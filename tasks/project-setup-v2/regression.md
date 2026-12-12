# 回归测试文档: project-setup-v2

需求文档 `spec/project-setup-v2.md`，技术方案 `tasks/project-setup-v2/design.md`。

## 用例清单

### R1: 配置字段扩展与激活判定跨函数对齐
- 步骤：校验 `project_config.py` 对 `workflow`、`skillBridge` 与退役键 `unset` 的处理及 `project_link.enabled()` 一致性
- 预期：非法值拒绝且 `workflow=off` 优先于历史信号
- 执行方式：command
- 命令：`python3 -B tests/test_project_config.py && python3 -B tests/test_project_link.py`
- 证据：运行输出

### R2: `setup`/`teardown` 默认纯配置零 `.md` 与原子回滚
- 步骤：运行纯配置安装、`--lite`、`--with-md` 瘦指针、`--replace` 老块保护及 `teardown` 设置 `workflow="off"` 场景
- 预期：默认零 `.md` 污染，异常时原子回滚，未启用退出 2
- 执行方式：command
- 命令：`/bin/bash tests/test-setup-teardown.sh`
- 证据：运行输出

### R3: 老项目无损一键迁移幂等与安全护栏
- 步骤：运行 `migrate_convention.py` 的 `--dry-run`、异常整批前拒、`--confirm` 保 `spec-guard-local` 与二次幂等验证
- 预期：零业务目录改动、双侧旧块摘除干净、幂等通过
- 执行方式：command
- 命令：`python3 -B tests/test_migrate_convention.py`
- 证据：运行输出

### R4: 全量校验与工作流兼容全绿
- 步骤：跑通全量验证含命令对称性、`lite` 工作流与本地路径扫描
- 预期：全部退出 0
- 执行方式：command
- 命令：`/bin/bash scripts/validate.sh`
- 证据：运行输出

## 成功标准对照

| 成功标准 | 用例 |
|---|---|
| S1 | R1 |
| S2 | R2 |
| S3 | R3 |
| S4 | R4 |

## 受影响的老功能

### R5: 轻量流、`/map` 视图与 Codex 指令根保持兼容
- 步骤：运行 `test_lite_workflow.py` 与 `evals/test-codex-skill-teardown-history.sh`
- 预期：既有模板拆除及工作流行为零回归
- 执行方式：command
- 命令：`python3 -B tests/test_lite_workflow.py && /bin/bash evals/test-codex-skill-teardown-history.sh`
- 证据：运行输出
