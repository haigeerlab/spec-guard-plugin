# 技术方案: codebase-reuse-map

需求文档：`spec/codebase-reuse-map.md`；总体技术方案：`spec/overall/lean-implementation-design.md`。

## 现状调研

- `plugins/spec-guard/hooks/module_stage.py` 的 `describe()` 目前先调 `_describe_body()`，再根据 `last_state != code` 决定返回完整文本或 1 行 `brief_line()`；若在 `_describe_body()` 中扫描仓库，常规 `quiet-injection` 续跑也会触发无用扫描，必须延迟到 `describe()` 的 `last_state != code` 路径之后。
- `plugins/spec-guard/hooks/project_config.py` 通过 `DEFAULTS`、`VALIDATORS`、`_change()` 与 `CONCURRENCY = ("off", "on")` 管理逐键容错配置；当前 `reuseMap` 尚未注册。
- `plugins/spec-guard/interface.json` 当前为 `1.32`，`tests/test_map_view.py` 与 `tests/test_sg_skill_map.py` 显式校验该版本号；`scripts/check-interface.py` 校验各入口一致性，允许向后兼容增量新增顶层契约块。

## 影响面

| 文件 | 改动内容 |
|---|---|
| `plugins/spec-guard/hooks/reuse_map.py` | 新增纯 Python 3.9+ 标准库只读复用地图引擎 |
| `plugins/spec-guard/hooks/project_config.py` | 注册 `reuseMap`（默认 `"on"`）及 `reuse_map_enabled()` |
| `plugins/spec-guard/hooks/module_stage.py` | `describe()` 延迟挂载 `_reuse_map_block()`；`facts` 不引入地图内容 |
| `plugins/spec-guard/interface.json` | 接口版本 `1.32` → `1.33`，新增 `reuseMap` 契约说明 |
| `plugins/spec-guard/commands/config.md`、`plugins/spec-guard/skills/spec-guard-ops/SKILL.md` | 配置说明补充 `reuseMap` |
| `docs/{design,commands}.md`、`README.md`、`README.en.md` | 同步 `reuse_map.py` 架构、接口 `1.33` 与配置说明（保持安装行与约定块不动） |
| `tests/{test_project_config.py,test_stop_rules.py,test_map_view.py,test_sg_skill_map.py,test-phase-guard.sh}` | 补齐安全、超时、截断、`quiet-injection`、配置开关及集成回归 |

## 实现方案

1. **新增 `plugins/spec-guard/hooks/reuse_map.py`（零写盘、fail-open）**：
   - 优先 `(root / ".git").exists()` 时调用 `git -C <root> ls-files -z`（`shell=False`、`stdin=subprocess.DEVNULL`、超时 `min(0.5, remaining)`）；失败或非 git 时降级 `os.scandir`（`depth <= 6`、`entry.is_symlink()` 直接跳过、`MAX_FILES = 4000`）。
   - 路径校验使用 `SAFE_PATH`（禁止换行/控制字符/引号/尖括号/`..`），过滤 `SKIP_DIRS` 与 `SKIP_FILE_RE`；对所有路径分量与目标执行 `os.lstat` 防软链穿透，并以 `os.O_RDONLY | os.O_NOFOLLOW` 读取前 `65536` 字节提取多语言（`.py`/`.js`/`.jsx`/`.ts`/`.tsx`/`.mjs`/`.cjs`/`.go`/`.rs`/`.sh`）顶层公开符号（受 `SAFE_SYMBOL` 约束）。
   - 按共享目录正则 `SHARED_DIR_RE` 优先排序、字典序稳定兜底；每目录最多 20 个符号，总输出硬限 `2000` 字符并在超预算时追加省略行。
2. **接入 `project_config.py` 与 `module_stage.py`**：
   - `project_config.py` 在 `DEFAULTS` 与 `VALIDATORS` 注册 `reuseMap`（取值 `"on"`/`"off"`，默认 `"on"`），新增 `reuse_map_enabled(root)`。
   - `module_stage._describe_body()` 仅在 `info` 记录 `reuse_map_eligible` 布尔标志（不放入 `facts`）；`describe()` 在 `last_state != code` 分支内按需延迟执行 `from reuse_map import build_map`，保证 `last_state == code` 时零导入、零 IO。
3. **升级 `interface.json` 与同步文档/测试**：
   - `interface.json` 升 `1.33`，新增 `reuseMap` 字段；同步文档及各单元测试与 Shell 集成回归。

## 接口和数据改动

- `plugins/spec-guard/interface.json`：`1.32` → `1.33`，顶层新增 `"reuseMap"` 契约块（向后兼容扩展）。
- `.agent/config.json`：新增可选键 `"reuseMap": "on" | "off"`（缺省 `"on"`，逐键校验失效不影响其他键）。
- 不新增本地状态文件或环境变量。

## 风险与回滚

- **Prompt 注入与目录环风险**：由 `SAFE_PATH` + `SAFE_SYMBOL` 白名单、`os.lstat` / `O_NOFOLLOW` 禁软链及 `1.5s` 超时 fail-open 兜底。
- **既有测试夹具影响**：现有单测多不含 `.py`/`.ts` 等源码文件或处于 `quiet-injection` 短行，只有含源码文件的 `NEEDS_DESIGN`/`BUILDING` 完整首轮才附加；通过全量 `validate.sh`、`test-phase-guard.sh`、`test-verify-artifacts.sh` 核实零回归。
- **回滚**：在项目中配置 `"reuseMap": "off"` 可秒级关闭；代码层移除 `reuse_map.py` 及上述接线并还原 `interface.json` 即可。

## 方案取舍

- **选项 A（采用）**：延迟在 `module_stage.describe()` 的 `last_state != code` 分支执行扫描且不进 `state_key()` `facts`。零常规续跑开销，源码符号变动不会刷掉 Prompt Cache。
- **选项 B（放弃）**：放进 `_describe_body()` 或在 `.git/` 写缓存索引。前者拖慢每次 `brief_line()` 轮次，后者违反 Hook 纯只读红线。

## 技术选型

纯 Python 3.9+ 标准库（`os`、`re`、`stat`、`subprocess`、`time`、`pathlib.Path`），头部声明 `from __future__ import annotations`，零外部依赖。

## 架构图

```mermaid
flowchart LR
  D["module_stage.describe()"] --> Q{"last_state == code ?"}
  Q -- "是" --> BL["brief_line()<br/>(零导入 · 零扫描)"]
  Q -- "否" --> E{"reuse_map_eligible<br/>& reuse_map_enabled ?"}
  E -- "否" --> SM["+ STATE_MARK"]
  E -- "是" --> RM["reuse_map.build_map()<br/>git ls-files / scandir + 白名单 + 1.5s fail-open"]
  RM --> SM
```

## 目录结构

- `plugins/spec-guard/hooks/reuse_map.py`（新增）
- `plugins/spec-guard/hooks/{project_config.py,module_stage.py}`
- `plugins/spec-guard/interface.json`
- `plugins/spec-guard/commands/config.md`、`plugins/spec-guard/skills/spec-guard-ops/SKILL.md`
- `docs/{design,commands}.md`、`README.md`、`README.en.md`
- `tests/{test_project_config.py,test_stop_rules.py,test_map_view.py,test_sg_skill_map.py,test-phase-guard.sh}`

## 数据模型

`reuse_map.build_map(root, zh=False, budget_sec=1.5, max_chars=2000) -> str` 仅返回紧凑多行字符串，不落盘，不进入 `state_key()`。

## 并行边界

- 独占文件：`plugins/spec-guard/hooks/reuse_map.py`、`spec/codebase-reuse-map.md`、`tasks/codebase-reuse-map/`。
- 共享文件：`plugins/spec-guard/hooks/module_stage.py`、`plugins/spec-guard/hooks/project_config.py`、`plugins/spec-guard/interface.json`、`docs/{design,commands}.md`、`README.md`、`README.en.md`、`tests/`（与 M1 串行推进，无并行业务冲突）。
