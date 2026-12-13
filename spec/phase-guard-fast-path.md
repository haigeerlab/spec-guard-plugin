# Spec: phase-guard-fast-path

<!-- spec-guard: flow v2 tier=normal -->

## 目标

优化 Antigravity（AGY）Hook 热路径延迟与子进程开销：在 `phase-guard.sh` 与 `skill_router.py` 支持内部环境变量 `SPEC_GUARD_AGY_OUTPUT=1` 直出 AGY `injectSteps` JSON，彻底移除 `agy-phase-guard.sh` 末尾的二次 Python 输出转换进程；同时在 `agy-phase-guard.sh` 为确定的非零 `invocationNum` 中途调用提供纯 Bash 零 Python 提前短路，在保持 Claude Code、Codex 与 `interface.json (1.29)` 零破坏的前提下显著降低每轮调用开销。

## 给谁用

- Antigravity（AGY）宿主的每次会话启动（`SessionStart`）与每次调用前置（`PreInvocation`）钩子触发链路。
- 继续通过 `phase-guard.sh` / `hooks.json` 运行的 Claude Code 与 Codex 宿主（保持完全向后兼容）。

## 使用场景

- AGY 在一次用户回合内连续触发 `invocationNum != 0` 的中途 `PreInvocation` 钩子时，`agy-phase-guard.sh` 在确信为顶层非 `SessionStart` 且顶层 `invocationNum` 非 `0`/`null` 的普通小负载 JSON 后，零 Python 冷启动直接输出 `{}` 并退出。
- AGY 首次调用（`invocationNum == 0` / `null`）或 `SessionStart` 转发至 `phase-guard.sh` 时，通过 `SPEC_GUARD_AGY_OUTPUT=1` 直接由 `phase-guard.sh`（及其调用的 `skill_router.py`）输出 AGY `{"injectSteps":[{"systemMessage":{"systemMessage":...}}]}` JSON，`agy-phase-guard.sh` 不再启动额外 `python3` 转换进程。
- `SPEC_GUARD_AGY_OUTPUT` 未设置或不为 `1` 时，Claude Code 与 Codex 保持原有 `{"hookSpecificOutput":{"hookEventName":...,"additionalContext":...}}` 输出一字不变。

## 业务规则和异常情形

1. **输出直出协议（`SPEC_GUARD_AGY_OUTPUT=1`）**：
   - `phase-guard.sh` 在 `fresh_out()`、`LEDGER_ONLY`、`emit()`、缺 `python3` 降级与 `python3` 故障降级共 5 处输出点均检查 `SPEC_GUARD_AGY_OUTPUT=1`，为真时直出 `{"injectSteps":[{"systemMessage":{"systemMessage":...}}]}`。
   - `skill_router.py spot --hook-output` 在 `SPEC_GUARD_AGY_OUTPUT=1` 时同步直出 AGY `injectSteps` JSON，其余场景保持 `hookSpecificOutput`。
2. **安全零 Python 前置短路（`fast` 模式 vs `strict` 模式）**：
   - `agy-phase-guard.sh` 保留无 Python 场景的 `strict` 完整门控；有 `python3` 时仅对非 `SessionStart`、非终端、`<=64KB` 且一次性完整读完的小负载运行 `fast` 模式 `_agy_nopy_top_gate`。
   - `fast` 模式只对 100% 确定的合法顶层 JSON 对象（`depth == 0`、`esc_key == 0`、顶层 `hookEventName` 非 `"SessionStart"`、且存在顶层 `invocationNum` 且值既非 `0` 也非 `null`）直接短路输出 `{}`；遇到任何转义键、截断、超 64KB 或模糊格式时一律放行给后续 `python3` 完整解析，确保零误杀。
3. **跨宿主与冷启动红线**：
   - 全程保持 Bash 3.2 兼容与 `PYTHONDONTWRITEBYTECODE=1` / `python3 -B`，禁止产生 `__pycache__`。
   - 不变更 `interface.json`（保持 `1.29`）与 `hooks.json` 入口命令签名。

## 不做什么

- 不把 Claude Code / Codex 的 `phase-guard.sh` 与 `agy-phase-guard.sh` 合并为单文件以致破坏现有宿主参数协议，而是保持轻薄适配层加内部直出开关 `SPEC_GUARD_AGY_OUTPUT=1`。
- 不修改 `interface.json` 版本号或既有外部 CLI/JSON 契约字段。

## 成功标准

- **S1（零二次包装进程）**：`agy-phase-guard.sh` 不再包含 `CONVERTED` 二次 `python3` 转换块，经 `SPEC_GUARD_AGY_OUTPUT=1` 直接输出合法 AGY `injectSteps` JSON。
- **S2（非零 `invocationNum` 零 Python 短路）**：通过 `python3` 计数桩实测，AGY `PreInvocation` 携带 `invocationNum=1` 时 `agy-phase-guard.sh` 输出 `{}` 且 `python3` 调用次数为 `0`。
- **S3（全回归与零破坏）**：`scripts/validate.sh`、`tests/test-phase-guard.sh`、`tests/test-verify-artifacts.sh` 与 `tests/test-agy-hook-entry.sh` 全部通过，Claude/Codex `hookSpecificOutput` 完全不变且冷启动零 `__pycache__`。

## 待定问题

- 无（已随 Stage 3A 纳入实施与验收）。
