#!/bin/zsh
# List every Firefox an MCP server is driving, name the Claude session that owns
# it, and kill the ones in the way.
#
# Three kinds are matched: the headless Firefox a solo server launched; the
# geckodriver a --connectExisting server holds on the dev's browser (Marionette
# takes one client, so a stale holder locks every other session out); and a
# stray: any orphaned Firefox whose profile lies outside the dev's own profile
# folder, such as a test browser a harness launched and lost.
#
# Strays are why the profile is read from the environment too. A Firefox that
# restarts itself (Safe Mode after repeated kills, an update) keeps its profile
# in XRE_PROFILE_PATH and drops every argument, so nothing in its command line
# says what it is and pkill -f misses it. Headless, its Safe Mode prompt can't
# be answered, so it spins at full CPU, and macOS hands it every `open` aimed at
# the dev's browser, which then fails with error -1712 (wac, 2026-12-03).
#
# Ownership is the process chain: firefox/geckodriver -> MCP node -> claude. A
# chain that reaches launchd (pid 1) before any claude is an orphan. The dev's
# own Firefox is never matched: its profile is under ~/Library/Application
# Support/Firefox, and a Firefox whose profile can't be read is left alone.
#
#   firefox-reap.sh            kill orphans; report the rest
#   firefox-reap.sh --others   also kill other live sessions' (keeps this session's)
#   firefox-reap.sh --dry      report only
set -u
MODE=${1:-}

claude_of() {
  local pid=$1 cmd
  while [[ -n $pid && $pid != 1 ]]; do
    pid=$(ps -o ppid= -p "$pid" 2>/dev/null | tr -d ' ')
    [[ -z $pid || $pid == 1 ]] && break
    cmd=$(ps -o command= -p "$pid" 2>/dev/null)
    if [[ $cmd == *claude* && $cmd != *firefox-devtools-mcp* ]]; then
      print -r -- "$pid"
      return
    fi
  done
  print orphan
}

# Run from Claude's Bash tool, this script's own chain names the calling session.
SELF=$(claude_of $$)
OWN_PROFILES="$HOME/Library/Application Support/Firefox"

# The profile a Firefox runs on, from its arguments or, after a self-restart,
# its environment. Empty when neither says.
profile_of() {
  ps eww -o command= -p "$1" 2>/dev/null | perl -ne '
    # An env value may hold spaces (Application Support); the next NAME= ends it.
    if (/ --?profile (\S+)/) { print $1; exit }
    if (/ XRE_PROFILE_PATH=(.*?)(?= [A-Za-z_][A-Za-z0-9_]*=|$)/) { print $1 }'
}

strays() {
  local pid ppid prof
  ps -axo pid=,ppid=,comm= | while read -r pid ppid comm; do
    [[ $comm == */Contents/MacOS/firefox && $ppid == 1 ]] || continue
    prof=$(profile_of "$pid")
    [[ -n $prof && $prof != "$OWN_PROFILES"* ]] || continue
    print "stray   $pid"
  done
}

{
  ps -axo pid=,command= | grep -- 'firefox --marionette -headless' | grep -- '.firefox-devtools-mcp' | sed 's/^ */firefox /'
  ps -axo pid=,command= | grep -- 'geckodriver.*--connect-existing' | sed 's/^ */holder  /'
  strays
} | grep -v grep | sort -u -k2,2 |
while read -r kind pid rest; do
  owner=$(claude_of "$pid")
  if [[ $owner == orphan ]]; then
    why="orphan"
  elif [[ $owner == "$SELF" ]]; then
    print "ours     $kind $pid"
    continue
  elif [[ $MODE == --others ]]; then
    why="claude $owner"
  else
    print "in use   $kind $pid owned by claude $owner (--others to kill)"
    continue
  fi
  if [[ $MODE == --dry ]]; then
    print "$why  $kind $pid (would kill)"
  else
    kill "$pid" && print "$why  $kind $pid killed"
  fi
done
