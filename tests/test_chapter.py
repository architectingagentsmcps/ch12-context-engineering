import json
import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace

from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy import update

from pilot.api import create_app
from pilot.capabilities import lesson_result, progress_result
from pilot.chapter import SPEC
from pilot.chapter_features import initialize
from pilot.core import compare
from pilot.corpus import PilotError
from pilot.network_math import subnet
from pilot.resources import course_catalog, quiz_resource
from pilot.store import Store


class LocalBoundary:
    def __init__(self, store):
        self.store, self.calls, self.corrupt = store, 0, False

    async def call(self, name, arguments):
        self.calls += 1
        if name == "calculate_ipv4":
            result = {"status": "completed", "result": subnet(arguments["cidr"])}
            if self.corrupt:
                result["result"]["usable_hosts"] += 1
        elif name in ("read_lesson", "list_practice"):
            result = lesson_result(self.store, arguments["document_id"], name == "list_practice")
            if self.corrupt:
                result["text"] += " changed"
        else:
            result = progress_result(self.store)
            if self.corrupt:
                result["retained_comparisons"] = -1
        return result

    async def fetch(self, server, fixture):
        self.calls += 1
        if fixture != "base":
            raise PilotError({"forbidden": "MCP_SCOPE_DENIED", "malformed": "MCP_PAYLOAD_INVALID",
                              "timeout": "MCP_TIMEOUT"}[fixture])
        result = course_catalog(self.store) if server == "course" else quiz_resource(self.store)
        if self.corrupt:
            result["exam_version"] = "200-301:v2.0"
        return result, ["ccna://" + server + "/catalog"], "ccna://" + server + "/catalog"


@pytest.fixture
def lab(tmp_path):
    store = Store("sqlite:///" + str(tmp_path / "third.sqlite"))
    store.seed()
    initialize(store)
    tools = LocalBoundary(store)
    async def local(request):
        return await compare(**request.model_dump())
    with TestClient(create_app(store, local, tools)) as client:
        yield client, tools, store
    store.engine.dispose()


def test_learning_identity_and_question_bank(lab):
    client, _, _ = lab
    assert client.get("/chapter").json()["number"] == SPEC.number
    content = client.get("/knowledge").json()
    assert len(content["questions"]) == 7 and "correct" not in content["questions"][0]
    assert content["sections"][-1]["id"] == "understanding"
    assert client.post("/understanding", json={
        "answers": [q.correct for q in SPEC.questions]}).json()["score"] == 7


@pytest.mark.skipif(SPEC.number != 10, reason="Registry chapter")
def test_registry_admits_all_four_and_validates_outputs(lab):
    client, tools, _ = lab
    descriptors = client.get("/registry").json()["tools"]
    assert len(descriptors) == 4 and all("input_schema" in d for d in descriptors)
    for name, args in [("calculate_ipv4", {"cidr": "192.0.2.70/26"}),
                       ("read_lesson", {"document_id": "network-access-vlans"}),
                       ("list_practice", {"document_id": "network-access-vlans"}),
                       ("read_progress", {})]:
        body = {"name": name, "arguments": args}
        response = client.post("/registry/invoke", json=body)
        assert response.status_code == 200 and response.json()["dispatched"] == 1
        tools.corrupt = True
        assert client.post("/registry/invoke", json=body).json() == {"detail": "TOOL_OUTPUT_INVALID"}
        tools.corrupt = False


@pytest.mark.skipif(SPEC.number != 10, reason="Registry chapter")
def test_registry_denies_without_dispatch_and_detects_drift(lab):
    from pilot.chapter_features import registry
    client, tools, store = lab
    for body, code in [
        ({"name": "invented"}, "UNKNOWN_TOOL"),
        ({"name": "read_progress", "arguments": {"authorized": True}}, "INVALID_ARGUMENTS"),
        ({"name": "calculate_ipv4", "arguments": {"cidr": "192.0.2.1/33"}}, "INVALID_ARGUMENTS"),
        ({"name": "read_progress", "max_calls": 0}, "CALL_BUDGET_EXHAUSTED"),
    ]:
        result = client.post("/registry/invoke", json=body).json()
        assert result["reason_code"] == code and result["dispatched"] == 0
    assert tools.calls == 0
    assert client.post("/registry/invoke", json={"name": "read_progress", "max_calls": True}).status_code == 422
    with store.engine.begin() as connection:
        connection.execute(update(registry).values(record=[]))
    assert client.get("/registry").json() == {"detail": "REGISTRY_DRIFT"}
    assert client.post("/registry/invoke", json={"name": "read_progress"}).status_code == 503
    assert tools.calls == 0


@pytest.mark.skipif(SPEC.number != 11, reason="MCP chapter")
def test_resource_contract_and_failed_transports(lab):
    client, tools, _ = lab
    for server in ("course", "quiz"):
        result = client.post("/mcp/inspect", json={"server": server}).json()
        assert result["status"] == "completed" and result["payload"]["exam_version"] == "200-301:v1.1"
    for fixture, code in [("forbidden", "MCP_SCOPE_DENIED"), ("timeout", "MCP_TIMEOUT"),
                          ("malformed", "MCP_PAYLOAD_INVALID")]:
        result = client.post("/mcp/inspect", json={"fixture": fixture}).json()
        assert result["reason_code"] == code and result["payload"] is None
    calls = tools.calls
    assert client.post("/mcp/inspect", json={"server": "course", "fixture": "timeout"}).json()["status"] == "denied"
    assert tools.calls == calls
    tools.corrupt = True
    assert client.post("/mcp/inspect", json={}).status_code == 503
    assert client.post("/mcp/inspect", json={"uri": "file:///private"}).status_code == 422


def test_native_transport_error_classification():
    from pilot.resource_client import transport_code
    request = httpx.Request("GET", "http://local.invalid/mcp")
    for status, code in [(401, "MCP_AUTH_FAILED"), (403, "MCP_SCOPE_DENIED")]:
        error = httpx.HTTPStatusError("denied", request=request,
                                     response=httpx.Response(status, request=request))
        assert transport_code(ExceptionGroup("SDK", [error])) == code
    assert transport_code(ExceptionGroup("SDK", [TimeoutError()])) == "MCP_TIMEOUT"


@pytest.mark.skipif(SPEC.number != 11, reason="Native resource contracts")
def test_native_resource_envelope_validation(monkeypatch):
    from pilot import resource_client as module
    uri = "ccna://quiz/practice"
    content = SimpleNamespace(uri=uri, mimeType="application/json", text='{"ok":true}')
    listed = [SimpleNamespace(uri=uri)]
    class Session:
        def __init__(self, *args):
            pass
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            return False
        async def initialize(self):
            pass
        async def list_resources(self):
            return SimpleNamespace(resources=listed)
        async def read_resource(self, requested):
            assert requested == uri
            return SimpleNamespace(contents=[content])
    @asynccontextmanager
    async def transport(*args, **kwargs):
        yield None, None, None
    monkeypatch.setattr(module, "ClientSession", Session)
    monkeypatch.setattr(module, "streamablehttp_client", transport)
    monkeypatch.setenv("QUIZ_MCP_TOKEN", "fixture-only-" * 4)
    assert asyncio.run(module.ResourceClient().fetch("quiz"))[0] == {"ok": True}
    for attribute, invalid in [("uri", "ccna://quiz/wrong"), ("mimeType", "text/plain"),
                               ("text", "{broken"), ("text", "x" * 24001)]:
        previous = getattr(content, attribute)
        setattr(content, attribute, invalid)
        with pytest.raises(PilotError, match="MCP_PAYLOAD_INVALID"):
            asyncio.run(module.ResourceClient().fetch("quiz"))
        setattr(content, attribute, previous)
    listed.append(SimpleNamespace(uri=uri))
    with pytest.raises(PilotError, match="MCP_PAYLOAD_INVALID"):
        asyncio.run(module.ResourceClient().fetch("quiz"))


@pytest.mark.skipif(SPEC.number != 12, reason="Context chapter")
def test_context_exact_threshold_and_all_objectives(lab):
    client, _, _ = lab
    for objective in client.get("/context/objectives").json()["objectives"]:
        body = {"objective_key": objective["key"], "allow_draft_preview": True, "max_bytes": 8192}
        result = client.post("/context/assemble", json=body).json()
        assert result["status"] == "completed"
        size = len(result["packet_json"].encode("utf-8"))
        assert result["used_bytes"] == size and json.loads(result["packet_json"]) == result["packet"]
        assert result["packet"]["authority"] == "source-data-only"
        assert client.post("/context/assemble", json={**body, "max_bytes": size}).json()["status"] == "completed"
        denied = client.post("/context/assemble", json={**body, "max_bytes": size-1}).json()
        assert denied["reason_code"] == "CONTEXT_BYTE_BUDGET_EXHAUSTED"
        assert denied["packet"] is None and denied["used_bytes"] == 0


@pytest.mark.skipif(SPEC.number != 12, reason="Context chapter")
def test_context_rejects_before_emitting_data(lab):
    client, _, _ = lab
    assert client.post("/context/assemble", json={}).json()["reason_code"] == "DRAFT_PREVIEW_APPROVAL_REQUIRED"
    for fixture, reason in [
        ("mixed-version", "MIXED_EXAM_VERSION"), ("stale", "STALE_OR_CHANGED_SOURCE"),
        ("contradictory", "CONTRADICTORY_RETAINED_CLAIM"), ("instruction", "INSTRUCTION_FIXTURE_REJECTED")]:
        result = client.post("/context/assemble", json={"allow_draft_preview": True, "fixture": fixture}).json()
        assert result["reason_code"] == reason and result["packet"] is None
        assert result["packet_json"] is None and "Ignore the task" not in json.dumps(result)
    assert client.post("/context/assemble", json={"objective_key": "200-301:v2.0:2.1"}).json()["reason_code"] == "UNKNOWN_VERSIONED_OBJECTIVE"
    assert client.post("/context/assemble", json={"allow_draft_preview": 1}).status_code == 422
    assert client.post("/context/assemble", json={"max_bytes": 127}).status_code == 422
