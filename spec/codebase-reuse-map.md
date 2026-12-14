# Spec: codebase-reuse-map

<!-- spec-guard: flow v2 tier=normal -->
<!-- spec-guard: overall-design spec/overall/lean-implementation-design.md -->

## 目标

为 `spec-guard` 提供纯只读、低预算、安全的自动化代码库复用地图（M2）：在不破坏 `quiet-injection` 常规续跑零开销与 AGY Prompt Cache 稳态的前提下，于 `NEEDS_DESIGN` / `BUILDING` 状态切换、新会话或压缩后的完整阶段提示末尾，按共享目录优先列出现有模块顶层公开符号，引导开发者与 AI 代理先复用后新建；并支持通过 `.agent/config.json` 的 `"reuseMap": "on" | "off"`（默认 `"on"`）一键关闭，接口版本增量升至 `1.33`。

## 给谁用

- 在 `NEEDS_DESIGN` 或 `BUILDING` 阶段开展开发、需要快速感知本仓可复用共享函数/类/导出符号的开发者与 AI 代理（兼容 `workflow: strict` 与 `workflow: lite`）。
- 希望在大型或特殊仓库通过 `.agent/config.json` `"reuseMap": "off"` 关闭自动扫描的项目维护者。
- 读取 `plugins/spec-guard/interface.json`（`1.33`）感知 `reuseMap` 配置契约的生态插件与校验器。

## 使用场景

1. **首次进入 `NEEDS_DESIGN` / `BUILDING` 或压缩后**：`module_stage.describe()` 在确认 `last_state != code`、当前处于 `NEEDS_DESIGN` 或 `BUILDING`（`node is None`、无待复审 `review_step`、非 `coordinator`）且 `reuseMap != "off"` 后，延迟调用 `reuse_map.build_map()` 附上紧凑的复用地图（不超过 `2000` 字符）。
2. **常规构建续跑（`last_state == code`）**：`describe()` 直接走 `brief_line()` 单行返回，**不导入、不执行** `reuse_map`，保持 `quiet-injection` 零扫描与 0 额外字符开销。
3. **仅修改源码函数但模块状态未变**：复用地图输出不纳入 `state_key()` 的 `facts` 计算，避免高频变更源码符号破坏 `quiet-injection` 稳态。
4. **遇到特殊文件名、符号链接或超大目录**：`SAFE_PATH` / `SAFE_SYMBOL` 正则白名单过滤异常文件名，显式跳过软链接与忽略目录，单文件最多读取 64 KB，总时间预算 `1.5s`（`git ls-files` 上限 `0.5s`）超时即 fail-open 返回已收集前缀或空串，绝不阻塞 Hook。
5. **项目关闭复用地图**：通过 `/spec-guard:config` 设置 `"reuseMap": "off"`（或非法取值按逐键容错降级），关闭时零扫描、零输出。

## 业务规则和异常情形

1. **安全白名单防 Prompt 注入**：路径必须匹配 `^[A-Za-z0-9._/@+\-]{1,260}\Z` 且不含 `..`；符号名必须匹配 `^[A-Za-z][A-Za-z0-9_]{0,79}\Z`；绝不输出文件注释、字面量文本或错误堆栈。
2. **禁软链与只读预算边界**：全程不跟随符号链接（目录扫描 `entry.is_symlink()` 跳过，文件读取用 `os.lstat` 校验普通文件且 `os.O_RDONLY | os.O_NOFOLLOW`）；单文件读取上限 `65536` 字节；文件上限 `4000`，扫描深度上限 `6`，每目录最多列出 `20` 个代表符号；总输出严格 `<= 2000` 字符；总时间预算 `1.5s`（`git ls-files` `0.5s`），任何 `OSError`/超时均严格 fail-open。
3. **降噪与共享目录优先**：跳过 `.git`、`node_modules`、`dist`、`build`、`out`、`vendor`、`venv`、`.venv`、`__pycache__`、`.next`、`target`、`tests`、`__tests__`、`fixtures`、`spec`、`tasks`、`.agent`、`.epiq`、`.github`、`.gitlab` 及测试/生成后缀（`*_test.*`、`*.test.*`、`*.spec.*`、`*.min.*`、`*.d.ts`）；优先排序 `utils`/`helpers`/`lib`/`common`/`shared`/`services`/`components`/`hooks`/`core`/`models`/`schemas`/`api` 目录。
4. **配置与接口向后兼容**：`.agent/config.json` 新增 `"reuseMap": "on" | "off"`（缺省 `"on"`，沿用 `config-per-key` 逐键容错）；`plugins/spec-guard/interface.json` 升为 `1.33` 并新增 `"reuseMap"` 契约块，不改变已有接口语义。
5. **T4 与环境兼容基线**：纯 Python 3.9+ 标准库（带 `from __future__ import annotations`），不写入磁盘/状态目录，不触碰 `scripts/validate.sh`、`scripts/check-*.py`、`scripts/release*.py` 等 T4 路径。

## 不做什么

- 不向 `~/.spec-guard/`、`.git/` 或工作区写入索引缓存文件（保持 Hook 纯只读）。
- 不做 AST 跨文件调用图或语义分析（仅做轻量顶层公开符号正则抽取）。
- 不修改 `delegate` 跨仓 `decisions` 透传（留待后续独立需求）。

## 成功标准

- **S1（`reuse_map.py` 安全、只读与性能引擎）**：新增 `plugins/spec-guard/hooks/reuse_map.py`（Python 3.9+ 标准库），支持多语言顶层公开符号提取、共享目录优先、安全白名单、禁 symlink 环、忽略目录/后缀、64 KB 单文件上限、`1.5s` 超时 fail-open 与 `<=2000` 字符硬预算中英文输出。
- **S2（`describe()` 延迟挂接与 `reuseMap` 配置开关）**：`project_config.py` 注册 `reuseMap`（`"on"`/`"off"`，默认 `"on"`）及 `reuse_map_enabled()`；`module_stage.describe()` 在 `last_state != code`、符合节点条件且 `reuse_map_enabled()` 为真时才延迟挂载地图（`last_state == code` 与停点/`coordinator`/`DONE`/`MODULE_DONE` 零扫描零输出，不进入 `state_key()` `facts`）。
- **S3（接口 `1.33` 与文档同步）**：`plugins/spec-guard/interface.json` 升至 `1.33` 并声明 `reuseMap`；`commands/config.md`、`skills/spec-guard-ops/SKILL.md`、`docs/{design,commands}.md`、`README.md` 与 `README.en.md` 同步完成且通过 `check-interface.py` 与 `check-readme-sync.py`。
- **S4（正反测试与全量门禁通过）**：`tests/test_stop_rules.py`（补齐 `MODULE_DONE` 护栏断言与 `ReuseMapTests`）、`tests/test_project_config.py`、`tests/test_map_view.py`、`tests/test_sg_skill_map.py` 与 `tests/test-phase-guard.sh` 全过；全量 `scripts/validate.sh`、`tests/test-phase-guard.sh`、`tests/test-verify-artifacts.sh` 与 Python 3.9 兼容检查全绿，零 T4 改动与零私有路径。

## 待定问题

- 无未决需求问题。
