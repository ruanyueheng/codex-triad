# Validation / 验证与兼容性

This is an alpha preview. A passing static check, a successful model call, native role metadata and a provider-side identity proof are different kinds of evidence.

## Desktop preview 0.2.0a10 — 2026-12-30 UTC

- Windows 11 x64 with Tk 8.6 ran 214 tests on each of Python 3.11.15, 3.12.14, 3.13.5 and 3.14.6. Each passed 211 and skipped three tests needing symbolic-link creation privileges. Ubuntu 24.04 under WSL with Python 3.12.3 and Tk 8.6.14 on X11 passed 212 out of 214. The Windows junction and DACL tests are Windows-only. Every test ran on at least one platform.
- A disposable Git project on Windows used the installed Codex CLI 0.180.0 and a temporary, unauthenticated `CODEX_HOME` with a loopback test provider. The Tk review sent a JSON output schema, received a synthetic finding, showed a completed root and unchecked collaboration, exported and reopened a private record and created a selected fix draft. The source file and Git selection stayed unchanged. This checks transport and handoff. It does not establish hosted model access or new multi-agent execution.
- [Review tests](../tests/test_review.py) run the historical CLI 0.163.0 trace through the shared collector, check exported metadata with the strict verifier and recover the same 2.746 s overlap. Negative cases cover approval requests, cancellation, interruption, disconnect, timeout, incorrect models, unobserved delegation, invalid output and changed targets. [Git regressions](../tests/test_git_status.py) cover subdirectory moves and a changed index object with identical status columns.
- [GUI tests](../tests/test_gui.py) select one of three findings, reopen the current record, check the untouched editor and exercise failed or mismatched paired trials. The desktop was also inspected in light and dark themes down to 920 × 620 for the workbench, 680 × 536 for reviews and 660 × 515 for comparison.
- PyInstaller 6.22.3 built both Windows packages. Self-tests and separate normal launches from non-ASCII paths with only System32 on PATH passed for the EXE and extracted ZIP. Both exited with code 0, their sidecar hashes matched and test project files remained unchanged. No native macOS run was performed.

## Desktop preview 0.2.0a9 — 2026-12-30 UTC

- Windows 11 x64 with Tk 8.6 on Python 3.11.15, 3.12.14, 3.13.3 and 3.14.6 ran 194 tests per interpreter. Each passed 191 and skipped the three tests that need symbolic-link creation privileges.
- Ubuntu 24.04 under WSL with Python 3.12.3 and temporary Tk 8.6.14 libraries on X11 passed 192 of 194, including the three symlink cases and the GUI tests. It skipped the two Windows-only junction and DACL cases. Those passed on Windows.
- The Windows workbench was inspected at 1240 × 794 and 920 × 620, including both themes. A disposable Git repository with 34 long paths exercised scrolling, refresh and stale selections. Tests also covered former-path filtering, revealing hidden selections, an offline tour, playback controls, invalid imports and the fields excluded from Markdown.
- PyInstaller 6.22.3 built both Windows layouts. Each passed its packaged self-test and a separate normal launch and exit from a Unicode directory with only System32 on PATH. Checksums matched and the disposable project contents stayed intact. The wheel and standalone skill were tested outside the checkout. The [recording](replay.gif) uses the historical fixture described in the [guide](GETTING_STARTED.md).
- These are local checks. They exclude a live Codex generation, remote CI for the new changes, native macOS testing and any publishing step.

## Desktop preview 0.2.0a7 — 2026-12-14

- Windows 11 x64, Python 3.14.6 and Tk 8.6. All 184 unit/integration tests passed. GUI regressions verify `Ctrl+Shift+C` acts only from the task editor, copies from its preview, and leaves the clipboard untouched when the preview is stale. Git picker tests cover per-scope pending choices, refresh, changed path/status, read errors, disabled empty states and cancel-without-write. Other checks cover deferred directory changes, per-role resets, draft matching, filtered or concurrent draft deletion and read-only review. A disposable Git repository with 34 long Unicode paths was exercised in a native 540 × 380 dialog: horizontal/vertical scrolling, refresh position, scoped staged/worktree selection, `Enter` confirmation, stale-entry warnings, light/dark themes and linked-file removal. Main workbench checks also ran at 1240 × 794 and 920 × 620.
- The template library was inspected in both themes at 750 × 520. Tests covered switching templates, returning from the editor, failed saves, confirmation before discarding filled fields, and keeping entered values out of saved and exported definitions.
- PyInstaller 6.22.3 built a single executable and a folder ZIP. Each passed `--self-test` from a separate directory with a disposable profile and only Windows System32 on `PATH`. The test opens the task UI, checks highlighted fields, previews a temporary draft, reverts a model edit, checks template values after switching examples and returning from the editor, prepares a read-only prompt, reads bundled license files and validates the offline example. It leaves the selected project empty.
- Both SHA-256 sidecars matched the local files. Each standalone copy also launched its own visible workbench from a Unicode path with a disposable profile and only Windows System32 on `PATH`; it exited normally without changing the synthetic project or placing extra files beside the EXE. This check did not run a paid task, publish a release or verify the new CI workflow on GitHub.

## Workbench review scope and evidence states — 2026-12-14

- Windows / Python 3.14.6: 164 unit and GUI tests passed. New coverage exercises porcelain status columns, staged/unstaged/untracked selection, spaces and Unicode paths, rename/deletion entries, stale-status rejection, exact read-only prompt scope, draft round-tripping and bulk deletion, and separate root-turn/collaboration states.
- Tk interaction tests verified selecting changes, switching to read-only mode, blocking a stale selection, clearing the Git scope and switching the bound project. The picker reads status metadata only; it does not collect patch contents.
- Python 3.13.3 built the wheel, source archive and standalone skill in an isolated staging directory. Clean wheel installation and the offline standalone skill lifecycle passed with the new Git module.
- No live Codex task or generation request was started. GitHub Actions was not run from this local change set.

## Graphical task workbench — 2026-10-26

The native Tk window was opened on Windows and its layout and mode switching inspected. Focused interaction checks cover empty tasks, preservation of an existing draft, copying the selected project and mode, read-only review launch arguments, duplicate-launch prevention and restoring the start button after session exit. The installed npm Codex launcher successfully resolved through Node without a shell. All 128 unit/integration tests passed locally; wheel and standalone skill lifecycle checks passed, including the graphical entry point and bundled GUI files. No model-generation task was started by this UI check, and native Linux/macOS graphical launch was not exercised.

## Model diagnostics and transport lifecycle — 2026-10-26

- Windows / Python 3.11.15 and 3.14: all 122 unit/integration tests passed on each interpreter. New coverage includes opt-in catalog checks, preserved user settings and edited role files, missing models/efforts, unavailable catalogs, no-write/default-static behavior, malformed JSON/UTF-8, pipe errors, persistent disconnects, and graceful/forced shutdown.
- A real launcher/child subprocess test confirms stdin EOF allows the child to finish before the launcher exits. Windows tree termination and POSIX terminate/kill escalation are separately exercised with mocks; this is not a native Linux/macOS result.
- CLI 0.164.0 in a fresh, unauthenticated child Codex home returned a model catalog. Doctor matched six configured entries in one run; another run deliberately used an absent worker model and returned four WARN entries plus matching main/advisor entries. Runtime access remained UNKNOWN, with project bytes and global configuration hashes unchanged. No Codex generation turns were started.
- Initial live probes exposed extension-startup Git processes remaining after the main App Server exited. With hooks/apps/plugins disabled at process startup, a fresh probe started only the cmd/node/codex launcher tree and all observed members exited after close. The before/after process inspection, rather than the main process exit alone, establishes this bounded result.
- The wheel and standalone skill passed isolated install/doctor/report/uninstall checks, including discovery of the new flag in both distributions. Source compilation, changed-document local links and diff whitespace checks passed. Build tools were installed only into an ignored local build environment; project runtime dependencies remain standard-library-only.
- These are local pre-push results; the Windows/Linux CI matrix must be checked against the exact GitHub commit. No new paid three-role workflow or native Linux/macOS integration was run locally. Temporary live-observation directories were retained after an automatic approval policy rejected cleanup of an earlier test directory; private diagnostics are outside the repository and release manifest.

## Review hardening — 2026-10-24

### Skill continuation and automatic model selection — 2026-10-24

- New isolated CSV repair runs kept the original requirements and 13 acceptance tests unchanged. The original skill completed the repair and passed those 13 tests plus 7 independent checks, including a 300-row case and raw embedded-CRLF preservation. Its Luna spawn failed on CLI 0.164.0, and it explicitly used a single-agent fallback.
- The revised workflow also passed 13 acceptance and 7 independent checks and obtained a real Sol `triad_explorer` response. The parent turn exceeded 480 seconds before advisor review completed. A separate single-model run also timed out. These runs do not establish complete three-role operation or a speed/cost/quality advantage; retain the timeouts rather than treating them as passes.
- Model selection now compares stable family IDs numerically, refreshes automatic assignments on init, preserves manual and legacy choices, and refuses absent families or incompatible pinned efforts without writes. Automatic efforts adapt to supported defaults; the picker can repair pinned-effort conflicts. The Windows Python 3.13 suite passed 108 tests, including selection/installation races, visible automatic-to-pinned manifest previews, legacy/programmatic compatibility, independent catalog listing and structured runtime-evidence file errors. Fully explicit setup remains offline.
- A fresh CLI catalog query returned latest candidates `gpt-6.1-sol` and `gpt-6-astra`, with no visible Luna. Automatic preview failed without creating project files. An explicitly selected Sol worker installed successfully while main/advisor remained automatic. This check started no generation turns. Model visibility remains separate from provider-side identity and successful subagent execution.
- Each completed isolated runtime check and the live catalog check reported unchanged global configuration hashes. Provider authentication was supplied only in child-process environment variables; credentials and raw runtime records remain outside this repository and its archives.
- `models` succeeded with the normal current Codex home as well as the isolated home; text/JSON listing created no project files. Scripted interactive inputs used the live catalog and real preview/install paths, selecting Sol/high for main, Sol/medium for workers and Astra/high for advisor, with both automatic-provenance lists cleared as intended. These checks started no generation turns and preserved the global configuration hash.
- Two real Astra review requests examined the model-selection change. The first identified a stale-selection race and an invisible manifest-only preview change; both received focused regression tests and fixes. The second reported no demonstrated blocker and raised documented compatibility limits. The final preview-context adjustment and catalog command were subsequently validated by tests and live catalog/selection checks.

- Windows / Python 3.13.5: 93 unit/integration tests passed, including the new home-target, partial-update, packaging, transport, collector and paired-CSV regressions. Source compilation and the diff whitespace check (allowing the existing CRLF files) passed.
- The clean wheel and standalone skill lifecycles passed. An extracted source ZIP also passed all 93 tests without a Git checkout.
- In an isolated copy, synthetic private files were added under `evaluation/`, `docs/` and `src/codex_triad/`. Actual wheel, source ZIP, skill ZIP and setuptools source-distribution builds excluded both their names and marker contents.
- `tests/test_collector.py` replays the existing sanitized Windows CLI 0.163.0 evidence through collection, including completion buffered before the request reply and an unrelated earlier turn. `tests/test_appserver.py` uses synthetic stdio messages to cover request/response ID overlap, errors, malformed messages, disconnect and timeout. These are offline contract checks, not a new live-client compatibility claim.
- `report --paired` was tested with synthetic matched/mismatched records, repeated tasks, failed runs and unknown costs. No real A/B study or savings result was produced.

The existing Windows/Linux CI matrix will run these regressions on the submitted commit. This local check did not run macOS or a new paid Codex workflow. The historical observations below retain their original date and scope.

## Observed results — 2026-10-23

| Check | Observed scope | Meaning |
|---|---|---|
| Unit/integration suite | 77 tests on Windows; CI matrix covers Windows/Linux × Python 3.11–3.14 | Installer, recovery, conflicts, selection and offline evidence behavior |
| Package checks | Clean wheel install and standalone skill archive lifecycle | Delivered artifacts work outside the checkout |
| npm skills installation | skills CLI 1.7.4, Node 24.18.0; project installation in default and copy modes | Installed helper passed the offline command lifecycle, including model listing; CI checks npm installation and bundled imports |
| 0.2.0a4 standalone live walkthrough | Extracted 19-file skill; real interactive preview/install/doctor, two concurrent Luna roles, Astra review, uninstall | Passed with a dedicated child CODEX_HOME; global config hashes identical, temporary auth reference removed |
| CLI role runtime | Windows Codex CLI 0.163.0; configured Sol coordinator, Luna workers, Astra advisor | App Server roles, parent/child IDs, startup models, completion and ordering |
| Model reuse | One model assigned to all three responsibilities, real native runtime pass | Responsibilities are not fixed to model families |
| Independent repair exercise | CSV tool; 13 original tests improved from 3 to 13 passing; 7 added tests and 7 parent checks passed | A concrete task completed; not a general quality benchmark |
| macOS native integration | Not tested | Do not infer it from Linux CI |
| Backend identity, speed/cost advantage | Not independently verified/measured | No identity certification or savings claim |

The source of the native evidence is described in [CLI verification](CLI_NATIVE_VERIFICATION.md); the sanitized fixture is [checked in](../evaluation/cli-runtime-20261023.json). The verifier checks internal consistency, not cryptographic provenance. CI status for each actual commit is visible in [GitHub Actions](https://github.com/ruanyueheng/codex-triad/actions/workflows/ci.yml).

Runtime observations apply to the tested account, date and client. Model catalogs and authorization can differ. Native role configuration also depends on project trust. No claim is made that every listed model is callable.

## Configuration-isolation observation

During a separate desktop collaboration repair exercise, the user's global reasoning setting changed from `ultra` to `high`. The user confirmed no manual switch. Explicit command review found no global config write, but the change's source was not established. The prior bytes were restored and verified by the original SHA-256.

That desktop exercise therefore **did not pass configuration-isolation acceptance**. It is reported separately from native CLI validation. A disposable project directory alone does not isolate client preference persistence. Use a child CLI/App Server with its own `CODEX_HOME` for tests requiring isolation; do not use desktop model/effort overrides to assert that guarantee. Keep before/after hashes local rather than publishing configuration contents.

## Reproduce the offline checks

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
python -m compileall -q src tests tools scripts
python tools/build_release.py
python tools/check_wheel.py
python scripts/triad.py report --runtime-evidence evaluation/cli-runtime-20261023.json --json
```

A normal pip install may access the network for build tools. The remaining commands perform offline checks, apart from a local CLI version probe. Follow [getting started](GETTING_STARTED.md) for a no-install file lifecycle.

Live checks are optional, quota-consuming and require normal client authentication. Instructions and exact evidence requirements are in [native verification](CLI_NATIVE_VERIFICATION.md). Do not upload raw client stderr, auth data, project configuration or recovery journals.

## Historical reports

`docs/work/` and root `WORK_*` files retain earlier development snapshots. Their old test counts and NOT_VERIFIED statements are historical, not the current status table. They are not required by the standalone skill. No single-model A/B comparison or production workload study has been completed.
