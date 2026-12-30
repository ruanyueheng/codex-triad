# Codex Triad

[![CI](https://github.com/ruanyueheng/codex-triad/actions/workflows/ci.yml/badge.svg)](https://github.com/ruanyueheng/codex-triad/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)](pyproject.toml)
[![MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

[English](README.md) · [安装](#安装) · [使用](#使用) · [完整指南](docs/GETTING_STARTED.md)

**让 Codex 审查指定的 Git 改动，只把你选中的问题转成修复任务。**

在桌面工作台里选文件、看实时进度、核对谁参与了审查。两名工作者真的同时在做事吗？顾问什么时候开始复核？有完整的客户端记录时，Triad 可以回放时间线，并生成能贴到 PR 里的用时表。

![历史样本回放，两名工作者并行 2.746 秒，随后顾问开始审查](docs/replay.gif)

*动图以约 4 倍速播放[历史 CLI 验证记录](docs/CLI_NATIVE_VERIFICATION.md)。时间轴只覆盖子线程。审查前的间隔无法说明主线程是否空闲，也不能据此推断提速幅度。*

## 离线试用

下载本版源码，在仓库根目录用 Python 3.11+ 任选一条命令运行。无需登录或配置项目，不调用模型。

```bash
python scripts/triad.py report --example --markdown
python scripts/triad_gui.pyw
```

第一条直接输出 Markdown 表格。第二条打开桌面端，需要 Tk。按 **Ctrl+3**，点击 **开始回放**。可以拖动时间线，或聚焦图表后用左右方向键逐个查看事件。

已有审查意见？选一个项目，在空白工作台按 **Ctrl+R**，选择目标文件，粘贴问题并写下验收条件。保存后按 **Ctrl+Shift+D** 查看修复草稿。整个过程可离线完成，项目文件保持原样。

## 一次审查，从选改动到修复草稿

1. **圈定范围**。按 `Ctrl+G` 选择已暂存、工作区或全部改动。打开仓库子目录时，只列出这个目录下的路径。
2. **启动只读审查**。按 `Ctrl+R` 核对范围、角色和完整指令。点“开始只读审查”后，兼容的 Codex CLI 才会执行。该步骤可能消耗额度，相关代码可能发送给模型服务。
3. **检查结果**。主回合状态和协作证据分开显示。点“查看复盘”可核对本次记录。只有角色、模型和时序都通过检查，才会显示可分享的时间线。
4. **决定改什么**。勾选要修复的问题，再点“保存修复草稿”。草稿只包含所选问题、关联文件、复现方式和验收条件。原审查保留，修复需另行启动。

![在三条演示发现中只勾选第一条，将它保存为独立修复草稿](docs/review.png)

*截图使用演示问题和历史协作记录。审查正文仅在本次窗口中显示。另存的私有 JSON 包含模型和线程标识，分享时请使用“复制 Markdown”。[使用条件与数据说明](docs/GETTING_STARTED.md#monitored-review)*

## 安装

**Windows x64 桌面版**可在[发布页](https://github.com/ruanyueheng/codex-triad/releases)查找。要试用主分支，登录 GitHub，打开 [CI 构建](https://github.com/ruanyueheng/codex-triad/actions/workflows/ci.yml?query=branch%3Amain)中成功的运行，在 Artifacts 下载 `codex-triad-windows-x64-exe` 或 `codex-triad-windows-x64`（保留 14 天）。解压下载包，单文件版直接运行 EXE，便携版需再完整解压内层 ZIP，打开 `Codex Triad.exe`。两种包都内置 Python 和 Tk，也可[自行构建](docs/GETTING_STARTED.md#graphical-task-workbench)。启动任务还需另装并登录 Codex CLI。

要安装 skill，在你的项目目录运行以下命令。

```bash
npx skills add ruanyueheng/codex-triad --agent codex
```

通过 [skills CLI](https://github.com/vercel-labs/skills) 安装到 `.agents/skills/codex-triad/`。需要 Node.js 22.20+；内置配置工具使用 Python 3.11+ 和你的 Codex CLI。

## 使用

已安装 skill 时，可以用以下命令打开任务工作台。

```bash
python .agents/skills/codex-triad/scripts/triad.py gui --project .
```

![任务工作台的只读项目导览、Git 审查和离线协作示例入口](docs/workbench.jpg)

| 我想做什么 | 从这里开始 |
|---|---|
| 熟悉陌生仓库 | 选好目录，点击空白编辑器中的 **读懂项目**。工作台会填入只读任务，要求梳理入口、调用链和验证命令。按 `Ctrl+P` 可预览。 |
| 只审查几处改动 | 按 `Ctrl+G`，选择全部、已暂存或未暂存与未跟踪改动。可搜现用路径或重命名前的路径。生成指令前会复核路径和状态，Triad 不会自动上传 diff。 |
| 准备可复用的任务 | 选择自动协作、快速处理、多人协作或只做审查。关联文件，用 `Tab` 填写模板，按 `Ctrl+S` 保存本机草稿。按 `Ctrl+Shift+D` 可搜索并恢复。 |
| 分享协作时间线 | 按 `Ctrl+3` 导入[兼容的运行记录](docs/CLI_NATIVE_VERIFICATION.md)。核验通过后，**复制 Markdown** 只带出角色、相对用时和固定说明，省略路径、模型名和线程 ID。 |
| 对比单人与多人协作 | 按 `Ctrl+3`，点 **对比 CSV**，导入[配对实验](docs/EVALUATION.md)。比较成功率、失败次数、用时中位数和已观测的用量。缺少数据的合计显示“未知”。 |

按 `Ctrl+Shift+I` 可收起分工预览。按 `Ctrl+Enter` 打开原生终端，审查模式请求只读沙箱，此路径不采集运行记录。复制和粘贴指令不会改变已有对话的权限。需要在工作台观察审查时，请使用 `Ctrl+R`。

**项目设置**会显示改动前的模型、推理强度和并发上限，支持逐项还原。先预览文件差异，确认后才会写入当前项目。Windows 源码用户可用支持 Tk 的 Python 双击运行 `scripts/triad_gui.pyw`。[操作说明和示例环境](docs/GETTING_STARTED.md#graphical-task-workbench)

也可以在项目的 Codex 对话里配置三种角色。

```text
$codex-triad
为当前项目配置 Triad，让我从客户端的模型列表中
分别选择主协调、工作者和顾问使用的模型。
```

每种职责都可以选择模型和推理强度，也可以让同一个模型承担多个职责。

配置后直接交给它任务：

```text
$codex-triad
修复 CSV 导入问题。让工作者分别检查导入逻辑和测试，
由主协调器修改代码、运行测试，再请顾问审查实际差异。
```

## 三权分工

| 职责 | 负责什么 | Codex 角色 |
|---|---|---|
| 主协调 | 规划、实现、测试与整合 | 主会话 |
| 工作者 | 代码探索、依赖研究与故障诊断 | `triad_explorer`、`triad_researcher`、`triad_triage` |
| 顾问 | 设计评审、重复失败诊断与重要改动审查 | `triad_architect` |

未指定时，自动选择客户端可见的最新稳定 Sol（主协调）、Luna（工作者）和 Astra（顾问）；重新运行 `init` 更新自动选择，保留手动指定的模型。三种职责仍可自由分配模型。

## CLI

[安装本版 Python 包](docs/GETTING_STARTED.md#optional-python-package-installation)后，可以用项目安装记录核对私有证据，生成适合贴到 PR 的用时表。核验失败时退出码为 2，不输出表格。`--json` 会包含线程 ID，请保留在本机。

```bash
codex-triad report --runtime-evidence path/to/evidence.json --project . --markdown
```

需要手动配置或检查时，可以直接使用安装后的工具：

```bash
python .agents/skills/codex-triad/scripts/triad.py models --project .
python .agents/skills/codex-triad/scripts/triad.py init --project . --interactive
python .agents/skills/codex-triad/scripts/triad.py doctor --project . --json
```

已有配置遇到模型或推理强度问题时，加 `doctor --check-models` 对照当前客户端目录；只查询、不生成，目录不匹配显示警告。[诊断说明](docs/MODEL_ASSIGNMENT.md)

提供 `gui`、`models`、`init`、`doctor`、`smoke`、`uninstall`、`report` 七个命令。`models --json` 可导出模型和支持的推理强度；`init --interactive` 自选三种职责及强度。安装和卸载加 `--dry-run` 可先预览。源码安装、离线演练和更多示例见[完整指南](docs/GETTING_STARTED.md)。

## 测试

单元/集成测试、Windows/Linux 与 Python 3.11–3.14 的 CI、独立 wheel/skill 安装检查，以及真实三模型 CLI 协作验证。复现命令和详细结果见[验证记录](docs/VALIDATION.md)。

[![AgentShield Security](https://merx.help/badge/A+.svg)](https://merx.help/shield) 第三方扫描徽章的适用范围和证据状态见[安全说明](SECURITY.md#agentshield-badge)。

## 文档

[模型选择](docs/MODEL_ASSIGNMENT.md) · [架构](docs/ARCHITECTURE.md) · [路线图](docs/ROADMAP.md) · [故障排查](docs/TROUBLESHOOTING.md) · [更新记录](CHANGELOG.md)

[参与贡献](CONTRIBUTING.md) · [反馈问题](https://github.com/ruanyueheng/codex-triad/issues/new/choose) · [安全报告](SECURITY.md)

MIT · Alpha 预览版 · 面向 Codex 的社区项目。
