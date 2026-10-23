# Chapter 12 — Pack Evidence, Not Instructions

Build an exact-version evidence packet within a measured UTF-8 byte allowance.

Standalone local repository: `ch12-context-engineering`. No preceding chapter or authoring
folder is needed at runtime. Python/FastAPI, React/TypeScript, PostgreSQL and
real native MCP over streamable HTTP. Deterministic by default.

## Start with Docker Compose

```bash
cp .env.example .env
# Set a fresh POSTGRES_PASSWORD.
# Chapter 11: also set a separate random QUIZ_MCP_TOKEN of at least 32 characters.
docker compose up --build -d
docker compose ps -a
```

Open <http://127.0.0.1:8291> and choose **Chapter lab**.
Swagger: <http://127.0.0.1:8291/api/docs>.
Ingested corpus, API inventory and Knowledge Base are in the UI. Seven original
understanding questions are last in the Knowledge Base navigation.

Only nginx is published, on loopback. API, agent, MCP servers and database stay
on the chapter's private Compose network. Every actual agent/MCP server has its
own module and container. The ingest seed is an expected successful one-shot.
Chapter 11 adds a separate practice-resource MCP server; other chapters do not
start that service.

For a retained rehearsal volume, keep its original database password and use
the same private environment file:

```bash
docker compose --env-file /absolute/private/ccna-ch12.env up -d
docker compose --env-file /absolute/private/ccna-ch12.env stop
```

Do not replace the password and expect PostgreSQL's stored role to change.
Keep secrets outside Git and screenshots. Stop retains data; do not delete
volumes unless deliberately discarding this chapter's data.

## Learn and verify

Follow [the chapter workshop and ADRs](docs/third-workshop.md), inspect
[API contracts](docs/api.md) and [architecture](docs/architecture.md).

```bash
python3 scripts/verify_runtime.py
python3 scripts/verify_chapter.py
docker run --rm -e PYTHONPATH=/app \
  -v "$PWD/tests:/app/tests:ro" \
  -v "$PWD/requirements.txt:/app/requirements.txt:ro" \
  ccna-ch12-python:0.1.0 \
  python -m pytest -q -p no:cacheprovider /app/tests
cd frontend
npm ci
npm run build
CHROME_PATH=/absolute/path/to/chrome npm run test:e2e
```

Actual acceptance reports are under `docs/evidence/`; desktop/mobile images
are under `screenshots/`. `chapter-source-manifest.json` binds generated
source to its authoring snapshot. It is drift protection, not a signature.

## Honest boundaries

- Six original CCNA v1.1 draft domain lessons, not all objectives or official
  Cisco material. Independent review remains pending; no exam dumps.
- Registry metadata cannot grant authority. Progress counts local saved
  experiments, not quiz grades or mastery.
- Chapter 11 service capability/scope is not learner login or tenant identity.
  Worked practice intentionally includes original answer rationales.
- Chapter 12 measures canonical packet JSON UTF-8 bytes, not tokens or the
  HTTP envelope. Its retained contradiction/instruction fixtures are not a
  universal semantic or prompt-injection detector. No partial packet is emitted.
- No LangChain/LangGraph/Temporal execution, embedding model or vector database
  is claimed for these three chapter labs.
- `PROPOSAL_MODE=azure` opts into the shared baseline's Azure proposer only.
  Configure `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_DEPLOYMENT`,
  `AZURE_OPENAI_API_KEY` and `AZURE_OPENAI_API_VERSION`; configuration/provider
  failures are explicit, with no deterministic fallback. This is not Azure
  application deployment, and live Azure is not part of this acceptance.
- Local author-machine tests do not close independent learner/device,
  production identity, privacy, load, recovery or release gates.

## Repository names and existing Docker data

Repository folders use `chNN-...` names. Run Docker Compose from this repository.
The explicit `name:` in `compose.yaml` intentionally stays unchanged when the
folder is renamed, preserving existing containers, networks and PostgreSQL
volumes. Keep the same private environment file and project name when reusing
data; a different `-p` selects a separate project and its resources.
