"""Real HTTP acceptance against the selected standalone Compose deployment."""

from datetime import datetime, timezone
import json
from pathlib import Path
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
chapter = json.loads((ROOT / "chapter.json").read_text())
base = f"http://127.0.0.1:{chapter['port']}/api"


def api(path, body=None):
    request = Request(base + path, headers={"Content-Type": "application/json"},
                      data=json.dumps(body).encode() if body is not None else None)
    with urlopen(request, timeout=15) as response:
        return json.load(response)


checks = []
number = chapter["number"]
if number == 10:
    assert len(api("/registry")["tools"]) == 4
    for name, arguments in [("calculate_ipv4", {"cidr": "192.0.2.70/26"}),
                            ("read_lesson", {"document_id": "network-access-vlans"}),
                            ("list_practice", {"document_id": "network-access-vlans"}),
                            ("read_progress", {})]:
        result = api("/registry/invoke", {"name": name, "arguments": arguments})
        assert result["status"] == "completed" and result["dispatched"] == 1, result
    checks.append("all four typed capabilities execute through actual native MCP")
    for body, code in [({"name": "invented"}, "UNKNOWN_TOOL"),
                        ({"name": "read_progress", "arguments": {"authority": "all"}}, "INVALID_ARGUMENTS"),
                        ({"name": "read_progress", "max_calls": 0}, "CALL_BUDGET_EXHAUSTED"),
                        ({"name": "calculate_ipv4", "arguments": {"cidr": "192.0.2.1/33"}}, "INVALID_ARGUMENTS")]:
        result = api("/registry/invoke", body)
        assert result["reason_code"] == code and result["dispatched"] == 0, result
    checks.append("unknown/extra/invalid arguments and zero allowance denied before dispatch")
elif number == 11:
    for server in ("course", "quiz"):
        result = api("/mcp/inspect", {"server": server})
        assert result["status"] == "completed" and result["uri"] in result["discovered"], result
    checks.append("native discovery and resource reads from two separate deployed MCP servers")
    for fixture, code in [("forbidden", "MCP_SCOPE_DENIED"),
                          ("malformed", "MCP_PAYLOAD_INVALID"), ("timeout", "MCP_TIMEOUT")]:
        result = api("/mcp/inspect", {"fixture": fixture})
        assert result["status"] == "failed" and result["reason_code"] == code, result
        assert result["payload"] is None
    checks.append("actual service-scope rejection, malformed response and real slow-read timeout")
else:
    assert api("/context/assemble", {})["reason_code"] == "DRAFT_PREVIEW_APPROVAL_REQUIRED"
    for objective in api("/context/objectives")["objectives"]:
        body = {"objective_key": objective["key"], "allow_draft_preview": True, "max_bytes": 8192}
        result = api("/context/assemble", body)
        assert result["status"] == "completed", result
        size = len(result["packet_json"].encode("utf-8"))
        assert result["used_bytes"] == size
        assert api("/context/assemble", {**body, "max_bytes": size})["status"] == "completed"
        denied = api("/context/assemble", {**body, "max_bytes": size-1})
        assert denied["reason_code"] == "CONTEXT_BYTE_BUDGET_EXHAUSTED" and denied["packet"] is None
    checks.append("all six mapped objectives assemble; exact byte threshold passes, one byte less fails")
    for fixture, code in [("mixed-version", "MIXED_EXAM_VERSION"), ("stale", "STALE_OR_CHANGED_SOURCE"),
                          ("contradictory", "CONTRADICTORY_RETAINED_CLAIM"),
                          ("instruction", "INSTRUCTION_FIXTURE_REJECTED")]:
        result = api("/context/assemble", {"allow_draft_preview": True, "fixture": fixture})
        assert result["reason_code"] == code and result["packet"] is None, result
    checks.append("mixed version, stale, contradictory and instruction fixtures emit no packet")
out = ROOT / "docs/evidence/chapter-runtime.json"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps({"status": "passed", "chapter": number, "checks": checks, "artifacts": {},
                          "recorded_at": datetime.now(timezone.utc).isoformat(),
                          "qualification": "Actual deterministic author-machine HTTP/MCP/PostgreSQL; "
                          "not independent review or production qualification"}, indent=2) + "\n")
print(json.dumps({"status": "passed", "chapter": number, "checks": len(checks)}))
