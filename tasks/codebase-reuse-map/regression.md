# 回归测试文档: codebase-reuse-map

需求文档 `spec/codebase-reuse-map.md`，技术方案 `tasks/codebase-reuse-map/design.md`。

## 用例清单

### R1: `reuse_map.py` 多语言符号提取、共享目录排序与硬预算截断
- 步骤：运行 `tests/test_stop_rules.py`（`ReuseMapTests`），验证 Python/JS/TS/Go/Rust/Shell 顶层符号抽取、共享目录优先排序、`<=2000` 字符预算限制与省略尾行（中英文），以及 `>64 KB` 大文件读取截断与 `budget_sec=0` fail-open
- 预期：所有符号抽取、排序、预算截断与超时降级断言通过
- 执行方式：command
- 命令：`python3 -B -m unittest tests/test_stop_rules.py`
- 证据：运行输出

### R2: 路径白名单、软链接免疫与忽略目录过滤
- 步骤：运行 `tests/test_stop_rules.py`（`ReuseMapTests`），构造含换行/控制字符/尖括号/`..` 的恶意文件名、软链接文件与循环目录软链接、`node_modules`/`tests`/`spec`/`*.test.ts`/`*.d.ts` 等忽略条目，核验全部被安全过滤且零异常抛出
- 预期：恶意文件名、软链环与噪声目录均不进入复用地图输出
- 执行方式：command
- 命令：`python3 -B -m unittest tests/test_stop_rules.py`
- 证据：运行输出

### R3: `describe()` 延迟挂载、`quiet-injection` 零扫描与 `MODULE_DONE` 护栏收口
- 步骤：运行 `tests/test_stop_rules.py`（`ReuseMapTests` 与 `LeanGuardBlock`），核验 `NEEDS_DESIGN`/`BUILDING`（含 `strict` 与 `workflow: lite`）首轮注入复用地图、`last_state == code` 时零调用 `build_map`、修改源码符号不改变 `state_key`、`reuseMap="off"` 零扫描，以及停点/`MODULE_DONE`/`DONE`/`coordinator` 下均不输出地图或护栏
- 预期：延迟执行与静默边界全部精确命中
- 执行方式：command
- 命令：`python3 -B -m unittest tests/test_stop_rules.py tests/test_lite_workflow.py`
- 证据：运行输出

### R4: `reuseMap` 配置校验、`interface.json` `1.33` 与端到端 Hook 回归
- 步骤：运行 `tests/test_project_config.py`、`tests/test_map_view.py`、`tests/test_sg_skill_map.py` 与 `tests/test-phase-guard.sh`，验证 `reuseMap` 默认 `"on"`、`set`/`unset`、逐键降级、接口 `1.33` 与 `phase-guard.sh` 端到端注入/短行/`reuseMap=off` 行为
- 预期：配置、接口与端到端 Shell 回归全部通过
- 执行方式：command
- 命令：`python3 -B -m unittest tests/test_project_config.py tests/test_map_view.py tests/test_sg_skill_map.py && /bin/bash tests/test-phase-guard.sh`
- 证据：运行输出

## 成功标准对照

| 成功标准 | 用例 |
|---|---|
| S1 | R1, R2 |
| S2 | R3, R4 |
| S3 | R4 |
| S4 | R1, R2, R3, R4, R5 |

## 受影响的老功能

### R5: 全量仓库校验、Artifacts 校验与 Python 3.9 兼容零退化
- 步骤：运行 `/bin/bash scripts/validate.sh`、`/bin/bash tests/test-verify-artifacts.sh` 与 `/usr/bin/python3 -B -m unittest tests/test_python_compat.py`，核对 `check-interface.py`、`check-readme-sync.py`、`check-local-paths.py` 与零 T4 文件改动
- 预期：全量 78+ 步骤、148+ artifact 回归与 Python 3.9 兼容全绿
- 执行方式：command
- 命令：`/bin/bash scripts/validate.sh && /bin/bash tests/test-verify-artifacts.sh`
- 证据：运行输出
