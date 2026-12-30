# Roadmap

Status markers: `[x]` implemented, `[ ]` proposed (not promised).

## From review scope to evidence — 2026-12-30

Triad should help a maintainer answer three questions. What exactly was in scope? Which agents actually worked together? What can I safely share with a reviewer?

- [x] **First run.** Open the [offline replay](GETTING_STARTED.md#replay-the-offline-example--离线协作回放) or run `report --example --markdown` without a project or a model call. Prepare a read-only repository tour from the empty editor.
- [x] **Before a review.** Filter Git changes by current or previous path. Reveal any hidden selections before accepting them. Recheck paths and status before handoff.
- [x] **After a recorded check.** Scrub through verified role events and export only fixed role labels, relative times and scope notes. The chart and Markdown use the same verified snapshot.
- [x] **Watch one review.** `Ctrl+R` previews the request, starts a temporary read-only review on demand, shows observed child activity and opens the current record directly. Only an explicit export creates a private JSON. The terminal launcher remains separate.
- [x] **Take selected findings into a fix task.** Recheck the selected files and index before saving a separate local draft. Pasted findings work offline. No automatic fix or publication.
- [x] **Compare trials.** `Ctrl+3` → **对比 CSV** reuses [paired CSV checks](EVALUATION.md). It includes failures and elapsed-time medians, shows missing aggregates as unknown and rejects mismatched trials.

**下一步验证客户端兼容性。** 当前已通过本地 CLI 与合成响应的端到端检查，以及历史多角色记录的离线回归。还需要在独立且已获授权的账号环境中验证当前客户端的真实多角色审查。请记录未触发委派、权限受限和取消等情况。配对对比页只汇总用户提供的数据，实际收益仍待测量。

## Workbench direction — 2026-12-14

The workbench now supports task templates, explicit Git change scopes, project file references, manual drafts, role previews, offline configuration checks, independent task/evidence reporting and a preview-before-apply model editor. Runtime execution remains in the native Codex client.

1. [x] **Review a change set.** Pick paths from local Git status, separate staged from working-tree/untracked changes, bind the exact status snapshot, and revalidate it before use. Renames, deletions and mixed staged/unstaged files are shown; diffs are not automatically uploaded.
2. [x] **Separate task outcome from collaboration evidence.** The review panel now distinguishes a completed/failed/unknown root turn from verified, incomplete, unobserved or invalid role evidence. Strict `report` verification remains unchanged.
3. [x] **Control local draft retention.** Remove one saved draft or all drafts for the current project after confirmation; stale Git selections are revalidated during restore.
4. [x] **Reuse team workflows.** Turn a draft into a reusable template with named fields and acceptance checks. Keep project paths and completed task text out of exports by default.
5. [x] **Find and preview drafts.** Search saved text, collaboration modes and paths within a project. Preview references and recheck them on restore.
6. [x] **Distribute Windows previews.** Build a single executable and a folder ZIP, test both in isolation and generate a checksum for each.

## Compatibility and evaluation

1. [x] Diagnose installed model/effort drift with opt-in `doctor --check-models`; keep catalog matching distinct from generation access.
2. [x] Surface transport failures promptly and close CLI launchers gracefully; cover EOF, malformed streams, inherited pipes and bounded shutdown.
3. [ ] Expand the client compatibility fixtures to additional pinned releases and macOS, retaining actual failure records.
4. [ ] Collect repeated paired task measurements, including failed and timed-out runs, before claiming collaboration quality, speed or cost gains.

The next evidence gap is repeatable client compatibility and measured task outcomes. A new scheduler remains research until supported event contracts and concrete user needs justify its maintenance cost.

## v0.1 — Reproducible, safe foundation

- [x] Generate official-format Codex custom agents.
- [x] Non-destructive project installation, dry-run and uninstall.
- [x] Config/role doctor with machine-readable JSON.
- [x] Bounded delegated result contracts.
- [x] Smoke prompts for real subagent validation.
- [x] Windows/Linux CI and unit tests.
- [x] Native CLI model/role/thread confirmation on the tested Windows CLI 0.163.0 account; not a universal compatibility claim.

## v0.2.0a1 — Safe writes and reproducible local delivery

- [x] OS lock, atomic file replacement, transaction rollback and explicit interruption recovery.
- [x] Junction/hardlink guards, strict manifests, safe TOML semantic comparisons.
- [x] CLI integration tests, UNKNOWN diagnostics and optional evaluation/provenance fields.
- [x] Local source ZIP, wheel and clean-environment wheel verification tools.
- [x] Official hooks/SDK/API feasibility assessment, without installing a gate.

## Next — Opt-in observability and evaluation

- [x] Opt-in, privacy-aware runtime evidence collector for agent/model/thread IDs (only where supported by Codex).
- [ ] Reproducible A/B harness for tasks and real token/cost comparison.
- [x] Offline paired CSV validation for frozen task conditions, repeated trials and retained failures; real measurements remain pending.
- [ ] Version compatibility matrix with pinned client builds and accepted model IDs.
- [x] Offline App Server transport regressions and collector replay of the sanitized CLI 0.163.0 fixture.
- [x] Better config migration/rollback reports and conflict inspection.
- [x] User-selected models and reasoning efforts, including model reuse across responsibilities.
- [x] Standalone skill archive with isolated, site-packages-free lifecycle verification.
- [ ] Identify the source of the desktop global-setting change documented in [validation](VALIDATION.md).
- [ ] Additional account/client-version reports and macOS native integration.

## v0.3 — Reliable policy engine (research)

- [ ] Investigate supported event hooks or Agents API for deterministic checkpoints.
- [ ] Two-failure signature detector and review-before-commit gate (explicit user opt-in).
- [ ] Safe fallback when advisor model is unavailable; no silent privilege escalation.
- [ ] Limits on wall-time, budget and delegation to prevent runaway agent spawning.

## v1.0 — Production quality target

- [ ] End-to-end Windows/macOS/Linux integration tests against pinned Codex versions.
- [ ] Threat model, compatibility policy, contributor-driven benchmarks.
- [ ] Real performance claims backed by reproducible measurements.
