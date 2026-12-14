#!/usr/bin/env bash
# Read-only guidance for the local multi-spec convention.
set -u
export PYTHONDONTWRITEBYTECODE=1

# 触发事件由 hooks.json 的注册处用参数告诉本脚本（compact-phase-injection）：SessionStart 一项只在上下文压缩后触发；
# 不带参数或其他值一律按 UserPromptSubmit，输出与改前逐字相同。
# open-commitments：另一项 SessionStart（会话开始与清空后）带第二个参数 fresh，只出账本读回提醒，见下面的 fresh_out。
FRESH=""
case "${1:-}" in
  SessionStart) EVENT=SessionStart; [ "${2:-}" != fresh ] || FRESH=1 ;;
  *) EVENT=UserPromptSubmit ;;
esac

# 只用 bash 内建取脚本目录：本 hook 只能依赖 bash、git 与 python3。
case "${BASH_SOURCE[0]}" in */*) HOOKDIR="${BASH_SOURCE[0]%/*}" ;; *) HOOKDIR=. ;; esac
HOOKDIR="$(cd "$HOOKDIR" && pwd)"
# Claude Code 提供 CLAUDE_PROJECT_DIR；Codex 不提供，并在会话目录里运行 hook。
# 从仓库子目录启动时按 git 仓库根目录判断激活，不在仓库里时才用当前目录。
if [ -n "${CLAUDE_PROJECT_DIR:-}" ]; then
  ROOT="$CLAUDE_PROJECT_DIR"
else
  ROOT="$(git rev-parse --show-toplevel 2>/dev/null)" || ROOT=""
  [ -n "$ROOT" ] || ROOT="$(pwd)"
fi
# 激活信号必须是本插件写下的：独占一行的声明块标记（与 managed-block.py 相同），或含
# activeModule 的 state.json。正文里提到标记不算。注意判据是纯文本匹配：别的工具若在自己的
# .agent/state.json 里也用 activeModule 这个键（包括嵌套位置），同样会激活——比此前那条按值匹配
# 的判据宽。代价有限：本 hook 只读文件并打印阶段，不写任何东西。
# activeModule 是本插件写这个文件的唯一理由，所以它是准确的激活证据；此前判据用的
# `tracker` 字段已随远端 tracker 模式退役（docs/retirements/state-tracker-field.md）。
# 逐行匹配只用 bash 内建（不依赖 grep；审查 F12）：$2 是扩展正则，读不到文件即不匹配。
file_has_line() {  # $1=文件 $2=正则
  local line pattern="$2"
  [ -f "$1" ] && [ -r "$1" ] || return 1
  while IFS= read -r line || [ -n "$line" ]; do
    [[ $line =~ $pattern ]] && return 0
  done < "$1"
  return 1
}

has_block() {  # $1=目录，默认当前目录
  file_has_line "${1:-.}/CLAUDE.md" '^[[:space:]]*<!-- BEGIN:agent-skills-convention -->[[:space:]]*$' ||
    file_has_line "${1:-.}/AGENTS.md" '^[[:space:]]*<!-- BEGIN:spec-guard-codex-convention -->[[:space:]]*$' ||
    file_has_line "${1:-.}/AGENTS.md" '^[[:space:]]*<!-- BEGIN:spec-guard -->[[:space:]]*$'
}

has_state() {  # $1=目录，默认当前目录
  file_has_line "${1:-.}/.agent/state.json" '"activeModule"[[:space:]]*:'
}

_jp_ws() {
  local ch=""
  while [ "$_JP_POS" -lt "$_JP_LEN" ]; do
    ch="${_JP_S:_JP_POS:1}"
    case "$ch" in
      ' '|$'\t'|$'\n'|$'\r') _JP_POS=$((_JP_POS + 1)) ;;
      *) break ;;
    esac
  done
}

_jp_str() {
  local ch="" esc="" hex="" oct="" dec="" cp=0
  [ "${_JP_S:_JP_POS:1}" = '"' ] || return 1
  _JP_POS=$((_JP_POS + 1))
  _JP_TOK=""
  while [ "$_JP_POS" -lt "$_JP_LEN" ]; do
    ch="${_JP_S:_JP_POS:1}"
    if [ "$ch" = '"' ]; then
      _JP_POS=$((_JP_POS + 1))
      return 0
    fi
    if [ "$ch" = '\' ]; then
      _JP_POS=$((_JP_POS + 1))
      [ "$_JP_POS" -lt "$_JP_LEN" ] || return 1
      esc="${_JP_S:_JP_POS:1}"
      case "$esc" in
        '"') _JP_TOK="${_JP_TOK}"'"'; _JP_POS=$((_JP_POS + 1)) ;;
        '\') _JP_TOK="${_JP_TOK}\\"; _JP_POS=$((_JP_POS + 1)) ;;
        '/') _JP_TOK="${_JP_TOK}/"; _JP_POS=$((_JP_POS + 1)) ;;
        b|f|n|r|t) _JP_TOK="${_JP_TOK}\\${esc}"; _JP_POS=$((_JP_POS + 1)) ;;
        u)
          hex="${_JP_S:$((_JP_POS + 1)):4}"
          [[ $hex =~ ^[0-9a-fA-F]{4}$ ]] || return 1
          cp=$((16#$hex))
          if [ "$cp" -ge 32 ] && [ "$cp" -le 126 ]; then
            printf -v oct '%03o' "$cp"
            printf -v dec "\\$oct"
            _JP_TOK="${_JP_TOK}${dec}"
          else
            _JP_TOK="${_JP_TOK}\\u${hex}"
          fi
          _JP_POS=$((_JP_POS + 5))
          ;;
        *) return 1 ;;
      esac
      continue
    fi
    case "$ch" in
      [[:cntrl:]]) return 1 ;;
    esac
    _JP_TOK="${_JP_TOK}${ch}"
    _JP_POS=$((_JP_POS + 1))
  done
  return 1
}

_jp_digits() {
  local d=0 ch=""
  while [ "$_JP_POS" -lt "$_JP_LEN" ]; do
    ch="${_JP_S:_JP_POS:1}"
    case "$ch" in
      [0-9]) _JP_LAST_VAL="${_JP_LAST_VAL}${ch}"; _JP_POS=$((_JP_POS + 1)); d=1 ;;
      *) break ;;
    esac
  done
  [ "$d" -eq 1 ]
}

_jp_num() {
  local ch=""
  _JP_LAST_VAL=""
  if [ "${_JP_S:_JP_POS:1}" = '-' ]; then
    _JP_LAST_VAL="-"
    _JP_POS=$((_JP_POS + 1))
  fi
  [ "$_JP_POS" -lt "$_JP_LEN" ] || return 1
  ch="${_JP_S:_JP_POS:1}"
  if [ "$ch" = '0' ]; then
    _JP_LAST_VAL="${_JP_LAST_VAL}0"
    _JP_POS=$((_JP_POS + 1))
  elif [[ $ch =~ ^[1-9]$ ]]; then
    _jp_digits || return 1
  else
    return 1
  fi
  if [ "${_JP_S:_JP_POS:1}" = '.' ]; then
    _JP_LAST_VAL="${_JP_LAST_VAL}."
    _JP_POS=$((_JP_POS + 1))
    _jp_digits || return 1
  fi
  ch="${_JP_S:_JP_POS:1}"
  if [ "$ch" = 'e' ] || [ "$ch" = 'E' ]; then
    _JP_LAST_VAL="${_JP_LAST_VAL}${ch}"
    _JP_POS=$((_JP_POS + 1))
    ch="${_JP_S:_JP_POS:1}"
    if [ "$ch" = '+' ] || [ "$ch" = '-' ]; then
      _JP_LAST_VAL="${_JP_LAST_VAL}${ch}"
      _JP_POS=$((_JP_POS + 1))
    fi
    _jp_digits || return 1
  fi
  _JP_LAST_TYPE="num"
  return 0
}

_jp_num_is_one() {
  local s="$1" mant="" exp_str="" exp=0 sign=1 ed="" int_p="" frac_p="" digits="" lead=0 dec_pos=0
  case "$s" in
    -*) return 1 ;;
  esac
  case "$s" in
    *e*) mant="${s%%e*}"; exp_str="${s#*e}" ;;
    *E*) mant="${s%%E*}"; exp_str="${s#*E}" ;;
    *) mant="$s" ;;
  esac
  if [ -n "$exp_str" ]; then
    case "$exp_str" in
      +*) ed="${exp_str#+}" ;;
      -*) sign=-1; ed="${exp_str#-}" ;;
      *) ed="$exp_str" ;;
    esac
    while :; do
      case "$ed" in
        0?*) ed="${ed#0}" ;;
        *) break ;;
      esac
    done
    [ -n "$ed" ] && [ "${#ed}" -le 6 ] || return 1
    exp=$((sign * ed))
  fi
  case "$mant" in
    *.*) int_p="${mant%%.*}"; frac_p="${mant#*.}" ;;
    *) int_p="$mant"; frac_p="" ;;
  esac
  digits="${int_p}${frac_p}"
  dec_pos=$(( ${#int_p} + exp ))
  while :; do
    case "$digits" in
      0*) digits="${digits#0}"; lead=$((lead + 1)) ;;
      *) break ;;
    esac
  done
  while :; do
    case "$digits" in
      *0) digits="${digits%0}" ;;
      *) break ;;
    esac
  done
  [ "$digits" = "1" ] && [ $((dec_pos - lead)) -eq 1 ]
}

_jp_val() {
  local ch="" k=""
  _jp_ws
  [ "$_JP_POS" -lt "$_JP_LEN" ] || return 1
  ch="${_JP_S:_JP_POS:1}"
  case "$ch" in
    '"')
      _jp_str || return 1
      _JP_LAST_TYPE="str"
      _JP_LAST_VAL="$_JP_TOK"
      return 0
      ;;
    '{')
      [ "$_JP_DEPTH" -lt 64 ] || return 1
      _JP_DEPTH=$((_JP_DEPTH + 1))
      _JP_POS=$((_JP_POS + 1))
      _jp_ws
      if [ "${_JP_S:_JP_POS:1}" = '}' ]; then
        _JP_POS=$((_JP_POS + 1))
        _JP_DEPTH=$((_JP_DEPTH - 1))
        _JP_LAST_TYPE="obj"
        _JP_LAST_VAL=""
        return 0
      fi
      while :; do
        _jp_ws
        _jp_str || { _JP_DEPTH=$((_JP_DEPTH - 1)); return 1; }
        k="$_JP_TOK"
        _jp_ws
        [ "${_JP_S:_JP_POS:1}" = ':' ] || { _JP_DEPTH=$((_JP_DEPTH - 1)); return 1; }
        _JP_POS=$((_JP_POS + 1))
        _jp_val || { _JP_DEPTH=$((_JP_DEPTH - 1)); return 1; }
        _jp_ws
        ch="${_JP_S:_JP_POS:1}"
        if [ "$ch" = ',' ]; then
          _JP_POS=$((_JP_POS + 1))
          continue
        elif [ "$ch" = '}' ]; then
          _JP_POS=$((_JP_POS + 1))
          _JP_DEPTH=$((_JP_DEPTH - 1))
          _JP_LAST_TYPE="obj"
          _JP_LAST_VAL=""
          return 0
        else
          _JP_DEPTH=$((_JP_DEPTH - 1))
          return 1
        fi
      done
      ;;
    '[')
      [ "$_JP_DEPTH" -lt 64 ] || return 1
      _JP_DEPTH=$((_JP_DEPTH + 1))
      _JP_POS=$((_JP_POS + 1))
      _jp_ws
      if [ "${_JP_S:_JP_POS:1}" = ']' ]; then
        _JP_POS=$((_JP_POS + 1))
        _JP_DEPTH=$((_JP_DEPTH - 1))
        _JP_LAST_TYPE="arr"
        _JP_LAST_VAL=""
        return 0
      fi
      while :; do
        _jp_val || { _JP_DEPTH=$((_JP_DEPTH - 1)); return 1; }
        _jp_ws
        ch="${_JP_S:_JP_POS:1}"
        if [ "$ch" = ',' ]; then
          _JP_POS=$((_JP_POS + 1))
          continue
        elif [ "$ch" = ']' ]; then
          _JP_POS=$((_JP_POS + 1))
          _JP_DEPTH=$((_JP_DEPTH - 1))
          _JP_LAST_TYPE="arr"
          _JP_LAST_VAL=""
          return 0
        else
          _JP_DEPTH=$((_JP_DEPTH - 1))
          return 1
        fi
      done
      ;;
    t)
      [ "${_JP_S:_JP_POS:4}" = "true" ] || return 1
      _JP_POS=$((_JP_POS + 4)); _JP_LAST_TYPE="lit"; _JP_LAST_VAL="true"; return 0 ;;
    f)
      [ "${_JP_S:_JP_POS:5}" = "false" ] || return 1
      _JP_POS=$((_JP_POS + 5)); _JP_LAST_TYPE="lit"; _JP_LAST_VAL="false"; return 0 ;;
    n)
      [ "${_JP_S:_JP_POS:4}" = "null" ] || return 1
      _JP_POS=$((_JP_POS + 4)); _JP_LAST_TYPE="lit"; _JP_LAST_VAL="null"; return 0 ;;
    -|0|1|2|3|4|5|6|7|8|9)
      _jp_num || return 1
      return 0
      ;;
    *) return 1 ;;
  esac
}

_read_config_v1_bash_fallback() {  # $1=raw_json $2=key $3=allow_regex
  _JP_S="$1"
  _JP_POS=0
  _JP_LEN=${#_JP_S}
  _JP_DEPTH=0
  _JP_LAST_TYPE=""
  _JP_LAST_VAL=""
  _JP_TOK=""
  local target="$2" allow="$3" ver_ok=0 key_val="" ch="" k=""
  _jp_ws
  [ "${_JP_S:_JP_POS:1}" = '{' ] || return 0
  _JP_POS=$((_JP_POS + 1))
  _jp_ws
  if [ "${_JP_S:_JP_POS:1}" = '}' ]; then
    _JP_POS=$((_JP_POS + 1))
    _jp_ws
    return 0
  fi
  while :; do
    _jp_ws
    _jp_str || return 0
    k="$_JP_TOK"
    _jp_ws
    [ "${_JP_S:_JP_POS:1}" = ':' ] || return 0
    _JP_POS=$((_JP_POS + 1))
    _jp_val || return 0
    if [ "$k" = "version" ]; then
      if [ "$_JP_LAST_TYPE" = "num" ] && _jp_num_is_one "$_JP_LAST_VAL"; then
        ver_ok=1
      else
        ver_ok=0
      fi
    elif [ "$k" = "$target" ]; then
      if [ "$_JP_LAST_TYPE" = "str" ] && [[ $_JP_LAST_VAL =~ ^(${allow})$ ]]; then
        key_val="$_JP_LAST_VAL"
      else
        key_val=""
      fi
    fi
    _jp_ws
    ch="${_JP_S:_JP_POS:1}"
    if [ "$ch" = ',' ]; then
      _JP_POS=$((_JP_POS + 1))
      continue
    elif [ "$ch" = '}' ]; then
      _JP_POS=$((_JP_POS + 1))
      break
    else
      return 0
    fi
  done
  _jp_ws
  [ "$_JP_POS" -eq "$_JP_LEN" ] || return 0
  [ "$ver_ok" -eq 1 ] && [ -n "$key_val" ] && printf '%s' "$key_val"
  return 0
}

_read_config_v1_str() {  # $1=项目目录 $2=键名 $3=允许值正则(竖线分隔)
  local root="${1:-.}" cfg="${1:-.}/.agent/config.json" key="$2" allow="$3"
  [ -f "$cfg" ] && [ ! -L "$cfg" ] && [ ! -L "${root}/.agent" ] && [ -r "$cfg" ] || return 0
  local flat="" line="" n=0 nl=$'\n'
  while :; do
    if IFS= read -r line; then
      flat="${flat}${line}${nl}"
      n=$((n + ${#line} + 1))
    elif [ -n "$line" ]; then
      flat="${flat}${line}"
      n=$((n + ${#line}))
    else
      break
    fi
    [ "$n" -le 65536 ] || { flat=""; break; }
  done < "$cfg"
  [ -n "$flat" ] || return 0
  local trimmed="$flat" inner="" rest=""
  while :; do
    case "$trimmed" in
      ' '*|$'\t'*|$'\n'*|$'\r'*) trimmed="${trimmed#?}" ;;
      *) break ;;
    esac
  done
  while :; do
    case "$trimmed" in
      *' '|*$'\t'|*$'\n'|*$'\r') trimmed="${trimmed%?}" ;;
      *) break ;;
    esac
  done
  case "$trimmed" in
    *\\*) ;;
    '{'*'}')
      inner="${trimmed#\{}"
      local ws=$' \t\n\r'
      local json_val='("[^"\\[:cntrl:]]*"|-?(0|[1-9][0-9]*)|true|false|null)'
      local json_pair="\"[^\"\\\\[:cntrl:]]+\"[${ws}]*:[${ws}]*${json_val}"
      local json_flat="^\{[${ws}]*(${json_pair}([${ws}]*,[${ws}]*${json_pair})*)?[${ws}]*\}$"
      if [[ $inner != *'{'* && $trimmed != *'['* && $trimmed =~ $json_flat ]]; then
        local re_v1="[\\{,][${ws}]*\"version\"[${ws}]*:[${ws}]*1[${ws}]*[,}]"
        local re_key="[\\{,][${ws}]*\"${key}\"[${ws}]*:[${ws}]*\"(${allow})\"[${ws}]*[,}]"
        local dup=0
        case "$trimmed" in *'"version"'*) ;; *) return 0 ;; esac
        rest="${trimmed#*\"version\"}"
        case "$rest" in *'"version"'*) dup=1 ;; esac
        if [ "$dup" -eq 0 ]; then
          [[ $trimmed =~ $re_v1 ]] || return 0
          case "$trimmed" in *"\"${key}\""*) ;; *) return 0 ;; esac
          rest="${trimmed#*\"${key}\"}"
          case "$rest" in *"\"${key}\""*) dup=1 ;; esac
          if [ "$dup" -eq 0 ]; then
            if [[ $trimmed =~ $re_key ]]; then
              printf '%s' "${BASH_REMATCH[1]}"
            fi
            return 0
          fi
        fi
      fi ;;
  esac
  _read_config_v1_bash_fallback "$trimmed" "$key" "$allow"
}

config_workflow() {  # $1=目录；输出 off/strict/lite 或空
  _read_config_v1_str "${1:-.}" "workflow" "off|strict|lite"
}

has_workflow() {  # $1=目录，默认当前目录
  local d="${1:-.}" wf
  wf="$(config_workflow "$d")"
  case "$wf" in
    off) return 1 ;;
    strict|lite) return 0 ;;
  esac
  has_block "$d" || has_state "$d"
}

_norm_bridge_env() {
  local v="${SPEC_GUARD_SKILL_BRIDGE:-}"
  while :; do
    case "$v" in
      ' '*|$'\t'*|$'\n'*|$'\r'*) v="${v#?}" ;;
      *) break ;;
    esac
  done
  while :; do
    case "$v" in
      *' '|*$'\t'|*$'\n'|*$'\r') v="${v%?}" ;;
      *) break ;;
    esac
  done
  case "$v" in
    [aA][uU][tT][oO]) printf '%s' "auto" ;;
    [oO][fF][fF]) printf '%s' "off" ;;
    [pP][iI][pP][eE][lL][iI][nN][eE]-[oO][nN][lL][yY]) printf '%s' "pipeline-only" ;;
  esac
}

spot_env_disabled() {
  case "$(_norm_bridge_env)" in
    off|pipeline-only) return 0 ;;
  esac
  return 1
}

config_skill_bridge_disabled() {  # $1=目录；在 .agent/config.json 为 valid v1 且 skillBridge=off|pipeline-only 时返回 0
  case "$(_read_config_v1_str "${1:-.}" "skillBridge" "off|pipeline-only|auto")" in
    off|pipeline-only) return 0 ;;
  esac
  return 1
}

_dir_has_skill_md() {
  local d="$1" _e
  [ -d "$d" ] || return 1
  for _e in "$d"/*; do
    [ -f "$_e/SKILL.md" ] && return 0
  done
  return 1
}

_agy_has_agent_skills_plugin() {
  local plugins_dir="$1" _p
  [ -d "$plugins_dir" ] || return 1
  for _p in "$plugins_dir"/*; do
    [ -d "$_p" ] || continue
    if [ -f "$_p/plugin.json" ] && [ ! -L "$_p/plugin.json" ] && file_has_line "$_p/plugin.json" '"agent-skills"'; then
      return 0
    fi
    if [ -f "$_p/.antigravity-plugin/plugin.json" ] && [ ! -L "$_p/.antigravity-plugin/plugin.json" ] && \
       file_has_line "$_p/.antigravity-plugin/plugin.json" '"agent-skills"'; then
      return 0
    fi
  done
  return 1
}

host_has_agent_skills_candidate() {  # $1=proj $2=host_hint
  local proj="${1:-.}" h="${2:-auto}"
  local shared="${AGENTS_SKILLS_DIR:-$HOME/.agents/skills}"
  _dir_has_skill_md "$shared" && return 0
  _dir_has_skill_md "$proj/.agents/skills" && return 0
  if [ "$h" = claude ] || [ "$h" = auto ]; then
    local chome="${CLAUDE_CONFIG_DIR:-$HOME/.claude}"
    if [ -f "$chome/plugins/installed_plugins.json" ] && [ ! -L "$chome/plugins/installed_plugins.json" ] && \
       file_has_line "$chome/plugins/installed_plugins.json" 'agent-skills'; then
      return 0
    fi
    _dir_has_skill_md "$chome/skills" && return 0
    _dir_has_skill_md "$proj/.claude/skills" && return 0
  fi
  if [ "$h" = codex ] || [ "$h" = auto ]; then
    local xhome="${CODEX_HOME:-$HOME/.codex}"
    if [ -f "$xhome/config.toml" ] && [ ! -L "$xhome/config.toml" ] && \
       file_has_line "$xhome/config.toml" 'agent-skills'; then
      return 0
    fi
    _dir_has_skill_md "$xhome/skills" && return 0
    _dir_has_skill_md "$proj/.codex/skills" && return 0
  fi
  if [ "$h" = agy ] || [ "$h" = auto ]; then
    local ahome="${ANTIGRAVITY_CONFIG_DIR:-$HOME/.gemini/config}"
    _agy_has_agent_skills_plugin "$ahome/plugins" && return 0
  fi
  return 1
}

raw_may_match_spot() {
  [ "$EVENT" = UserPromptSubmit ] || return 1
  spot_env_disabled && return 1
  [ -z "${RAW_MORE:-}" ] || return 0
  local payload="${RAW:-${HOOK_INPUT:-}}"
  case "$payload" in *'\'*) return 0 ;; esac
  local p_re='"prompt"[[:space:]]*:[[:space:]]*"([^"\\]*)"'
  local l_re='"lastUserInput"[[:space:]]*:[[:space:]]*"([^"\\]*)"'
  case "$payload" in
    *'"prompt"'*|*'"lastUserInput"'*) ;;
    *) return 1 ;;
  esac
  local val="" matched="" rest=""
  if [[ $payload =~ $p_re ]]; then
    val="${BASH_REMATCH[1]}"; matched=1
    rest="${payload#*\"prompt\"}"
    case "$rest" in *'"prompt"'*) return 0 ;; esac
  elif [[ $payload =~ $l_re ]]; then
    val="${BASH_REMATCH[1]}"; matched=1
    rest="${payload#*\"lastUserInput\"}"
    case "$rest" in *'"lastUserInput"'*) return 0 ;; esac
  fi
  if [ -n "$matched" ]; then
    [ "${#val}" -gt 3 ] || return 1
  fi
  return 0
}

spot_host_hint() {
  local payload="${RAW:-${HOOK_INPUT:-}}"
  case "${SPEC_GUARD_HOST:-}" in
    claude|codex|agy) printf '%s' "$SPEC_GUARD_HOST"; return 0 ;;
  esac
  case "$payload" in
    *'"turn_id"'*) printf '%s' "codex"; return 0 ;;
    *'"invocationNum"'*|*'"lastUserInput"'*|*'"workspacePaths"'*) printf '%s' "agy"; return 0 ;;
  esac
  if [ -n "${CLAUDE_PROJECT_DIR:-}" ]; then printf '%s' "claude"
  elif [ -n "${PLUGIN_ROOT:-}" ]; then printf '%s' "codex"
  else printf '%s' "auto"; fi
}

_extract_prompt_for_prefilter() {  # $1=raw hook json; sets _PF_TEXT, returns 1 only when concept-question or routine excluded
  local payload="${1:-}"
  _PF_TEXT="${1:-}"
  local p_re='"prompt"[[:space:]]*:[[:space:]]*"([^"\\]*)"'
  local l_re='"lastUserInput"[[:space:]]*:[[:space:]]*"([^"\\]*)"'
  local pu_re='"prompt"[[:space:]]*:[[:space:]]*"([^"]*)"'
  local lu_re='"lastUserInput"[[:space:]]*:[[:space:]]*"([^"]*)"'
  if [[ $payload =~ $p_re ]]; then
    _PF_TEXT="${BASH_REMATCH[1]}"
  elif [[ $payload =~ $l_re ]]; then
    _PF_TEXT="${BASH_REMATCH[1]}"
  elif [[ $payload =~ $pu_re ]]; then
    _PF_TEXT="${BASH_REMATCH[1]}"
    case "$_PF_TEXT" in *'\') _PF_TEXT=""; return 0 ;; esac
  elif [[ $payload =~ $lu_re ]]; then
    _PF_TEXT="${BASH_REMATCH[1]}"
    case "$_PF_TEXT" in *'\') _PF_TEXT=""; return 0 ;; esac
  fi
  case "$_PF_TEXT" in
    *'\u'*)
      local ut_pfx='^(请|\\[uU]8[bB][fF]7|帮我|\\[uU]5[eE]2[eE]\\[uU]6211|帮忙|\\[uU]5[eE]2[eE]\\[uU]5[fF][dD]9|先|\\[uU]5148|[[:space:]])*'
      local ut_core='(跑一下单测|\\[uU]8[dD][dD]1\\[uU]4[eE]00\\[uU]4[eE]0[bB]\\[uU]5355\\[uU]6[dD]4[bB]|跑单测|\\[uU]8[dD][dD]1\\[uU]5355\\[uU]6[dD]4[bB]|单元测试|\\[uU]5355\\[uU]5143\\[uU]6[dD]4[bB]\\[uU]8[bB][dD]5|代码格式化|\\[uU]4[eE][eE]3\\[uU]7801\\[uU]683[cC]\\[uU]5[fF]0[fF]\\[uU]5316|[uU][nN][iI][tT][[:space:]]*[tT][eE][sS][tT][sS]?|git[[:space:]]+(commit|push|rebase|merge|status|diff)|lint[[:space:]]+fix)'
      local ut_sfx='(。|\\[uU]3002|[[:space:].!?])*$'
      local ut_re="${ut_pfx}${ut_core}${ut_sfx}"
      if [[ $_PF_TEXT =~ $ut_re ]]; then
        return 1
      fi
      _PF_TEXT=""
      return 0
      ;;
  esac
  case "$_PF_TEXT" in
    *什么是*|*什么叫*|*解释一下*|*解释下*|*介绍一下*|*介绍下*|*说明一下*|*说明下*|*讲讲*|*科普一下*|*[wW][hH][aA][tT]' '[iI][sS]*|*[wW][hH][aA][tT]' '[aA][rR][eE]*|*[eE][xX][pP][lL][aA][iI][nN]*|*[tT][eE][lL][lL]' '[mM][eE]' '[aA][bB][oO][uU][tT]*)
      case "$_PF_TEXT" in
        *排查*|*检查*|*修*|*改*|*配置*|*打开*|*调试*|*定位*|*怎么*|*[dD][eE][bB][uU][gG]*|*[cC][hH][eE][cC][kK]*|*[fF][iI][xX]*|*[oO][pP][eE][nN]*) ;;
        *) return 1 ;;
      esac ;;
  esac
  return 0
}

raw_may_match_capability() {  # $1=raw hook json; pure bash 3.2 prefilter for sensory tools
  local _PF_TEXT=""
  _extract_prompt_for_prefilter "${1:-}" || return 1
  [ -n "$_PF_TEXT" ] || return 0
  case "$_PF_TEXT" in
    *[cC][hH][rR][oO][mM][eE]*|*浏览器*|*[sS][sS][oO]*|*[pP][lL][aA][yY][wW][rR][iI][gG][hH][tT]*|*标签页*|*控制台*|*[cC][oO][nN][sS][oO][lL][eE]*|*[nN][eE][tT][wW][oO][rR][kK]*|*网络请求*|*白屏*|*黑屏*|*[dD][eE][vV][tT][oO][oO][lL][sS]*|*[dD][oO][mM]*|*计算样式*|*样式错乱*|*页面报错*|*渲染异常*|*堆快照*|*[lL][cC][pP]*|*电脑*|*桌面*|*[mM][aA][cC]*|*系统设置*|*[fF][iI][nN][dD][eE][rR]*|*原生*|*弹窗*|*对话框*|*[pP][eE][eE][kK][aA][bB][oO][oO]*|*[gG][uU][iI]*|*[dD][eE][sS][kK][tT][oO][pP]*|*[lL][oO][cC][aA][lL][hH][oO][sS][tT]*|*127.0.0.1*|*本地页面*|*本地前端*|*本地预览*|*本地站点*|*本地服务*|*静态页*|*公开页*|*公开网站*|*网页效果*|*页面样式*|*官方文档*|*[oO][fF][fF][iI][cC][iI][aA][lL]*[dD][oO][cC][sS]*|*[cC][oO][nN][tT][eE][xX][tT]7*|*[lL][iI][bB][rR][aA][rR][yY]*[dD][oO][cC][sS]*|*最新版本*|*升级用法*|*签名*)
      return 0 ;;
  esac
  return 1
}

raw_may_match_sensing() {  # $1=raw hook json; pure bash 3.2 prefilter for V2 domain/tool sensing
  local _PF_TEXT=""
  _extract_prompt_for_prefilter "${1:-}" || return 1
  [ -n "$_PF_TEXT" ] || return 0
  case "$_PF_TEXT" in
    *跑一下单测*|*跑单测*|*单元测试*|*[uU][nN][iI][tT]' '[tT][eE][sS][tT]*|*[uU][nN][iI][tT][tT][eE][sS][tT]*|*git\ commit*|*git\ push*|*git\ rebase*|*git\ merge*|*git\ status*|*git\ diff*|*代码格式化*|*lint\ fix*)
      return 1 ;;
  esac
  case "$_PF_TEXT" in
    *有没有*|*推荐*|*用什么*|*找个*|*找一下*|*安装*|*装个*|*装一个*|*接入*|*集成*|*连接*|*[rR][eE][cC][oO][mM][mM][eE][nN][dD]*|*[iI][nN][sS][tT][aA][lL][lL]*|*[iI][nN][tT][eE][gG][rR][aA][tT][eE]*|*[cC][oO][nN][nN][eE][cC][tT]*|*[wW][hH][iI][cC][hH]*|*[aA][nN][yY]*) ;;
    *) return 1 ;;
  esac
  if [[ $_PF_TEXT =~ (^|[^A-Za-z0-9_])([gG][hH])($|[^A-Za-z0-9_]) ]]; then
    return 0
  fi
  case "$_PF_TEXT" in
    *[mM][cC][pP]*|*插件*|*[pP][lL][uU][gG][iI][nN]*|*[sS][kK][iI][lL][lL]*|*[cC][lL][iI]*|*开源*|*轮子*|*工具*|*[tT][oO][oO][lL]*|*[oO][pP][eE][nN]*[sS][oO][uU][rR][cC][eE]*|*[cC][lL][oO][uU][dD][fF][lL][aA][rR][eE]*|*[wW][rR][aA][nN][gG][lL][eE][rR]*|*[wW][oO][rR][kK][eE][rR][sS]*|*[fF][iI][gG][mM][aA]*|*设计稿*|*[lL][iI][nN][eE][aA][rR]*|*[sS][uU][pP][aA][bB][aA][sS][eE]*|*[vV][eE][rR][cC][eE][lL]*|*[nN][eE][tT][lL][iI][fF][yY]*|*[sS][tT][rR][iI][pP][eE]*|*[dD][oO][cC][kK][eE][rR]*|*容器镜像*|*[kK][uU][bB][eE][cC][tT][lL]*|*[kK][uU][bB][eE][rR][nN][eE][tT][eE][sS]*|*[kK]8[sS]*|*集群*|*[aA][nN][dD][rR][oO][iI][dD]*|*安卓*|*模拟器*|*真机*|*[aA][dD][bB]*|*[nN][oO][tT][iI][oO][nN]*|*[pP][oO][sS][tT][gG][rR][eE][sS]*|*[pP][sS][qQ][lL]*|*[gG][oO][oO][gG][lL][eE]*[dD][oO][cC][sS]*|*[gG][oO][oO][gG][lL][eE]*[dD][rR][iI][vV][eE]*|*[gG][oO][oO][gG][lL][eE]*[sS][hH][eE][eE][tT][sS]*|*[gG][dD][oO][cC][sS]*|*[gG][dD][rR][iI][vV][eE]*|*[gG][sS][hH][eE][eE][tT][sS]*|*[gG][mM][aA][iI][lL]*|*[gG][iI][tT][hH][uU][bB]*|*[gG][iI][tT][lL][aA][bB]*|*[gG][lL][aA][bB]*)
      return 0 ;;
  esac
  return 1
}

has_adopted_learned_tools() {  # pure bash 3.2 bounded regular-file check for local adopted tools
  local sroot="${SPEC_GUARD_STATE_DIR:-$HOME/.spec-guard}"
  [ -n "$sroot" ] && [ -d "$sroot" ] && [ ! -L "$sroot" ] || return 1
  local ldir="${sroot}/learned-tools"
  [ -d "$ldir" ] && [ ! -L "$ldir" ] || return 1
  local f="${ldir}/tools.json"
  [ -f "$f" ] && [ ! -L "$f" ] && [ -r "$f" ] || return 1
  local line count=0
  while IFS= read -r line || [ -n "$line" ]; do
    case "$line" in
      *'"adopted"'*) return 0 ;;
    esac
    count=$((count + 1))
    [ "$count" -lt 1500 ] || return 1
  done < "$f"
  return 1
}

raw_may_match_distill() {  # $1=raw hook json; pure bash 3.2 zero-subprocess prefilter for V3 distillation
  local _PF_TEXT=""
  _extract_prompt_for_prefilter "${1:-}" || return 1
  [ -n "$_PF_TEXT" ] || return 0
  case "$_PF_TEXT" in
    *跑一下单测*|*跑单测*|*单元测试*|*[uU][nN][iI][tT]' '[tT][eE][sS][tT]*|*[uU][nN][iI][tT][tT][eE][sS][tT]*|*git\ commit*|*git\ push*|*git\ rebase*|*git\ merge*|*git\ status*|*git\ diff*|*代码格式化*|*lint\ fix*)
      return 1 ;;
  esac
  case "$_PF_TEXT" in
    *踩*坑*|*沉淀*|*复盘*|*总反复*|*老出错*|*老是出错*|*第[二三四五两]次*|*每次都*|*反复*|*重复*|*试错*|*绕弯*|*折腾*|*记住这个坑*|*总结成*|*整理成*|*固化成*|*写成*SOP*|*写成*sop*|*写成*Skill*|*写成*skill*|*写成*脚本*|*[dD][iI][sS][tT][iI][lL][lL]*|*[rR][uU][nN][bB][oO][oO][kK]*|*[pP][oO][sS][tT][mM][oO][rR][tT][eE][mM]*)
      return 0 ;;
  esac
  return 1
}

_hook_is_plan_mode() {
  case "${SPEC_GUARD_PERMISSION_MODE:-}" in
    plan) return 0 ;;
  esac
  local payload="${1:-}" re='"permission_mode"[[:space:]]*:[[:space:]]*"plan"'
  [[ $payload =~ $re ]]
}

run_spot_only() {  # $1=目标项目目录 $2=hook输入
  [ -n "${2:-}" ] || return 0
  local proj="${1:-.}" shost
  case "$(_norm_bridge_env)" in
    auto) ;;
    *) config_skill_bridge_disabled "$proj" && return 0 ;;
  esac
  shost="$(spot_host_hint)"
  host_has_agent_skills_candidate "$proj" "$shost" || raw_may_match_capability "$2" || raw_may_match_sensing "$2" || has_adopted_learned_tools || raw_may_match_distill "$2" || return 0
  command -v python3 >/dev/null 2>&1 || return 0
  printf '%s' "$2" | python3 -B "$HOOKDIR/skill_router.py" spot --project "$proj" --host "$shost" --hook-input --hook-output 2>/dev/null || true
}

has_link() {  # $1=目录，默认当前目录
  [ -e "${1:-.}/.agent/spec-guard-link.json" ] || [ -L "${1:-.}/.agent/spec-guard-link.json" ]
}

# ledger-standalone-reminder（D11）：本地事项账本不是激活信号，但有它时即使没启用约定也出三处账本提醒（见 LEDGER_ONLY）。
has_ledger() {  # $1=目录，默认当前目录
  [ -f "${1:-.}/.epiq/project.json" ]
}

# fact-fixes：启动 python3 之前先在 bash 里判断 hook 输入可能指向的两个根目录（宿主给的 ROOT、输入 cwd 所在 git 仓库）
# 是否都没有激活信号与指向文件；拿得准都没有时返回 0，调用方直接静默退出。bash 的 read 从管道逐字节读，大输入很慢，
# 所以只读前 64KB（RAW_MORE=1 表示后面还有，包括 1 秒内没读完）：没读完、cwd 不是不含转义的普通字符串、或出现不止一次，都算拿不准
# （返回 1），交给 python3 照旧解析。拿得准只有账本时也返回 1，并设 PRE_LEDGER=1，留给调用方再判一次。
inactive_before_python() {  # 读 RAW、RAW_MORE 与 ROOT；若判定未激活则设 PRE_TARGET 并返回 0
  local rest cwd top re='"cwd"[[:space:]]*:[[:space:]]*"([^"\\]*)"'
  PRE_TARGET="$ROOT"
  if has_workflow "$ROOT" || has_link "$ROOT"; then return 1; fi
  [ -z "$RAW_MORE" ] || return 1
  ! has_ledger "$ROOT" || PRE_LEDGER=1
  case "$RAW" in *'"cwd"'*) ;; *) [ -z "$PRE_LEDGER" ]; return ;; esac
  rest="${RAW#*\"cwd\"}"
  case "$rest" in *'"cwd"'*) return 1 ;; esac
  [[ $RAW =~ $re ]] || return 1
  cwd="${BASH_REMATCH[1]}"
  { [ -n "$cwd" ] && [ -d "$cwd" ] && top="$(git -C "$cwd" rev-parse --show-toplevel 2>/dev/null)" && [ -n "$top" ]; } ||
    { [ -z "$PRE_LEDGER" ]; return; }
  if has_workflow "$top" || has_link "$top"; then PRE_LEDGER=""; return 1; fi
  PRE_TARGET="$top"
  ! has_ledger "$top" || PRE_LEDGER=1
  [ -z "$PRE_LEDGER" ]
}

# 桌面版 worktree 会话里，宿主给的项目目录可能是主检出目录，而会话在 linked worktree 里：hook 输入的 cwd
# 所在 git 仓库优先（session_context.py --resolve-root，最多等 1 秒、上限 1MB）。标准输入只读这一次：bash 读过的前缀
# 与其余部分按原字节交给 python3（其余部分由一个同样最多等 1 秒的拷贝进程转过去），留给后面的会话事实。
# 输入不可用或缺 python3 时根目录不变。
HOOK_INPUT=""
if [ ! -t 0 ] && command -v python3 >/dev/null 2>&1; then
  RAW="" RAW_MORE=""
  # 读满 64KB 返回 0；1 秒内没读完（bash ≥ 4 返回 >128，已读部分留在 RAW）同样算后面还有。读到结尾返回 1。
  # bash 3.2 超时也返回 1 并丢掉已读部分，分不出来，与 0.83.2 只等 1 秒的结果相同。
  IFS= read -r -n 65536 -d '' -t 1 RAW; rc=$?
  if [ "$rc" -eq 0 ] || [ "$rc" -gt 128 ]; then RAW_MORE=1; fi
  PRE_LEDGER="" PRE_TARGET="$ROOT"
  if inactive_before_python; then
    raw_may_match_spot && run_spot_only "$PRE_TARGET" "$RAW"
    exit 0
  fi
  # 只有账本时 UserPromptSubmit 只在别的会话转来消息那一轮给账本提醒；非跨会话消息时仍允许按需走 Spot 快路径。
  re='"prompt"[[:space:]]*:[[:space:]]*"<cross-session-message '
  if [ -n "$PRE_LEDGER" ] && [ "$EVENT" = UserPromptSubmit ] && ! [[ $RAW =~ $re ]]; then
    raw_may_match_spot && run_spot_only "$PRE_TARGET" "$RAW"
    exit 0
  fi
  RESOLVED="$({ printf '%s' "$RAW"
    [ -z "$RAW_MORE" ] || python3 -B -c '
import os, select, time
deadline = time.monotonic() + 1.0
while True:
    left = deadline - time.monotonic()
    if left <= 0 or not select.select([0], [], [], left)[0]:
        break
    chunk = os.read(0, 65536)
    if not chunk:
        break
    os.write(1, chunk)
' 2>/dev/null
  } | python3 -B "$HOOKDIR/session_context.py" --resolve-root "$ROOT" 2>/dev/null)" || RESOLVED=""
  case "$RESOLVED" in *$'\n'*) ROOT="${RESOLVED%%$'\n'*}"; HOOK_INPUT="${RESOLVED#*$'\n'}" ;; esac
fi
cd "$ROOT" 2>/dev/null || exit 0

# linked-project-root：会话目录自己没有形态 B 激活信号时，指向文件算数；否则仅在账本或 Spot 快路径可用时继续。
LINKED="" LEDGER_ONLY=""
if ! has_workflow; then
  if has_link; then LINKED=1
  elif has_ledger; then LEDGER_ONLY=1
  else
    raw_may_match_spot && [ -n "$HOOK_INPUT" ] && run_spot_only . "$HOOK_INPUT"
    exit 0
  fi
fi

# open-commitments：会话开始与清空后只出一句读回提醒，不出阶段摘要（随后的 UserPromptSubmit 会给）。只看项目根有没有
# .epiq/project.json，不读账本内容、不调 Epiq；没有就静默。提醒是固定文字，JSON 手写，不依赖 python3 生成。
# record-on-receipt：两处读回提醒末尾都给出调用账本工具要传的 repoRoot。路径来自当前目录（跟随指向时已在目标项目里）；
# 含引号、反斜杠或控制字符时不写路径，免得手写的 JSON 出错。$1 为 zh 时用中文。
ledger_root_note() {
  local root="$PWD"
  if [[ $root == *'"'* || $root == *'\'* || $root =~ [[:cntrl:]] ]]; then
    if [ "${1:-}" = zh ]; then printf '%s' '调用账本工具时都传 `repoRoot` 为项目根目录。'
    else printf '%s' ' Pass `repoRoot` = the project root to every ledger tool call.'; fi
  elif [ "${1:-}" = zh ]; then printf '%s' "调用账本工具时都传 \`repoRoot\` 为 \`${root}\`。"
  else printf '%s' " Pass \`repoRoot\` = \`${root}\` to every ledger tool call."; fi
}
_fallback_hook_json() {  # $1=EVENT $2=message
  if [ "${SPEC_GUARD_AGY_OUTPUT:-}" = 1 ]; then
    printf '%s\n' '{"injectSteps":[{"systemMessage":{"systemMessage":"'"$2"'"}}]}'
  else
    printf '%s\n' '{"hookSpecificOutput":{"hookEventName":"'"$1"'","additionalContext":"'"$2"'"}}'
  fi
}

_format_hook_json() {  # $1=EVENT $2=text
  printf '%s' "$2" | python3 -B -c '
import json, sys
text = sys.stdin.read()
if len(sys.argv) > 2 and sys.argv[2] == "1":
    print(json.dumps({"injectSteps": [{"systemMessage": {"systemMessage": text}}]}, ensure_ascii=False))
else:
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": sys.argv[1],
        "additionalContext": text,
    }}))
' "$1" "${SPEC_GUARD_AGY_OUTPUT:-}" 2>/dev/null
}

fresh_out() {
  [ -f .epiq/project.json ] || exit 0
  local text='This project has the local ticket ledger enabled: first list the open issues tagged `waiting-on-me`, `waiting-on-them` or `waiting-on-user`; carry on with the `waiting-on-me` ones, follow up once on the `waiting-on-them` ones if needed, and hand the `waiting-on-user` ones to the user, then continue with what the user asked. If there are none, just continue.'
  if command -v python3 >/dev/null 2>&1 &&
    [ "$(python3 "$HOOKDIR/module_stage.py" . --hint-language 2>/dev/null)" = zh-CN ]; then
    text='本项目启用了本地事项账本：先列出带 `waiting-on-me`／`waiting-on-them`／`waiting-on-user` 标签的未关闭事项，`waiting-on-me` 的接着处理，`waiting-on-them` 的按需追问一次，`waiting-on-user` 的交给用户，再继续用户的请求；没有就直接继续。'
    text="${text}$(ledger_root_note zh)"
  else
    text="${text}$(ledger_root_note)"
  fi
  _fallback_hook_json SessionStart "${text}"
  exit 0
}
# receipt-hint-on-message：有账本、且这一轮是别的会话转来的消息时，建议下一步之前多一行当场记账的提醒。
# 判定与清理在 session_context.py --received（只读提示词开头的包装与它的两个属性）；其他情形不出这一行。
receipt_hint() {
  [ "$EVENT" = UserPromptSubmit ] && [ -f .epiq/project.json ] || return 0
  local got name session who
  got="$(printf '%s' "$HOOK_INPUT" | python3 -B "$HOOKDIR/session_context.py" --received 2>/dev/null)" || return 0
  case "$got" in received$'\t'*) ;; *) return 0 ;; esac
  got="${got#received$'\t'}"; name="${got%%$'\t'*}"; session="${got#*$'\t'}"
  if [ -n "$ZH" ]; then
    who=""
    [ -z "$name" ] || who="对方 \`${name}\`"
    [ -z "$session" ] || who="${who:+${who}，}会话 \`${session}\`"
    printf '%s' "- 这一轮是别的会话发来的消息${who:+（${who}）}：先把它记进本地事项账本——对方、来路与回路、内容、球在谁手里（\`waiting-on-me\`／\`waiting-on-user\`）——再决定要不要问用户；记账不是受理，要不要做仍由用户定。$(ledger_root_note zh)"
  else
    who=""
    [ -z "$name" ] || who="sender \`${name}\`"
    [ -z "$session" ] || who="${who:+${who}, }session \`${session}\`"
    printf '%s' "- Message from another session${who:+ (${who})}: record it in the local ticket ledger first -- who sent it, the way it came and the way back, what it asks, whose move it is (\`waiting-on-me\` / \`waiting-on-user\`) -- then decide whether to ask the user; recording is not accepting it, and whether to do it is still the user's call.$(ledger_root_note)"
  fi
}
# ledger-standalone-reminder（D11）：只有账本、没启用约定时只出账本提醒，不出阶段内容：会话开始与清空后是上面的读回提醒，
# 压缩后是只讲账本的一句核对提醒，UserPromptSubmit 只在别的会话转来消息那一轮出记账提醒；其余静默。这里本来没有阶段注入，
# 缺 python3 或生成 JSON 失败时也静默（fresh 除外，它不依赖 python3）。不带状态码，所以不会被当成上一次阶段注入。
if [ -n "$LEDGER_ONLY" ]; then
  [ -z "$FRESH" ] || fresh_out
  command -v python3 >/dev/null 2>&1 || exit 0
  ZH=""
  [ "$(python3 "$HOOKDIR/module_stage.py" . --hint-language 2>/dev/null)" != zh-CN ] || ZH=1
  if [ "$EVENT" = SessionStart ]; then
    if [ -n "$ZH" ]; then
      LEDGER_TEXT='上下文刚被压缩：摘要里较早的请求可能已经做完；重做之前先核对账本里未关闭的 `waiting-on-*` 事项。'"$(ledger_root_note zh)"
    else
      LEDGER_TEXT='Context was just compacted: earlier requests in the summary may already be done; check the open `waiting-on-*` issues in the ledger before redoing anything.'"$(ledger_root_note)"
    fi
  else
    LEDGER_TEXT="$(receipt_hint)"
  fi
  if [ -z "$LEDGER_TEXT" ]; then
    raw_may_match_spot && [ -n "$HOOK_INPUT" ] && run_spot_only . "$HOOK_INPUT"
    exit 0
  fi
  _format_hook_json "$EVENT" "$LEDGER_TEXT" || true
  exit 0
fi
if [ -n "$FRESH" ]; then
  [ -n "$LINKED" ] || fresh_out
  # 跟随指向要用 python3；缺 python3 或指向失效时静默，诊断留给随后的 UserPromptSubmit。
  command -v python3 >/dev/null 2>&1 || exit 0
fi

# 已启用却缺 python3 时不能静默：静默会被当成“未启用”。这段 JSON 手写转义，不依赖 python3。
if ! command -v python3 >/dev/null 2>&1; then
  _fallback_hook_json "$EVENT" "spec-guard: 本项目已启用约定，但 python3 不可用，本轮没有阶段注入。这不是「未启用」；安装 python3 后恢复。"
  exit 0
fi

# python3 在 PATH 上却跑不起来时 emit 自己也会失败；同样不能静默，退回一段手写转义的 JSON。
# 压缩后（SessionStart）多一句核对提醒：摘要里较早的请求可能已做完；不说“旧指令不是新任务”，压缩前刚下的指令也可能还没进 todo。
COMPACT_NOTE='Context was just compacted: earlier requests in the summary may already be done; check the todo and the state record before redoing anything, and once checked, carry on with the suggested next step above, if there is one, instead of ending the turn.'
SPOT_EXTRA=""
DIAG_MSG=""
emit() {
  local out text="$1" mark
  # receipt-hint-on-message：提醒行放在建议下一步之前（没有建议下一步时放在末尾）。
  if [ -n "${RECEIPT:-}" ]; then
    case "$text" in
      *$'\n\n建议下一步'*) mark=$'\n\n建议下一步' ;;
      *$'\n\nSuggested next step'*) mark=$'\n\nSuggested next step' ;;
      *) mark="" ;;
    esac
    if [ -n "$mark" ]; then text="${text%%"$mark"*}"$'\n'"${RECEIPT}${mark}${text#*"$mark"}"
    else text="${text}"$'\n\n'"${RECEIPT}"; fi
  fi
  [ "$EVENT" != SessionStart ] || text="${text}

${COMPACT_NOTE}"
  if [ -z "${DIAG_MSG:-}" ] && [ -n "${HOOK_INPUT:-}" ] && raw_may_match_spot; then
    local slang="en"
    [ -z "${ZH:-}" ] || slang="zh-CN"
    SPOT_EXTRA="$(printf '%s' "$HOOK_INPUT" | SG_STAGE_TEXT="$text" python3 -B "$HOOKDIR/skill_router.py" spot --project . --host "${HOST:-auto}" --lang "$slang" --hook-input 2>/dev/null)" || SPOT_EXTRA=""
    [ -z "$SPOT_EXTRA" ] || text="${text}

${SPOT_EXTRA}"
  fi
  out="$(_format_hook_json "$EVENT" "$text")" || out=""
  case "$out" in
    '{'*) printf '%s\n' "$out" ;;
    *) _fallback_hook_json "$EVENT" "spec-guard: 本项目已启用约定，但 python3 无法运行，本轮没有阶段注入。这不是「未启用」；修复 python3 后恢复。" ;;
  esac
}

# 跟随指向：判定在 project_link.py；目标是否已启用仍用上面的 has_block／has_state（cd 过去后重用）。不连环跟随：
# 只看目标自己的激活信号，不读目标里的指向文件。失效不是「未启用」，所以给诊断而不静默。
if [ -n "$LINKED" ]; then
  # link-per-session：把 hook 输入转交过去，由它取会话标识；本会话的登记优先，其次目录级指向。
  LINK_OUT="$(printf '%s' "$HOOK_INPUT" | python3 -B "$HOOKDIR/project_link.py" resolve --from . --hook-input 2>/dev/null)" || LINK_OUT=""
  LINK_STATUS="${LINK_OUT%%$'\n'*}"
  LINK_REST=""
  case "$LINK_OUT" in *$'\n'*) LINK_REST="${LINK_OUT#*$'\n'}" ;; esac
  LINK_TARGET="${LINK_REST%%$'\n'*}"
  LINK_SHOWN=""; LINK_FROM=""
  case "$LINK_REST" in *$'\n'*) LINK_SHOWN="${LINK_REST#*$'\n'}" ;; esac
  case "$LINK_SHOWN" in *$'\n'*) LINK_FROM="${LINK_SHOWN#*$'\n'}"; LINK_FROM="${LINK_FROM%%$'\n'*}" ;; esac
  LINK_SHOWN="${LINK_SHOWN%%$'\n'*}"
  # 第五行是来源：session（本会话自己的登记）或 directory（目录级指向）。
  LINK_SOURCE=""
  case "$LINK_OUT" in *$'\n'session) LINK_SOURCE=session ;; esac
  if [ "$LINK_SOURCE" = session ]; then LINK_WHICH="其中本会话的登记"; else LINK_WHICH="它"; fi
  LINK_FIX='用 `/spec-guard:link-project`（Codex：`spec-guard-ops` 的 link-project 一节）查看、重新建立或解除指向。这是指向失效，不是「未启用」。'
  LINK_BAD=""
  case "$LINK_STATUS" in
    ok)
      if ! cd "$LINK_TARGET" 2>/dev/null; then
        LINK_BAD="${LINK_WHICH}指向的目录进不去（${LINK_SHOWN}）"
      elif ! has_workflow; then
        LINK_BAD="${LINK_WHICH}指向的目录没有启用 spec-guard（${LINK_SHOWN}）：那里没有约定块，也没有带 activeModule 的 \`.agent/state.json\`"
      fi ;;
    missing) LINK_BAD="${LINK_WHICH}指向的目录不存在或不是目录（${LINK_SHOWN}）" ;;
    # 文件里只有别的会话的登记、没有目录级指向：对本会话等于没有指向，照旧静默（但允许 Spot 快路径）。
    none) raw_may_match_spot && [ -n "${HOOK_INPUT:-}" ] && run_spot_only "$PWD" "$HOOK_INPUT"; exit 0 ;;
    invalid) LINK_BAD="它的格式无效（应为 JSON 对象：版本 1 只含 version 与 project；版本 2 含 version、sessions，可选 project）" ;;
    *) LINK_BAD="没能读取它（检查没有正常运行）" ;;
  esac
  if [ -n "$LINK_BAD" ]; then
    [ -z "$FRESH" ] || exit 0
    DIAG_MSG=1
    emit "## spec-guard local workflow

spec-guard: 本目录有指向文件 \`.agent/spec-guard-link.json\`，但${LINK_BAD}，本轮没有阶段注入。${LINK_FIX}"
    exit 0
  fi
fi
[ -z "$FRESH" ] || fresh_out

# hint-language-follow：说明文字的语言只由 module_stage.py --hint-language 判定（artifactLanguage 恰好是 zh-CN 才是中文）；
# 取不到时按英文，输出与改前逐字相同。跟随指向时这里已在目标项目里，用的是目标项目的配置。
ZH=""
[ "$(python3 "$HOOKDIR/module_stage.py" . --hint-language 2>/dev/null)" != zh-CN ] || ZH=1
[ -z "$ZH" ] || COMPACT_NOTE='上下文刚被压缩：摘要里较早的请求可能已经做完；重做之前先核对 todo 和状态记录，核对后接着做上面的建议下一步（有的话），不要就此结束这一轮。'
# open-commitments：项目启用了本地事项账本时，压缩后的核对也包括账本里未关闭的 waiting-on-* 事项；没有账本时上面两句不变。
if [ -f .epiq/project.json ]; then
  if [ -n "$ZH" ]; then
    COMPACT_NOTE='上下文刚被压缩：摘要里较早的请求可能已经做完；重做之前先核对 todo、状态记录和账本里未关闭的 `waiting-on-*` 事项，核对后接着做上面的建议下一步（有的话），不要就此结束这一轮。'
    COMPACT_NOTE="${COMPACT_NOTE}$(ledger_root_note zh)"
  else
    COMPACT_NOTE='Context was just compacted: earlier requests in the summary may already be done; check the todo, the state record and the open `waiting-on-*` issues in the ledger before redoing anything, and once checked, carry on with the suggested next step above, if there is one, instead of ending the turn.'
    COMPACT_NOTE="${COMPACT_NOTE}$(ledger_root_note)"
  fi
fi

RECEIPT="$(receipt_hint)"

# 会话事实（session_context.py，只读）：三行——位置行、宿主（codex 或空）、会话记录里最近一次 spec-guard 注入的状态码
# （quiet-injection；压缩之后、读不到或没有时为空）。读不到的为空。hook 输入已在上面读过，这里转交那一行原文。
FACTS="$(printf '%s' "$HOOK_INPUT" | python3 -B "$HOOKDIR/session_context.py" . ${ZH:+--lang zh-CN} 2>/dev/null)" || FACTS=""
LOCATION="${FACTS%%$'\n'*}"
REST=""
case "$FACTS" in *$'\n'*) REST="${FACTS#*$'\n'}" ;; esac
FACT_HOST="${REST%%$'\n'*}"
case "$REST" in *$'\n'*) REST="${REST#*$'\n'}" ;; *) REST="" ;; esac
LAST="${REST%%$'\n'*}"
case "$LAST" in [0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]) ;; *) LAST="" ;; esac
# 压缩后（SessionStart）总是给完整内容。
[ "$EVENT" != SessionStart ] || LAST=""
# 宿主（codex-command-wording）：命令提示按宿主给写法。显式的 SPEC_GUARD_HOST 优先（Codex 的 spec-guard-ops 手动
# 运行时会带 CLAUDE_PROJECT_DIR）；其次是第二行，hook 输入本身说明是 Codex（turn_id 或 session_meta）；再看环境：
# Claude Code 给 hook 设 CLAUDE_PROJECT_DIR，Codex 只设 PLUGIN_ROOT（两边都设的 CLAUDE_PLUGIN_ROOT 不能用）。
# 都判断不了时 HOST 为空，输出与改前逐字相同。
case "${SPEC_GUARD_HOST:-}" in
  codex|claude|agy) HOST="$SPEC_GUARD_HOST" ;;
  *)
    case "$FACT_HOST" in
      codex) HOST=codex ;;
      agy) HOST=agy ;;
      *) if [ -n "${CLAUDE_PROJECT_DIR:-}" ]; then HOST=claude
         elif [ -n "${PLUGIN_ROOT:-}" ]; then HOST=codex
         else HOST=""; fi ;;
    esac ;;
esac
if [ "$HOST" = codex ]; then VERIFY_CMD='`$spec-guard-ops` verify-artifacts'
elif [ "$HOST" = agy ]; then VERIFY_CMD='`spec-guard-ops` verify-artifacts'
else VERIFY_CMD='`/spec-guard:verify-artifacts`'; fi
# 位置行放在标题与阶段行（“当前阶段”／“Current stage”）之间，所有阶段都带；不在 git 仓库里时没有这一行。
HEADER="## spec-guard local workflow"
[ -z "$LOCATION" ] || HEADER="${HEADER}

${LOCATION}"
# 跟随指向时写明项目在哪：阶段是那个项目的，位置行也是它的；路径已在 project_link.py 里清洗。
if [ -n "$LINKED" ] && [ -n "$ZH" ] && [ "$LINK_SOURCE" = session ]; then
  HEADER="${HEADER}

关联项目: \`${LINK_SHOWN}\` — 本会话在 \`${LINK_FROM}\` 下的 \`.agent/spec-guard-link.json\` 里有自己的登记，指向这个项目；那个目录里的其他会话不受影响。spec-guard 命令会自动跟随到这个项目。"
elif [ -n "$LINKED" ] && [ -n "$ZH" ]; then
  HEADER="${HEADER}

关联项目: \`${LINK_SHOWN}\` — 本会话的目录 \`${LINK_FROM}\` 通过 \`.agent/spec-guard-link.json\` 指向它。spec-guard 命令会自动跟随到这个项目。这个指向对在该目录里运行的每个会话都生效；如果本会话做的是别的项目，忽略这里的阶段，用 \`link-project\` 给本会话登记自己的项目。"
elif [ -n "$LINKED" ] && [ "$LINK_SOURCE" = session ]; then
  HEADER="${HEADER}

Linked project: \`${LINK_SHOWN}\` — this session is linked to it by its own entry in \`.agent/spec-guard-link.json\` under \`${LINK_FROM}\`; other sessions in that directory are not affected. spec-guard commands follow it automatically."
elif [ -n "$LINKED" ]; then
  HEADER="${HEADER}

Linked project: \`${LINK_SHOWN}\` — this session's directory \`${LINK_FROM}\` points to it through \`.agent/spec-guard-link.json\`. spec-guard commands follow it automatically. The link applies to every session that runs in that directory; if this session works on a different project, ignore this stage and register this session's own project with \`link-project\`."
fi

# quiet-injection（D5）：状态码里本 hook 自己掌握的事实——位置行与跟随指向的项目；其余由 module_stage.py 算。
PLAN_MODE=""
_hook_is_plan_mode "${HOOK_INPUT:-${RAW:-}}" && PLAN_MODE=1
STATE_EXTRA="${LOCATION}
${LINKED:+${LINK_SOURCE}:${LINK_SHOWN}:${LINK_FROM}}"
[ -z "$PLAN_MODE" ] || STATE_EXTRA="${STATE_EXTRA}
plan_mode=1"

SPECS=0
for spec in spec/*.md; do
  [ -e "$spec" ] || continue
  [ "${spec##*/}" = CAPABILITY-MAP.md ] || SPECS=$((SPECS + 1))
done

# 能力图存在却读不了是读取故障，不是能力图的状态：不论有没有模块 spec 都报 UNKNOWN（与 module_stage 同一行）。
if [ -e spec/CAPABILITY-MAP.md ] && { [ ! -f spec/CAPABILITY-MAP.md ] || [ ! -r spec/CAPABILITY-MAP.md ]; }; then
  DIAG_MSG=1
  if [ ! -f spec/CAPABILITY-MAP.md ]; then REASON="not a regular file"; else REASON="no read permission"; fi
  if [ -n "$ZH" ]; then
    if [ ! -f spec/CAPABILITY-MAP.md ]; then REASON="不是普通文件"; else REASON="没有读取权限"; fi
    emit "${HEADER}

当前阶段: **UNKNOWN**

- 能力图: 已有但读不了（${REASON}）
- 模块 Spec: ${SPECS}

建议下一步: 让 \`spec/CAPABILITY-MAP.md\` 成为可读的文件（检查它的权限），然后再发下一条消息；这是读取故障，不是能力图的状态。"
    exit 0
  fi
  emit "${HEADER}

Current stage: **UNKNOWN**

- Capability map: present but unreadable (${REASON})
- Module specs: ${SPECS}

Suggested next step: make \`spec/CAPABILITY-MAP.md\` a readable file (check its permissions), then send the next prompt; this is a read failure, not a state of the map."
  exit 0
fi

# phase-hint-gaps：IDLE 与 MAP_ONLY 不经 module_stage.py 的完整判定，项目配置行（产物语言、combined 节奏、配置无效）
# 另向它取，与其他阶段同一实现；取不到时不加，阶段输出照旧。
CONFIG_LINES=""
if [ ! -f spec/CAPABILITY-MAP.md ] || [ "$SPECS" -eq 0 ]; then
  CONFIG_LINES="$(python3 "$HOOKDIR/module_stage.py" . --config-lines ${HOST:+--host "$HOST"} 2>/dev/null)" || CONFIG_LINES=""
  [ -z "$CONFIG_LINES" ] || CONFIG_LINES="
${CONFIG_LINES}"
fi

# rules-at-nodes：IDLE 要写能力图、MAP_ONLY 要写第一份 Spec，各附那个节点的停点规则（取自 node-rules.md，经 module_stage.py）；
# 取不到时为空，输出与改前逐字相同。标签的语言跟提示一致，规则正文只有中文。
STOP_RULES=""
WF_MODE=""
if [ ! -f spec/CAPABILITY-MAP.md ] || [ "$SPECS" -eq 0 ]; then
  WF_MODE="$(config_workflow .)"
  if [ ! -f spec/CAPABILITY-MAP.md ]; then NODE='map-review'; else NODE='spec-review'; fi
  if [ -z "$PLAN_MODE" ] && { [ "$NODE" != spec-review ] || [ "$WF_MODE" != lite ]; }; then
    SECTION="$(python3 "$HOOKDIR/module_stage.py" . --node-rules "$NODE" 2>/dev/null)" || SECTION=""
    if [ -n "$SECTION" ]; then
      case "$NODE${ZH:+-zh}" in
        map-review-zh) LABEL='停点规则（能力图审阅）：' ;;
        spec-review-zh) LABEL='停点规则（Spec 交审）：' ;;
        map-review) LABEL='Stop rules (capability map review):' ;;
        *) LABEL='Stop rules (Spec review):' ;;
      esac
      STOP_RULES="

${LABEL}

${SECTION}"
    fi
  fi
  # 状态码（module_stage.py --state-key，与其他阶段同一算法）接在最后；取不到时不加，输出与改前相同。
  if [ ! -f spec/CAPABILITY-MAP.md ]; then KEY_STAGE=IDLE; else KEY_STAGE=MAP_ONLY; fi
  KEY="$(python3 "$HOOKDIR/module_stage.py" . --state-key --stage "$KEY_STAGE" --node "$NODE" --state-extra "$STATE_EXTRA" \
    ${HOST:+--host "$HOST"} 2>/dev/null)" || KEY=""
  BRIEF=""
  case "$KEY" in *$'\n'*) BRIEF="${KEY#*$'\n'}"; KEY="${KEY%%$'\n'*}" ;; esac
  case "$KEY" in [0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f])
    # 状态码与上一次相同：只给一行（quiet-injection）。
    if [ "$KEY" = "$LAST" ] && [ -n "$BRIEF" ]; then
      emit "$BRIEF"
      exit 0
    fi
    STOP_RULES="${STOP_RULES}

<!-- spec-guard-state: ${KEY} -->" ;;
  esac
fi

if [ ! -f spec/CAPABILITY-MAP.md ] && [ -n "$ZH" ]; then
  NEXT_IDLE_ZH="先跟用户确认需求已说完，再写能力图并交审，然后做规划。"
  [ -z "$PLAN_MODE" ] || NEXT_IDLE_ZH="当前处于只读 Plan Mode：先完成需求调研与方案定稿并交用户确认（切勿在 Plan Mode 内强写仓库文件）；退出 Plan Mode 后的第一步再落盘能力图或模块 Spec。"
  emit "${HEADER}

当前阶段: **IDLE**

- 能力图: 没有
- 模块 Spec: ${SPECS}${CONFIG_LINES}

建议下一步: ${NEXT_IDLE_ZH}${STOP_RULES}"
  exit 0
fi

if [ ! -f spec/CAPABILITY-MAP.md ]; then
  NEXT_IDLE_EN="confirm with the user that the requirement is complete, then create and review a capability map before planning."
  [ -z "$PLAN_MODE" ] || NEXT_IDLE_EN="Currently in read-only Plan Mode: complete discovery and finalize the plan for user approval without writing repo files; write the capability map or first module spec as the first step after exiting Plan Mode."
  emit "${HEADER}

Current stage: **IDLE**

- Capability map: absent
- Module specs: ${SPECS}${CONFIG_LINES}

Suggested next step: ${NEXT_IDLE_EN}${STOP_RULES}"
  exit 0
fi

if [ "$SPECS" -eq 0 ] && [ -n "$ZH" ]; then
  if [ -n "$PLAN_MODE" ]; then
    NEXT_MAP_ZH="当前处于只读 Plan Mode：先完成需求调研与方案定稿并交用户确认（切勿在 Plan Mode 内强写仓库文件）；退出 Plan Mode 后的第一步再落盘能力图或模块 Spec。"
  elif [ "$WF_MODE" = lite ]; then
    NEXT_MAP_ZH="先跟用户确认第一个模块的需求，再在 \`spec/\` 下写第一份模块 Spec（workflow=lite：写完即可推进，不停下交审）。"
  else
    NEXT_MAP_ZH="先跟用户确认第一个模块的需求已说完，再在 \`spec/\` 下写第一份模块 Spec 并交审。"
  fi
  emit "${HEADER}

当前阶段: **MAP_ONLY**

- 能力图: 已有
- 模块 Spec: 没有${CONFIG_LINES}

建议下一步: ${NEXT_MAP_ZH}${STOP_RULES}"
  exit 0
fi

if [ "$SPECS" -eq 0 ]; then
  if [ -n "$PLAN_MODE" ]; then
    NEXT_MAP_EN="Currently in read-only Plan Mode: complete discovery and finalize the plan for user approval without writing repo files; write the capability map or first module spec as the first step after exiting Plan Mode."
  elif [ "$WF_MODE" = lite ]; then
    NEXT_MAP_EN="confirm the first module requirement, then write the first module spec under \`spec/\` (workflow=lite: proceed without review stop)."
  else
    NEXT_MAP_EN="confirm with the user that the first module's requirement is complete, then write the first reviewed module spec under \`spec/\`."
  fi
  emit "${HEADER}

Current stage: **MAP_ONLY**

- Capability map: present
- Module specs: absent${CONFIG_LINES}

Suggested next step: ${NEXT_MAP_EN}${STOP_RULES}"
  exit 0
fi

# 按模块判断当前在哪一步（module_stage.py，只读）；它失败时注入诊断，而不是静默。
if STAGE="$(python3 "$HOOKDIR/module_stage.py" . ${HOST:+--host "$HOST"} --state-extra "$STATE_EXTRA" ${LAST:+--last-state "$LAST"} ${PLAN_MODE:+--plan-mode} 2>/dev/null)"; then
  case "$STAGE" in
    'spec-guard: '*) emit "$STAGE" ;;  # quiet-injection：状态码与上一次相同，只给一行
    *) emit "${HEADER}

${STAGE}" ;;
  esac
elif [ -n "$ZH" ]; then
  DIAG_MSG=1
  emit "${HEADER}

当前阶段: **UNKNOWN**

- 模块 Spec: ${SPECS}
- 没能算出模块阶段；运行 ${VERIFY_CMD} 查看详情。"
else
  DIAG_MSG=1
  emit "${HEADER}

Current stage: **UNKNOWN**

- Module specs: ${SPECS}
- The module stage could not be computed; run ${VERIFY_CMD} for details."
fi
