# Progress Log

Reverse-chronological log of work on xmagic-sdk. See [DESIGN.md](DESIGN.md) for
the plan and [TODO.md](TODO.md) for what's next.

---

## 2026-12-28 — `openai` floor raised to 1.55.3

The declared `[openai]` floor, 1.30, had been broken for as long as `httpx`
0.28 has existed: every release before 1.55.3 builds its client with
`proxies=`, which 0.28 removed, so the adapter raised `TypeError` on the first
request. A resolver honouring only our pins could produce that pair. The floor
is now `>=1.55.3,<4`.

- **Bisected, not assumed.** 1.55.2 fails the OpenAI adapter tests (9
  failed, 28 errors); 1.55.3 passes all 152. 1.30, 1.40 and 1.54.5 fail the
  same way as 1.55.2.
- **CI tests the floor now.** One matrix entry runs the OpenAI adapter test
  files on `openai==1.55.3` with the LiteLLM tests deselected. litellm
  itself requires `openai>=2.20`, so layering an old `openai` underneath it
  breaks litellm's import, which is about the overlay, not about us.
- **Seen and left alone:** on `httpx` 0.27, which `httpx>=0.27` still allows,
  14 xMagic client tests fail. The cause is that they assert on exact request
  bytes and 0.28 started writing JSON compactly. The SDK behaves the same on
  both versions, so this only affects the tests and is a separate decision.

## 2026-12-20 — `openai` 3.x supported

The cap from #76 is lifted: `[openai]` is now `>=1.30,<4`. `openai` 3.0 moved
the SDK from `httpx` to `httpx2` (on `httpcore2`), which none of respx's
mockers reach, so every adapter test sent its request to the real API (34
failures, all 401s). The adapter itself needed nothing.

- **The bridge, in `tests/conftest.py`.** An autouse fixture swaps the
  OpenAI SDK's own client classes for subclasses whose transport rebuilds
  each `httpx2` request as an `httpx` one and sends it through
  `httpx.HTTPTransport`, the method respx patches. Every route in the test
  files stays as written, and an unmocked request still fails as
  unmocked. It is scoped to clients the OpenAI SDK builds, never `httpx2`
  at large, because the MCP tests stream SSE from a real loopback server over
  `httpx2` and a buffering bridge would break them. On 2.x it does nothing.
- **Both majors in CI.** The main matrix now resolves 3.x; one entry reruns
  the suite with `openai>=2,<3`.
- Not a new crossing in the DESIGN.md §8 sense: nothing in `src` hands an
  `httpx2` object anywhere, so the #34 decision stands.
- The declared floor, `openai` 1.30, does not run against `httpx` 0.28
  (it passes the removed `proxies=`). That was already true before this
  change; the floor was raised to 1.55.3 on 2026-12-28.
- Resolving 3.x pulls litellm 1.95 → 1.114 and `httpx2` 2.9 → 2.18. That
  adds 16 pydantic `ReadOnly` warnings from inside litellm, none from here.

## 2026-10-18 — 0.6.0 shipped, and the execution loop landed for 0.7.0

The release prepared on 2026-09-22 (#70) finally went out, and the last
stage of tool calling went in behind it. Merge order mattered: the release
first, so the new work's changelog entries land in the next version's
Unreleased section rather than inside a section already dated.

- **v0.6.0 is on PyPI** ([release](https://github.com/stochasticai/xmagic-sdk/releases/tag/v0.6.0)),
  dated to the tag day per RELEASING.md §5. What held it was nothing in the
  release itself: the litellm capability tests read `litellm.model_cost`
  live, litellm 1.105 pruned the groq model one of them named, and
  `release.yml` would have failed at tag time on a fresh resolve. #71 pins
  the registry entries the tests read, so they test our mapping of the
  flags rather than which models litellm lists this week.
- **Stage D, the execution loop** (#73, closing #16). `Provider.run_tools`
  / `arun_tools`, inside the §13.8 Q1 boundary exactly: messages, tools
  and a turn cap, nothing else configurable. The cap raises
  `ToolTurnsExceeded` carrying a resendable history, with the final turn's
  calls not executed; arguments validate through the tool's own argument
  model, so a nested pydantic parameter arrives as an instance; summed
  usage rides `ToolRun` because the intermediate turns' counts exist
  nowhere else. What the implementation settled is recorded in DESIGN.md
  §13.6. Suite: 505 tests, from 464.
- **`response_format=` works alongside `tools=`** (#74, which the loop
  needed). Both adapters ran `parse_structured` on every turn, including
  one whose reply is tool calls with `content: null`, so the combination
  always raised. One shared rule (`parse_structured_turn`) now skips
  validation when the turn carries tool calls; the answering turn still
  validates or raises.
- A process note for stacked PRs: GitHub **closed** #72 rather than
  retargeting it when its base branch was deleted at merge. #74 is the
  same change reopened against main. Merge a stacked base without
  `--delete-branch` until the dependents are retargeted.

## 2026-09-15 — Execution loop decided in scope

The one question left in #16 was whether stage D of tool calling, the
call/execute/feed-back loop, crosses DESIGN.md §1's non-goal of not being
an orchestration framework. It had been asked twice and answered by
nobody, so the work never started.

- **Decided: in scope, as a primitive**, with the boundary written into
  §13.8 Q1. One method, sync and async, taking messages, tools and a turn
  cap; nothing else configurable. Handoffs, memory, planners, persistence
  and retry policy stay out; a feature that needs a config object is a
  framework and belongs elsewhere.
- The §13 status banner was stale, still saying stage B was unbuilt when
  the staging table and the changelog recorded it as shipped. Corrected.
- TODO.md now carries stage D as work rather than as a blocked decision.
  The `capabilities()` vocabulary (§13.8 Q3) is the remaining open item
  for the version after 0.6.0.

## 2026-09-15 — Coding-agent bridge: pi's contract verified

Two of the six questions in #3 were answerable from source rather than
from a reviewer, so they were answered. Checked against pi 0.85.1
(`earendil-works/pi` at `8a7b0c0`); nothing in the SDK changed.

- **The driver sketch in DESIGN.md §11.6 was wrong three times over:** the
  flag is `--mode rpc`, not `--rpc`; the prompt field is `message`, not
  `text`; and there is no `done` event, the finished signal is
  `agent_settled`. All three would have failed silently or hung. The
  sketch now shows the verified invocation, and §11.6 lists what a real
  driver must also handle: cancel, shutdown, tool events, usage, model
  selection, and the two ways pi can block waiting for input.
- **Skills are the same format.** pi and xMagic both use the Agent Skills
  `SKILL.md` convention. An xMagic skill zip runs in pi once unzipped into
  a directory; nothing is rewritten. Recorded in §11.9.
- **§11.5** now says where the status tool's `turns` and `tokens` come
  from. §11.9 keeps four questions open, with the scope question tied to
  the redactor's answer.

## 2026-09-15 — Redactor design: review answered, decisions recorded

Vamshi reviewed DESIGN.md §12 in #4 on 2026-09-04 and approved the direction
with ten points. The design now records the answers instead of leaving them
in the thread:

- **Decided:** one-way redaction for v1, so no pseudonym vault in R1; HIPAA
  Safe Harbor as the definition of done, GDPR as a later policy; L3 measured
  at R0 and in the default path only if it earns it; L3 names entities and
  code computes offsets; the engine lives outside this repo.
- **Sequencing fixed:** a minimal `--template redactor` at R2 instead of R6,
  so §11.8's claim that the redactor proves the template machinery first is
  what the roadmap does.
- **Transport sharpened:** the `uploaded_files` chat path is ruled out before
  redaction; a short-lived, file-scoped credential is preferred over a tenant
  key; the output flow, Drive upload by default, is now part of the R2
  contract. Q1 in #5 is still the one blocker, and only for R2.
- **Q2 closed** from the 2026-09-12 hosting check: the design is
  deployment-agnostic and does not depend on xMagic-hosted containers.
- The R1 recall figures are marked as milestones, not the production bar.

## 2026-09-15 — Drive listings walk every page

The last 0.6.0 item, and the one the release plan expected to slip: the
pagination parameters for `GET /knowledge-bases` were undocumented and #5
Q15 had gone unanswered for six weeks. They were measured instead, against
a live account with 44 folders.

- **Measured:** `page` (zero-indexed) and `page_size` (1..200, 422 outside;
  default 20), both echoed in `data.pagination` beside `total_count`. A page
  past the end is 200 with empty results. `limit`, `offset`, `per_page` and
  `size` are ignored. `data.knowledge_bases` duplicates `data.results`. The
  file listing under `?parent_kb_id=` pages the same way. The union of 44
  single-item pages equals the unpaged set, so paging is stable.
- **Client:** `list_folders` and `list_files` walk every page at 200, on
  both clients, through one `_take_page` rule that reads the response's own
  evidence to stop, so a server that ignored the parameters still terminates.
  Review tightened the rule before merge: `total_count` decides whenever the
  server reports one, and a short page ends the walk only when it does not,
  so a server that silently served fewer than the `page_size` it echoed would
  still be walked to the end; a `pagination` block with neither number is one
  page, not a loop.
  Eager, not an iterator: a Drive listing is something callers iterate over,
  unlike worklists, where `skip`/`limit` stay explicit by design.
- **Fake:** `FakeXMagic` honours and echoes `page` and `page_size` and
  rejects a size outside 1..200, so a consumer's test sees the same walk.
- Recorded on #5 the same day, so the platform team can say if any of it is
  unintended rather than the contract.

## 2026-09-14 — Worklist outputs to Drive

Third 0.6.0 item, and the example that 0.3.0's README described as if it
existed. `examples/09_worklist_outputs_to_drive.py`.

- **The route**: completed tasks, paged with `skip`/`limit` until `total` is
  reached; each task's last run message fetched with `downloadable_output=True`,
  which maps a short key to a presigned URL; each URL streamed to disk with a
  plain `httpx` request (the URL is the credential, no API key goes with it);
  each file uploaded with `drive.upload_file`. `--task` limits it to one task,
  `--keep DIR` keeps the local copies. Nothing on the worklist is modified.
- **Seen live while surveying**: a completed task can carry
  `output_s3_file_paths` and an empty `run_message_ids`, so there is no
  message to ask for a URL. The API exposes no other way to sign an
  `s3://` path, so the example reports those tasks and skips them.
- **Verified live on 2026-09-14** (General agent, everything deleted after):
  a task asked to produce `hello-outputs.txt` completed with one
  `output_s3_file_paths` entry and one run message; that message's
  `downloadable_output` carried one key (`Z5v2bx`, the same key
  `output_assets` uses) mapped to a presigned URL whose path ends in the real
  filename; the example fetched 16 bytes, `outputs-probe-ok`, and
  `drive.upload_file` filed it into the folder. The whole flow, as written.
- **Tested** in `tests/test_example_worklist_outputs.py` by importing the
  script as a module and driving its functions over respx: two pages of
  tasks, one with an output, one with outputs but no message, one with a
  message but no outputs; the presigned URL fetched with its signature and
  without the key; the filename taken from the URL path.

## 2026-09-14 — Worklist inputs from local files

Second 0.6.0 item. Since 2026-08-12 a task's `input_s3_file_paths` had to be
S3 paths the caller already had, and nothing in the SDK could produce one.

- **The route is Drive.** `POST /uploaded-files` returns only an id, with no
  read route (#53), and the worklist API is not in the public docs at all. The
  one response that reveals where an upload landed is the Drive attach
  response, whose `value` is the object's `s3://` path. So
  `worklists.upload_inputs(folder_id, paths)` uploads and attaches each file
  through `drive.upload_file` and returns the values; `DriveFile.value` is a
  typed field now. The files stay in the folder, visible and deletable, which
  is also the answer to the orphaned-upload problem #53 describes.
- **Live probe on 2026-09-14** (General agent, everything deleted after): a
  `needs_review` task created with the attach `value` was accepted and read
  back unchanged. So was one created with the bare upload id, which means the
  API validates nothing in that field; a wrong path fails at run time. Whether
  an executing run reads the Drive-attached object is the one thing still
  unverified, since it needs a real run. `test_live_worklist_input_from_local_file`
  carries the creation check for whoever runs live tests next.
- **CLI**: `--input FILE` (repeatable) and `--folder` on `worklists create`
  and `edit`, and an `input_files` list in the YAML; `--input` pre-fills it so
  the editor shows what will be uploaded. Files land in a `worklist-inputs`
  Drive folder, created on first use, unless `--folder` gives a folder id. A
  missing file fails before any upload; the API never sees `input_files`.
- **Three review fixes before merge**: `create` resolves the agent before the
  editor opens, so a missing `--agent` no longer uploads files it then has no
  task to attach to; files upload one at a time and each is reported as it
  lands, so a failure part-way says what is already in the folder; and the
  `worklist-inputs` folder is found across the whole listing, not the first
  page only, now that #69 walks every page. The `delete` and `schedules delete` prompts go
  to stderr, so an interactive answer leaves `--json` stdout as one document.
- 13 tests over respx (worklists have no recorded fixtures, so the fake stays
  out of it), plus the guarded live test.

## 2026-09-14 — Drive on the command line

First 0.6.0 item ("files in, results out"). The client had spoken every
documented Drive route since 2026-08-06; the CLI exposed two of them.

- **`xmagic drive`** gains `mkdir`, `info` (with counts), `rename`,
  `download FOLDER FILE...` (the platform's ZIP, `--output` to name it,
  `--extract DIR` to unpack it and keep no archive), `rm FOLDER FILE...`
  for files and `rm FOLDER` for the folder and everything in it, behind a
  confirmation that `--yes` skips. `ls FOLDER` lists a folder's files and
  `ls -R` pairs every top-level folder with its files, as a table or as
  `[{"folder", "files"}]` under `--json`.
- **Recursion is client-side**: one `list_files` per folder that `list_folders`
  returns, which is the top-level ones; the client does not model subfolders.
  The live listing response carries a `query_info.recursive` flag, so the
  platform has a server-side form, but its request parameter is undocumented,
  so it is not guessed at (same rule as pagination, #5).
- **Two review fixes before merge**: the `rm` confirmation prompt goes to
  stderr, so `rm FOLDER --json` answered interactively still leaves one JSON
  document on stdout; and a `download` whose `--output` or `--extract` path
  cannot be written fails on stderr with exit 1 instead of a traceback.
- **Tested against the fake**, not route-by-route mocks: `tests/test_cli_drive.py`
  binds the CLI's client to `FakeXMagic` with one monkeypatch and asserts on
  the fake's state and call log. 13 tests, including the confirmation prompt
  declined and accepted, and both download modes reading the ZIP back.

## 2026-09-14 — 0.5.0 released to PyPI

The first version cut under RELEASING.md and the release plan in TODO.md:
the plan named the capability, the last item (#60) landed, and the release
followed the same day.

- **Prepared in #61**: version and CITATION to 0.5.0, the two Added lists
  merged into one in theme order, a Changed section for the four behaviour
  differences, link references updated. The [0.4.0] section stayed
  byte-identical to its tag. CITATION.cff's `date-released` had drifted
  (still 2026-08-25 after 0.4.0 shipped on 09-10) and was corrected.
- **Tagged `v0.5.0`** on the merge commit and published as a GitHub Release
  with the changelog summary as notes; `release.yml` re-verified the tag
  against the version, ran the suite, built, and **published to PyPI**, wheel
  and sdist, through trusted publishing. The TestPyPI rehearsal step failed as
  it does without a TestPyPI publisher, and is allowed to.
- 0.5.0 is done. The next capability is 0.6.0, Drive and Worklists on the
  command line.

## 2026-09-14 — A test double for consumers

The last 0.5.0 item, and the one the release was waiting for (TODO.md,
Release plan): code built on the SDK can now be tested with no key and no
network, against the shapes the live API was recorded producing.

- **`xmagic.testing.FakeXMagic`** (DESIGN.md §15) is an `httpx.MockTransport`
  the real client talks to. `XMagicClient` and `AsyncXMagicClient` gained
  `http_transport=`; `fake.client()` / `fake.async_client()` build one already
  wired. Chats, streaming, uploads, and Drive are answered with state kept in
  memory; `fake.agent(id).replies(...)` scripts answers (strings or callables,
  last one repeats, unscripted echoes); `fake.calls` records what was sent
  without the key; `fail_next(status)` injects the backend's error envelope
  through the real retry loop.
- **The recorded fixtures moved into the package** as
  `xmagic/testing/fixtures/`, with `load_fixture`, `fixture_path`, and
  `sse_frames` over them. The fake renders every body from them, and the
  contract tests now load them from there, so there is one set. The fixtures
  README moved with them.
- **Unrecorded routes fail loudly**: `400 not_faked` naming the route, raised
  as `BadRequestError`. Worklists, agents, workspaces, phones, and
  `async_query` stay unfaked until recorded, rather than answered with an
  invented shape.
- **`XMagicProvider(client=...)`** takes a ready client, so the `xmagic:`
  adapter is testable the same way.
- 22 new tests (`tests/test_testing_fake.py`, plus `examples/08_offline_tests.py`,
  which runs under pytest as well as as a script). Each faked body is checked
  to carry the keys of the fixture it was rendered from, on both transports.

## 2026-09-11 — `chat --schema`, and SKILL.md read as YAML

Two loose ends from 0.5.0, taken together because both are small and both were
named in TODO.md as the natural next step.

- **`xmagic chat --schema FILE`.** DESIGN.md §14.1 says `response_format=`
  takes a pydantic class and not a dict, and a shell cannot write a class, so
  the CLI builds one from a JSON Schema file (`cli/_schema.py`, §14.3) and the
  adapters are untouched. The mapping is deliberately a subset — objects,
  arrays, scalars, `enum`/`const`, `anyOf`, nullable types, `required`,
  `default`, the numeric and length constraints — and every other keyword is
  refused by name, because a `pattern` the vendor never sees is a constraint
  the caller wrongly believes is enforced. `--json` gains `parsed`, always
  present, `null` without a schema. Validated on the plain path too.
- **SKILL.md frontmatter through `yaml.safe_load`.** The line-based parser
  read `description: >` as the literal `>` and a quoted colon as the end of
  the key. Now a non-mapping block and a non-string value are refused with the
  reason rather than coerced.
- 32 new tests: the converter and its refusals, the flag on both stream and
  blocking paths, refusal and validation failures, the pre-request failure on
  a bad file, the xMagic rejection with no request made, and the YAML cases.


Fifth 0.5.0 item, and the smallest. xMagic sends the id of the message it is
generating in a `metadata` frame before any text; the provider dropped that
frame, so a streaming caller could read the whole answer and still not know
which message it was — the id `chats.get_message` and the worklist review
flow take. It was named in a code comment and in TODO.md as a known gap.

- **`Completion.id` and `CompletionChunk.id`**, the latter on the terminal
  chunk with `usage`, `tool_calls`, and `parsed`, even though the frame
  arrives first — one place to look rather than one per provider.
- **The same field on every adapter:** OpenAI's `chatcmpl-...` id and
  whatever LiteLLM passes through. A backend that omits it leaves `None`.
- **`_message_id_from`** reads the recorded live shape and, like
  `_usage_from`, yields `None` on anything unexpected rather than failing a
  generation over an id.
- `xmagic chat --json` reports it as `id`. 8 new tests, including the CLI path
  and the recorded frame shape verbatim.

## 2026-09-10 — Closable streams

Fourth 0.5.0 item. `sse()` yielded from inside `with connect_sse(...)`, so a
caller who broke out of the loop left the response open until the collector
reached the suspended generator — and nothing in the type said the stream
could be closed at all.

- **`Stream` and `AsyncStream`** in `client/streaming.py` wrap the generator.
  Still iterators, so every existing loop is unchanged; `close()` / `aclose()`
  raise `GeneratorExit` at the suspended `yield`, which unwinds the transport's
  `with` and closes the response right then. Both are context managers.
  Exported from `xmagic`.
- **Every streaming call returns one:** `chats.stream()` on both clients and
  `stream()` on all three provider adapters. The adapters gained a
  `_chunks()` generator behind a plain `stream()`, which also means argument
  validation now raises at the call rather than at the first `next()`.
- **The async client is where it mattered.** An abandoned async generator is
  finalized by the loop's `asyncgen` hooks, on the loop's schedule, and not at
  all once the loop is gone. The async `stream()` had to become a plain method
  returning the wrapper — as `async def` it returned a coroutine, and `async
  for` over it broke, which the async contract tests caught on the first run.
- **Vendor streams are closed too** through `contextlib.closing`, where the
  vendor offers a `close()`: OpenAI's `Stream` does, LiteLLM's wrapper does not.
- **Streaming retry stays out, on purpose,** and DESIGN.md §8 says why:
  re-sending a partially-delivered query is safe only if the agent does not
  see it twice, which is a platform fact to ask about on #5, not one to assume.

## 2026-09-10 — `--json` everywhere it means something

Third 0.5.0 item. The TODO line said nothing was scriptable; that was half
stale — `models`, `tools`, and the worklist reads already had `--json` — but
the half that was true covered the commands a script most wants: `chat`,
`workspaces`, `agents`, `drive`, and every worklist mutation.

- **One rule, in `cli/_output.py`:** under `--json`, stdout carries one JSON
  document written by `json.dumps` and nothing else; errors go to stderr via
  `fail()` with a non-zero exit. Rich's `print_json` was replaced at the sites
  that already used it — it highlights and is bound to a console width, and a
  script should get the bytes `json.dumps` produced.
- **`chat --json`** consumes the stream and emits `{model, text, reasoning,
  usage}` once, after the answer completes; streaming JSON fragments would hand
  a script something it cannot parse until the end anyway. Refuses interactive
  mode. The "uploaded x -> id" progress line moved to stderr for the same reason.
- **Errors to stderr** for every command touched. `CliRunner.output` combines
  both streams under Click 8.4, so no existing assertion moved.
- **Not given the flag, on purpose:** `configure`, `mcp init|dev`,
  `skills new|pack`, `serve`, `tools register`, and interactive `chat` produce
  files or a session, not data.
- Tests in `tests/test_cli_json.py` parse `result.stdout` for each command and
  pin that a failure leaves stdout empty.

## 2026-09-10 — Logging, and a `User-Agent`

Second 0.5.0 item. Both close the same gap: a failing call was uninspectable
on our side and unattributable on the server's.

- **Logging** under `xmagic` / `xmagic.http`, `NullHandler` at the package
  root. Request and response lines are `DEBUG` (method, path, status, elapsed,
  and the server's request id through the same header lookup
  `XMagicAPIError.request_id` uses); a retry is `INFO` with its delay and
  attempt count. Headers and bodies are never logged, and a test pins that the
  key does not appear in any record, retries included. Both transports run off
  three shared helpers so the sync and async lines cannot drift.
- **`xmagic -v`** attaches a stderr handler at `DEBUG` — the CLI is the
  application, so it is the one place in the package that attaches a real
  handler.
- **`User-Agent: xmagic-sdk/<v> python/<v> httpx/<v>`** on every request, sync,
  async, and streaming. The version moved into `xmagic/_version.py` so the
  transport can read it without importing the package root, which imports the
  client, which imports the transport.
- **Left alone on purpose:** the OpenAI and LiteLLM adapters keep their
  vendors' user agents. Overriding OpenAI's would corrupt their telemetry to
  feed ours.
- 12 new tests in `tests/test_logging_and_user_agent.py`.

## 2026-09-10 — Structured output

First item of the 0.5.0 cycle, and the natural sequel to §13: same wire module,
same strict-mode rule, same promise about failure.

- **`response_format=`** on `complete()` and `stream()` takes a pydantic model
  class. Its schema goes out as the vendor's `json_schema` format and the reply
  comes back validated on `Completion.parsed`.
- **Never a silent `None`.** A reply that does not validate raises with
  pydantic's reasons and the reply text; a vendor refusal raises in the vendor's
  words rather than as a JSON error on empty content. Found while writing the
  refusal test: OpenAI sends `content: null` alongside `refusal`, so parsing the
  content would have produced "expected value at line 1" and hidden the reason.
- **`claim_strict`** extracted from `ToolDef.from_callable` so tools and
  response formats decide strict mode by one rule.
- **Streaming** places the instance on the terminal chunk, like `tool_calls`
  and `usage`. The OpenAI adapter's close-after-loop path from this morning's
  review now also fires when a schema is owed, so a stream cut off mid-object
  raises instead of ending silently.
- `capabilities()` gains `structured_output`, read from
  `litellm.supports_response_schema` on the LiteLLM path.
- 18 new tests, in `tests/test_structured_output.py`. DESIGN.md §14 records the
  decisions and what was left out on purpose: no `json_object` mode, no second
  parse helper, no CLI flag yet.

## 2026-09-10 — Streaming tool calls (stage B), reviewed and merged

[#42](https://github.com/stochasticai/xmagic-sdk/pull/42) closes stage B of
DESIGN.md §13.6. `tools=` on `stream()` now works on the `openai:` and
`litellm:` refs instead of raising.

- **`ToolCallAccumulator`** in `_openai_wire.py`, shared by both adapters.
  Fragments are keyed by `index`, since only the opening fragment carries an id
  and parallel calls interleave; a backend that omits `index` falls back to
  position within the delta.
- **Calls ride the terminal chunk only.** A fragment is not valid JSON on its
  own and a half-built call looks the same as a finished one, so there is no
  honest intermediate value. Same placement `usage` already has.
- **A truncated call raises** out of `finish()` rather than arriving half-built,
  matching D1 on the blocking path.

One defect found in review, fixed before merge: the OpenAI adapter emitted its
terminal chunk only on `finish_reason`, so a server that closed the stream
without one yielded *nothing* — no `done`, no error, and the accumulated call
gone. Verified by driving a two-fragment stream with no finish reason through
the adapter: an empty list came back. The LiteLLM adapter already closed after
the loop and raised here. The OpenAI adapter now does the same, so both paths
keep the promise the PR makes. 298 tests.

The 0.4.0 changelog entry absorbed this — that release was prepared on `main`
in #41 but had not been tagged or published. Reached `main` through #43, with
a tool-calling example (#44) added before the tag. **`v0.4.0` shipped to PyPI
the same day**, wheel and sdist, through the release workflow.

---

## 2026-08-25 — Recovering two tests from a closed PR, and branch cleanup

Deleted 22 merged branches. One would not go: `fix/client-robustness`, the
branch behind **#25 — closed, not merged**. Issue #35 recorded that a review of
its replacement (#26) "invalidated the reasoning behind closing #25", and nobody
had gone back to check what that meant.

Diffed it against `main`. The verdict on the source is clean: every change was
superseded by #26, and by better versions — `stream_timeout` is configurable
where the closed branch hardcoded `read=None`, and the error hierarchy gained
`APITimeoutError` on top of what the branch had. Main's tests are broader too on
four of six areas, including pinning the jitter *spread* rather than only its
band.

Two assertions went down with it, though, and both are now recovered:

- **The async transport's connection-error wrapping had no test at all.**
  `AsyncHttpTransport._send` duplicates the sync `except httpx.HTTPError` rather
  than sharing it, and nothing executed that branch. Verified by deleting the
  wrapping: all four parametrized cases fail, so the test guards what it claims.
  Both transports now run off one shared failure list.
- **Nothing asserted that unary requests keep their ordinary read deadline.**
  Only the streaming half of the invariant was pinned. Verified the same way, by
  making `_stream_timeout` leak onto the unary path.

The closed branch can go once this lands. Its tip was `904bc4c`.

## 2026-08-24 — Tool calling as a typed surface (stages A and C)

The provider layer could not express the one capability that makes an agent an
agent: `capabilities()` advertised `tools: True` while `complete` had no `tools`
parameter, and `ChatMessage` could not represent a tool result at all.

- **Stage A** — `ToolDef` / `ToolCall`, `ChatMessage.tool_calls` and
  `tool_call_id`, `content` widened to `str | list[ContentPart] | None`, and
  `Completion.tool_calls`. One mapping in `providers/_openai_wire.py` serves both
  the `openai:` and `litellm:` adapters, which is the bet in §13.2 paying off:
  LiteLLM normalizes every vendor onto the OpenAI shape, so this is one mapping
  rather than one vendor's.
- **Stage C** — `ToolDef.from_callable` builds the schema from a typed signature
  and the description from the docstring.
- **D4 implemented as designed**: `XMagicProvider` reports `tools: False` and
  *rejects* `tools=` instead of ignoring it. So does `stream()` on every adapter,
  because stage B is not built and silently dropping the calls a model made is
  the exact failure this surface exists to prevent.
- **Two things the design did not settle, found while building:**
  - `strict` cannot be claimed for a schema with defaults or nested models —
    strict mode requires every property required and additional ones forbidden at
    every level, so `from_callable` turns it off rather than sending something
    the vendor rejects outright.
  - `get_type_hints` raises a bare `NameError` when a tool refers to a class
    defined inside a function under postponed annotations. It now raises a
    `ValueError` that says what to do about it.
- **`_flatten` was quietly wrong the moment `content` widened** — it would have
  interpolated the string "None" into an xMagic query. mypy caught it on the
  first run, which is the second time in a week the type gate has found a real
  defect rather than a style one.
- 27 new tests. Stages B and D remain, and §13.8 Q1 (is the execution loop ours
  to ship?) and Q3 (`capabilities()` has no vocabulary) are still open.

## 2026-08-23 — `xmagic models`, and the last missing example

Phase 3 is closed and `examples/` is complete.

- **`xmagic models list` / `xmagic models providers`**, over a new
  `providers/catalogue.py` that reads `litellm.model_cost` — chosen over
  `model_list` because it also carries mode, capability flags, context window,
  and prices. Chat models only by default (that is all `Provider` does); an
  unflagged model shows `?` rather than `no`, since ~700 of the 2,390 carry no
  flags and "unsupported" would be invented; truncation is announced, on stderr
  under `--json` so a piped stdout stays valid JSON. The command says in its own
  output that this is LiteLLM's catalogue and not xMagic's — xMagic publishes no
  model list, and a command called `xmagic models` implying otherwise is exactly
  the misreading worth heading off (DESIGN.md §10.6).
- **`examples/06_provider_model.py`** — the last unwritten example. Any
  `provider:model` ref, no xMagic key, and no key at all against
  `litellm:ollama/<model>`.
- **Verified live**, not only mocked: the example ran against OpenAI on both the
  `openai:` and `litellm:` paths, streaming and reporting 258 tokens off the
  terminal chunk. That is the gap the #37 review notes said only a live vendor
  could close.
- **Found in passing:** `examples/README.md` documented
  `06_worklist_outputs_to_drive.py` — a table row and two Notes paragraphs, in
  the shipped 0.3.0 — for a script that was never written. The false entries are
  removed and the script is filed in TODO.md.
- 20 new tests, driving a fake catalogue for everything that would otherwise
  break on LiteLLM's release schedule, plus a short section on the real one.

## 2026-08-23 — LiteLLMProvider

The last stubbed adapter is implemented, which closes the largest unblocked gap
in the SDK surface: one adapter, roughly 150 vendors, over the `Provider`
interface that already carried `xmagic:` and `openai:`.

- **`complete` and `stream`**, with reasoning deltas (LiteLLM normalizes every
  vendor's thinking channel onto `reasoning_content`), token usage, and vendor
  errors translated into this SDK's hierarchy. `done` is emitted at the end of
  the stream rather than on `finish_reason`, unlike the OpenAI adapter: the
  usage frame arrives *after* the finish reason, so closing early would drop the
  counts every time.
- **`capabilities()` reads LiteLLM's model metadata** instead of a hand-kept
  table (`supports_function_calling` / `supports_vision`), off the model the ref
  names.
- **Three behaviours found by testing rather than assumed**, each pinned:
  LiteLLM attaches a zero-filled `Usage` to a response that carried none (now
  treated as absent, not as three measured zeros); it validates parameters
  against the model before sending, so `temperature=0.2` on gpt-5 fails locally;
  and it classifies a dead socket on the OpenAI path as `InternalServerError`,
  so that surfaces as `ServerError` rather than `APIConnectionError`. The last
  one is documented rather than re-classified — undoing it would mean
  string-matching LiteLLM's messages.
- **22 tests**, driving real LiteLLM through respx — no vendor double — plus the
  registry and CLI paths (`xmagic chat -m litellm:openai/gpt-5`), which is what
  proves credential resolution from the vendor's own environment variable works
  end to end.

## 2026-08-22 — Test coverage for the authenticated tools path, and typed tests

Closes the two mechanical gaps left open at 0.3.0.

- **`xmagic tools --url` with a key is exercised over a real socket** (#32). The
  suite scaffolds a project, imports the server `mcp init` generates — middleware
  included — and serves it with uvicorn on an ephemeral loopback port, then drives
  it through `list_tools`/`call_tool` and through the CLI. Wrong key and no key
  both assert the error reads as an auth problem rather than an SSE content-type
  complaint. A separate unit test pins that `_target` hands the transport an
  `httpx2` client: verified by reintroducing the #28 defect, and it is the *only*
  check that catches it — the seven socket tests stay green with an `httpx`
  client, because that path never opens a standalone SSE stream.
- **`mypy --strict` covers `tests/`** (#33), `files = ["src", "tests"]`, 58 errors
  fixed. The four substantive ones: `StreamEvent(type=...)` built with a `str`
  outside its `Literal` — fixed by naming the `Literal` `StreamEventType` in
  `client/models.py` and annotating the test helper against it, so the list is
  stated once; `ChatType | None` dereferenced with `.value` in the sync and async
  contract tests, now `is ChatType.STANDARD` (the wire spelling was already
  pinned by the request assertion next to it); `ModuleSpec | None` passed to
  `module_from_spec`; and `.text` read off the five-member MCP content union
  without an `isinstance` narrow.
- **`tests/_helpers.py`** — the scaffold-import dance existed in two places and
  the new file would have made three, so it is one typed helper now.

Verification: 214 passed, ruff clean, `mypy --strict` clean over 67 files, on
both ends of the matrix (3.11 and 3.14).

## 2026-08-13 — Agent deployment review hardening

- **Deployment no longer changes workspace state while validating an agent.**
  `xmagic agents deploy` now requires a known current workspace, fetches the
  agent directly, and compares its `organization_id` with the current workspace
  instead of switching through every accessible workspace.
- **Optional phone association is safer and scriptable.** `--phone <id>` and
  `--no-phone` make the deployment path deterministic for CI and other
  non-interactive callers. Phone discovery skips only known unavailable-service
  errors and prints a warning; prompt EOF or invalid input skips the optional
  association rather than aborting deployment.
- **Client response handling is consistent.** Response-shape and editor failures
  now use the `XMagicError` hierarchy, `unwrap_data` is shared by client
  resources, and temporary config responses require the verified string `id`
  field.
- **Composer invocation uses a plain chat runner.** The `--composer/-C` path
  calls the same concrete chat implementation as the CLI without passing
  Typer option objects through the call boundary.
- `PhonesAPI` / `AsyncPhonesAPI` are included in the async signature-parity test. 

## 2026-08-13 — Workspace switching and agent config/deploy CLI

- **`xmagic workspaces`** — lists all accessible workspaces with current-workspace
  marker, switches by exact name (`xmagic workspaces "Name"`) or by id
  (`xmagic workspaces --id <id>`). Backed by `WorkspacesAPI`/`AsyncWorkspacesAPI`
  wrapping `GET /users/workspaces` and `POST /users/workspaces/switch`.
- **`xmagic agents`** — default invocation lists agents in the current workspace
  context (`GET /agents`). Two subcommands:
  - **`xmagic agents config [--agent <id>]`** — fetches the agent's temporary
    config (`GET /agents/{id}/configs/temporary` then `…/{cfg_id}/config`),
    serialises it to YAML, opens `$VISUAL`/`$EDITOR`/`nano` for editing, and
    pushes the diff back with `PATCH /agents/{id}/configs/temporary`.
    No-op if the file is saved without changes. `--composer/-C "<prompt>"` is
    an alias that delegates to `xmagic chat --chat-type configuration` instead
    of opening an editor.
  - **`xmagic agents deploy [--agent <id>] [--version "…"]`** — saves the
    current temporary config as a named version (`POST /agents/{id}/configs`),
    optionally attaches a phone number (with optional subagent scope) via
    interactive selection, then deploys (`POST /agents/{id}/configs/{cfg}/deploy`).
    Default version name mirrors the frontend's dayjs format
    (`"August 6, 2:30:45 PM"`). Phone step is silently skipped if `/phones`
    returns an error (voice not enabled on the account).
- **`config_codec.py`** — `json_to_yaml` / `yaml_to_json` / `validate_config_json`
  helpers (backed by `PyYAML>=6.0`, added to `pyproject.toml`). Normalises the
  wire-shape quirk where the backend may return `jobs` instead of `subagents`.
  Required top-level keys (`config_values`, `subagents`, `agent_level_tools`,
  `agent_level_quick_actions`) are validated before any PATCH.
- **New client modules**: `client/agents.py` (`AgentsAPI`/`AsyncAgentsAPI` —
  list, get/export temporary config, update, save, deploy, list subagents),
  `client/phones.py` (`PhonesAPI`/`AsyncPhonesAPI` — list, associate),
  `client/workspaces.py` (`WorkspacesAPI`/`AsyncWorkspacesAPI` — list, switch).
  All three are wired into both `XMagicClient` and `AsyncXMagicClient` in
  `client/__init__.py`.
- **New Pydantic models** in `client/models.py`: `Workspace`, `WorkspaceState`,
  `AgentSummary`, `SavedConfig`, `PhoneSummary`, `SubagentSummary`.
- **README quickstart** renumbered and expanded: workspace listing/switching and
  agent config/deploy steps (formerly steps 3 and 4) are now steps 3–6, with
  the original "Talk to your agent" step bumped to 6.
- **Tests**: `test_cli_agent.py` (12 tests covering agent list, config no-op,
  config edit-and-patch, default agent from config, deploy with/without phones,
  subagent selection, phone skip on 501), `test_cli_workspace.py` (4 tests),
  `test_config_codec.py` (round-trip + missing-key validation). `AgentsAPI` /
  `AsyncAgentsAPI` and `WorkspacesAPI` / `AsyncWorkspacesAPI` added to the
  async-parity parametrize in `test_async_client.py`.

## 2026-08-12 — Worklist SDK and CLI

- Added sync/async Worklist task and recurring-schedule resources covering list,
  get, create, update, delete, trigger, rerun, stop, and schedule pause/resume
  operations. List requests expose explicit single-page `skip`/`limit` controls.
- Added `xmagic worklists` commands for task lifecycle management and YAML-based
  create/edit flows, plus `schedules get|edit|pause|resume|delete`. Task lookup
  fetches the latest related chat message with downloadable output URLs when a
  run is available.
- Added Pydantic models, YAML validation/diff codecs, shared editor handling,
  API/CLI tests, async parity coverage, and documentation. Direct local-file
  upload for `input_s3_file_paths` remains deferred; current inputs must be
  pre-existing S3 paths.
- Worklist review now has two API outcomes: mark a `needs_review` task
  `completed` without another agent action, or send guidance in the existing
  run chat. The CLI shows tasks one at a time: blank completes, `/skip` leaves
  the task in `needs_review`, and any other input sends guidance.


## 2026-08-07 — Client hygiene: typing, timeouts, and the error contract

The five audit findings that were listed as "ready now, nothing blocks them" and
had sat unclaimed for two days. Cheap individually; together they are most of
what a consumer notices when something goes wrong.

- **`py.typed`.** Every module here is annotated and none of it reached
  consumers — PEP 561 treats an installed package without the marker as untyped,
  so `xmagic` resolved to `Any` in every downstream mypy and pyright run.
  Nothing local notices, since we test the source. It needed no
  `pyproject.toml` change, contrary to how it was filed: hatchling picks the
  marker up from the package directory. Verified by building both artifacts and
  looking inside, not by reading the docs.
- **Streams no longer inherit the 60s request timeout.** On a stream the read
  timeout bounds the gap *between events*, not the whole exchange, so an agent
  that thought for longer than `timeout` raised `ReadTimeout` mid-answer.
  Separate `stream_timeout`, default 300s.
- **Error hierarchy filled in**: 403, any 5xx, and wrapped transport failures, so
  `except XMagicError` now actually contains the SDK — previously a DNS failure
  or timeout meant also catching httpx. `XMagicAPIError` carries the response,
  headers, body, and a best-effort request id.
- **Jittered backoff.** The old `min(2**attempt, 30)` was deterministic, so
  clients that failed together retried in lockstep and rebuilt the spike that
  caused the failure. `Retry-After` is left verbatim — the server named a time.
- **Root exports** for `ConfigurationError` and `ChatType`. The first is what
  `XMagicClient()` raises on a missing API key, the likeliest first-run failure
  of all, and catching it meant importing from a path that looks private.

**A defect found by doing the work, not by the audit.** A 401 on `chats.stream`
raised `SSEError("Expected response header Content-Type to contain
'text/event-stream', got 'application/json'")` — the symptom, from httpx_sse's
exception tree, for what was really an auth failure. `connect_sse` validates the
content type and nothing validated the status. Wrapping transport errors made it
briefly worse, since `SSEError` subclasses `httpx.TransportError`: the auth
failure started reporting as "Could not reach <base_url>". Both transports now
check the status before decoding frames and raise what the equivalent unary call
would. Caught by probing a mocked 401 rather than by the test suite, which had no
case for a stream that fails before it starts.

Two things this surfaced and did **not** fix, now in TODO.md: streaming calls are
never retried at all (`sse()` has no retry loop, so a 429 on `stream` fails
immediately while the same status on `query` gets the full schedule), and a
typechecker in CI is now the most valuable item on that list rather than the
least — we are publishing annotations that nothing verifies.

Tests: 105 → 142. Also reconciled TODO.md, which was underselling itself: token
usage and all three addressed release-hygiene items were still listed as pending.

**Note for anyone whose local suite is red on `main`:** a stale `uv.lock` pinning
`mcp` 1.28.1 against the `>=2.0` requirement fails six tests in
`test_tool_invocation.py` while CI stays green. `uv lock --upgrade` clears it.
Third time this trap has cost someone time; it is documented in PLAN.md's notes.

## 2026-08-06/07 — MCP repair, OpenAI provider, release hygiene

A long session. The through-line is that several things believed to be working
were not, and were only found by running them rather than reading them.

**Live defect: `xmagic mcp init` generated projects that could not start.** The
template imported `mcp.server.fastmcp.FastMCP`; mcp 2.0 moved that class, and both
the template and this package declared an unbounded `mcp>=1.0`, so a fresh install
resolved to 2.x and every scaffolded server died at import. **This is still true of
the published 0.1.0** — the fix is on main, unreleased. The scaffold test could not
have caught it: it used `py_compile`, which parses without resolving imports.
Ported to `MCPServer`, bounded to `>=2.0,<3`, and the test now imports the rendered
module for real and drives it over MCP's in-memory transport (#11).

**Live defect: streamed errors were silently discarded.** `XMagicProvider.stream`
branched on done/response/reasoning with no `else`, so an `error` frame vanished —
a failed generation was indistinguishable from a short successful one, and
`xmagic chat` exited 0. Now raises (#20). There was no provider-level test file at
all, which is exactly how it went unnoticed.

**Also shipped:** local tool invocation, `xmagic tools list/call --url`, which
closes the deploy → tunnel → register → hope-the-agent-calls-it dev loop and gives
`mcp init` its first real integration test (#14). A weekly drift check that tests
the *published* artifact from PyPI, since CI only ever exercises the working tree
(#13). `OpenAIProvider`, the first non-xMagic model (#9). Four documented Drive
routes (#15). Token usage surfaced (#20). Release gating and a TestPyPI rehearsal
(#19), and one source of version truth (#18).

**PyPI audit** — see the entry below for the full account.

**Platform questions.** Unpacking the 0.0.3 wheel turned up a `/v1/mcp-servers`
deployment API and a **non-MCP REST tool contract**, both bearing on questions #5
marks as blocking. #21 then confirmed the `agents` hierarchy is the old `personas`
tree renamed — response fields still say `persona_id`. Q5 is resolved; Q13 and Q15
narrowed; Q16 added for the auth-dependent `subagents`→`jobs` key transform.

**Corrected along the way:** xMagic documents no model selection anywhere, so
multi-provider was deprioritised to LiteLLM plus one native adapter. Undocumented
behaviour is treated as unsupported rather than built against — a rule this session
broke once and then adopted deliberately.

## 2026-08-05 — PyPI audit: name mismatch, ownership, and a legacy shim

Audited this project's PyPI presence. Findings are written up in
[PYPI_HISTORY.md](PYPI_HISTORY.md); the short version:

- **`xmagic-sdk` carries two unrelated packages.** Releases 0.0.1–0.0.3
  (November 2025, setuptools) installed a top-level `xmagic_sdk` module with a
  different public API; 0.1.0 installs `xmagic`. Same distribution name, so
  `pip install -U` deletes the old package and `import xmagic_sdk` breaks. Gone
  with it: `run_mcp_server`, `fetch_info_from_kb_v1`/`_v3`, and the hosted
  deployment commands (`xmagic mcp run`/`list`/`logs`/`start`/`stop`/`delete`/
  `validate`, ~1,100 lines in `mcp/deploy_mcp.py`). `configure` and `chat`
  survive by name with different flags, which makes the break quieter, not
  smaller. ~275 non-mirror downloads in the six months before 0.1.0, essentially
  all 0.0.3.
- **Added a raising `xmagic_sdk` shim** (`src/xmagic_sdk/__init__.py`) so that
  import fails with the replacement name, the version boundary, the specific
  dead APIs, and `pip install 'xmagic-sdk==0.0.3'` as the escape hatch. A
  re-export shim was impossible — nothing in the 0.0.x API has a counterpart
  today, so the choice was a pointed error or silence. Pinned by
  `tests/test_legacy_shim.py`, removable at 1.0. Verified by installing a built
  wheel into a clean venv.
- **`xmagic` on PyPI is owned by someone else**, and always was: account
  `XOne_Team` (Amr Elmenyawy), which registered it alongside `XMagics` and
  `XOne-Magic` in **August 2022** — three years before xMagic. Their published
  code is an SMS helper. So the install/import mismatch is permanent, not an
  oversight, and renaming the distribution would need a PEP 541 transfer. The
  ownership is not visible via the JSON API or the project page (JS challenge);
  PyPI's XML-RPC `package_roles` still answers it, and the recipe is in the
  write-up.
- **`xmagic-sdk` has a single role holder**, `internal_apis`, which owns no other
  packages. Trusted publishing means routine releases don't depend on it, but
  yank/delete/maintainer rights do.
- **0.0.3 was a burned version number** — 44 minutes after 0.0.2, for a single
  `logger.warning` → `logger.debug` line. 0.0.1 was a 1,225-byte name
  reservation whose only module read `version = "0.0.1"`. Filed the release
  guards that would prevent a repeat under Phase 6 in [TODO.md](TODO.md); the
  sharpest is that `release.yml` runs no tests before publishing.

Suite 50 → 53 passing.

## 2026-08-05 — Phase 1 complete: async client, chat polish, retry coverage

- **`AsyncXMagicClient` implemented**, closing the last Phase 1 gap and the only
  `NotImplementedError` in the package that wasn't honestly deferred to a later
  phase — it was exported from the package root and raised on construction.
  Sync and async transports now sit side by side in `client/http.py` and share
  auth, retry, and SSE decoding; each resource module holds both classes over
  shared path/payload helpers, so the two cannot drift on the wire. The async
  tests replay the *same* recorded fixtures as the sync contract tests, plus a
  structural parity test that fails if either side gains a method or renames an
  argument.
- **Found and fixed a real bug while writing the retry tests**: `Retry-After` is
  allowed by RFC 9110 to carry an HTTP-date, and `float(retry_after)` raised
  `ValueError` mid-retry rather than retrying. Unparseable or non-positive values
  now fall back to exponential backoff. The README had advertised this retry
  behavior since 0.1.0 with no test covering it.
- **`xmagic chat`**: `-f/--file` (repeatable) uploads and references files on the
  query, `--chat-type` selects the UI context, and reasoning renders dimmed above
  the answer. `CompletionChunk` gained a `kind` field to carry that distinction
  through the provider interface without forcing other adapters to care.
  *Session reuse across interactive turns was already working* — the provider is
  constructed once and `_ensure_chat` caches the chat id — so that item needed a
  test, not an implementation.
- Suite went 18 → 50 passing (3 live tests still deselected): 9 retry, 13 async,
  10 CLI.
- Added `examples/05_skills.py`; `examples/` is now 5 scripts, 2 of which need no
  API key. Only the multi-provider example is left, still blocked on Phase 3.
- Dev dependency: `pytest-asyncio` (bounded `>=1.0,<2`) with `asyncio_mode =
  "auto"`.

## 2026-08-03 — 0.1.0 released to PyPI

- **`xmagic-sdk` 0.1.0 is on PyPI**, published from tag `v0.1.0` via the
  trusted-publishing workflow. The one-time setup PLAN.md §7 flagged as blocking
  (PyPI trusted publisher + a GitHub `pypi` environment) is done, so the release
  path is proven end to end rather than only written. The README's PyPI badges
  now resolve against a real release.
- Added **CHANGELOG.md** covering 0.1.0. Note that PyPI also carries 0.0.1–0.0.3
  from November 2025; those predate this repository's history, so 0.1.0 is the
  first release cut from this codebase and the changelog starts there.
- `CITATION.cff` gained `date-released: 2026-08-03`, which it had been carrying a
  TODO comment for since Phase 1 of PLAN.md.

## 2026-07-31 — Live API validation (#2 closed)

- **Request/response shapes are confirmed against a live agent** and locked
  down, closing [#2](https://github.com/stochasticai/xmagic-sdk/issues/2) —
  the item TODO.md had listed as blocking the rest of Phase 1. Verified chat,
  stream, upload, and Drive endpoints; replaced defensive `.get` chains with the
  confirmed shapes; fixed `StreamEvent`'s `Literal` and `Message.output_assets`.
- Added `tests/test_client_contracts.py` (324 lines) with respx-mocked tests over
  9 recorded fixtures, including SSE frames, plus opt-in live tests that resolve
  an API key from the environment, `.env`, or `xmagic configure`'s config.toml.
  Suite is now 18 passing with the 3 live tests deselected by default.
- Landed via PR #6 (`e0e39c2`), merged to main in `f932e6f`.
- **Phase 1 is unblocked.** `AsyncXMagicClient` is next: it mirrors a now-verified
  sync client, and it is the only `NotImplementedError` left in the package that
  belongs to Phase 1 rather than a later phase.

## 2026-07-29 — Docs accuracy pass

- **README no longer advertises unimplemented features as working.** It pitched
  multi-provider chat, BYO models, the async client, and `xmagic serve` as
  capabilities; all four raise `NotImplementedError`. The Quickstart's second
  command (`xmagic chat -m anthropic:...`) printed "Phase 3 (see DESIGN.md)"
  rather than talking to a model. Split into working-today vs planned, each
  planned item tagged with its phase.
- Added `ruff format --check .` to the documented checks in README and
  CONTRIBUTING — CI had started gating on it, so contributors would pass locally
  and get a red PR. CONTRIBUTING also still claimed formatting was "not yet
  enforced repo-wide".
- Reconciled `TODO.md` Phase 6 (CI, badges, and git init were done but listed as
  pending) and refreshed this log.

## 2026-07-28 — CI repair, Python 3.14, open-source readiness

**CI had been failing on every run since the workflows landed**, while
`ruff check` passed locally. Cause: `ruff>=0.5` unbounded with no explicit
`select`. CI resolved ruff 0.16.0, whose default rule set is wider than 0.15's,
so it enforced 15 rules the local 0.15.21 never checked.

- Declared `[tool.ruff.lint] select` explicitly and bounded the dev dependency
  to `ruff>=0.16,<0.17`, so a ruff upgrade can change fix behavior but never
  silently change which rules are enforced. `B008` ignored under `cli/` —
  Typer's API requires callables as parameter defaults.
- Cleared what the wider set legitimately found: `B904` (10 CLI handlers now
  `raise ... from None`), `BLE001` (narrowed a blind `except Exception` in
  `_parse_error` to `(ValueError, AttributeError)`), `PYI034` (`__enter__`
  returns `Self`), `UP042` (`ChatType` → `StrEnum`; wire format unchanged since
  the payload reads `.value`), plus `RUF022`/`UP037` autofixes.
- **Python 3.14 added to the CI matrix** and `requires-python` bounded to
  `">=3.11,<3.15"`. The previous open-ended `">=3.11"` asked resolvers to
  satisfy *all* future Pythons; every litellm release caps out, so nothing
  qualified and resolution degraded to an old pin. litellm ships cp314 wheels
  as of 1.93.0.
- Root cause of the local/CI drift was a stale gitignored `uv.lock` pinning
  litellm 1.92.0 (declares `<3.14`, no macOS wheel) and holding ruff at 0.15.
  `uv lock --upgrade` clears it — worth knowing "no committed lock" in practice
  means an invisible per-developer lock that ages silently.
- Open-source readiness (PLAN.md Phases 1–2): LICENSE, CoC, CONTRIBUTING,
  ISSUES, CITATION.cff, issue/PR templates, PEP 639 metadata, sdist include
  list, CI matrix, and a PyPI trusted-publishing release workflow.
- Filed [#2](https://github.com/stochasticai/xmagic-sdk/issues/2) for Phase 1
  live API validation.

## 2026-07-20

- Added `PROGRESS.md` (this file) and `TODO.md` for ongoing tracking.

## 2026-07-12 — Review, fixes, and end-to-end verification

Full code review of the scaffold; **5 bugs found and fixed**:

1. `cli/chat.py` — `-m <ref>` without a colon produced an empty model name
   (`ref.partition(":")[2]`); now resolved via `ModelRef.parse()`.
2. `mcp/templates/Dockerfile.tmpl` — `uv pip install .` ran before `COPY src/`,
   so image builds could never succeed; switched to deps-only install
   (`uv pip install -r pyproject.toml`).
3. `mcp/templates/Dockerfile.tmpl` — healthcheck shell-quoting bug made
   containers permanently unhealthy; replaced HTTP probe with a TCP socket check.
4. `mcp/templates/server.py.tmpl` — `TOOL_API_KEY` was read but never enforced
   (contradicted DESIGN.md's "auth-on-by-default"); added `ApiKeyMiddleware`
   accepting `x-api-key` or `Authorization: Bearer`, 401 on mismatch, and a loud
   warning when no key is set. Generated project now lists `starlette`/`uvicorn`
   explicitly.
5. `client/files.py`, `client/drive.py` — uploads passed open file handles
   through the retry loop (retries would send empty bodies); now read bytes
   up front.

Verification:

- pytest **10/10** (4 new tests: rendered server compiles + contains auth
  middleware, Dockerfile regression checks, CLI error paths, ModelRef regression)
- ruff clean
- Live e2e: `xmagic mcp init my-tool` → installed deps → booted generated
  server → probed `/mcp`: no key **401**, wrong key **401**, `x-api-key` **200**
  (full MCP `initialize` handshake over SSE), `Bearer` **200**
- Skills flow: `skills new` → `validate` → `pack` produced an upload-ready zip

Also this session (earlier):

- **Changed CLI provider path default chat type** from `playground` to
  `standard` (`XMagicProvider._ensure_chat`); SDK and CLI now consistently
  default to `standard`.

## 2026-07-09 — Design plan + scaffold (Phase 0)

- Researched xMagic docs: API base `https://api.xmagic.ai/xmagic-backend/v1`,
  `x-api-key` auth, chat/query/SSE/async endpoints, Drive API, custom tools
  (public HTTPS MCP URL + optional key, dashboard-registered), skills
  (`SKILL.md` zip), rate limits.
- Wrote **DESIGN.md**: goals (MCP scaffolding, API access, multi-provider,
  BYO models, local web app), architecture, package layout, roadmap
  (Phases 0–6), open questions.
- Decisions (with user): local web app = **proxy of hosted app** (+ fallback
  UI), providers = **hybrid** (own interface + optional LiteLLM), stack =
  **uv + Typer + httpx**, deliverable = design + scaffold.
- Scaffolded the repo:
  - Working sync client: chats (create/query/stream/async), files, Drive;
    httpx transport with retries/backoff and SSE; typed error hierarchy;
    config precedence (env > `~/.config/xmagic/config.toml` > defaults)
  - Provider layer: `Provider` ABC, registry with entry-point plugins,
    functional `XMagicProvider`; OpenAI/Anthropic/Google/LiteLLM as
    optional-extra stubs (Phase 3)
  - MCP toolkit: `xmagic mcp init` generating Dockerfile, compose, FastMCP
    streamable-HTTP server, `.env.example`, registration README
  - Skills tooling: `new` / `validate` / `pack` (fully working)
  - CLI: `configure`, `chat`, `mcp`, `skills`, `tools`, `drive`, `serve`,
    `version`
  - 6 smoke tests, ruff clean, `requires-python >= 3.11`
