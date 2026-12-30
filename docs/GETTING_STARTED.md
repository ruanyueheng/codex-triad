# Getting started / 上手指南

Use the graphical workbench to prepare tasks and configure roles, or use the CLI for setup and diagnostics. The skill gives Codex instructions for working with those roles. Installation itself does not launch agents.

图形工作台支持任务编辑和角色配置。也可以用 CLI 配置和诊断项目，用 skill 指导 Codex 分工。安装本身不会启动 Agent。

## Replay the offline example / 离线协作回放

Run from the checkout or the extracted skill folder. The first command also works as `codex-triad report --example --markdown` after wheel installation. Both examples work offline without configuring a target project.

```bash
python scripts/triad.py report --example --markdown
python scripts/triad_gui.pyw
```

按 `Ctrl+3` 打开协作复盘。点击“开始回放”，或直接点击工作台左下方的“回放协作示例”。拖动时间线可定位，聚焦图表后按空格可暂停或继续，左右方向键逐个跳转到角色开始或结束的时刻，`Home` 和 `End` 分别跳到开头和结尾。小窗口收起示例卡片时，协作复盘入口和快捷键仍可用。

Press `Ctrl+3` and choose **开始回放**. Drag the playhead, or focus the timeline and use Space, Left, Right, Home and End. **导入运行记录** opens an evidence file. **复制 Markdown** copies a table of relative times after all checks pass. The bundled example uses its original model assignments independently of your open project.

| Historical check / 历史样本 | What the time measures / 时间含义 |
|---|---|
| 26.619 s | First worker start to advisor completion · 首位工作者开始至顾问完成，范围仅覆盖子线程 |
| 2.746 s | Time when both workers were active · 两位工作者同时执行的时长 |
| 8.503 s | Last worker finish to advisor start · 最后一位工作者结束至顾问启动，主线程在此期间做了什么未知 |

Import `evidence.json` from the [opt-in collector](CLI_NATIVE_VERIFICATION.md). A normal launch does not create this record. The GUI compares imports to the selected project's Triad installation or uses historical defaults if no assignment is available. An unreadable project leaves collaboration unchecked. The CLI requires an installed assignment when you specify `--project`.

```bash
python scripts/triad.py report --runtime-evidence /private/evidence.json --project /path/to/project --markdown
```

导入[主动采集](CLI_NATIVE_VERIFICATION.md)得到的 `evidence.json`。普通启动不会自动记录。未选项目或没有安装记录时，图形界面使用内置默认模型。项目设置不可读时，仅显示能从记录得出的主回合状态。命令行显式提供 `--project` 时必须存在安装记录。核验失败或记录不完整时不会生成可分享的时间表。Markdown 使用固定的角色名和相对用时，不含原始路径、对话、线程 ID 或模型名。`--json` 包含运行标识，请单独保管。

## Monitored review

### 从审查到修复

1. 选定可信项目，在编辑器选择“只做审查”并描述目标。要限定改动，按 `Ctrl+G`，勾选文件并确认。以子目录为项目时，所有路径相对于该子目录。跨目录移入或移出只显示范围内的新增或删除。
2. 按 `Ctrl+R`。先核对任务、文件和目标角色，点“查看完整指令”查看将发送的内容。只在点“开始只读审查”后调用 Codex。未安装 Triad 时请求单人审查。已安装时请求两名工作者并行检查行为和测试，再由顾问复核。客户端是否支持、是否委派以及模型访问权限均以运行结果为准。
3. 运行窗口按本机观察到事件的时间绘图。主回合最多等待 10 分钟，连接和清理另计。“取消审查”会请求中断已知回合并关闭本次客户端。已发出的请求仍可能消耗额度。普通 `Ctrl+Enter` 终端会话保持独立。
4. “查看复盘”直接打开本次记录。只有完整且匹配的客户端时间戳、父子关系、角色和模型能生成通过时间线。即使没有完整委派证据，也可以查看成功主回合给出的审查结果。没有可解析的结构化输出时，请核对原文。
5. 勾选要处理的问题后点“保存修复草稿”。按 `Ctrl+Shift+D` 查看新草稿。打开和启动修复均需单独操作。修复使用自动协作模式，启动后可能写入项目。已有审查保持只读，不继承为写入授权。

已有其他工具的反馈时，在空白编辑器按 `Ctrl+R`，或从审查预览选“粘贴已有发现”。选择项目内现有文件，填写问题和验收条件，可补充复现步骤。此路径可离线使用。草稿保存在用户目录，包含明文问题和路径，保存前请清理敏感内容。

范围核对包括项目、关联文件、Git 路径、状态、暂存对象 ID 及所选文件的大小和修改时间等元数据。状态或文件发生变化时请重新审查。它不能检测所有内容变化。修复草稿只接受当前项目中安全且存在的普通文件。选定范围时，超出范围的路径无法直接转成修复草稿。

### Session and data boundaries

Use `Ctrl+G` to select Git paths, then `Ctrl+R` to preview a review. A read-only task with file references or a written scope also works. **开始只读审查** explicitly starts the installed Codex App Server. The client must confirm the project directory, an ephemeral session, read-only sandbox with network access disabled for sandboxed commands, and no interactive approvals. The provider can still receive the task and relevant code. Scope instructions guide the model and do not isolate file reads. Review only trusted projects. See [validation](VALIDATION.md) for client coverage.

With a Triad installation, the prompt requests two concurrent workers followed by the advisor. Without one it requests direct review and leaves collaboration unchecked. Live bars use local observation times. **查看复盘** uses the client's role, model, relationship and timing evidence. Missing delegation, an interrupted child or a failed turn cannot produce a passing timeline. The 10-minute turn wait excludes setup and shutdown. Cancellation attempts to interrupt the known turn and closes this client. Already submitted requests can still use quota.

| Action | What remains |
| --- | --- |
| Close the review | Triad keeps no automatic transcript or saved findings. The client and provider have their own data policies. |
| **另存记录** | A new private JSON outside the project. It contains client model names, role and thread metadata, turn IDs, activity states and timestamps. Remove the file to discard the export. Import it with `Ctrl+3`. |
| **复制 Markdown** after verification | Fixed labels and relative durations. The summary excludes task text, paths, model names and thread IDs. |
| **保存修复草稿** | Only checked findings, paths, reproductions and acceptance checks enter a separate plaintext local draft. Reopen with `Ctrl+Shift+D`. Review before launching since the new Auto task can change files. |

To prepare a draft offline, press `Ctrl+R` from an empty editor or choose **粘贴已有发现** at preflight. Supply an existing project file, a finding and an acceptance check. Draft creation rechecks the selected scope, Git index entries and file metadata. It does not freeze file contents. To compare your own trials, open `Ctrl+3` → **对比 CSV** and select a [paired CSV](EVALUATION.md). No benchmark runs automatically.

## Graphical task workbench

**Windows x64 桌面预览版**有两种包。单文件版可直接运行 `codex-triad-<版本>-windows-x64.exe`。便携 ZIP 需完整解压，让 `Codex Triad.exe` 与 `_internal` 放在同一目录。两者均可把项目文件夹拖到程序图标上启动。按 `F1` 查看快捷键和许可说明。更换版本时请解压到新目录，避免混用不同版本的依赖。

**Windows x64 builds.** Run the standalone EXE or extract the complete ZIP and keep `_internal` beside `Codex Triad.exe`. Drop a project folder onto either executable or select a directory after launch. Press `F1` for shortcuts and licenses. Both builds support offline editing and copying without a separate Python installation. Starting a session requires an authenticated Codex CLI.

To build both previews from a checkout, use 64-bit Windows Python with Tcl/Tk and a dedicated virtual environment. The builder tests both executables in isolation before copying them and their SHA-256 files into `dist/`.

```powershell
python -m pip install "pyinstaller>=6.16,<7"
python tools/build_windows.py
```

在源码目录运行 `python scripts/triad.py gui --project PATH`，或在 Windows 双击 `scripts/triad_gui.pyw`。安装 wheel 后也可运行 `codex-triad-gui`。图形界面使用 Python 自带的 Tk；没有 Tk 的精简 Python 环境仍可使用原有 CLI。

1. 选择项目目录。右侧显示项目文件里的模型。未配置角色时也可以继续，实际模型和分工以 Codex 会话为准。
2. 空白编辑器中的“读懂项目”会填入一份只读导览任务，等待你预览、复制或启动。也可以直接写任务，或选用修复问题、开发功能、审查改动、补充测试四种快捷模板。点击高亮字段，或用 `Tab` 和 `Shift+Tab` 前后切换。填完才能预览、复制或启动，未完成的任务也能保存为草稿。
3. 点击“关联文件”选择项目内的普通文件。指令只列出相对路径，Codex 执行时可按权限读取。审查 Git 时点击“Git 改动”，选择全部、已暂存或未暂存/未跟踪范围，再选择路径。按住 `Ctrl` 可多选，按 `Enter` 确认关联。同一窗口会分别保留各范围的选择。刷新后，路径或状态有变化的项目会取消选中并提示核对。状态中的 `M`（已修改）、`A`（新增）、`D`（删除）和 `R`（重命名）会保留。选择后自动进入只读审查，并在生成指令时重新校验所选状态。暂存审查只检查暂存 diff；未暂存审查对比工作区与索引；未跟踪文件需由 Codex 读取。Triad 只传递路径和范围，不会自动上传 diff。切换目录后须重新选择。无法安全核对的链接和共享文件会被拒绝。
4. 选择协作方式并查看右侧预览。自动模式让 Codex 按需分工，快速模式只显示主协调的模型，多人模式请求并行调查和审查，只做审查要求仅报告问题。点击标题旁的“收起预览”或按 `Ctrl+Shift+I` 可扩大编辑区。再次按下即可展开，任务和项目设置中的修改都会保留。
5. 在任务编辑器中按 `Ctrl+Shift+C` 直接复制完整指令；按 `Ctrl+P` 可先预览，再用“复制指令”或 `Ctrl+Shift+C` 复制。预览期间任务有改动时，需关闭预览并重新核对后才能复制。自行粘贴到已有对话不会改变其权限；也可按 `Ctrl+Enter` 在 Codex 中启动新会话。执行任务可能消耗模型额度。

按 `Ctrl+G` 打开 Git 审查，`Ctrl+F` 搜索当前路径或重命名前的路径。全选仅作用于当前列表，筛选之外的选择会保留。若存在隐藏选择，首次确认会展开完整列表，核对后再次确认才会关联。`Esc` 先清空搜索，再关闭窗口。生成指令前只复核路径和 Git 状态，文件内容可能在状态不变时发生变化。

Windows 会使用新控制台，Linux 需要 `x-terminal-emulator`。没有受支持的终端启动器时（包括当前 macOS 路径），请用“复制指令”。启动审查任务会附加 `--sandbox read-only`。复制指令不会改变已有会话的权限。

**草稿**只在明确保存时创建。每次按 `Ctrl+S` 都会在 `~/.codex-triad/drafts/` 下按项目新建一份明文 JSON，包含文字、模式、关联路径、所选 Git 状态和保存时间。请勿填写密钥。编辑区会显示保存状态。`Ctrl+N` 确认后清空编辑区，保留已保存的草稿。关闭窗口时可以保存、放弃或取消关闭。

用 `Ctrl+Shift+D` 打开**草稿箱**，按 `Ctrl+F` 搜索正文、协作模式或关联路径。预览只显示保存时的文字和路径。恢复时会重新核对文件和 Git 范围，失效后可选择只恢复文字和模式。`Esc` 先清空搜索，再关闭窗口。搜索时停用整批删除，清空搜索后可确认删除此窗口列出的全部草稿。其他窗口在此期间新建的草稿会保留。

**模板库**按模板分别保留填写值，只在窗口打开期间有效。切换示例、本机模板或取消“编辑副本”后，原填写值会恢复；不同模板的同名字段不会混用。关闭时会提示尚未使用的填写值将被清空。保存或导出只包含模板定义，不包含填写值。填入任务时，若关闭会清空其他模板的填写值，会先提示确认；修改模板并移除已填写的字段，也会先确认。

**项目设置**默认只检查本地文件。可离线填写模型 ID，也可点“读取模型列表”查询客户端。查询可能联网，不启动生成。它会为留空的职责寻找对应系列的稳定模型，并根据目录更新可选推理强度。列表无法证明账号有调用权限。点击“查看详情”可阅读当前磁盘配置的检查结果。

修改后，角色行和并发上限会显示原值。点“还原此项”只撤销当前行的改动。切换页签会保留同一项目的表单。编辑目录时按 `Enter` 确认，按 `Esc` 恢复原目录。有未应用的设置时，切换项目需要确认。

点击“预览配置差异”核对 `.codex/config.toml`、角色文件、安装记录和 `AGENTS.md` 的变化。“确认写入项目”复用 CLI 安装器，保留已有用户值，拒绝接管同名文件。已有值与表单目标不一致时请检查 `WARNING`。预览后文件变化需重新核对。手动选择的模型会固定，已有自动分配在模型未改动时保留。

From source, run `python scripts/triad.py gui --project PATH`. Link files by relative path or choose specific Git paths in staged, working-tree/untracked, or combined scope. The picker reads local status metadata and keeps selections separate for each scope while open. Refresh keeps only entries with matching paths and status and flags any dropped selections. Press `Enter` in the list to confirm. Preview and launch revalidate the selection. It does not upload diffs automatically. Selecting a change set switches to read-only Review. Preview with `Ctrl+P` and launch with `Ctrl+Enter`. Pasting a prompt into an existing session preserves its permissions. `Ctrl+S` saves each draft as plaintext under `~/.codex-triad/drafts/`, grouped by project; the draft manager can remove one draft or all drafts for the current project after confirmation. `Ctrl+N` clears the editor after confirmation. There is no autosave. Project settings supports offline manual IDs and an explicit catalog query that may contact your provider. Check the diff and any warnings before applying project changes.

Press `Ctrl+Shift+I` to hide or show the preview panel on the task and project settings pages. Quick mode only shows the coordinator’s model. Use `Tab` and `Shift+Tab` to move between highlighted fields. Press `Ctrl+Shift+C` while the task editor has focus to copy the complete prompt; `Ctrl+P` opens a preview that can also be copied with that shortcut. A stale preview stays open for review and cannot overwrite the clipboard. Open Drafts with `Ctrl+Shift+D`, then use `Ctrl+F` to search saved text, modes and paths. Press `Esc` to clear the filter. Bulk deletion is disabled while filtering and only affects drafts listed when the window opened. Template fills are isolated per template and kept only while the window is open; switching templates or cancelling a definition edit restores them. Closing warns before clearing unused values. Saved and exported templates contain definitions, never fill values. Applying one of several filled templates warns if that will clear the others; removing a field with a pending fill also requires confirmation. Project settings shows previous values and lets you revert each role or the concurrency limit separately. Confirm a project switch with `Enter` or restore the original directory with `Esc` when edits are pending.

Use **读懂项目** in an empty editor to prepare a read-only project tour. Press `Ctrl+G` for Git review, then `Ctrl+F` to search current and former paths. Select All affects only visible matches. If you have selected hidden items, the first confirmation reveals the full list. Review it and confirm again. Revalidation compares Git paths and statuses. A file's contents may still change while its status stays the same.

The [workbench](workbench.jpg) and [review](review.png) were captured from `0.2.0a10` on Windows, December 30, 2026 UTC, with Python 3.14.6 and Tk 8.6. The 1240 × 794 window uses a disposable `workspace/paperplane` project. The review screenshot combines three synthetic findings with the historical role trace to show selective handoff. The [840 × 615 replay](replay.gif) shows `0.2.0a9` playing the [October 23 CLI record](../evaluation/cli-runtime-20261023.json) at approximately 4×, with a hold at the end. These captures used no model calls.

## Prerequisites

- Python 3.11+; runtime code has no third-party dependencies.
- Codex CLI authenticated with your normal account for model lookup or live collection. Supported role/effort fields depend on the client; CLI 0.163.0 was tested on Windows.
- An existing target project directory. Review it before granting trust. Unknown configuration is preserved, so check `doctor` after installation.

CLI walkthroughs below start in the cloned `codex-triad` source directory. The npm installation section runs in your target project. `python` means your chosen Python 3.11+ interpreter.

## Offline walkthrough

This route needs no Codex login or model access. It uses the legacy presets to demonstrate file operations, not to prove those model IDs are available to you.

```bash
mkdir ../triad-offline-demo
python scripts/triad.py init --project ../triad-offline-demo --main-model gpt-6.1-sol --worker-model gpt-6-luna --advisor-model gpt-6-astra --dry-run
python scripts/triad.py init --project ../triad-offline-demo --main-model gpt-6.1-sol --worker-model gpt-6-luna --advisor-model gpt-6-astra
python scripts/triad.py doctor --project ../triad-offline-demo --json
python scripts/triad.py smoke --phase workers
python scripts/triad.py report --runtime-evidence evaluation/cli-runtime-20261023.json --json
python scripts/triad.py uninstall --project ../triad-offline-demo --dry-run
python scripts/triad.py uninstall --project ../triad-offline-demo
```

Expected: preview prints proposed changes, install creates the role/config files, doctor reports static facts and runtime `UNKNOWN`, smoke prints a prompt, report validates the supplied historical fixture, and uninstall removes unedited managed content. None of these offline commands generates model requests. Empty directories and `.triad.lock` may remain.

`doctor` exit 0 means no static FAIL, not a verified working account. Partial uninstall can also retain exit 0 for compatibility: read `PARTIAL_UNINSTALL` messages.

## Choose models before use

For an actual project, use a fresh target directory or inspect existing settings first:

```bash
python scripts/triad.py models --project ../my-app
python scripts/triad.py models --project ../my-app --json
python scripts/triad.py init --project ../my-app --interactive --dry-run
python scripts/triad.py init --project ../my-app --interactive
python scripts/triad.py doctor --project ../my-app --json
```

Choose a catalog number or full ID and a supported reasoning effort for each responsibility. Reuse is allowed. Preview choices are not saved. Query failure or cancellation does not write project files. Catalog visibility is not proof of account permission; do not silently fall back after a failed call.

For automation use `--main-model`, `--worker-model`, `--advisor-model` and the corresponding `--*-effort` flags with IDs/options valid for your client. Existing user configuration remains protected. See [model assignment](MODEL_ASSIGNMENT.md).

Without model flags, a fresh installation selects the latest visible stable Sol/Luna/Astra for coordinator/workers/advisor. Re-running `init` refreshes roles recorded as automatic. Explicit model flags and interactive choices pin their roles; historical manifests also keep their saved choices. Compatible saved efforts and concurrency stay unchanged. Automatic efforts can adapt to a new model's capabilities; unsupported pinned efforts require explicit correction or `--interactive`. See [selection rules](MODEL_ASSIGNMENT.md).

Default discovery and `--interactive` query the local client without starting generation turns. A missing family stops automatic installation; select a model explicitly or use the interactive picker. Specifying all three models skips discovery and supports offline setup.

The default and configured Codex homes are protected targets, including when a project would use one as its `.codex` directory. Install, uninstall and recovery refuse these targets before creating a lock. Choose a normal project directory; managed worktrees inside a Codex home remain supported.

The main model is a project configuration target: it does not switch the model of an already-running desktop chat. Open a new session in the trusted target and verify its effective settings. Workers and advisor are custom roles, not an independent security sandbox.

If a desktop configuration contains fields or MCP transports unsupported by the installed CLI, App Server startup can fail before listing models. Preserve the original configuration, configure/authenticate a separate Codex home through the normal client, and pass `--codex-home PATH`. Do not rewrite global settings to hide a client-version mismatch. See [troubleshooting](TROUBLESHOOTING.md).

## Use the skill

### Install with npm / 使用 npm 安装

From your target project, run:

```bash
npx skills add ruanyueheng/codex-triad --agent codex
```

The [skills CLI](https://github.com/vercel-labs/skills) downloads the skill from GitHub into `.agents/skills/codex-triad/`. It requires Node.js 22.20+. Python 3.11+ runs the bundled configuration helper.

For a non-interactive copy installation:

```bash
npx --yes skills add ruanyueheng/codex-triad --skill codex-triad --agent codex --copy --yes
```

Check the installation with `npx skills list --agent codex`, then invoke `$codex-triad` in Codex. Restart Codex if the new skill has not appeared yet. The npm package supplies the installer; the skill itself comes from this repository.

### ZIP or source installation

You can also reference the cloned root `SKILL.md` by absolute path, or extract the whole skill ZIP into `.agents/skills/`.

Build it locally with existing setuptools/wheel, or download the preview artifact from a successful [CI run](https://github.com/ruanyueheng/codex-triad/actions/workflows/ci.yml) (GitHub may require sign-in for artifact downloads):

```bash
python tools/build_release.py
```

For a local 0.2.0a10 build, substitute the path to your own project in this PowerShell example.

```powershell
New-Item -ItemType Directory -Force 'C:\Projects\MyApp\.agents\skills'
Expand-Archive -LiteralPath '.\dist\codex-triad-0.2.0a10-skill.zip' -DestinationPath 'C:\Projects\MyApp\.agents\skills'
```

The destination `codex-triad` folder must not already exist; compare an existing skill before upgrading. On macOS/Linux, extract the same ZIP into the target's `.agents/skills/` with your archive tool. Preserve `SKILL.md`, `LICENSE`, `scripts/`, `src/`, `docs/` and `evaluation/` together. No global pip or Codex configuration change is required.

Check `/skills` or invoke `$codex-triad`. Codex detects local skills; restart if it does not appear. This follows [official skill discovery guidance](https://learn.chatgpt.com/docs/build-skills).

Example task:

```text
$codex-triad
Fix the CSV import regression in this repository. Keep its public interfaces.
Use the project's selected models and scoped investigations where useful.
Run the existing acceptance tests unchanged and have the advisor review the diff.
Do not commit, publish or change global settings unless I ask.
```

For installation instead of implementation:

```text
$codex-triad
Preview setup for the current repository and let me assign its three responsibilities.
Preserve existing settings. Show static diagnostics and distinguish runtime unknowns.
```

### Remove the skill

Remove Triad's project roles from your target project:

```bash
python .agents/skills/codex-triad/scripts/triad.py uninstall --project . --dry-run
python .agents/skills/codex-triad/scripts/triad.py uninstall --project .
```

Then delete `.agents/skills/codex-triad/` to remove the skill files.

## Optional Python package installation

Use a virtual environment if you prefer a `codex-triad` console command:

```bash
python -m venv .venv
```

Windows:

```powershell
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m codex_triad --help
```

macOS/Linux:

```bash
.venv/bin/python -m pip install -e .
.venv/bin/python -m codex_triad --help
```

Ordinary pip installation may download build tooling. With suitable setuptools/wheel already installed, an offline build can use `--no-index --no-deps --no-build-isolation`. Do not use `pip install codex-triad` as a project installation instruction: this project has not published that package on PyPI.

## Real runtime checks and isolation

Only run paid model tests when authorized. Use a disposable trusted project and, when configuration isolation is required, a separately configured/logged-in Codex home:

```bash
python scripts/collect_runtime.py --project ../triad-demo --codex-home /path/to/isolated-codex-home --output /path/to/new-private-output --run
```

Paths are placeholders and must be replaced; the home must exist and output must be new. Configure authentication through the normal client; never put credentials in this repository. `--system-proxy` optionally inherits your existing system proxy in the child only. Do not relax global permissions to make a check pass.

The collector performs a bounded, read-only delegation fixture, not a production code repair. It checks two concurrent workers followed by an advisor. Inspect its result and original errors. Keep logs private; model runtime metadata is not independent backend identity. See [native verification](CLI_NATIVE_VERIFICATION.md) and [validation limits](VALIDATION.md).

## Conflicts and recovery

- Unknown role files: compare/move them yourself; `--force` does not claim them.
- Preserved model/provider settings: inspect the warning and effective project config, not just the requested assignment.
- Interrupted transaction: protect `.codex/.triad-transaction.json`, then run `init --project PATH --recover`. Recovery refuses later conflicting edits.
- Modified installed files: uninstall retains them and the relevant manifest entries.

[Full troubleshooting](TROUBLESHOOTING.md) · [Storage guarantees and limits](ADR-001-SAFE-INSTALL.md).
