# Changelog

## Unreleased

- Open `Ctrl+R` to preview and explicitly run a monitored, temporary read-only Codex review. Watch the observed child activity, cancel the turn or open the verified replay without finding a file. The optional private JSON uses a metadata allowlist shared with the smoke collector.
- Save selected structured findings or pasted feedback as a separate local fix draft with reproduction and acceptance checks. Recheck project, paths, Git status, selected index entries and file metadata. The workbench never starts a fix on save.
- Limit Git reviews to the selected subdirectory, including both sides of local renames. Represent a move across the boundary using only the local addition or deletion.
- Compare paired CSV trials from the replay window, including failures and missing usage. Reject mismatched trial pairs. An interrupted role no longer qualifies for a passing timeline even if a later completion arrives.
- Replay the bundled CLI record or an imported evidence file offline. Seek by role events, inspect worker overlap and copy a verified Markdown table without model names, paths or thread IDs. Try `report --example --markdown` from the checkout, wheel or standalone skill.
- Start a read-only project tour from the empty editor. Use `Ctrl+G` to review Git paths and `Ctrl+3` to open the replay. Filter by current or former path and review hidden selections before applying them.
- Give the light and dark workbench clearer action hierarchy, keyboard hints and a live preview of the bundled timeline. Bundle the same reference record in the wheel and both Windows builds.
- Refresh the desktop workbench with light and dark artwork, rounded controls, clearer focus states and compact navigation. Toggle the preview with `Ctrl+Shift+I` on both pages. Quick mode distinguishes the coordinator from inactive roles.
- Keep the timeline and Close button visible at the minimum report size and show role descriptions before a project is selected. Abbreviate long project paths only when the field is idle.
- Keep task-template fills isolated per template for the current window, restore them after navigation or cancelled edits, confirm discard on close/apply, and never include fill values in saved or exported definitions.
- Preserve each Git picker scope while the dialog is open; refresh retains exact path/status matches and flags stale entries, with counts, Return-to-confirm, scrollable long paths and reliable selection/error feedback in compact dialogs.
- Scope `Ctrl+Shift+C` to the task editor so using the shortcut elsewhere in the workbench cannot copy or replace the active clipboard unexpectedly. Regression-test direct and preview copy, including stale-preview refusal.
- Add a searchable draft browser with full previews, a live save indicator, clickable template fields and per-role settings resets. Keep unsaved settings safe after the project-path typing timer expires.
- Build and test a standalone Windows x64 EXE alongside the portable ZIP, with bundled notices and SHA-256 checksums for each.
- Separate the observed root-turn outcome from collaboration evidence in the GUI, without weakening strict offline evidence verification.
- Add a local Git change picker for staged, working-tree/untracked, and combined scopes. Bind path/status snapshots, show renames and deletions, revalidate before prompt creation, and keep review read-only without uploading diffs.
- Add confirmed per-project bulk draft deletion and preserve validated Git selections in local drafts. Clarify that opening a Codex terminal is not evidence that its task completed.
- Add a graphical task workbench (`gui`, `codex-triad-gui` and a Windows double-click entry point) with project/model overview, task templates, four collaboration modes, prompt preview/copy and interactive Codex launch. Preserve drafts when choosing templates, pass selected project context, and enforce a read-only sandbox for launched review tasks.
- Add opt-in `doctor --check-models` to compare actual project model/effort settings with the client catalog, with structured warnings and isolated-home/proxy options. Default doctor stays static; catalog visibility never proves generation access.
- Propagate malformed JSON, UTF-8 and pipe-reader failures immediately through the shared App Server client; retain terminal failures so later calls do not write to a known-disconnected server or wait for another timeout.
- Close App Server stdin and wait for graceful exit before termination; on Windows, timed-out launchers are stopped with their child process tree. Keep shutdown idempotent and bound escalation waits.
- Disable hooks, apps and plugins at probe-process startup, preventing extension initialization from launching unrelated Git synchronization during catalog discovery or the bounded runtime smoke test.
- Normalize missing, unreadable and non-UTF-8 runtime evidence files to `EvidenceError` so the CLI keeps structured error handling.
- Synchronize architecture and validation docs with the six-command CLI and current offline lifecycle checks.

## 0.2.0a5 — 2026-10-24 · Automatic selection and model discovery

- Add `models` to inspect current client-visible models and supported/default reasoning efforts independently of installation, with text and JSON output. Retain interactive role/effort selection and model reuse.
- Resolve unspecified roles from the client's latest visible stable Sol/Luna/Astra models. Track automatic assignments for refresh on init, preserve explicit/interactive and legacy choices, reject absent families without writes, and keep fully explicit offline setup.
- Adapt automatic efforts to model capabilities, allow interactive correction of unsupported pinned efforts, reject stale selection state inside the installation lock, and preview selection-provenance changes.
- Preserve regression baselines and supplied acceptance tests, finish baseline investigations before edits, and check changed parsing/serialization boundaries end to end. Request advisor review before delivering a nontrivial repair even without a commit.
- Protect default, environment-selected and explicitly supplied Codex homes before installation writes; apply the same shared guard to uninstall/recovery and previews while allowing managed worktrees.
- Preserve installed model, effort and concurrency choices during non-interactive partial updates and repeated init.
- Build wheel/source/skill artifacts from the explicit public-file list in MANIFEST.in; exclude unlisted local code, notes and evaluation data regardless of Git ignore rules.
- Distinguish App Server requests from responses, reject malformed responses, and consume buffered completion events for the exact active turn. Add offline transport regressions and replay the sanitized CLI 0.163.0 fixture through the collector.
- Add opt-in `report --csv PATH --paired` validation for matched task repetitions, frozen conditions, unique run IDs and recorded failures; retain the existing report JSON shape and unknown-cost handling.
- Display the requested AgentShield badge in both READMEs with its provenance and unverified certification scope in SECURITY.md.

## 0.2.0a4 — 2026-10-23 · Public preview preparation

- Lead the bilingual README with `npx skills add`, verify npm-installed helpers and add a pinned skills CLI compatibility check in CI.
- Rebuild bilingual onboarding, repository-scoped skill instructions and current validation documentation.
- Separate the standalone skill archive from development history; verify it without site-packages alongside the clean wheel.
- Add public project metadata, issue/security routes and downloadable CI preview artifacts.
- Document the unresolved desktop setting observation and dedicated-CODEX_HOME isolation requirement without attributing an unproven cause.

## 0.2.0a3 — User-selected role models

- Add opt-in interactive role/model/effort picker using paginated App Server model/list. No generation turns are started.
- Permit model reuse, provider-style model IDs and none/minimal efforts; preserve legacy flags/defaults and protected user config.
- Remove model branding from generated advisor checkpoints and skill role responsibilities.
- Share App Server transport with runtime collection; verify custom assignments with report --runtime-evidence --project.


## 0.2.0a2 — 2026-10-23 · Native runtime evidence and skill

- Verify actual App Server role/parent/child/model/lifecycle records; do not rely on empty exec wait items or assistant self-report.
- Add opt-in `scripts/collect_runtime.py`, offline `report --runtime-evidence`, negative regression cases and a real sanitized fixture.
- Add self-contained root SKILL.md, bundled CLI launcher and skill ZIP; no global skill installation.
- Native CLI 0.163.0 smoke passed on the tested Windows account. Backend identity remains UNKNOWN. No public publication performed.


## 0.2.0a1 — 2026-10-23 · Local preview

- Fix project writes with shared path guards, process lock, byte snapshots, atomic replacement, rollback journal and explicit --recover.
- Refuse junctions, hardlinks, invalid manifests and unknown agent ownership even with --force; validate full TOML semantics around managed edits.
- Preserve UTF-8/CRLF, user whitespace and pre-existing empty files; retain partial-uninstall state.
- Add structured UNKNOWN diagnostics, effort/type checks, quota-aware smoke/evidence instructions and optional offline evaluation/provenance fields.
- Restore build compatibility with declared setuptools minimum, add CLI/fault-injection tests, broaden CI and provide offline ZIP/wheel verification tools.
- Keep all five commands/old flags. Existing schema-1 state remains readable. Intentional security tightening: --force no longer claims unknown files.
- Live three-model identity, enforced advisor gates, cost savings and remote publication remain NOT_VERIFIED/unimplemented.

## 0.1.0 — Initial pre-release

- Four native Codex custom subagent profiles: Astra advisor and three Luna specialists.
- Non-destructive project-local installer with idempotent config merge, dry-run, collision detection, state, and uninstall.
- Static doctor, smoke prompts, bilingual documentation, tests and CI.
- Documented clear limitations: checkpoint instructions are not enforced hooks; no runtime model guarantee or cost-reduction claim.
