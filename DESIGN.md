# xmagic-sdk — Design Plan

A Python SDK and CLI for [xMagic](https://xmagic.ai), Stochastic's AI agent platform.

Status: **Draft v0.1** · Target: Python >= 3.10 · License: Apache-2.0

---

## 1. Goals

1. **MCP server scaffolding** — `xmagic mcp init` generates a containerized MCP server
   (Dockerfile included) that satisfies xMagic's custom-tool contract: a public HTTPS
   MCP endpoint returning well-structured JSON.
2. **xMagic API access** — first-class Python client + CLI for chat (sync, streaming,
   async/webhook), tools, skills, agents, and Drive (knowledge base).
3. **Multi-provider extensibility** — a thin `Provider` interface with first-party
   adapters for xMagic and OpenAI, plus a LiteLLM adapter for the long tail
   (Anthropic and Google included). Anthropic/Google natives are reserved, §4.
4. **Bring-your-own-model** — select any provider/model at call time or via config
   using your own API keys (`provider:model` notation, e.g. `anthropic:claude-sonnet-5`).
5. **Local web app** — `xmagic serve` runs a local reverse proxy for the hosted xMagic
   web app with local config injection, plus a minimal built-in status/chat fallback UI.
6. **Coding-agent bridge** *(proposed, §11)* — an MCP server template that lets an xMagic
   chat agent delegate repo work to an open-weights coding agent running on your infra.
7. **Document redactor** *(proposed, §12)* — a reference MCP tool that redacts PII using
   local models, and the first template to validate `mcp init --template`.

### Non-goals (v0.x)

- Re-implementing the full xMagic web frontend.
- Agent orchestration frameworks (we expose primitives, not a graph runtime). §11 wraps
  an existing harness; it does not build one.
- Hosting/deployment of MCP servers beyond templates and docs (no built-in PaaS).
  Wrapping xMagic's own hosted deployment once the platform offers it is in scope;
  see §10.1.

---

## 2. xMagic platform facts (from docs.xmagic.ai)

These constrain the design:

| Aspect | Detail |
|---|---|
| Base URL | `https://api.xmagic.ai/xmagic-backend/v1` |
| Auth | API key via `x-api-key` header (dashboard → Settings → API Keys) |
| Entities | Agent (`agent_id`) → Chat (`chat_id`) → Message (`message_id`); Jobs = workflows |
| Chat types | `playground`, `configuration`, `interact`, `standard` |
| Chat | `POST /agents/{agent_id}/chats` |
| Query | `POST /agents/{agent_id}/chats/{chat_id}/query` (`is_stream` → SSE) |
| Async query | `POST /agents/{agent_id}/chats/{chat_id}/async_query` (webhook delivery) |
| SSE events | `reasoning`, `response`, `live_update`, `[DONE]` |
| Files | `POST /uploaded-files` → file id referenced in queries |
| Drive API | Folder/file CRUD, upload w/ auto-indexing, ZIP download |
| Custom tools | Registered in dashboard: name, description, **public HTTPS MCP server URL**, optional API key |
| Skills | `.zip` with `SKILL.md` (YAML frontmatter: `name`, `description`) + supporting files; attached at agent/subagent scope |
| Rate limits | Free 20 rpm · Pro 100 rpm · Business 500 rpm · Enterprise custom |
| Errors | `{error_code, message}`; 400/401/404/429 |

### Known documentation gaps (tracked as open questions, §10)

- No published Dockerfile/container spec for MCP servers — we define a sane default
  (streamable-HTTP MCP on `/mcp`) and keep the template configurable.
- No public API documented for registering custom tools or uploading skills — the CLI
  packages/validates locally and (for now) hands off to the dashboard; API wiring is
  isolated behind interfaces so it can be added without breaking changes.

---

## 3. Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                        CLI (Typer)                          │
│  xmagic chat · mcp · skills · tools · drive · serve · cfg   │
└──────────────┬──────────────────────────────┬───────────────┘
               │                              │
┌──────────────▼───────────┐   ┌──────────────▼───────────────┐
│   Provider layer          │   │  Web app proxy (`serve`)     │
│   base.Provider (ABC)     │   │  Starlette/FastAPI reverse   │
│   ├─ XMagicProvider ──┐   │   │  proxy → app.xmagic.ai       │
│   ├─ OpenAIProvider   │   │   │  + header/config injection   │
│   ├─ AnthropicProvider│   │   │  + fallback local UI         │
│   ├─ GoogleProvider   │   │   └──────────────────────────────┘
│   └─ LiteLLMProvider  │   │
└───────────────────────┼───┘   ┌──────────────────────────────┐
                        │       │  MCP toolkit                 │
┌───────────────────────▼───┐   │  scaffold templates:         │
│   xMagic API client        │   │  server.py (MCPServer,       │
│   httpx sync+async, SSE,   │   │  streamable-http) +          │
│   retries, pydantic models │   │  Dockerfile + compose        │
└────────────────────────────┘   └──────────────────────────────┘
```

### Package layout

```
src/xmagic/
├── __init__.py            # XMagicClient, AsyncXMagicClient, __version__
├── config.py              # Settings: env > file (~/.config/xmagic/config.toml) > defaults
├── errors.py              # XMagicError hierarchy (Auth, RateLimit, NotFound, ...)
├── config_codec.py        # YAML↔JSON codec for agent config editing (PyYAML)
├── client/
│   ├── http.py            # httpx transport, x-api-key, retries/backoff, SSE
│   ├── models.py          # Pydantic v2 models (Chat, Message, StreamEvent, ...)
│   ├── chats.py           # create chat, query (sync/stream/async), messages
│   ├── files.py           # uploaded-files
│   ├── drive.py           # knowledge-base folders/files
│   ├── agents.py          # agent list, temporary config CRUD, save/deploy, subagents
│   ├── phones.py          # phone number listing and association
│   ├── worklists.py       # background tasks and recurring schedules
│   └── workspaces.py      # workspace listing and switching
├── worklist_codec.py      # YAML templates and validation for Worklists
├── providers/
│   ├── base.py            # Provider ABC: complete(), stream(); ModelRef parsing
│   ├── registry.py        # "provider:model" resolution, entry-point plugins
│   ├── xmagic.py          # maps chat completion semantics onto agent chats
│   ├── openai.py          # implemented; optional extra [openai]
│   ├── anthropic.py       # reserved extension point — no extra, not implemented
│   ├── google.py          # reserved extension point — no extra, not implemented
│   └── litellm.py         # optional extra [litellm] — the multi-provider path
├── skills/
│   └── packaging.py       # validate SKILL.md frontmatter, build/inspect zips
├── mcp/
│   ├── scaffold.py        # `xmagic mcp init` project generator
│   └── templates/         # server.py, Dockerfile, compose, pyproject, README
├── webapp/
│   └── proxy.py           # reverse proxy + fallback UI (extra: [serve])
└── cli/
    ├── main.py            # Typer app, sub-app mounting
    └── ...                # agents.py, chat.py, mcp.py, skills.py, tools.py, drive.py, 
                           # serve.py, configure.py, worklists.py, workspaces.py
```

---

## 4. SDK surface (Python)

```python
from xmagic import XMagicClient

client = XMagicClient()  # key from env/config
chat = client.chats.create(agent_id, title="demo", chat_type="standard")

# Blocking
resp = client.chats.query(agent_id, chat.id, "Summarize this file", uploaded_files=[file_id])

# Streaming (SSE)
for event in client.chats.stream(agent_id, chat.id, "Explain step by step"):
    if event.type == "response":
        print(event.text, end="")

# Async client mirrors the sync API 1:1
from xmagic import AsyncXMagicClient
```

Provider layer (BYO model):

```python
from xmagic.providers import get_provider

llm = get_provider("openai:gpt-5")  # or "xmagic:<agent_id>", "litellm:groq/..."
result = llm.complete(messages=[...], model="gpt-5")
for chunk in llm.stream(messages=[...], model="gpt-5"):
    ...  # anthropic:/google: reserved -- reach both through litellm:
```

Design rules:

- `Provider` is intentionally minimal (`complete`, `stream`, `capabilities`) —
  normalization lives in adapters, not callers.
- `XMagicProvider` adapts agent-chat semantics to the message interface (creates an
  ephemeral `standard` chat per session unless given a `chat_id`).
- Third parties register providers via the `xmagic.providers` entry-point group.
- **`OpenAIProvider` is the one vendor-native adapter**, and the worked example
  of the pattern: message mapping, vendor errors translated into this SDK's own
  hierarchy, and a stream ending in a terminal `done` chunk. It keeps `[openai]`.
- **LiteLLM covers the rest.** It reaches Anthropic, Google and ~150 other
  vendors through a single optional extra, so `AnthropicProvider` and
  `GoogleProvider` stay reserved extension points: the classes and entry points
  exist, but they ship no extra and no implementation. Build one natively only if
  a vendor-specific need (parameters, auth, transport) makes routing through
  LiteLLM wrong, and add its extra at that point -- copying `openai.py`.

---

## 5. CLI surface

```
xmagic configure                      # interactive setup; writes config.toml
xmagic chat [--agent ID | --model provider:model] [--stream/--no-stream] [-f FILE]
xmagic workspaces [NAME | --id ID]    # list or switch accessible workspaces
xmagic agents                         # list agents in current workspace
xmagic agents config [--agent ID] [-C "prompt"]  # edit temp config as YAML, or via Composer
xmagic agents deploy [--agent ID] [--version NAME] [--phone ID | --no-phone]
                                                # save + deploy; optional phone association
xmagic agents list                    # as API coverage allows
xmagic worklists                       # list one page of background tasks
xmagic worklists get TASK_ID            # task metadata plus latest result
xmagic worklists create|edit TASK_ID   # edit task YAML; --input FILE uploads inputs
xmagic worklists cancel|delete TASK_ID # stop or delete a task
xmagic worklists review [TASK_ID]      # review tasks marked needs_review
xmagic worklists schedules ...         # inspect/edit/pause/resume/delete schedules
xmagic drive ls [FOLDER] [-R]|mkdir|info|rename|upload|download|rm
xmagic skills new NAME                # scaffold SKILL.md + layout
xmagic skills validate PATH           # frontmatter/zip lint
xmagic skills pack PATH               # build upload-ready zip
xmagic tools register --dry-run       # emits dashboard checklist until an API exists
xmagic tools list --url URL           # MCP tools/list against a running server
xmagic tools call NAME --url URL      # invoke one tool directly (see §6.1)
xmagic mcp init NAME                  # scaffold containerized MCP server
xmagic mcp dev [--tunnel]             # run locally; hint ngrok/cloudflared for HTTPS
xmagic serve [--port 8377]            # local web app proxy
xmagic models list                    # models across configured providers
```

Every command that produces data takes `--json`. Under it, stdout carries one
JSON document and nothing else — no table, no footnote, no progress line — and
errors go to stderr with a non-zero exit, so `xmagic ... --json | jq` works
without cleanup and a script branches on the exit code. JSON is written with
`json.dumps`, not Rich, so a script gets exact bytes rather than a highlighted,
width-bound rendering. Interactive commands (`configure`, `mcp init|dev`,
`skills new|pack`, `serve`, `tools register`, and an interactive `chat`) have
no `--json`: they produce files or a session, not data.

Config precedence: CLI flags > env (`XMAGIC_API_KEY`, `XMAGIC_BASE_URL`,
`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GOOGLE_API_KEY`, ...) >
`~/.config/xmagic/config.toml` > defaults. Keys are never written to project dirs.

Agent deployment validates ownership without switching workspaces: it requires
the current workspace id and compares it with the agent's `organization_id`.
Phone association is optional and can be selected interactively, supplied with
`--phone`, or disabled with `--no-phone`; unavailable phone services are
reported and skipped rather than treated as a successful association. GUI
editors used by `agents config` should be launched with `--wait` so the CLI can
observe the saved YAML file.

---

## 6. MCP server toolkit (Goal 1)

`xmagic mcp init my-tool` generates:

```
my-tool/
├── Dockerfile              # python:3.12-slim + uv, non-root, HEALTHCHECK
├── compose.yaml            # local run on :8000
├── pyproject.toml          # deps: mcp>=2.0,<3 (MCPServer)
├── src/my_tool/server.py   # MCPServer app, streamable-http transport at /mcp
├── .env.example            # TOOL_API_KEY for xMagic's optional key field
└── README.md               # register-with-xMagic walkthrough
```

Contract targeted (per xMagic custom-tools guide):

- **Transport**: MCP streamable HTTP mounted at `/mcp` (works behind any HTTPS LB).
- **Auth**: optional shared secret; template validates the API key xMagic sends.
- **Responses**: tools return structured JSON; template includes error envelopes,
  timeouts, and request logging (docs explicitly recommend all three).
- **Deploy**: container is platform-agnostic (Cloud Run, Fly.io, ECS, k8s). Dev flow:
  `xmagic mcp dev --tunnel` prints a cloudflared/ngrok command to get a temporary
  public HTTPS URL for dashboard registration.

If/when xMagic publishes an official container spec, only `mcp/templates/` changes.

### 6.1 Local tool invocation (open)

Developing a custom tool currently means: `docker compose up` → tunnel →
register in the dashboard → open a chat → hope the agent decides to call it.
That is minutes per iteration, and the last step is not under our control — a
tool that is broken and a tool the agent simply declined to invoke produce the
same result. Anything built on §11 or §12 will feel this constantly.

Two independent halves:

**Local — ours to build.** `xmagic tools list --url` and `xmagic tools call NAME
--url` speaking MCP streamable HTTP straight to a running server. No account, no
tunnel, no registration. This also gives `mcp init` a real integration test: scaffold
a project, start it, call `ping`, assert the response — which is the gap TODO.md
flags on `docker build` coverage, approached from the other side.

**Remote — a platform question.** Can a *registered* tool be invoked through the
xMagic API directly, rather than only as a side effect of an agent chat? If yes,
tools become testable against the real platform and scriptable in CI. If no, the
dashboard-plus-chat loop is the only integration test that exists. Tracked in §10.

Open design point: whether these live under `xmagic tools` (next to `register`) or
`xmagic mcp` (next to `init`/`dev`). The local command is an MCP client; the remote
one is an xMagic API call. Grouping them by user intent argues for `tools`; grouping
by what they actually talk to argues for splitting them.

---

## 7. Local web app (Goal 5)

Chosen approach: **local proxy of the hosted xMagic web app**.

- `xmagic serve` starts a Starlette reverse proxy on `localhost:8377` forwarding to
  the hosted app, streaming bodies, rewriting `Host`/cookies as needed, and injecting
  local configuration (e.g., default agent, API base override for self-hosted xMagic
  deployments — the platform supports own-cloud installs).
- **Known risks** (documented, not hidden): CSP headers, third-party auth cookies, and
  frontend changes on xMagic's side can break proxying. Mitigations: header rewrite
  allowlist, `--passthrough` mode, and a built-in minimal chat UI (single HTML page
  talking to our own `/api/*` endpoints backed by the SDK) as a graceful fallback.
- For self-hosted/enterprise xMagic deployments, `--upstream URL` points the proxy at
  the customer's own instance — this is the strongest use case for the proxy design.

---

## 8. Cross-cutting concerns

- **HTTP**: httpx with retries + exponential backoff on 429/5xx honoring
  `Retry-After`; client-side rate-limit awareness per plan tier.
- **Stream lifecycle**: `chats.stream()` and every `Provider.stream()` return
  a `Stream` (`AsyncStream` on the async client): an iterator with a
  `close()` / `aclose()` that raises `GeneratorExit` at the suspended `yield`,
  unwinding the transport's `with connect_sse(...)` and closing the response
  right then. That is also how a query is cancelled. Both are context managers.
  Without it, a stream abandoned mid-loop was released at garbage collection —
  and an abandoned *async* generator only when the loop's finalizer ran, which
  after the loop is gone is never. Adapters close the vendor's stream too when
  it offers a `close()` (OpenAI's does; LiteLLM's wrapper does not).
  **Streams are not retried**, on purpose: a 429 on `chats.stream` fails on the
  first attempt while `chats.query` gets the backoff schedule. Restarting a
  stream re-sends the query, and whether a partially-delivered query is safe to
  re-send is a platform fact — does the agent see it twice? — that only the
  platform can state (#5). Until it does, the honest behaviour is to raise and
  let the caller decide.
- **Logging and identification**: the package logs under `xmagic` (transport
  under `xmagic.http`) with a `NullHandler` at the root, so it is silent until
  the application attaches a handler — the CLI does on `-v`. Request and
  response lines (method, path, status, elapsed, server request id) are
  `DEBUG`; a retry is `INFO`, since it is the one event worth hearing about by
  default. Headers and bodies are never logged: the request carries the API
  key. Every request sends `User-Agent: xmagic-sdk/<v> python/<v> httpx/<v>`,
  which is what makes server-side version telemetry possible at all. Provider
  adapters keep their vendors' own user agents — overriding OpenAI's would
  corrupt *their* telemetry to feed ours.
- **Two HTTP stacks, and the rule for them**: `mcp` (2.x) requires `httpx2`, a
  separate distribution from the `httpx` this package uses — separate import
  names, so nothing complains at install time and `[mcp]` installs both. The rule:
  **anything constructed to cross into `mcp` uses `httpx2`; everything else uses
  `httpx`.** Today that boundary is one call site, `mcp/client.py::_target`, which
  builds the `httpx2.AsyncClient` that `streamable_http_client` calls `.sse()` on.
  Handing it an `httpx` client instead fails only when a server opens that
  standalone stream, so request/response tools keep working and the bug stays
  latent (#28). `httpx2.*` is in the mypy overrides, which is what turns the
  boundary into something checked rather than remembered. We accepted the
  split instead of migrating: the 4 source files are mechanical, but 14 test files
  mock through respx, which intercepts `httpx` only. Revisit on a trigger, not a
  schedule — a third crossing appearing, or `mcp` returning to mainline `httpx`
  (#34). `openai` 3.x also runs on `httpx2`, but it builds its own client and
  nothing of ours crosses into it, so it is not a crossing; its tests reach
  respx through a transport bridge in `tests/conftest.py`.
- **Errors**: typed hierarchy mapping `{error_code, message}`; response-shape and
   editor failures also stay under `XMagicError`; never swallow bodies.
- **Streaming**: one SSE parser (httpx-sse) shared by SDK and CLI; events typed as
  `Reasoning | Response | LiveUpdate | Done`.
- **Security**: keys via env/keyring-style config only; redact `x-api-key` in logs;
  MCP template ships auth-on-by-default.
- **Testing**: pytest + respx (httpx mocking); recorded SSE fixtures; template
  golden-file tests for `mcp init`; CLI tests via Typer's runner.
- **Packaging**: uv + hatchling; extras: `[openai] [litellm] [serve] [mcp] [all]`;
  single console script `xmagic`. A vendor extra only where the adapter is
  implemented — see §4.
- **Git conventions**: [Conventional Commits](https://www.conventionalcommits.org)
  for all commit messages (`feat:`, `fix:`, `docs:`, `test:`, `chore:`,
  `refactor:`; scope optional, e.g. `feat(mcp): ...`). Enables changelog
  generation and semantic-version bumps at release time.

---

## 9. Roadmap

| Phase | Scope |
|---|---|
| **0 — Scaffold** (this session) | Repo layout, pyproject, config, CLI skeleton, MCP templates |
| **1 — Core client** | chats/query/stream/files, errors, retries; `xmagic chat` end-to-end |
| **2 — MCP toolkit** | `mcp init/dev`, template hardening, register walkthrough |
| **3 — Providers** *(partly done)* | `OpenAIProvider` ✅ and `LiteLLMProvider` ✅ implemented. Remaining: `models list`. xMagic documents no model selection (`model` is an agent id), so bring-your-own-model lives entirely in the adapters; Anthropic/Google stay reserved, see §4 and §10.6 |
| **4 — Skills & Drive** | skills new/validate/pack, drive CRUD |
| **5 — Serve** | proxy + fallback UI, `--upstream` for self-hosted |
| **6 — Polish** | docs, examples, CI, PyPI release |
| **7 — Document redactor** *(proposed)* | `mcp init --template redactor`; see §12 |
| **8 — Coding-agent bridge** *(proposed)* | `mcp init --template coding-agent`; see §11 |
| **9 — Tool calling** *(A + B + C done)* | Typed `tools=` on the provider interface. Stages A and C shipped 2026-08-24, streaming (B) followed; the execution loop (D) was decided in scope on 2026-09-15 and is the next piece of work — see §13.8 Q1 |
| **10 — Structured output** *(done)* | `response_format=` takes a pydantic model, `Completion.parsed` carries the validated instance; see §14 |

## 10. Open questions

These, plus the platform-facing questions in §11.9 and §12.11, are consolidated for the
platform team in [#5](https://github.com/stochasticai/xmagic-sdk/issues/5).

1. Does xMagic expose (or plan) APIs for custom-tool registration and skill upload?
   (CLI currently stops at "packaged + validated, register in dashboard".)
   **Partly resolved 2026-09-12:** `/v1/custom-tool-configs` (registration) and
   `/v1/mcp-servers` (hosted deployment) are both reachable and validate input.
   Hosting is on the platform roadmap but not offered yet — deployments are
   rejected before scheduling. Neither surface is documented. Details in
   TODO.md Phase 2.
2. Exact MCP transport xMagic's agent runtime speaks (streamable HTTP assumed; SSE
   legacy transport kept available behind a template flag).
3. Web-app proxy viability against the hosted app's CSP/auth — validate early in
   Phase 5; fallback UI is the hedge.
4. ~~Are agent listing/management endpoints public?~~ **Resolved** — `GET /agents`, temporary-config read/write, save, and deploy endpoints are live and confirmed. `xmagic agents` is implemented.
5. Can a registered custom tool be **invoked** through the API, independently of an
   agent chat? Decides whether tools are testable against the real platform and
   scriptable in CI, or whether the dashboard-plus-chat loop is the only integration
   test available. See §6.1.
6. **Is model selection a supported surface at all?** As of 2026-08-05 the docs say
   no: none of the 15 endpoints in the API reference takes a `model` parameter, no
   endpoint lists available models, and none of the 103 documented pages covers
   choosing one (agent-config offers only an "Allow Model's Knowledge" toggle,
   which concerns pretrained knowledge rather than model choice). Whatever the
   platform does internally is undocumented, so we treat it as unsupported and
   build nothing against it. If it is meant to be public, it needs documenting
   before `xmagic models list` can mean anything on the xMagic side — today that
   command can only report what LiteLLM can reach.

---

## 11. Coding-agent bridge (proposed)

> **Status: proposed, not accepted.** Nothing here is implemented. This section exists
> to be reviewed and either adopted into the roadmap or dropped. Review thread:
> [#3](https://github.com/stochasticai/xmagic-sdk/issues/3).

### 11.1 Motivation

Drive a coding agent from the xMagic chat interface — "fix the flaky test in
`payments/`" typed into a chat, executed by a real coding harness against a real
checkout — with the model being open weights on infrastructure you control.

### 11.2 Why wrap `pi` rather than build a harness

[`earendil-works/pi`](https://github.com/earendil-works/pi) (formerly `badlogic/pi-mono`)
is a minimal terminal coding harness: a four-tool core (Read, Write, Edit, Bash),
extensible via TypeScript extensions, skills, and prompt templates rather than by
forking. It ships an **RPC mode** (JSON protocol over stdio) intended for exactly this
— being driven by another process — and the monorepo already includes vLLM pods for
serving open weights.

Building our own harness would mean re-deriving the agent loop, tool dispatch, and
session state that pi already has, and would land squarely on our stated non-goal (§1).
Wrapping it does not. **pi is TypeScript**, so the harness itself cannot live in this
Python package regardless; only the bridge can.

### 11.3 Controlling constraint

xMagic reaches custom tools **only at public HTTPS MCP URLs** (§2). Therefore pi runs
**server-side**, in a container we deploy. The developer's machine is never exposed.

**Rejected alternative — local pi behind a tunnel.** Exposing an exec-capable MCP server
from a developer machine means a public internet URL granting arbitrary code execution
on that machine, gated on one shared secret. Workable for a local demo with eyes open;
it must not become the documented path.

### 11.4 Architecture

```
                        Developer
                            │  "fix the flaky test in payments/"
                            ▼
                 ┌──────────────────────┐
                 │  xMagic chat         │   agent (+ optional "coder"
                 │  hosted UI/runtime   │    subagent) with skills attached
                 └──────────┬───────────┘
                            │  custom tool call, public HTTPS
                            ▼
┌───────────────────────────────────────────────────────────┐
│  coding-agent MCP server            (you deploy)          │
│  MCPServer · streamable-HTTP /mcp · TOOL_API_KEY enforced │
│                                                           │
│    code_task_start   ──▶ job store ──┐                    │
│    code_task_status  ◀───────────────┤                    │
│    code_task_result  ◀───────────────┤                    │
│    code_task_cancel  ──▶─────────────┘                    │
│                          │                                │
│                          ▼  spawn; JSON over stdio        │
│                 ┌────────────────────┐                    │
│                 │  pi  (RPC mode)    │                    │
│                 │  Read Write Edit   │                    │
│                 │  Bash              │                    │
│                 └─────────┬──────────┘                    │
│                           │                               │
│              ephemeral git worktree, one per job          │
│                           │                               │
└───────────────────────────┼───────────────────────────────┘
                            │  OpenAI-compatible
                            ▼
                 ┌──────────────────────┐
                 │  vLLM — open weights │
                 │  your GPU            │
                 └──────────────────────┘

  output: branch + patch (+ PR url), never a push to a protected ref
```

Nothing leaves your infrastructure except the chat text itself.

### 11.5 Tool surface — job-shaped, not blocking

MCP tool calls are request/response; a pi run takes minutes. A single blocking
`code_task` would time out. So the surface is a job:

```
code_task_start(repo, instruction, base_ref="main", timeout_s=1800)
    -> {job_id, state}

code_task_status(job_id)
    -> {state, elapsed_s, log_tail, turns, tokens}

code_task_result(job_id)
    -> {state, summary, patch, files_changed, branch, pr_url, error}

code_task_cancel(job_id)                      # optional but cheap
    -> {state}
```

`state` ∈ `queued | running | succeeded | failed | timeout | cancelled`.

Where the status fields come from, verified against pi (11.6): `tokens` from the
`usage` block pi puts on every assistant message, with session totals from its
`get_session_stats` command; `turns` by counting `turn_start` events, since pi keeps no
turn counter; `log_tail` from the event stream itself.

The agent polls `code_task_status` between turns; `log_tail` is what makes the chat feel
live. MCP progress notifications over streamable HTTP are the more elegant option, but
agent-side support is unverified — polling is the version that works today.

Note `async_query` (§2) does **not** help here: it is chat-side delivery, not tool-side.

### 11.6 pi driver

The MCP server is Python (MCPServer, consistent with the existing template in §6), so the
driver is a subprocess wrapper over pi's RPC mode:

```python
async def run_pi(workdir: Path, instruction: str, on_event) -> PiResult:
    proc = await asyncio.create_subprocess_exec(
        "pi",
        "--mode",
        "rpc",
        "--no-session",  # plus --provider P --model M
        cwd=workdir,  # pi has no --cwd flag
        stdin=PIPE,
        stdout=PIPE,
        stderr=PIPE,
    )
    prompt = {"id": "1", "type": "prompt", "message": instruction}
    proc.stdin.write(json.dumps(prompt).encode() + b"\n")
    await proc.stdin.drain()

    async for line in proc.stdout:  # JSONL, LF-delimited
        event = json.loads(line)
        on_event(event)  # appended to the job's log_tail
        if event.get("type") == "agent_settled":
            break
    proc.stdin.close()  # pi exits 0 when stdin closes
    ...
```

**Verified against pi 0.85.1** (`earendil-works/pi` at `8a7b0c0`, 2026-09-15; the RPC
mode lives in `packages/coding-agent/src/modes/rpc/` and `docs/rpc.md` matches it).
The first draft of this sketch had three details wrong, all load-bearing:

- **The flag is `--mode rpc`.** There is no `--rpc`, and pi ignores unknown flags rather
  than rejecting them, so the wrong flag silently starts interactive mode.
- **The prompt field is `message`**, not `text`. Every command gets a `response` line
  back with `success` and, on failure, `error`; an `id` on the command is echoed.
- **There is no `done` event.** `agent_settled` means nothing more will run.
  `agent_end` fires per low-level run and can be followed by an automatic retry,
  compaction, or a queued follow-up, so it is the wrong signal to stop on.

What else a real driver needs, all present:

- **Cancel:** send `clear_queue`, then `abort`, and wait for the abort response.
  **Shutdown:** close stdin, or SIGTERM.
- **Tool calls** arrive as `tool_execution_start` / `_update` / `_end` events carrying
  `toolCallId`, `toolName`, `args`, and on end `result` and `isError`.
- **Usage:** every assistant message carries `usage` (input, output, cache tokens, cost)
  and a `stopReason`; `get_session_stats` returns session totals.
- **Model:** `--provider` and `--model` at launch, or a `set_model` command. pi exits 1
  at startup if no model resolves. OpenAI-compatible endpoints such as vLLM go through
  pi's models configuration, which was not audited.
- **Two ways to hang.** Extensions can emit `extension_ui_request` events that block
  until the client answers; run with `--no-extensions` or answer them. And project-local
  skills and extensions under the working directory load only when the project is
  trusted, so the driver passes `--approve` or the repo's own skills never load.

pi's **print mode** would be simpler. Its text form yields only the final answer, but
`--mode json` streams the same events in a single shot, so a `log_tail` is possible
there too. RPC is still the right choice: it is the only mode with cancellation, which
11.5 requires.

### 11.7 Isolation

The server executes model-authored shell commands. The existing template's non-root user
and healthcheck (§6) are a floor, not sufficient:

- **No ambient cloud credentials** in the job container — no instance metadata access, no
  mounted service-account keys.
- **Scoped per-repo token**, not an org-wide one. Least privilege that still allows a
  branch push.
- **Ephemeral worktree per job**, destroyed on completion; no state shared between jobs.
- **Egress restrictions** — the model endpoint and the git host, not the open internet.
- **Wall-clock and turn caps**, enforced by the server rather than trusted to the prompt.
- Output is a **branch or patch**. Never a push to a protected ref, never a deploy.

### 11.8 What lands where

| Piece | Home | Rough size |
|---|---|---|
| `coding-agent` template set | **this repo**, `mcp/templates/coding-agent/` | ~500 lines |
| `--template` flag on `mcp init` | **this repo**, `mcp/scaffold.py` | ~30 lines |
| Deployed bridge service | **separate repo**, generated from the template | — |
| pi extensions / skills | **separate repo** (TypeScript) | — |

Shipping MCP server templates is already this package's job (§6), and `scaffold.py` is a
56-line dict-driven generator — a second template set is a small, natural extension. The
running service is not our artifact; the scaffold for it is.

**Sequencing:** the `--template` machinery should be proven by the document redactor
(§12) first. It needs the same scaffold change and the same xMagic tool contract, but
carries none of the arbitrary-code-execution risk — a cheaper way to find out whether
the multi-template approach is right.

Template breakdown (~500 lines): `server.py` four tools + job store (~200), `pi_driver.py`
(~120), `jobs.py` asyncio job registry (~80), `Dockerfile` python + node + pi + git (~40),
compose/pyproject/README/.env (~60).

### 11.9 Open questions for review

**Verified (2026-09-15, against pi 0.85.1 at `8a7b0c0`):**

- **pi's RPC contract** (formerly Q3) — the driver sketch in 11.6 is now the verified
  shape. Three assumptions were wrong: the flag, the prompt field, and the terminal
  event. Everything the bridge needs beyond that exists and is documented.
- **xMagic skills and pi skills share a format** (formerly Q4) — yes. Both are the
  Agent Skills convention: a `SKILL.md` whose YAML frontmatter carries `name` and
  `description`, plus free supporting files referenced by relative path. An xMagic
  skill zip (`skills/packaging.py`) runs in pi after one step, unzipping it into a
  directory pi scans (`.pi/skills/` under the working directory, or any path given to
  `--skill`), because pi loads directories and has no archive loader. No frontmatter is
  rewritten in either direction. Two soft edges: pi warns, but still loads, when a name
  has characters outside lowercase letters, digits and hyphens, which xMagic does not
  enforce; and pi warns above 1024 characters of description, which xMagic does not
  cap. The reverse, pi skill to xMagic zip, is a plain zip of the directory, since
  xMagic ignores pi's extra fields.

**Still open:**

1. **Is this in scope for xmagic-sdk at all?** The counter-argument: it is a product
   feature wearing an SDK costume, and templates for it could live in their own repo.
   The argument for: §6 already establishes template-shipping as our job. The redactor
   got "yes, as a template; the engine is not" (§12.11 Q6), and the two answers should
   agree.
2. **Tool or subagent?** These are not alternatives. It is a *tool* at the implementation
   layer; "subagent" is packaging — an xMagic subagent scoped to this tool plus coding
   skills (§2). Decide the packaging separately from the build.
3. **Who hosts the reference deployment**, and does the vLLM pod ship with it or is BYO
   endpoint the only supported story? xMagic-hosted containers are on the roadmap and
   not offered (§12.11 Q2), so for now this is a deployment we run.
4. **Multi-tenancy** — is one job per container acceptable, or does the job store need to
   survive restarts (i.e. Redis/Postgres rather than in-memory)?

---

## 12. Document redactor (proposed)

> **Status: reviewed, direction accepted, nothing implemented.** Reviewed on
> 2026-09-04 in [#4](https://github.com/stochasticai/xmagic-sdk/issues/4); the
> decisions that review asked for are recorded in §12.11 (2026-09-15). R0–R1 can
> start in the engine repo. R2, the xMagic tool, waits on the transport question
> (§12.5), which only the platform can answer.

A reference MCP tool: redact PII from documents using models that run on your own
infrastructure, exposed to xMagic chat as a custom tool. The **first**
`mcp init --template` (see §11.8 sequencing), with a minimal template at R2 and
the hardened one at R6.

### 12.1 Why this one, and why local models

Redaction is the rare case where local inference is a *requirement*, not a preference:
you cannot send an unredacted document to a third-party API in order to discover what is
sensitive in it. The constraint is what makes this worth building as the reference
example — it exercises the full MCP + open-weights path against a real need, with a
narrow tool surface and no arbitrary code execution.

### 12.2 Core decision: spans, not text

**The model returns spans. Code applies the redaction from character offsets.**

```json
{"start": 142, "end": 153, "type": "US_SSN", "score": 0.99, "detector": "regex+luhn"}
```

If an LLM emits redacted *text* instead, it will silently paraphrase, reorder, and drop
content, and the result cannot be unit-tested or audited. Span-based output makes the
transformation deterministic, diffable, and reviewable. Every design choice below assumes
this.

The LLM layer is not asked to compute offsets. It names the entity text it found;
deterministic code aligns that string back onto the canonical extracted text and emits
the span. Models are unreliable at counting characters, and an off-by-one on a redaction
boundary is a leak.

### 12.3 Layered detection

An LLM alone is the wrong engine: a miss is a leak, so recall must be near-perfect and
behavior must be reproducible.

| Layer | Catches | Tech |
|---|---|---|
| **L1** deterministic | SSN, credit card (Luhn), email, phone, IBAN, IP, MRN, dates | regex + validators |
| **L2** statistical NER | names, organizations, locations | spaCy / transformer NER |
| **L3** local LLM | quasi-identifiers, context-dependent references ("the patient's daughter"), narrative free text | Qwen / Llama 8B-class |

L1+L2 are essentially [Microsoft Presidio](https://github.com/microsoft/presidio)
(Apache-2.0, ~50 recognizers, pluggable). Reimplementing that is months of work for a
worse result — adopt it and spend our effort on L3, the merge logic, and evaluation.

The LLM's job is escalation and the long tail. It must not be load-bearing for structured
identifiers, which L1 already catches deterministically. It is also not in the default
path until it has earned it: R0 measures recall with and without L3, and it ships enabled
only where it moves the number on named entities and free text. If it does not, the
default configuration is L1+L2 and L3 stays an option.

### 12.4 Architecture

```
   Document owner
        │  uploads contract.pdf
        ▼
┌────────────────────┐
│   xMagic chat      │   agent decides to call the tool
└─────────┬──────────┘
          │  redact_document(file_ref, policy="hipaa_safe_harbor")
          │  ─── a reference, never the document text (see 12.5) ───
          ▼
┌──────────────────────────────────────────────────────┐
│  redactor MCP server            (your infra)         │
│  MCPServer · streamable-HTTP /mcp · TOOL_API_KEY     │
│                                                      │
│   1. fetch bytes by ref                              │
│   2. extract text + offset/bbox map                  │
│   3. detect ──┬── L1  regex + validators             │
│               ├── L2  NER (spaCy / Presidio)         │
│               └── L3  local LLM ────────────┐        │
│   4. merge spans, resolve overlaps          │        │
│   5. apply operator by offset               │        │
│      (mask | replace | hash)                │        │
│                                             │        │
└──────────┬──────────────────────────────────┼────────┘
           │                                  │  OpenAI-compatible
           ▼                                  ▼
   redacted document                 ┌──────────────────┐
   + span audit record               │  vLLM / Ollama   │
                                     │  open weights    │
   unredacted bytes never egress     └──────────────────┘
```

The L3 endpoint is configuration, not architecture: anything OpenAI-compatible (vLLM,
Ollama, a customer-hosted model) at a URL the operator sets. The server itself is
deployment-agnostic — Kubernetes, a VM, CPU-only or GPU-backed are operator concerns, and
the template must not assume any of them. xMagic-hosted containers are a separate platform
capability, on the roadmap and not offered today
([#5](https://github.com/stochasticai/xmagic-sdk/issues/5) Q2,
[#53](https://github.com/stochasticai/xmagic-sdk/issues/53)); the design does not depend
on them.

### 12.5 Document transport — the self-defeat trap

If the xMagic agent passes document **text** inline in the tool call, the unredacted
document has already passed through the platform and the model context. The redactor has
defeated itself before it runs.

So how bytes reach the tool is load-bearing, not an implementation detail:

| Option | Verdict |
|---|---|
| (a) Inline text in the tool call | **Self-defeating.** Demo only. |
| (b) Tool fetches by xMagic file id | Workable only with a fetch endpoint the platform does not document — **unverified**, see 12.11 — and it makes the tool hold a tenant-wide xMagic key to read one file. |
| (c) Short-lived, file-scoped URL or token passed to the tool | **Preferred.** The tool can read exactly one document for a bounded time and holds no standing credential. Also unverified; the same question. |
| (d) Direct upload to the tool's own endpoint | Fallback that always works; costs a separate upload step and a second place documents live. |

Design for (c), accept (b) if that is what the platform offers, build (d) as the
guaranteed path.

One path is ruled out even though it exists today: attaching the file to the chat through
`uploaded_files` on the query endpoint. That path exists so the agent can read the file,
which is exactly what must not happen before redaction. The document has to reach
xMagic's store without entering the agent's context, and only its reference may reach the
tool call.

**The output has to travel too.** `redact_document` returns an `output_ref`, and the
redacted document has to get back to where the user can use it:

| Option | Verdict |
|---|---|
| (e) Tool uploads the result to Drive and returns the file id | Uses a documented route the SDK already speaks (`client/drive.py`); the redacted bytes are safe to hand to the platform. Costs the tool a Drive-capable key. |
| (f) Tool serves the result from its own storage by signed URL | No platform credential in the tool; the result lives in a second place and needs its own lifecycle. |

(e) is the default because it is verified today and (f) is not; the credential concern
in (b) applies with less force because the payload is already redacted. Input and output
should be decided together, since a scoped credential that covers both is the clean
answer to each. This is part of the R2 contract, not R0/R1.

### 12.6 Tool surface

```
analyze_document(file_ref, policy="hipaa_safe_harbor")
    -> {ok, findings: [{type, count, samples_masked}], spans_total}

redact_document(file_ref, policy, operator="replace", dry_run=false)
    -> {ok, output_ref, entity_counts: {US_SSN: 3, PERSON: 12}, spans_redacted: 47}
```

`analyze_document` matters more than it looks: it lets a human approve before anything is
destroyed, and it is how reviewers build trust in the tool. Large documents move to the
job-shaped pattern from §11.5 — MCP is request/response and OCR is slow.

### 12.7 Formats, and the PDF trap

Scope grows fastest here, so it is phased (12.8):

- **Text / Markdown** — offsets are trivial.
- **PDF, text layer** — PyMuPDF. **Must use `add_redact_annot()` + `apply_redactions()`,
  which remove content.** Drawing black rectangles over selectable text is the classic
  redaction failure that leaks the original on copy-paste.
- **Scanned PDF / images** — OCR, spans map to bounding boxes rather than offsets.
- **DOCX** — entities routinely split across XML runs; naive offset replacement corrupts
  the file.

### 12.8 Evaluation

The part that separates a demo from a product, and the reason R0 starts with the eval set
rather than the engine.

- **Recall per entity type is the headline metric** — a miss is a leak. Precision is
  secondary: over-redaction destroys utility but does not disclose.
- Eval corpus: synthetic (Faker) plus a public de-identification corpus.
- **CI gate:** recall must not regress below a per-type threshold.
- **The R1 figures in 12.9 are development milestones, not the production bar.** The
  shipping threshold is set per type from measured results before R2 registers anything,
  and for names it must sit materially above 0.90: a miss is a leak, and 0.90 means one
  name in ten leaks.
- **Definition of done: HIPAA Safe Harbor's 18 identifiers.** Without a named standard,
  "done" is unfalsifiable. GDPR and other regimes arrive later as additional policy
  configurations, not by changing v1's entity list.

### 12.9 Roadmap

| Phase | Scope | Exit criteria |
|---|---|---|
| **R0 — Spike** | Presidio on plain text, CLI only, no MCP; local LLM as an optional layer | Spans from a text file; recall on ~50 synthetic docs measured with and without L3 |
| **R1 — Engine** | Policy config, one-way operators, span merge | HIPAA 18 covered; recall ≥ 0.98 structured, ≥ 0.90 names (milestones, see 12.8) |
| **R2 — MCP tool** | Wrap in the §6 scaffold, structured errors, auth, input and output transport (12.5), minimal `--template redactor` | Registered in the xMagic dashboard, end-to-end on text, from `mcp init --template redactor` |
| **R3 — PDF** | Text-layer PDFs, true redaction | Extracted text of the output contains zero known entities |
| **R4 — Async** | Job-shaped tools, large documents, concurrency | 200-page PDF without timeout |
| **R5 — OCR + DOCX** | Scanned documents, Office formats | Bounding-box redaction verified on scans |
| **R6 — Productize** | Eval in CI, audit log, hardened template | The template ships what R3–R5 proved |

**R0–R2 is the milestone that matters** — a working xMagic tool. R3+ is where document
formats consume the schedule.

### 12.10 What lands where

| Piece | Home |
|---|---|
| `redactor` template set | **this repo**, `mcp/templates/redactor/` (minimal at R2, hardened at R6) |
| `--template` flag on `mcp init` | **this repo**, `mcp/scaffold.py` (R2) |
| Redaction engine + eval corpus | **separate repo** — it is a product, not SDK surface |
| Deployed service | **separate repo**, generated from the template |

Note the ordering: the engine is built and proven standalone (R0–R1) before anything is
scaffolded, and the template appears in two steps. R2 ships the minimal shape — the tool
surface, fetch-by-reference, structured errors, a configurable L3 endpoint — because that
is what §11.8 needs proven before the coding-agent bridge, and it is small enough to
extract from a working R2 service. R6 hardens it with what R3–R5 taught. Designing the
full template up front is still the thing to avoid.

### 12.11 Open questions for review

Reviewed in [#4](https://github.com/stochasticai/xmagic-sdk/issues/4) on 2026-09-04. The
direction was accepted; the decisions below were recorded on 2026-09-15.

**Decided:**

- **Q3, reversible or one-way — one-way for v1.** A pseudonym vault is a second sensitive
  datastore with its own storage, access control and lifecycle, and nothing yet requires
  reversibility. Operators are mask, replace and hash; pseudonymisation returns only with
  a concrete requirement. R1 no longer includes a vault.
- **Q4, which standard — HIPAA Safe Harbor's 18 identifiers.** A named standard makes
  "done" falsifiable. GDPR and other regimes arrive later as additional policy
  configurations, not by changing v1's entity list (12.8).
- **Q5, does L3 earn its place — measured at R0, not assumed.** L3 is in the default path
  only if it moves recall on names and free text; otherwise the default is L1+L2 and L3
  is an option (12.3). Either way L3 names entities and code computes offsets (12.2).
- **Q6, in scope for this repo — yes, as a template; the engine is not.** The SDK owns
  the `--template` machinery and the reference scaffold (12.10). The engine, eval corpus,
  document handling and model integration live in a separate repo. §11.9 Q1 should get
  the same answer.
- **Q2, does xMagic host tool containers — not today.** Confirmed on 2026-09-12: hosting
  is on the platform roadmap and not offered
  ([#5](https://github.com/stochasticai/xmagic-sdk/issues/5) Q2,
  [#53](https://github.com/stochasticai/xmagic-sdk/issues/53)). The design is
  deployment-agnostic (12.4) and gains nothing from waiting.
- **Sequencing** — the template is extracted in a minimal form at R2 rather than R6, so
  §11.8's "prove the machinery on the redactor first" describes the plan and not just
  the intent (12.9, 12.10).
- **The R1 recall figures are milestones**, not the production bar (12.8).

**Still open:**

1. **Can a custom tool fetch an xMagic uploaded file by reference, and with what
   credential?** (12.5) Still the one blocker: it decides the tool signature and whether
   the design is coherent. The reviewer's preference, and now the design's, is a
   short-lived, file-scoped mechanism over a standing tenant key. Tracked for the
   platform team as [#5](https://github.com/stochasticai/xmagic-sdk/issues/5) Q1. R0–R1
   do not wait on it; R2 does.
2. **How does the redacted output get back to the user?** (12.5) Drive upload is the
   verified default; whether the platform offers a scoped mechanism that covers both
   directions is the same question as 1. Decide before R2.

---

## 13. Tool calling as a typed surface

> **Status: all four stages implemented** (A and C 2026-08-24, B after,
> D 2026-10-17). D1-D5 were accepted as written. D, the execution loop, was
> decided in scope on 2026-09-15 (open question 1 below, with the boundary
> that keeps it a primitive) and shipped as `Provider.run_tools` /
> `arun_tools` within that boundary.
> Review thread: [#16](https://github.com/stochasticai/xmagic-sdk/issues/16).

The provider layer could not express the one capability that makes an agent an
agent. What follows is the design as proposed; what shipped matched it, with the
two implementation notes recorded in §13.6.

### 13.1 The gap

`Provider` is `complete`, `stream`, `capabilities`. **None of them mentions tools**,
yet `XMagicProvider.capabilities()` returns `tools: True`. Three concrete
consequences:

- `ChatMessage` is `role` + `content`. `Role` already includes `"tool"`, but there is
  no `tool_call_id`, so a tool *result* cannot be correlated with the call that asked
  for it. The message type physically cannot represent one.
- `Completion` is `text`, `model`, `raw`. A tool call has nowhere to arrive, so a
  caller would dig it out of `raw` — provider-specific, which is what the abstraction
  exists to prevent.
- Tools therefore "work" only by `**params` passthrough to one adapter. That is not a
  surface; it is a hole that happens to line up.

### 13.2 What the ecosystem settled on

Verified against `openai` 2.53.0 rather than recalled:

| Piece | Shape |
|---|---|
| Tool definition | `{"type": "function", "function": {name, description, parameters, strict}}` — `parameters` is JSON Schema |
| Call returned | assistant message carries `tool_calls`: `{id, type, function: {name, arguments}}` |
| `arguments` | typed **`str`** — a JSON string, parsed by the caller, malformed if `strict` is off |
| Result returned | a separate message `{role: "tool", tool_call_id, content}` |
| Streaming | deltas of `{index, id, function}` where `function.arguments` arrives as **JSON fragments**, accumulated by `index`, with no completion event |

Anthropic diverges on every one of those: `input` arrives already parsed, results go
back as a `tool_result` block inside a **user** message keyed by `tool_use_id`, and
content is a list of typed blocks rather than a string.

**LiteLLM normalizes all of it to the OpenAI shape.** So building the typed surface
against OpenAI's model is not a bet on one vendor — it is the shape the ecosystem
converged on, and the shape `LiteLLMProvider` will hand us for every other vendor.

The higher-level SDKs (OpenAI Agents, Anthropic's tool runner, Vercel AI SDK, Pydantic
AI, LangChain) then converge on two conveniences: derive the JSON Schema from a typed
Python function, and ship the execution loop.

### 13.3 The real blocker is `content: str`

Not the missing `tool_call_id`. An assistant turn that only calls tools has **no
text**, and Anthropic-style content is a list of blocks. Adding one id field papers
over a type that cannot represent the conversation.

Proposed: `content: str | list[ContentPart]`, with plain `str` remaining valid and
idiomatic for the overwhelmingly common case. Existing callers do not change.

### 13.4 Decisions proposed

- **D1 — `arguments` is a parsed dict, not a JSON string.** OpenAI's string is a wire
  detail. Making every caller `json.loads` it, with no guarantee it parses, is the
  abstraction failing at its only job.
- **D2 — `content` becomes `str | list[ContentPart]`.** See 13.3.
- **D3 — tool results travel as `ChatMessage(role="tool", tool_call_id=...)`.** Adapters
  map to each vendor's carrier; the neutral layer keeps one shape.
- **D4 — `capabilities()["tools"]` means per-call tool definitions**, so
  `XMagicProvider` reports `False` and rejects a `tools=` argument rather than
  silently ignoring it. xMagic's tools are real but registered platform-side and
  attached to an agent, which is a different capability and deserves a different flag.
- **D5 — set `strict` where the vendor supports it.** The difference between usually
  valid arguments and valid arguments.

### 13.5 Surface sketch

```python
@dataclass
class ToolDef:
    name: str
    description: str
    parameters: dict[str, Any]  # JSON Schema


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]  # parsed, per D1


completion = provider.complete(messages, model=..., tools=[ToolDef(...)])
for call in completion.tool_calls:
    result = run(call.name, call.arguments)
    messages.append(ChatMessage(role="tool", tool_call_id=call.id, content=result))
```

### 13.6 Staging

| Stage | Scope | Status |
|---|---|---|
| **A — types + blocking** | `ToolDef`/`ToolCall`, `ChatMessage` and `Completion` changes, OpenAI mapping both ways | ✅ 2026-08-24, in `providers/_openai_wire.py` and both adapters |
| **B — streaming** | Accumulate `arguments` fragments by `index`, emit a complete `ToolCall` | ✅ `ToolCallAccumulator` in `_openai_wire.py`; calls ride the terminal chunk |
| **C — schemas from callables** | Typed Python function → JSON Schema, via pydantic | ✅ 2026-08-24, `ToolDef.from_callable` |
| **D — execution loop** | call → execute → feed back → repeat | ✅ 2026-10-17, `Provider.run_tools` / `arun_tools` in `providers/tool_loop.py` |

**A and C are the milestone that matters.** B followed, since a streaming caller
passing `tools=` had no path at all; D landed last, inside the boundary 13.8 Q1
drew for it.

Stage B settled one thing the design left open: **where a completed call surfaces.**
Arguments arrive as JSON slices that are invalid until the last one lands, so there is
no honest intermediate value — a half-built call is indistinguishable from a finished
one. `CompletionChunk.tool_calls` is therefore populated on the terminal chunk only,
which is where `usage` already lives. A stream that ends mid-arguments raises rather
than yielding a truncated call, matching D1 on the blocking path.

Two things the implementation settled that the design did not:

- **`strict` is claimed conservatively.** Strict mode requires every property to
  be required *and* additional properties forbidden, at every level of the
  schema. `from_callable` therefore sets `strict` only for a flat, fully-required
  schema: a parameter with a default, or a nested pydantic model (`$defs`), turns
  it off rather than sending a schema the vendor rejects outright.
- **Unresolvable annotations get their own error.** `get_type_hints` raises a
  bare `NameError` naming a type and nothing else when a tool refers to a class
  defined inside a function under `from __future__ import annotations`. That is
  common enough to explain rather than propagate.

Stage D settled five more, all within the Q1 boundary:

- **The cap raises.** `max_turns` counts model calls; when the last allowed
  call still returns tool calls, those calls are *not* executed (their results
  could never reach the model, and a side-effecting run whose output goes
  nowhere is worse than none) and `ToolTurnsExceeded` is raised rather than a
  completion returned — a run that stopped mid-loop must not look like an
  answer, the same rule `parse_structured` applies. The error carries the
  final completion and a resendable history, so a caller for whom a cap hit is
  routine continues with a fresh cap rather than reconstructing state.
- **Arguments are validated through the tool's own argument model.**
  `ToolDef.from_callable` now keeps both the callable (`fn`) and the pydantic
  model it derived the schema from, excluded from equality and repr. The loop
  validates `call.arguments` through that model, which is what coerces `"3"`
  to `3` and hands a nested model parameter over as an instance rather than a
  dict. A `ValidationError` goes back to the model in pydantic's words.
- **Async rides a worker thread.** There is no async provider API; rather
  than add one to every adapter, `arun_tools` runs the blocking `complete` in
  `asyncio.to_thread` and awaits `async def` tools natively. When a real
  `acomplete` lands, the loop's internals change and its shape does not.
  `arun_tools` is also the package's first `a`-prefixed name — the client's
  convention is a separate `Async` class, but a second provider surface for
  one method was not worth it, and the prefix is what vendor SDK users expect.
- **Summed usage rides the result.** The intermediate turns' token counts
  exist nowhere else once the loop returns, so `ToolRun.usage` carries the sum
  across every turn that reported counts. Result data, not a knob.
- **`capabilities()` does not gate the loop.** LiteLLM reports `tools: False`
  for any model its metadata does not list, so the only honest gate is
  `complete(tools=...)` itself; `xmagic:` fails the first turn with its usual
  per-call-tools error. `response_format=` is accepted and lands on the turn
  that answers in text — the adapters no longer validate a tool-calling turn
  against it (that combination used to raise unconditionally).

### 13.7 What lands where

Everything is `providers/base.py` plus one adapter, both already in this package. No
new dependency: pydantic is a core dependency and does the schema generation.

### 13.8 Open questions for review

1. **Is the execution loop (D) in scope?** §1 lists "agent orchestration frameworks
   (we expose primitives, not a graph runtime)" as a **non-goal**. A call-execute-feed-back
   loop is a primitive rather than a runtime, and every peer SDK now ships one — but it
   is close enough to the line to be worth an explicit decision rather than a drift.

   **Decided 2026-09-15: yes, as a primitive, with the boundary written down.** The
   test is whether a caller could have written it in thirty lines; the SDK ships it so
   nobody writes it thirty times. Concretely:

   - One method, sync and async, taking messages, tools, and a turn cap. It calls the
     model, dispatches each returned call by name to the callable its `ToolDef` was
     built from, appends the result as a `role="tool"` message, and calls again until
     the model answers in text or the cap is hit.
   - A tool that raises sends its error text back to the model as the tool result, so
     the model can recover; the caller can opt into raising instead.
   - It returns the final `Completion` and the full message history.
   - It applies to the adapters that report per-call tools (D4): `openai:` and
     `litellm:`. `XMagicProvider` rejects `tools=` and is unaffected.

   Out of scope, and what keeps the non-goal true: handoffs between agents, planners,
   memory, persistence, guardrails, retry policy, parallel tool execution as a
   configurable, and anything else configured beyond tools and a cap. If a feature
   needs a config object, it is a framework and belongs elsewhere.
2. **Does changing `ChatMessage` count as breaking at 0.x?** It is public API
   (`xmagic.providers.ChatMessage`). D2 and D3 are additive and existing construction
   keeps working, but the type genuinely changes.
3. **Should `capabilities()` be reshaped rather than patched?** D4 makes one flag
   honest; the flags are a `dict[str, bool]` with no defined vocabulary, which will not
   survive many more capabilities.
4. **Does xMagic expose any per-call tool surface at all?** D4 assumes not, on the
   evidence that the documented query payload has no tool field. Consolidated for the
   platform team in [#5](https://github.com/stochasticai/xmagic-sdk/issues/5).
5. **Should this wait for `LiteLLMProvider`?** Building A against OpenAI alone risks
   encoding one vendor's model; building it against LiteLLM's normalization proves the
   shape generalizes. Sequencing question, not a design one.

## 14. Structured output

`response_format=` on `complete()` and `stream()` takes a pydantic model class.
The adapter sends its JSON Schema as the vendor's `json_schema` response format
and validates the reply into an instance on `Completion.parsed` (and on the
terminal `CompletionChunk` when streaming). Table stakes across every peer SDK,
and the natural sequel to §13: the same wire module, the same strict-mode rule,
the same promise about failure.

### 14.1 Decisions

- **A pydantic class, not a dict.** A raw `{"type": "json_schema", ...}` dict is
  rejected with directions, for the same reason raw tool dicts are (§13.4). The
  class is the schema *and* the parser, so there is exactly one thing to write.
- **`parsed` is never a silent `None` for a request that asked for a schema.** A
  reply that does not validate raises `XMagicError` with pydantic's reasons and
  the reply text. A vendor refusal (OpenAI's `refusal` field, which LiteLLM
  passes through) raises in the vendor's words rather than as a JSON error on
  empty content. This is D1 from §13 applied to output: the caller reaches for
  `.parsed.field` next, and a `None` there is a crash in *their* code that says
  nothing about why.
- **Strict mode is claimed by the same rule tools use** — flat and fully
  required — through one shared `claim_strict`. A nested model or a default
  turns it off rather than sending a schema the vendor rejects. Unlike tools,
  `strict` is always sent, because every backend that offers `json_schema` at
  all knows the key.
- **Streaming: JSON as text, instance on the terminal chunk.** The same
  placement as `tool_calls` and `usage`, for the same reason — half a JSON
  object is not an instance of anything. A stream that closes mid-object raises
  out of the parser; the OpenAI adapter closes after the loop when a schema is
  owed, as it already does for a pending tool call.
- **`xmagic:` rejects it.** An agent's output shape is part of its dashboard
  configuration, not a per-call parameter. `capabilities()["structured_output"]`
  is `False` there, `True` on `openai:`, and read from
  `litellm.supports_response_schema` on `litellm:`.

### 14.2 Not done, on purpose

- No `json_object` mode. It guarantees syntax and nothing about shape, which is
  the failure `parsed` exists to close.
- No `Completion.parse(Model)` helper alongside `parsed`. Two ways to get the
  same instance is one too many; `Model.model_validate_json(completion.text)`
  is there for anyone who wants to parse after the fact.

### 14.3 The CLI flag

`xmagic chat --schema FILE` takes a JSON Schema file, because a shell cannot
write a pydantic class. The rule in §14.1 holds: the CLI builds the class from
the file (`cli/_schema.py`) and hands *that* to the provider, so the adapters
still see exactly one kind of `response_format=`. The mapping covers the subset
a response format uses -- an object of typed, described properties, nested
objects and arrays, `enum`/`const`, `anyOf` and nullable types, `required`,
`default`, and the numeric and length constraints -- and refuses every other
keyword by name. Dropping a `pattern` or a `format` the vendor never sees would
leave the caller believing a constraint is enforced when nothing enforces it.
A property that is not `required` reads as `None` when absent, since JSON has
no other way to say so. Under `--json` the validated instance is `parsed`,
next to `text`, `id`, and `usage`; without `--json` the reply is still
validated, and a mismatch fails the command rather than printing it.

## 15. Test double for consumers

`xmagic.testing.FakeXMagic` is an in-process fake of the backend for tests of
code built on this SDK. The real client runs unchanged and talks to it through
an `httpx` transport; it keeps state (chats, messages, uploads, Drive folders),
scripts what an agent replies, and renders every response from the recorded
fixtures. A consumer's test therefore needs no key and no network, and passes
or fails on the same wire shapes the SDK's own contract tests pin.

### 15.1 Decisions

- **Fake the transport, not the client.** `XMagicClient` and
  `AsyncXMagicClient` take `http_transport=`, and the fake is an
  `httpx.MockTransport`. Everything above the socket -- resources, payload
  builders, the retry loop, the SSE parser, `Stream.close()` -- is the code
  that ships. A fake that re-implemented the client's methods would pass tests
  the real client fails, which is the one thing a test double must not do.
- **Render from the recordings.** Each body is a recorded fixture with the ids
  and text substituted, so the fake cannot answer in a shape the live API was
  never observed to produce. The fixtures moved from `tests/` into the package
  (`xmagic/testing/fixtures/`, exposed as `load_fixture` and friends) so there
  is one set: the contract tests load them from there too.
- **Unfaked means loud.** A route with no recording -- worklists, agents,
  workspaces, phones, `async_query` -- answers `400` with
  `error_code="not_faked"` and the route in the message, which the client
  raises as `BadRequestError`. Inventing those shapes would be exactly the
  hand-written fixture the fixtures README forbids.
- **Script replies; do not simulate an agent.** `fake.agent(id).replies(...)`
  takes strings or `(query) -> str` callables, consumed in order with the last
  repeating; an unscripted agent echoes the query. Tests assert on what the
  code under test sent (`fake.calls`, `fake.chats`) and what it did with a
  known reply, not on a model's behaviour.
- **Failures go through the real error path.** `fail_next(status)` answers
  with the backend's `{"error": {...}}` envelope so the same typed error is
  raised; a `429` carries a small `Retry-After` so the client's retry loop
  runs in milliseconds rather than backing off for seconds.
- **The provider takes a client.** `XMagicProvider(client=fake.client())`
  puts the fake behind the `xmagic:` adapter, so code written against the
  `Provider` interface is testable the same way.

### 15.2 Not done, on purpose

- No `token_usage`, `reasoning`, or `error` frames in a faked stream. None has
  been observed live; the fake emits the recorded `metadata`, `response`,
  `end_response`, `[DONE]` sequence and nothing it has not seen.
- Not a pytest plugin. One class with a `client()` method is the whole API; a
  `conftest.py` fixture around it is three lines, and a plugin would be a
  second thing to version.
- The `openai:` and `litellm:` adapters are not faked here. They call vendor
  SDKs, which ship their own test doubles.
