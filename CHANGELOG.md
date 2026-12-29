# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Versions 0.0.1–0.0.3 exist on PyPI (November 2025) but predate this repository's
history and are not covered below. **0.1.0 is the first release cut from this
codebase.**

## [Unreleased]

### Fixed

- **The `[openai]` extra supports `openai` 3.x** (`>=1.55.3,<4`). 3.x sends
  requests through `httpx2` instead of `httpx`; the adapter needed no change,
  but its tests mock through `respx`, which sees only `httpx`, so the extra was
  briefly capped at `<3` (#76). The suite now bridges the SDK's `httpx2`
  transport to `respx`, and CI runs it on both 3.x and 2.x.

- **The `[openai]` extra's floor is `openai>=1.55.3`, up from `1.30`.**
  Releases before 1.55.3 pass `httpx` a `proxies=` argument that `httpx` 0.28
  removed, so with a current `httpx` the adapter failed on its first call.
  1.55.3 is the first release that works on 0.28, and CI now tests it.

- **`response_format=` works alongside `tools=`.** A completion that returned
  tool calls was still validated against the requested schema, so the
  combination raised on every call whose model reached for a tool before
  answering. A tool-calling turn now carries `parsed=None`; the turn that
  answers in text validates or raises exactly as before. Both adapters, both
  the blocking and streaming paths.

### Added

- **The tool-calling execution loop** (DESIGN.md §13, stage D — the last one).
  `provider.run_tools(messages, model=, tools=, max_turns=10)` calls the
  model, dispatches each returned call to the callable its `ToolDef` was
  built from, feeds the results back, and repeats until the model answers in
  text; `await provider.arun_tools(...)` is the same loop for an event loop,
  awaiting `async def` tools. Errors — a raising tool, an unknown name,
  arguments that fail validation — go back to the model as the tool result
  unless `raise_errors=True`. Hitting the cap raises `ToolTurnsExceeded`
  (exported from `xmagic`) carrying the final completion and a resendable
  history. The result is a `ToolRun` (exported from `xmagic.providers`):
  the final `Completion`, the full message history, and token usage summed
  across every turn. Arguments are validated through the tool's own argument
  model, so a nested pydantic parameter arrives as an instance. Inherited by
  every adapter; works where `complete(tools=)` works (`openai:`, `litellm:`).
  `ToolDef` gained `fn` and `arguments_model` fields, set by `from_callable`
  and excluded from equality and repr.

## [0.6.0] — 2026-10-18

Four feature PRs since 0.5.0 (#63, #64, #65, #69), and they close one loop:
everything a worklist consumes or produces is now reachable from the SDK and
CLI without opening the web app. `xmagic drive` reaches every Drive route the
client speaks, a worklist task takes local files as inputs from the command
line or from its YAML, an example files a task's outputs back into Drive, and
a Drive listing returns the whole listing instead of its first 20 items.

Read **Changed** before upgrading. One behaviour differs: `list_folders()` and
`list_files()` walk every page, so a caller that got 20 items from a larger
Drive now gets all of them, and a listing of a large Drive makes more than one
request. That is what makes this a minor bump rather than a patch.

The suite went from 425 tests to 464. Three docs PRs (#66, #67, #68) record
design decisions for the redactor, the coding-agent bridge and the tool-calling
execution loop, and change no code.

### Added

- **Drive on the command line.** `xmagic drive` now reaches every route the
  client implements: `ls -R` lists every top-level folder with its files, `ls FOLDER`
  lists one folder's files, `mkdir` creates a folder, `info` shows one with
  its counts, `rename` renames it, `download FOLDER FILE...` writes the ZIP
  the platform exports (`--output` to name it, `--extract DIR` to unpack it
  and keep no archive), and `rm FOLDER FILE...` deletes files while
  `rm FOLDER` deletes the folder and everything in it after a confirmation
  that `--yes` skips. Every command takes `--json`, and the `rm` prompt goes
  to stderr so stdout stays one JSON document. A `download` that cannot write
  its output reports the path on stderr and exits 1 rather than raising. First
  item of the 0.6.0 release plan, "files in, results out".
- **Worklist inputs from local files.** `xmagic worklists create` and `edit`
  take `--input FILE` (repeatable), and the YAML gains an `input_files` list;
  on save each file is uploaded into a Drive folder (`worklist-inputs`,
  created once, or the one whose id `--folder` gives) and its storage path appended to
  `input_s3_file_paths`. From Python, `client.worklists.upload_inputs(folder_id,
  paths)` does the same and returns the paths. `DriveFile.value`, the storage
  path an attach response carries, is now a typed field: it is the one place
  the platform reveals where an upload landed, and the form a worklist input
  takes (confirmed live; the API accepts the path and echoes it back). Second
  item of the 0.6.0 release plan.
- **`examples/09_worklist_outputs_to_drive.py`** — the walkthrough 0.3.0's
  README described and never shipped: page through an agent's completed
  worklist tasks, take each output's presigned URL from the task's last run
  message, stream the file to disk, and upload it into a Drive folder. Its
  functions are exercised under pytest over respx, so the flow it shows is
  pinned rather than trusted. Third item of the 0.6.0 release plan.

### Changed

- **Drive listings are complete.** `drive.list_folders()` and
  `drive.list_files()` walk every page of `GET /knowledge-bases` and return the
  whole listing, where before they returned the first 20 items with no
  indication more existed. The request parameters were undocumented and are
  now measured (issue #5, Q15): `page`, zero-indexed, and `page_size`, at most
  200, both echoed in the response. The client asks for 200 a page. The walk
  stops on the response's own evidence: `total_count` reached when the server
  reports one, a short page only when it does not, an empty page, or no
  `pagination` block at all. So a server that ignored the parameters, or one
  that served fewer items per page than the `page_size` it echoed, would still
  return the whole listing and terminate. `xmagic.testing.FakeXMagic` pages the same way, echoing `page` and
  `page_size` and rejecting a size outside 1..200 with a 422 like the platform.

## [0.5.0] — 2026-09-14

Eight feature PRs since 0.4.0 (#45–#49, #51, #52, #60), and they add up to one
thing: the SDK and CLI are now something you can drive from a script and test
without the network. Every command that produces data has `--json`, a reply can
be asked for as a validated pydantic instance from the SDK or from a JSON
Schema file on the command line, a failing call can be inspected through the
`xmagic` loggers and tied to the platform's message by its id, a stream can be
closed the moment you stop reading it, and `xmagic.testing.FakeXMagic` stands
in for the backend so code built on the client can be tested with no key at
all.

Read **Changed** before upgrading. Four behaviours differ, none of them likely
to break a caller: `chat --json` gained a key, SKILL.md frontmatter is read as
YAML and malformed blocks are refused rather than coerced, `stream()` validates
its arguments at the call rather than at the first `next()`, and the commands
that already had `--json` write plain `json.dumps` output.

The suite went from 297 tests to 425, and the recorded fixtures that pin the
wire shapes now ship inside the package, so a consumer's tests replay the same
recordings this suite does.

### Added

- **Structured output** (DESIGN.md §14). `response_format=` on `complete()` and
  `stream()` takes a pydantic model class; the vendor is asked for its schema as
  a `json_schema` response format and the reply comes back validated on
  **`Completion.parsed`** — or raises, with pydantic's reasons and the reply
  text, never a silent `None`. A vendor refusal raises in the vendor's words.
  Strict mode is claimed by the rule tools already use, through one shared
  `claim_strict`. On `stream()` the JSON arrives as text and the instance rides
  the terminal chunk as `CompletionChunk.parsed`, next to `usage` and
  `tool_calls`. Supported on `openai:` and `litellm:` refs; `xmagic:` rejects it,
  since an agent's output shape is dashboard configuration.
- **`capabilities()["structured_output"]`**: `True` on `openai:`, read from
  LiteLLM's model metadata on `litellm:`, `False` on `xmagic:`.
- **`xmagic chat --schema FILE`** — structured output from the command line.
  The file is a JSON Schema; the CLI builds the pydantic model the provider
  interface takes (DESIGN.md §14.3), the reply is validated against it, and
  under `--json` the instance is a new **`parsed`** key next to `text`, `id`,
  and `usage`. A reply that does not validate, or a vendor refusal, fails the
  command with the reason on stderr and nothing on stdout. The mapping covers
  objects, arrays, scalars, `enum`/`const`, `anyOf` and nullable types,
  `required`, `description`, `default`, and the numeric and length
  constraints; every other keyword (`$ref`, `format`, `oneOf`, ...) is refused
  by name rather than dropped, and a bad file fails before any request.
  `openai:` and `litellm:` refs only, as with `response_format=`.
- **`--json` on every command that produces data.** New on `chat` (one-shot),
  `drive ls|upload`, `workspaces` (list and switch), `agents` (list),
  `skills validate`, `version`, and the worklist mutations — `create`, `edit`,
  `delete`, `cancel`, `trigger`, `rerun`, and `schedules edit|pause|resume|delete`.
  Under the flag stdout carries one JSON document and nothing else, and errors
  go to stderr with a non-zero exit, so output pipes straight into `jq`.
  `chat --json` emits `{model, text, reasoning, usage, id, parsed}` after the
  answer completes, and refuses interactive mode.
- **Logging.** The package logs under the `xmagic` logger (transport under
  `xmagic.http`) with a `NullHandler` at the root, so nothing changes for an
  application that configured no logging. Request and response lines — method,
  path, status, elapsed time, and the server's request id when it sent one —
  are `DEBUG`; a retry, with its delay and attempt count, is `INFO`. Headers and
  bodies are never logged. Before this there was no logging anywhere in the
  package, so a failing call could not be inspected.
- **`xmagic -v` / `--verbose`** attaches a stderr handler at `DEBUG` for every
  CLI command, so a piped stdout stays clean.
- **A `User-Agent` header** on every xMagic request:
  `xmagic-sdk/<version> python/<version> httpx/<version>`. The client
  identified itself to no one before, which ruled out server-side version
  telemetry. Provider adapters keep their vendors' own user agents.
- **`Completion.id` and `CompletionChunk.id`** — the provider's identifier for
  the response. On xMagic it is the `message_id` that `chats.get_message` and
  the worklist review flow take; it arrives in a `metadata` frame before any
  text, and the provider used to drop that frame, so a streaming caller could
  read the whole answer and still not know which message it was. It now rides
  the terminal chunk next to `usage`. OpenAI's `chatcmpl-...` id and whatever
  LiteLLM passes through land in the same field. `xmagic chat --json` reports
  it as `id`.
- **Closable streams.** `chats.stream()` returns a `Stream` (`AsyncStream` on
  the async client) and every `Provider.stream()` does too: still an iterator,
  so no loop changes, plus `close()` / `aclose()` to cancel the query and
  release the connection now rather than at garbage collection, and a context
  manager that does so on exit. Before this, a stream abandoned mid-loop held
  its response until the collector reached it, and an abandoned async stream
  could hold it forever. Both classes are exported from `xmagic`. Adapters
  close the vendor's stream as well where it offers a `close()`.
- **A test double for consumers** (DESIGN.md §15). `xmagic.testing.FakeXMagic`
  is an in-process fake of the backend: the real client talks to it through
  `http_transport=`, it keeps chats, uploads, and Drive folders in memory,
  `fake.agent(id).replies(...)` scripts what an agent answers, and every
  response is rendered from the recorded fixtures, which now ship in the
  package (`xmagic.testing.load_fixture`). `fake.calls` records what the code
  under test sent; `fail_next(status)` injects a typed error through the real
  retry path. Routes with no recording answer `400 not_faked` naming the
  route. `XMagicProvider(client=...)` takes a ready client so the `xmagic:`
  adapter is testable the same way. Example: `examples/08_offline_tests.py`.
- **`xmagic mcp init` output fits the layout xMagic-hosted deployment will
  expect.** Hosting is on the platform roadmap, not available yet; its runtime
  runs `python /code/mcp_server.py` after `pip install -r requirements.txt`
  (see TODO.md Phase 2 for what was verified). The scaffold now generates
  both: a root-level `mcp_server.py` that imports the server from `src/` and
  a `requirements.txt` rendered from the same dependency list as
  `pyproject.toml`, so the container build and the hosted runtime cannot
  resolve different versions. One server, no hosted variant. The generated
  project already passes the platform's `validate-code` check.
- **`GET /health` on the generated server**, answering `{"ok": true}` without
  a key. The container `HEALTHCHECK` probes it instead of a bare TCP connect,
  and it is the health path to give a hosted deployment when that ships.

### Changed

- **`chat --json` always carries `parsed`**, `null` without `--schema`, so the
  document has one shape.
- **SKILL.md frontmatter is parsed as YAML** (`yaml.safe_load`) rather than
  split on the first colon per line. A folded multi-line `description`, a
  quoted value containing a colon, and a comment now read as written. A block
  that is not a mapping, and a `name` or `description` that is not a string,
  are refused with the reason instead of being coerced or read as empty; the
  missing-key message names one key at a time.
- **`stream()` validates its arguments at the call**, not at the first
  `next()`. Every streaming call now returns a `Stream` built around a
  generator, so a rejected `tools=` or `response_format=` raises where the
  call is written rather than inside the loop that consumes it.
- **The commands that already had `--json`** (`models`, `tools`, the worklist
  reads) write it as `json.dumps` to stdout rather than Rich's highlighted,
  width-bound `print_json`, so the bytes a script receives are the document.

## [0.4.0] — 2026-09-10

Six PRs since 0.3.0, and they add up to one thing: the provider layer is
finally worth using. `LiteLLMProvider` reaches the roughly 150 vendors LiteLLM
supports, `xmagic models` makes their models discoverable rather than
guesswork, and tool calling is a typed surface instead of a `**params` hole
that happened to line up — on the streaming path as well as the blocking one.

Read **Changed** before upgrading. Two behaviours differ, both in the tool
surface: `XMagicProvider.capabilities()["tools"]` is now `False`, and raw
vendor tool dicts passed through `**params` raise instead of being forwarded.
Neither affects code that does not use tools.

The suite went from 204 tests to 298, and `mypy --strict` now gates `tests/`
alongside `src/`. That gate earned itself twice this cycle, catching two real
defects rather than style ones — a `StreamEvent` built outside its own
`Literal`, and a message flattener that would have interpolated the string
"None" into a query.

### Added

- **Tool calling as a typed surface** (DESIGN.md §13, stages A, B and C). Before
  this, `capabilities()` advertised `tools: True` while `Provider.complete` had
  no `tools` parameter and `ChatMessage` had no `tool_call_id`, so a tool result
  could not be represented at all; tools "worked" only by `**params` passthrough
  with the caller digging results out of `raw`.
  - **`ToolDef` and `ToolCall`**, exported from `xmagic.providers`.
    `ToolCall.arguments` is a **parsed dict**, not the JSON string OpenAI puts on
    the wire — a string with no guarantee it parses is the abstraction failing at
    its one job.
  - **`ToolDef.from_callable(fn)`** derives the JSON Schema from a typed Python
    function and the description from its docstring, so a tool is written once
    rather than twice. `strict` is set only for a flat, fully-required schema:
    a default or a nested model turns it off rather than sending something the
    vendor rejects.
  - **`ChatMessage` gained `tool_calls` and `tool_call_id`, and `content` now
    accepts `None` or a list of parts.** All three are optional and every
    existing construction is unchanged. `content` had to widen: an assistant
    turn that only calls tools has no text at all.
  - **`Completion.tool_calls`** carries what the model asked for.
  - **Streaming works too** (stage B). A streamed call does not arrive whole:
    `arguments` comes as JSON *fragments* spread across deltas, tied together by
    `index` rather than by id (only the opening fragment has one) or arrival
    order (a model interleaves parallel calls freely). `ToolCallAccumulator`
    reassembles them.
    - **`CompletionChunk.tool_calls`** carries the completed calls, on the
      terminal chunk only. A fragment is not valid JSON alone and a half-built
      call cannot be distinguished from a finished one, so there is no honest
      intermediate value to emit — the same placement `usage` already uses.
    - A stream that ends mid-arguments **raises** rather than handing back a
      truncated call, matching the blocking path.
    - `index` is treated as advisory: backends reachable through `base_url` that
      omit it fall back to position within the delta.
  - Supported on `openai:` and `litellm:` refs, through one mapping — LiteLLM
    normalizes every vendor onto the OpenAI shape.

- **`LiteLLMProvider` is implemented** — `litellm:groq/llama-3.3-70b-versatile`,
  `litellm:anthropic/claude-sonnet-5`, `litellm:ollama/llama3`, and everything
  else in LiteLLM's namespace, through the same `Provider` interface as
  `xmagic:` and `openai:`. Optional extra: `xmagic-sdk[litellm]`. This is why
  `AnthropicProvider` and `GoogleProvider` stay reserved — both are reachable
  here. Two behaviours differ from `OpenAIProvider`, deliberately:
  - **A missing API key is not an error.** LiteLLM resolves credentials per
    vendor from the environment (`ANTHROPIC_API_KEY`, `GROQ_API_KEY`, …) and a
    local runtime needs none, so raising on construction would break the common
    case. An explicit key is forwarded when given.
  - **Parameters are validated before the request is sent.** LiteLLM checks them
    against its model metadata, so an unsupported parameter fails locally as a
    `BadRequestError` rather than at the vendor. Moving a call from `openai:` to
    `litellm:` can therefore surface an error the same arguments did not before.

- **`xmagic models list` and `xmagic models providers`** — the models reachable
  through LiteLLM, with capability flags, context windows, and per-million
  prices, plus `--provider`, `--search`, `--mode`, `--limit`, and `--json`. The
  same catalogue is available programmatically as
  `xmagic.providers.catalogue.list_models()`. Three things it is careful about:
  it lists chat models only unless asked (`--mode any`), because chat is all the
  `Provider` interface does; a model LiteLLM carries no capability flag for
  renders `?` rather than `no`, since roughly 700 of them have none and
  "unsupported" would be an invention; and truncation is always announced — on
  stderr under `--json`, so a piped stdout stays valid.
  **This is LiteLLM's catalogue, not xMagic's.** xMagic publishes no model list
  (a `xmagic:` ref names an agent, not a model), and the command says so in its
  own output rather than implying a coverage it does not have.

- **Capability flags are read, not maintained.** `LiteLLMProvider.capabilities()`
  consults `litellm.supports_function_calling` and `supports_vision` for the
  model the ref names. A model LiteLLM has no metadata for reports `False` for
  both — "cannot confirm", which is the honest answer.

- **Token usage on the LiteLLM path.** Non-streaming counts come from the
  provider's response. Streaming counts ride out on the terminal chunk — but
  note that when the upstream sends no usage frame, LiteLLM fills the gap with
  its own tokenizer, and nothing distinguishes the estimate from a measurement
  by the time it reaches us. `Usage.raw` keeps the payload. An all-zero `Usage`
  is treated as absent rather than reported as three measured zeros.

- **`StreamEventType`** in `xmagic.client.models` — the `Literal` of every token
  type a stream can carry, previously spelled inline on `StreamEvent.type`.
  Naming it lets callers that construct events annotate against it instead of
  restating eleven strings; nothing about `StreamEvent` itself changed.

- **The authenticated `xmagic tools --url` path is tested.** The scaffolded
  server now runs under uvicorn on a loopback port in the suite, exercised with
  a key through both the client helpers and the CLI, along with the wrong-key
  and no-key rejections. That branch had no coverage at all, which is how it
  shipped an `httpx` client to a transport that needs `httpx2` — a unit test now
  pins the library too, since a wrong-library client still works for
  request/response tools and would otherwise pass everything else.

- **The async transport's failure handling is tested.** `AsyncHttpTransport`
  duplicates the sync transport's `except httpx.HTTPError` wrapping rather than
  sharing it, and no test executed that branch — an async caller writing
  `except XMagicError` was relying on code nothing exercised. Both transports
  are now driven from one shared list of transport failures, so they cannot
  drift as it grows. No behaviour changed; the branch was correct, just
  unguarded.

- **A unary request keeping its ordinary read deadline is now pinned.** Only the
  streaming half of that invariant was asserted, so `_stream_timeout` leaking
  onto the non-streaming path would have failed no test.

- **`examples/07_tool_calling.py`.** Two typed functions become tools through
  `ToolDef.from_callable`, the script runs the call → execute → feed-back loop
  on `complete()` and then on `stream()`, where the calls surface on the
  terminal chunk. Needs no xMagic key. The loop is written out in the example
  rather than shipped in the SDK, which is the §13.8 Q1 question left as it is.

### Changed

- **`XMagicProvider.capabilities()["tools"]` is now `False`.** The flag means
  *per-call tool definitions*, which xMagic does not take: its tools are
  registered in the dashboard and attached to an agent, which is a real
  capability and a different one. Passing `tools=` to an `xmagic:` ref now
  raises on both `complete()` and `stream()`, rather than being silently
  ignored — dropping the calls a model made is the failure this surface exists
  to prevent. The `openai:` and `litellm:` refs accept it on both paths.

- **Raw vendor tool dicts are no longer passed through.** Before `tools=` was a
  typed parameter, `**params` with a list of OpenAI-shaped dicts was the only
  way to pass tools. Those now bind to `tools=` and raise a `TypeError` naming
  the replacement, rather than failing as an `AttributeError` three frames down.
  Build a `ToolDef`, or derive one with `ToolDef.from_callable`.

- **`mypy --strict` now covers `tests/` as well as `src/`.** All 58 errors are
  fixed. Four were real rather than mechanical: a `StreamEvent` built with a
  type outside its own `Literal`, `ChatType | None` dereferenced without a
  guard in two contract tests, `ModuleSpec | None` passed straight to
  `module_from_spec`, and `.text` read off the MCP content union without
  narrowing. No shipped code was affected; several tests were passing for a
  narrower reason than they appeared to.

## [0.3.0] — 2026-08-14

Two platform surfaces landed — Worklists and workspace/agent management — and the
client's failure behaviour became honest: errors are typed all the way down,
streams get their own timeout, and nothing leaks an `httpx` exception any more.

The package is also verifiably typed for the first time. `py.typed` shipped in
0.2.0 with nothing checking the annotations behind it; `mypy --strict` now gates
`src/` on every Python in the matrix. It caught a real defect on its first run —
see the `xmagic tools --url` entry under Fixed.

Read **Changed** before upgrading. Nothing here removes a public name, but four
behaviours differ: `Settings.load` now honours an explicit `None`, transport
failures raise this SDK's own errors instead of `httpx`'s, `max_retries` rejects
negatives at construction, and `pyyaml` is a new runtime dependency.

### Added

- **The package is typed for consumers (`py.typed`).** Every module here is
  annotated, and none of it reached downstream type checkers: PEP 561 treats an
  installed package without the marker as untyped, so `xmagic` resolved to `Any`
  in every consumer's mypy and pyright run. The marker now ships in both the
  wheel and the sdist.
- **`stream_timeout`** (default 300s, `None` waits forever) — streams no longer
  inherit the 60s request timeout. See Fixed.
- **`PermissionDeniedError` (403) and `ServerError` (5xx)**, plus
  **`APIConnectionError`** and **`APITimeoutError`** for failures that never
  produced a response. Any unmapped 5xx raises `ServerError`, so a backend fault
  is distinguishable from a client mistake without reading `status_code`.
- **`XMagicAPIError` exposes the response**: `.response`, `.headers`, `.body`,
  `.message`, and a best-effort `.request_id` (`x-request-id`, `request-id`, or
  `x-correlation-id`), so a support thread can quote an id rather than a
  screenshot. All are `None` for streamed error frames, which arrive inside an
  HTTP 200 body and have no error response to attach.
- **`ConfigurationError`, `ChatType`, `BadRequestError`, and the new error types
  are exported from the package root.** `ConfigurationError` is what
  `XMagicClient()` raises on the likeliest first-run failure — a missing API key
  — and catching it previously meant importing from `xmagic.errors`, a path that
  looks private.
- **A type check in CI.** `mypy --strict` over `src/`, on every entry of the
  3.11–3.14 matrix. `py.typed` shipped without anything verifying the
  annotations behind it, which is the one situation where a wrong annotation is
  worse for a consumer than no annotation at all. Clean as of this release;
  `tests/` is not covered yet.
- **Workspace and agent management** — `xmagic workspaces` lists and switches
  workspaces; `xmagic agents` lists agents, edits temporary configuration as
  YAML, and saves/deploys named versions with optional phone and subagent
  association. The sync and async clients expose matching workspace, agent, and
  phone resources.
- **Safer agent deployment** — deployment validates agent ownership without
  switching workspaces, supports `--phone` and `--no-phone` for deterministic
  automation, and reports unavailable phone services instead of hiding the
  optional step.
- **Agent configuration helpers** — JSON/YAML validation, typed response-shape
  and editor errors, shared response unwrapping, and a reusable chat runner for
  Composer-driven configuration updates.
- **Worklists — background tasks and recurring schedules.** `xmagic worklists`
  lists, inspects, creates, edits, cancels, deletes, triggers and reruns tasks,
  and `xmagic worklists schedules` gets, edits, pauses, resumes and deletes the
  recurring ones. `create`/`edit` open a pre-filled YAML template in `VISUAL`,
  then `EDITOR`, then the platform default. `worklists review` walks the tasks in
  `needs_review` one at a time: a message continues the task's existing chat
  thread, an empty one completes it without another agent action, `/skip` leaves
  it for later. `client.worklists` mirrors all of it on both the sync and async
  clients, with `WorklistTask`, `WorklistTaskPage`, `WorklistTaskStatus`,
  `WorklistReviewAction`, `WorklistReviewResult`, and `RecurrencySchedule`.

  Listing is deliberately single-page — `--skip` and `--limit` (1–200) fetch
  another, and the CLI reports page size and total count rather than quietly
  issuing more requests. `input_s3_file_paths` must name paths that already
  exist; uploading local files from this command is deferred.

  Adds `pyyaml` as a runtime dependency.

### Changed

- **`Settings.load` now applies an explicit `None` instead of discarding it.** It
  filtered every `None` override, which conflated "the caller did not pass this"
  with "the caller passed `None` deliberately" — fine for `api_key`, where `None`
  means unset, and wrong for `stream_timeout`, where it means "wait forever".
  `XMagicClient` and `AsyncXMagicClient` omit `api_key` and `base_url` when they
  are not supplied, so the config file and environment still win for those; every
  other keyword now reaches the field as written. Affects anyone who passed
  `default_agent_id=None` (or similar) expecting file/env fallback — omit the
  argument instead.
- **`max_retries` rejects negative values** at construction rather than failing
  with `UnboundLocalError` on the first request. `0` still disables retries.

### Fixed

- **`xmagic tools --url` with an API key passed the wrong kind of HTTP client.**
  `mcp` depends on `httpx2` — a separate distribution, version 2.x — while this
  package uses `httpx` 0.28, and the authenticated code path built an `httpx`
  client and handed it to a transport that calls `.sse()` on it. httpx 0.28 has
  no such method. Listing and calling tools happen to work, because neither
  reaches that call, but any flow that uses the standalone SSE stream would fail
  with `AttributeError`. Now builds the client `mcp` actually expects. Found by
  the new type check, and confirmed against a live server rather than assumed.
- **Streaming inherited the 60s request timeout**, so an agent that paused longer
  than `timeout` between two events raised `ReadTimeout` mid-answer. On a stream
  the read timeout bounds the *gap between events*, not the whole exchange, so
  the two cannot share a number. Streams now use `stream_timeout` (default 300s)
  for reads while connect/write/pool keep the normal bound. Thinking-heavy agents
  were the ones hitting this.
- **A failed streaming call reported the wrong thing entirely.** `connect_sse`
  validates only the content type, so a 401 on `chats.stream` raised
  `httpx_sse.SSEError("Expected response header Content-Type to contain
  'text/event-stream', got 'application/json'")` — the symptom rather than the
  cause, from a third-party exception tree, for what was really an auth failure.
  Error statuses on a stream now raise the same typed error the equivalent unary
  call would (`AuthenticationError`, `RateLimitError`, `ServerError`, …), body
  and all. A 2xx response that genuinely isn't an event stream raises
  `XMagicError` naming that, rather than being mistaken for a network fault.
- **Transport failures leaked `httpx` exceptions.** A DNS failure, refused
  connection, or timeout raised `httpx.ConnectError` / `httpx.ReadTimeout`
  straight through, so catching everything this SDK can raise meant catching
  `XMagicError` *and* importing httpx. They now raise `APIConnectionError` /
  `APITimeoutError`, with the original as `__cause__` and a message naming which
  timeout setting to raise. **Visible behaviour change** for anyone who caught
  the httpx types directly.

  The wrapping covers `httpx.RequestError` rather than only
  `httpx.TransportError`: `DecodingError` (a corrupt compressed body) and
  `TooManyRedirects` belong to the former but not the latter, and would
  otherwise have kept escaping while every connection-level failure looked
  correctly handled.
- **A timeout while opening a stream named the wrong setting.** Only the read
  deadline comes from `stream_timeout`; connect, write and pool stay on
  `timeout`. A `ConnectTimeout` on a streaming call nonetheless advised raising
  `stream_timeout`, which cannot affect it. The message now names the setting
  that actually governs the phase that timed out.
- **Retry backoff was deterministic**, so clients that failed together retried in
  lockstep and re-synchronized the load spike that caused the failure. Backoff
  now carries equal jitter: each delay is drawn from `[ceiling/2, ceiling]`, so
  it still grows and still respects the 30s cap. `Retry-After` is deliberately
  left un-jittered — the server named a time.

## [0.2.0] — 2026-08-07

Phase 1 (core client) completed, the MCP toolkit gained a working dev loop, and
the first non-xMagic model became callable.

Two fixes here were live defects rather than latent ones: `xmagic mcp init`
generated projects that could not start, and streamed errors were discarded so
that a failed generation looked like a short successful one. Both were found by
running the code rather than reading it, and both are covered by tests now.

Read **Changed** and **Compatibility** before upgrading — two extras were removed
and one streaming behaviour changed.

### Added

- **`AsyncXMagicClient`** — a full 1:1 async mirror of the sync client, replacing
  the placeholder that raised `NotImplementedError`. Same resources, arguments,
  and return types; `stream` is an async iterator. Backoff uses `asyncio.sleep`,
  so waiting on a rate limit does not block the event loop.
- **`xmagic chat` gains `-f/--file`** (repeatable) to attach files to a prompt,
  and **`--chat-type`** to choose the chat's UI context.
- **Reasoning is rendered dimmed** above the answer when an agent emits it.
  `CompletionChunk` gained a `kind` field (`"response"` / `"reasoning"`) so
  callers can distinguish the two; adapters with no reasoning channel emit the
  default and callers need not branch.
- `examples/` — runnable scripts for basic chat, streaming, files + Drive, the
  MCP server scaffold, and skills packaging. The last two need no API key.
- Test coverage for the retry/backoff contract and for the `chat` CLI, plus a
  structural test asserting the async API mirrors the sync one method for method.
- **Token usage is surfaced.** `token_usage` events reached the client and were
  then dropped by the provider. `Completion` and the terminal `CompletionChunk`
  now carry a `Usage` (input/output/total tokens, plus the raw payload). The
  shape is unconfirmed — it comes from the backend's private `TokenType` enum
  rather than the API reference — so parsing degrades to `None` rather than
  raising, and never reports zeros it did not measure.
- **`xmagic tools list` and `xmagic tools call`** — an MCP client that talks
  straight to a running custom-tool server. No xMagic account, no tunnel, no
  dashboard registration, and no waiting for an agent to decide to call the
  tool. `--arg key=value` (repeatable, JSON-coerced so numbers reach a typed
  tool as numbers), `--json-args` for a whole object, `--json` for scriptable
  output, and a non-zero exit when the tool reports an error so it works in CI.
  Requires `xmagic-sdk[mcp]`.

  This also gives `xmagic mcp init` its first real integration test: the suite
  scaffolds a project, imports it, and drives it over MCP's in-memory transport
  — no container, no port.
- **Four Drive routes** from the published API reference that the client lacked:
  `get_folder` (with optional `include_counts`), `update_folder` (partial — it
  sends only what you ask to change), `delete_files`, and `download_files`,
  which returns the ZIP export as bytes. Both sync and async.
  `HttpTransport`/`AsyncHttpTransport` gained `request_bytes` for the one
  documented endpoint that answers `application/zip` rather than JSON; the retry
  loop is now shared between both response shapes rather than duplicated.

- **`OpenAIProvider` is implemented** — the first non-xMagic model you can
  actually call: `xmagic chat -m openai:gpt-5`, or `get_provider("openai:gpt-5")`
  from Python, over the same `Provider` interface the xMagic path uses. Blocking
  and streaming, extra request params passed through, and OpenAI's exceptions
  translated into this SDK's own hierarchy, so a 429 from OpenAI raises the same
  `RateLimitError` a 429 from xMagic would. Unlike the xMagic adapter, `model` is
  a real model name rather than an agent id: there is no chat to create and no
  server-side session, so multi-turn context is whatever the caller passes.
  Optional extra: `xmagic-sdk[openai]`.

### Changed

- **Dropped the `[anthropic]` and `[google]` extras.** They installed vendor SDKs
  that nothing imports — both `complete` and `stream` on those adapters raise
  `NotImplementedError`, and LiteLLM already reaches both vendors (and ~150 more)
  through one dependency. `[all]` is now `[openai,litellm,serve,mcp]`;
  `anthropic` and the `google-genai` tree (google-auth, protobuf, grpcio) no
  longer install at all. The two adapter classes and their `xmagic.providers`
  entry points are unchanged and remain reserved extension points; an extra comes
  back alongside whichever one is actually implemented. Their error messages now
  point at `litellm:<vendor>/<model>` rather than at an extra that no longer
  exists.
- **An `xmagic_sdk` compatibility shim.** Importing it now raises an `ImportError`
  naming the replacement (`xmagic`), the version the change happened in, and
  `pip install 'xmagic-sdk==0.0.3'` for anyone who needs the old API. Scheduled
  for removal in 1.0. See Compatibility below.

### Fixed

- **Streamed errors were silently discarded.** `XMagicProvider.stream` branched
  on `done`/`response`/`reasoning` with no `else`, so an `error` frame fell
  through and vanished: the caller received whatever text arrived before the
  failure and a clean end of stream, indistinguishable from a short successful
  answer. `xmagic chat` printed the partial text and exited `0`. An `error` event
  now raises `XMagicAPIError`. **This is a visible behaviour change** — calls that
  previously returned truncated text now raise.

- **`xmagic mcp init` generated projects that could not start.** The template
  imported `mcp.server.fastmcp.FastMCP`; mcp 2.0 moved that class to
  `mcp.server.mcpserver.MCPServer`, and both the generated project and this
  package declared an unbounded `mcp>=1.0` — so a fresh install resolved to 2.x
  and every scaffolded server failed at import with `ModuleNotFoundError`. The
  template is ported, and both dependency declarations are now bounded to
  `>=2.0,<3`.

  The scaffold test could not have caught this: it used `py_compile`, which
  parses without resolving imports. It now imports the rendered module for real
  and drives it over MCP's in-memory transport — scaffold, `list_tools`, call
  `ping`, assert the response — so a broken generated server fails CI rather
  than reaching users.
- **`Retry-After` carrying an HTTP-date crashed the retry loop** with
  `ValueError` instead of retrying. RFC 9110 permits a date as well as a delay in
  seconds; an unparseable or non-positive value now degrades to the normal
  exponential backoff.
- **`xmagic chat` silently swallowed bracketed text in error messages.** Rich
  read `[providers.openai]` as a style tag and dropped it, turning "add
  `[providers.openai]` api_key to ..." into advice pointing at nothing. Error
  text is now escaped before rendering.

### Compatibility

- **0.1.0 changed this distribution's import name from `xmagic_sdk` to `xmagic`,
  and replaced its public API.** Releases 0.0.1-0.0.3 (November 2025) installed a
  top-level `xmagic_sdk` package built with setuptools; 0.1.0 installs `xmagic`.
  Because both ship under the distribution name `xmagic-sdk`, `pip install -U`
  deletes the old package, so `import xmagic_sdk` breaks. The 0.0.x helpers
  (`run_mcp_server`, `fetch_info_from_kb_v1` / `_v3`, `registry`) and the hosted
  deployment commands (`xmagic mcp run` / `list` / `logs` / `start` / `stop` /
  `delete` / `validate`, ~1,100 lines in `mcp/deploy_mcp.py`) have no equivalent
  in the current release. `xmagic configure` and `xmagic chat` survive by name but
  changed flags. Pin `xmagic-sdk==0.0.3` if you depend on any of it.

Work in progress is tracked in [TODO.md](TODO.md).

## [0.1.0] — 2026-08-03

First release from this codebase. Alpha: several surfaces are scaffolded and
raise `NotImplementedError`, each tagged with the roadmap phase that implements
it (see [DESIGN.md](DESIGN.md)).

### Added

- **xMagic API client** (sync) — chats (create / query / stream / async),
  file uploads, and Drive (knowledge base) operations. httpx transport with
  retries and exponential backoff honoring `Retry-After`, SSE streaming, and a
  typed error hierarchy.
- **CLI** (`xmagic`) — `configure`, `chat`, `mcp`, `skills`, `tools`, `drive`,
  `serve`, and `version`. Config precedence is explicit arguments → environment
  → `~/.config/xmagic/config.toml` (written mode `600`) → defaults.
- **MCP toolkit** — `xmagic mcp init` scaffolds a containerized FastMCP server
  over streamable HTTP, with Dockerfile, compose file, `.env.example`, and a
  registration walkthrough. The generated server enforces `TOOL_API_KEY` when
  set, accepting either `x-api-key` or `Authorization: Bearer`, and returns
  `401` otherwise.
- **Skills tooling** — `xmagic skills new` / `validate` / `pack`, producing an
  upload-ready zip.
- **Provider layer** — `Provider` ABC, a registry with entry-point plugin
  support, and a working `XMagicProvider`. OpenAI, Anthropic, Google, and
  LiteLLM ship as optional-extra stubs (Phase 3).
- Packaging: PEP 639 license metadata, granular extras (`[mcp]`, `[serve]`,
  `[openai]`, `[anthropic]`, `[google]`, `[litellm]`, `[all]`), and PyPI
  trusted publishing via GitHub OIDC with a tag-vs-version guard.
- Open-source docs: LICENSE (Apache-2.0), CONTRIBUTING, CODE_OF_CONDUCT,
  ISSUES, CITATION.cff, and issue/PR templates.

### Fixed

- Live request/response shapes verified against a real agent and locked with
  respx-mocked tests plus recorded SSE fixtures; defensive `.get` chains
  replaced with confirmed shapes, and `StreamEvent`'s `Literal` and
  `Message.output_assets` corrected ([#2]).
- `xmagic chat -m <ref>` without a colon produced an empty model name; model
  refs now resolve through `ModelRef.parse()`.
- Generated `Dockerfile` installed the project before copying `src/`, so image
  builds could never succeed; switched to a deps-only install.
- Generated `Dockerfile` healthcheck had a shell-quoting bug that left
  containers permanently unhealthy; replaced with a TCP socket check.
- `TOOL_API_KEY` was read but never enforced in the generated server,
  contradicting the auth-on-by-default design.
- File uploads passed open file handles through the retry loop, so a retry
  would send an empty body; bytes are now read up front.
- CLI provider path defaulted to the `playground` chat type while the SDK
  defaulted to `standard`; both now default to `standard`.

### Known limitations

- `AsyncXMagicClient` is exported but raises `NotImplementedError` (Phase 1).
- Provider adapters other than xMagic are stubs (Phase 3).
- `xmagic serve` (local web app proxy) is not implemented (Phase 5).
- Drive endpoint paths beyond those covered by the live validation remain
  unverified against docs.xmagic.ai/api-drive (Phase 4).

[#2]: https://github.com/stochasticai/xmagic-sdk/issues/2
[Unreleased]: https://github.com/stochasticai/xmagic-sdk/compare/v0.6.0...HEAD
[0.6.0]: https://github.com/stochasticai/xmagic-sdk/releases/tag/v0.6.0
[0.5.0]: https://github.com/stochasticai/xmagic-sdk/releases/tag/v0.5.0
[0.4.0]: https://github.com/stochasticai/xmagic-sdk/releases/tag/v0.4.0
[0.3.0]: https://github.com/stochasticai/xmagic-sdk/releases/tag/v0.3.0
[0.2.0]: https://github.com/stochasticai/xmagic-sdk/releases/tag/v0.2.0
[0.1.0]: https://github.com/stochasticai/xmagic-sdk/releases/tag/v0.1.0
