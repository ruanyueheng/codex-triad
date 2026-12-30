# Codex Triad

[![CI](https://github.com/ruanyueheng/codex-triad/actions/workflows/ci.yml/badge.svg)](https://github.com/ruanyueheng/codex-triad/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)](pyproject.toml)
[![MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

[中文](README.zh-CN.md) · [Install](#install) · [Usage](#usage) · [Guide](docs/GETTING_STARTED.md)

**Review selected Git changes with Codex. Turn only the findings you choose into a fix task.**

Select files, watch a read-only review and check who took part. Did the workers actually overlap? When did the advisor start? With complete client records, Triad can replay the timeline and copy a timing table for your pull request.

![An offline replay shows two workers overlapping for 2.746 seconds, followed by an advisor review](docs/replay.gif)

*4× replay of a [historical CLI check](docs/CLI_NATIVE_VERIFICATION.md). The bars cover child activity only. The gap before review does not establish idle time or a speedup.*

## Try it offline

From a checkout, run either command with Python 3.11+. No login, project configuration or model calls are needed.

```bash
python scripts/triad.py report --example --markdown
python scripts/triad_gui.pyw
```

The desktop UI is in Chinese and needs Tk. Press **Ctrl+3** and choose **开始回放** to play the sample. Drag the playhead or use the arrow keys to step through events. The CLI example works without Tk.

Already have feedback? Select a project and press **Ctrl+R** in the empty workbench. Choose a file, paste one finding, add an acceptance check and save. **Ctrl+Shift+D** opens the new draft. This works offline and leaves project files untouched.

## From a Git change to a fix draft

1. **Choose the scope.** Press `Ctrl+G` to select staged, working tree or all changes. Opening a subdirectory limits the picker to that part of the repository.
2. **Review the request.** Press `Ctrl+R` to inspect the paths, roles and full prompt. **开始只读审查** starts a temporary, read-only review with a compatible Codex CLI. It may consume quota and send relevant code to your model provider.
3. **Check the evidence.** The root turn and collaboration have separate outcomes. **查看复盘** opens this run directly. A shareable timeline requires matching role, model and timing records.
4. **Decide what to fix.** Check individual findings and choose **保存修复草稿**. A separate local draft includes the selected paths, findings, reproduction steps and acceptance checks. The review stays intact. Starting a fix is a separate action.

![One of three illustrative findings is selected for a separate fix draft](docs/review.png)

*The screenshot pairs illustrative findings with a historical role trace. Closing the review clears the displayed text. A private JSON export includes model and thread IDs. Use **复制 Markdown** for sharing. [Review requirements and data handling](docs/GETTING_STARTED.md#monitored-review)*

## Install

**Windows x64.** Check [release assets](https://github.com/ruanyueheng/codex-triad/releases) or sign in to GitHub and open a successful [main CI run](https://github.com/ruanyueheng/codex-triad/actions/workflows/ci.yml?query=branch%3Amain). Under Artifacts, download `codex-triad-windows-x64-exe` or `codex-triad-windows-x64` within 14 days. Unzip the download. Run the standalone EXE, or extract the entire inner portable ZIP and open `Codex Triad.exe`. Both bundle Python and Tk. You can also [build locally](docs/GETTING_STARTED.md#graphical-task-workbench). Launching a task requires an authenticated Codex CLI.

**Codex skill.** Run this in the project where you want to use the skill.

```bash
npx skills add ruanyueheng/codex-triad --agent codex
```

This uses the [skills CLI](https://github.com/vercel-labs/skills) to install into `.agents/skills/codex-triad/`. Requires Node.js 22.20+; the bundled configuration helper uses Python 3.11+ and your Codex CLI.

## Usage

To open the workbench from the installed skill, run the following command.

```bash
python .agents/skills/codex-triad/scripts/triad.py gui --project .
```

![The task workbench offers a read-only project tour, Git review and an offline replay](docs/workbench.jpg)

| I want to… | Start here |
|---|---|
| Understand a repository | Choose a project and click **读懂项目** in the empty editor. It prepares a read-only request for entry points, a traced code path and test commands. Review it with `Ctrl+P`. |
| Review part of a change | Press `Ctrl+G`. Choose staged, working tree/untracked or all changes. Search current or previous paths. Triad rechecks paths and status before use and never uploads the diff itself. |
| Prepare a handoff | Pick Auto, Quick, Team or Review. Link files, fill template fields with `Tab` and save a local draft with `Ctrl+S`. Use `Ctrl+Shift+D` to find it again. |
| Share a verified timeline | Press `Ctrl+3` and import a [compatible evidence JSON](docs/CLI_NATIVE_VERIFICATION.md). **复制 Markdown** copies role labels and relative timings without project paths, model names or thread IDs. |
| Compare one agent with Triad | Press `Ctrl+3` and select **对比 CSV**. Import [paired trials](docs/EVALUATION.md) to compare success rates, failures, median duration and recorded usage. Incomplete totals show as unknown. |

Press `Ctrl+Shift+I` to hide the role preview. `Ctrl+Enter` opens a native terminal without monitoring and requests a read-only sandbox for Review mode. Pasting a prompt preserves the existing chat’s permissions. Use `Ctrl+R` for a monitored review.

**Project settings** shows the original values for edited roles and the concurrency limit. Revert one row at a time or review the diff before applying changes. Windows source users can double-click `scripts/triad_gui.pyw` with a Tk-enabled Python installation. See the [workbench guide and screenshot details](docs/GETTING_STARTED.md#graphical-task-workbench).

You can also configure the roles from a Codex chat in your project.

```text
$codex-triad
Set up Triad for this project. Let me choose the coordinator,
worker and advisor models from my client's model list.
```

You choose a model and reasoning effort for each responsibility. The same model can serve multiple roles.

Then give it a task:

```text
$codex-triad
Fix the CSV import bug. Have workers investigate the importer and tests,
implement the fix, run the tests, and ask the advisor to review the diff.
```

## Roles

| Responsibility | What it does | Codex roles |
|---|---|---|
| Coordinator | Plans, implements, tests and integrates | Main session |
| Workers | Explore code, research dependencies and diagnose failures | `triad_explorer`, `triad_researcher`, `triad_triage` |
| Advisor | Reviews designs, repeated failures and important changes | `triad_architect` |

Unspecified roles automatically use the latest visible stable Sol (coordinator), Luna (workers) and Astra (advisor). Re-running `init` refreshes automatic choices and preserves manual ones. All three assignments remain configurable.

## CLI

After [installing the Python package](docs/GETTING_STARTED.md#optional-python-package-installation), point the CLI at a private record and the project whose installed assignments it should check. Failed checks exit with code 2 and produce no table. Keep `--json` output private because it includes thread IDs.

```bash
codex-triad report --runtime-evidence path/to/evidence.json --project . --markdown
```

Use the installed helper directly when you want to configure or inspect roles:

```bash
python .agents/skills/codex-triad/scripts/triad.py models --project .
python .agents/skills/codex-triad/scripts/triad.py init --project . --interactive
python .agents/skills/codex-triad/scripts/triad.py doctor --project . --json
```

For suspected model or reasoning-effort drift, add `doctor --check-models` to compare configuration with the current client catalog without generation calls. Missing entries produce warnings. See [model diagnostics](docs/MODEL_ASSIGNMENT.md).

The seven commands are `gui`, `models`, `init`, `doctor`, `smoke`, `uninstall` and `report`. `models --json` exports visible models and reasoning options; `init --interactive` lets you assign each role and effort. Add `--dry-run` to preview installation or removal. See the [guide](docs/GETTING_STARTED.md) for source installation, offline use and examples.

## Tests

Unit/integration tests, Windows/Linux CI on Python 3.11–3.14, clean wheel/skill installation checks, and an observed three-model CLI workflow. Details and reproducible commands are in [validation](docs/VALIDATION.md).

[![AgentShield Security](https://merx.help/badge/A+.svg)](https://merx.help/shield) See the [scope and verification status](SECURITY.md#agentshield-badge) of this third-party scan badge.

## Documentation

[Model selection](docs/MODEL_ASSIGNMENT.md) · [Architecture](docs/ARCHITECTURE.md) · [Roadmap](docs/ROADMAP.md) · [Troubleshooting](docs/TROUBLESHOOTING.md) · [Changelog](CHANGELOG.md)

[Contribute](CONTRIBUTING.md) · [Report a bug](https://github.com/ruanyueheng/codex-triad/issues/new/choose) · [Security](SECURITY.md)

MIT · Alpha preview · Community project for Codex.
