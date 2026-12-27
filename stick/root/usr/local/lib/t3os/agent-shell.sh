# shellcheck shell=bash
# Codex uses BASH_ENV. Bash skips it when stdin is a socket, and Claude passes
# one for commands with a heredoc, so its SessionStart hook also sources this
# file before each command. Use only builtins, even on repeats.
# A nested agent inherits both session IDs; T3OS_AGENT comes from the inner agent's
# own settings, so use it to pick the inner session ID.
case ${T3OS_AGENT:-} in
  claude) _t3os_key=${CLAUDE_CODE_SESSION_ID:-} ;;
  codex) _t3os_key=${CODEX_THREAD_ID:-} ;;
  *) _t3os_key=${CLAUDE_CODE_SESSION_ID:-${CODEX_THREAD_ID:-}} ;;
esac
if [[ $_t3os_key =~ ^[a-zA-Z0-9-]{1,64}$ ]]; then
  # A graphical login can also pass the local Wayland session to an agent.
  if [[ ${T3OS_OMARCHY:-} == 1 ]]; then
    unset WAYLAND_DISPLAY GDK_BACKEND GDK_SCALE
    unset MOZ_ENABLE_WAYLAND OZONE_PLATFORM ELECTRON_OZONE_PLATFORM_HINT QT_QPA_PLATFORM XDG_SESSION_TYPE
    if [[ ${DISPLAY:-} =~ ^:[0-9](\.0)?$ ]]; then
      unset DISPLAY
    fi
  fi
  # Keep explicit displays such as SSH forwarding and xvfb-run.
  if [[ -n ${T3OS_DISPLAY:-} && ${T3OS_OMARCHY:-} != 1 ]]; then
    export DISPLAY="$T3OS_DISPLAY"
  elif [[ ${DISPLAY:-} == :99 ]]; then
    unset DISPLAY
  elif [[ -n ${T3OS_SCREEN:-} && ${DISPLAY:-} == "${T3OS_SCREEN#* }" &&
    ${T3OS_SCREEN% *} != "$_t3os_key" ]]; then
    unset DISPLAY # inherited from the outer agent, not set explicitly
    if [[ ${T3OS_OMARCHY:-} == 1 ]]; then
      unset CHROME_USER_DATA_DIR
    fi
  fi
  # Every account can write to /tmp. Trust a screen only in this user's own folder.
  if [[ -z ${DISPLAY:-} && -O /tmp/t3os-spaces && ! -L /tmp/t3os-spaces &&
    -r /tmp/t3os-spaces/by-key/$_t3os_key ]] &&
    read -r _t3os_display <"/tmp/t3os-spaces/by-key/$_t3os_key" &&
    [[ ${T3OS_SCREEN:-} != "$_t3os_key $_t3os_display" ]] && # removed on purpose, such as env -u DISPLAY
    [[ $_t3os_display =~ ^:1[0-9][0-9]$ && -S /tmp/.X11-unix/X${_t3os_display#:} ]]; then
    export DISPLAY="$_t3os_display" T3OS_SCREEN="$_t3os_key $_t3os_display"
    if [[ ${T3OS_OMARCHY:-} == 1 ]]; then
      export BROWSER=chromium CHROME_USER_DATA_DIR="$HOME/.cache/t3os/spaces/$((${DISPLAY#:} - 100))/chrome"
    fi
  fi
fi
unset _t3os_key _t3os_display
