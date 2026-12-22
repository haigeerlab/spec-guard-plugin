# AGENTS.md

- 项目简介：spec-guard 多模块 Spec 本地目录约定与轻量阶段提示三宿主插件（Bash 3.2 + Python 3.9+ 标准库；提交/PR 用中文，详见 [docs/design.md](docs/design.md) 与 [docs/maintainer-workflow.md](docs/maintainer-workflow.md)）。
- 作用域：本文件仅配置在插件源码仓工作的 agent；消费者项目模板在 `plugins/spec-guard/templates/`。
- 检查命令：全量 `/bin/bash scripts/validate.sh`（外加 `tests/test-phase-guard.sh`、`tests/test-verify-artifacts.sh`），快检查 `--quick`；优先使用 `bash scripts/verify-and-commit.sh -- -m "<信息>"`。
- 核心文档与活跃合同：`docs/{PRD,ARCHITECTURE,GLOSSARY,FLOWS-AND-STATES}.md`、`docs/decisions/`、`spec/CAPABILITY-MAP.md`、`spec/<id>.md`（`.agent/config.json` 为准，已完结 `tasks/` 与历史退役档案已清理并留存于 Git）。
- 红线：公开仓严禁提交本机路径、用户名或明文密钥；改动 `.github/`、版本清单、校验/发版脚本或权限密钥属于 T4，须人工确认；通用自动驾驶策略由 `autopilot` 插件统一提供。
