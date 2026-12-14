# Codex Triad

[![CI](https://github.com/ruanyueheng/codex-triad/actions/workflows/ci.yml/badge.svg)](https://github.com/ruanyueheng/codex-triad/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)](pyproject.toml)
[![MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![AgentShield Security](https://merx.help/badge/A+.svg)](https://merx.help/shield)

AgentShield 为第三方扫描徽章，适用范围和证据状态见[安全说明](SECURITY.md#agentshield-badge)。

**三权分工，模型自选，在 Codex 中完成协作开发。**

[English](README.md) · [安装](#安装) · [使用](#使用) · [完整指南](docs/GETTING_STARTED.md)

Codex Triad 将实现、探索和审查分成三种职责。你来选择模型，让工作者并行调查，由主协调器实现和测试，在关键节点请顾问审查。

## 安装

**Windows x64 桌面预览版**可以直接双击单文件 `codex-triad-<版本>-windows-x64.exe`。使用便携 ZIP 时，完整解压后打开 `Codex Triad.exe`。两种版本都内置 Python 和 Tk，可离线编辑任务、复制指令。启动新会话需要另装并登录 Codex CLI。[查看构建和使用说明](docs/GETTING_STARTED.md#graphical-task-workbench)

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

![Triad 任务工作台，示例项目选择了多人协作并关联两个文件](docs/workbench.jpg)

选好项目后，写下任务或套用模板，关联文件；也可以从 Git 中选择审查范围，区分已暂存、未暂存/未跟踪及全部改动。Triad 只读取本机路径和状态，启动前会重新核对，不会自行上传 diff；选中后自动切换为只读审查。切换“自动协作 / 快速处理 / 多人协作 / 只做审查”，右侧会预览分工。按 `Ctrl+S` 在本机保存草稿，按 `Ctrl+P` 预览指令。你可以复制指令，或点“在 Codex 中启动”打开新会话。实际执行会使用 Codex 额度。

点击高亮字段就能填写模板，也可以用 `Tab` 和 `Shift+Tab` 前后切换。按 `Ctrl+Shift+D` 打开草稿箱，按正文、协作模式和路径搜索，预览后再恢复。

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

## 文档

[模型选择](docs/MODEL_ASSIGNMENT.md) · [架构](docs/ARCHITECTURE.md) · [故障排查](docs/TROUBLESHOOTING.md) · [更新记录](CHANGELOG.md)

[参与贡献](CONTRIBUTING.md) · [反馈问题](https://github.com/ruanyueheng/codex-triad/issues/new/choose) · [安全报告](SECURITY.md)

MIT · Alpha 预览版 · 面向 Codex 的社区项目。
