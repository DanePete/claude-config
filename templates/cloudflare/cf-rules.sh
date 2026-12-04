#!/usr/bin/env bash
#
# Cloudflare WAF custom-rule puller / applier.
#
#   bash cf-rules.sh account zones            # every zone the account token sees
#   bash cf-rules.sh <site-dir> show          # ordered table of the custom rules
#   bash cf-rules.sh <site-dir> pull          # raw JSON -> <site-dir>/out/
#   bash cf-rules.sh <site-dir> lists         # account IP lists + their items
#   bash cf-rules.sh <site-dir> backup        # timestamped snapshot of the ruleset
#   bash cf-rules.sh <site-dir> apply <file>  # PUT an edited rules array (atomic, reorders)
#   bash cf-rules.sh <site-dir> events <ip> [date]   # is this client getting through, and what hit it
#   bash cf-rules.sh <site-dir> audit [since] [before]
#                                             # who changed what, when (default: last 7 days)
#
# `audit` answers the question this tool actually gets reached for during an incident:
# not "what are the rules now" but "what changed, and did it change when the breakage
# started". Point it at the hour traffic died. It only sees changes made on YOUR side —
# a Cloudflare-pushed managed-ruleset or bot-scoring change leaves no entry here, so an
# empty result means "nobody here touched it", not "nothing changed".
#
# <site-dir> holds cf.env and receives out/. Prefer a gitignored dir in the site itself
# (.cloudflare/) over a parallel ~/.config tree — see cf.env.example. It must never be
# inside vendor/augustash/claude-config, which ships to every project.
# Requires: curl, jq.

set -euo pipefail

API="https://api.cloudflare.com/client/v4"

die() { printf '%s\n' "$*" >&2; exit 1; }

TARGET="${1:-}"
CMD="${2:-show}"
[ -n "$TARGET" ] || die "usage: bash cf-rules.sh <site-dir|domain|account> [show|events|pull|lists|backup|audit|zones|apply <file>]"

command -v jq >/dev/null || die "jq is required"

# Two ways to point at a zone:
#   <site-dir>  a dir holding cf.env (per-site token, CF_ZONE_ID set there).
#   <domain>    an account-wide token in $CF_ENV (default ~/.config/cloudflare/cf.env);
#               the zone id is looked up by name, so one token covers every zone.
#   account     the account token with no zone, for `zones`, `audit` and `lists`.
# The account-wide token is a personal, high-trust credential (today, one dev holds one).
# Everyone else uses the per-site form; both run the same commands.
ZONE_NAME=""
if [ -d "$TARGET" ]; then
  ENV_FILE="$TARGET/cf.env"; OUT="$TARGET/out"
else
  ENV_FILE="${CF_ENV:-$HOME/.config/cloudflare/cf.env}"
  [ "$TARGET" = account ] || ZONE_NAME="$TARGET"
  OUT="$(dirname "$ENV_FILE")/out/${ZONE_NAME:-account}"
fi
[ -f "$ENV_FILE" ] || die "no $ENV_FILE (copy cf.env.example there and fill it in)"

# shellcheck disable=SC1091
set -a; . "$ENV_FILE"; set +a
[ -n "${CF_API_TOKEN:-}" ] || die "CF_API_TOKEN not set in $ENV_FILE"
[ -n "$ZONE_NAME" ] && CF_ZONE_ID=""   # an account env's CF_ZONE_ID must not override the domain asked for

mkdir -p "$OUT"

cf() { # cf <method> <path> [body]
  local method="$1" path="$2" body="${3:-}"
  if [ -n "$body" ]; then
    curl -sS -X "$method" "$API$path" \
      -H "Authorization: Bearer $CF_API_TOKEN" \
      -H "Content-Type: application/json" \
      --data "$body"
  else
    curl -sS -X "$method" "$API$path" -H "Authorization: Bearer $CF_API_TOKEN"
  fi
}

gql() { # gql <query-string>
  local body; body="$(jq -n --arg q "$1" '{query:$q}')"
  curl -sS "https://api.cloudflare.com/client/v4/graphql" \
    -H "Authorization: Bearer $CF_API_TOKEN" \
    -H "Content-Type: application/json" --data "$body"
}

# The day after $1, in UTC. BSD date first, GNU second.
next_day() {
  date -u -j -v+1d -f %Y-%m-%d "$1" +%Y-%m-%d 2>/dev/null \
    || date -u -d "$1 + 1 day" +%Y-%m-%d
}

check() { # check <json> <what>
  echo "$1" | jq -e '.success == true' >/dev/null 2>&1 && return 0
  printf 'API error (%s):\n' "$2" >&2
  echo "$1" | jq -r '.errors[]? | "  [\(.code)] \(.message)"' >&2 2>/dev/null || echo "$1" >&2
  exit 1
}

# Token sanity — catches the single most common setup mistake before anything else.
#
# There are two kinds of Cloudflare API token and they verify at DIFFERENT endpoints:
#   User token    (My Profile > API Tokens)      -> /user/tokens/verify        ~40 chars
#   Account token (Manage Account > API Tokens)  -> /accounts/<id>/tokens/verify  ~53 chars
# An account token checked against the user endpoint returns [1000] Invalid API Token even
# though it works perfectly for every real call. Verifying against only one endpoint turns a
# working setup into a wild goose chase — so try both before believing the token is bad.
# An account token has one account; read its id rather than making it a setting.
need_account() {
  [ -n "${CF_ACCOUNT_ID:-}" ] && return 0
  local r; r="$(cf GET /accounts)"
  if [ "$(echo "$r" | jq -r '.result | length' 2>/dev/null)" = 1 ]; then
    CF_ACCOUNT_ID="$(echo "$r" | jq -r '.result[0].id')"; return 0
  fi
  # A token without account-read lists no accounts, but every zone names its own.
  r="$(cf GET "/zones?per_page=1")"
  CF_ACCOUNT_ID="$(echo "$r" | jq -r '.result[0].account.id // empty' 2>/dev/null)"
}

verify() {
  need_account
  local r; r="$(cf GET /user/tokens/verify)"
  echo "$r" | jq -e '.success == true' >/dev/null 2>&1 && return 0

  if [ -n "${CF_ACCOUNT_ID:-}" ]; then
    local a; a="$(cf GET "/accounts/$CF_ACCOUNT_ID/tokens/verify")"
    echo "$a" | jq -e '.success == true' >/dev/null 2>&1 && return 0
  fi

  printf 'Token rejected by Cloudflare at both verify endpoints.\n' >&2
  echo "$r" | jq -r '.errors[]? | "  [\(.code)] \(.message)"' >&2 2>/dev/null || true
  if [ -z "${CF_ACCOUNT_ID:-}" ]; then
    printf '\nOnly the user endpoint was tried: CF_ACCOUNT_ID is not set. If this is an\n' >&2
    printf 'account-owned token (Manage Account > API Tokens), set CF_ACCOUNT_ID and retry.\n' >&2
  fi
  printf '\nYour token is %s chars. User tokens are ~40, account tokens ~53; both are\n' \
    "${#CF_API_TOKEN}" >&2
  printf '[A-Za-z0-9_-]. A 32-char hex value is the token ID, not the token — the value is\n' >&2
  printf 'shown once, on the screen right after you create it, and cannot be re-read.\n' >&2
  exit 1
}

# Resolve the zone on first use, so account-level commands need none.
need_zone() {
  [ -n "${CF_ZONE_ID:-}" ] && return 0
  [ -n "$ZONE_NAME" ] || die "no zone: give a domain or a site dir with CF_ZONE_ID"
  local r; r="$(cf GET "/zones?name=$ZONE_NAME")"; check "$r" "look up zone $ZONE_NAME"
  CF_ZONE_ID="$(echo "$r" | jq -r '.result[0].id // empty')"
  [ -n "$CF_ZONE_ID" ] || die "no zone named $ZONE_NAME visible to this token"
}

# The custom-rules ruleset is the entrypoint whose phase is http_request_firewall_custom.
# Its id is stable per zone but must be discovered, not hardcoded.
ruleset_id() {
  need_zone
  local r; r="$(cf GET "/zones/$CF_ZONE_ID/rulesets")"
  check "$r" "list rulesets"
  local id
  id="$(echo "$r" | jq -r '
    .result[] | select(.phase == "http_request_firewall_custom" and .kind == "zone") | .id' | head -1)"
  [ -n "$id" ] && [ "$id" != "null" ] || die "no http_request_firewall_custom ruleset on this zone"
  printf '%s' "$id"
}

fetch_ruleset() { cf GET "/zones/$CF_ZONE_ID/rulesets/$(ruleset_id)"; }

case "$CMD" in
  zones)
    verify
    page=1
    while :; do
      r="$(cf GET "/zones?per_page=50&page=$page")"; check "$r" "list zones"
      echo "$r" | jq -r '.result[] | "\(.name)\t\(.status)\t\(.plan.name)\t\(.id)"'
      [ "$page" -ge "$(echo "$r" | jq -r '.result_info.total_pages')" ] && break
      page=$((page + 1))
    done
    ;;

  show)
    verify
    need_zone
    r="$(fetch_ruleset)"; check "$r" "get ruleset"
    echo "$r" | jq -r '
      .result.rules // []
      | to_entries[]
      | "\(.key + 1). [\(if .value.enabled then "on " else "OFF" end)] \(.value.action | ascii_upcase)  \(.value.description // "(no description)")"
        + "\n     expr:   \(.value.expression)"
        # `// null`, never `// empty`: empty makes jq drop the WHOLE entry rather than
        # falling through to the else, so every rule without these keys — i.e. every
        # non-SKIP rule, the blocking ones — vanished from the output silently.
        + (if (.value.action_parameters.phases // null) then "\n     skips:  \((.value.action_parameters.phases) | join(", "))" else "" end)
        + (if (.value.action_parameters.ruleset // null) then "\n     ALSO SKIPS: ruleset=\(.value.action_parameters.ruleset)" else "" end)
        + (if (.value.logging.enabled // true) then "" else "\n     logging: OFF" end)
        + "\n     id:     \(.value.id)\n"'
    ;;

  pull)
    verify
    need_zone
    rid="$(ruleset_id)"
    cf GET "/zones/$CF_ZONE_ID/rulesets"          > "$OUT/rulesets.json"
    cf GET "/zones/$CF_ZONE_ID/rulesets/$rid"     > "$OUT/custom-rules.json"
    jq '.result.rules' "$OUT/custom-rules.json"   > "$OUT/rules.json"
    printf 'wrote %s/{rulesets,custom-rules,rules}.json  (ruleset %s)\n' "$OUT" "$rid"
    printf 'edit rules.json, then: bash cf-rules.sh %s apply %s/rules.json\n' "$SITE_DIR" "$OUT"
    ;;

  lists)
    verify
    need_account
    [ -n "${CF_ACCOUNT_ID:-}" ] || die "CF_ACCOUNT_ID needed for lists (needs Account Rule Lists permission)"
    r="$(cf GET "/accounts/$CF_ACCOUNT_ID/rules/lists")"; check "$r" "get lists"
    echo "$r" | jq -r '.result[] | "\(.name)  (\(.kind), \(.num_items) items)  id=\(.id)"'
    echo "$r" | jq -r '.result[].id' | while read -r lid; do
      name="$(echo "$r" | jq -r --arg i "$lid" '.result[] | select(.id==$i) | .name')"
      printf '\n--- $%s ---\n' "$name"
      cf GET "/accounts/$CF_ACCOUNT_ID/rules/lists/$lid/items" \
        | jq -r '.result[]? | "  \(.ip // .redirect.source_url // .hostname // .asn)\(if .comment then "   # " + .comment else "" end)"'
    done
    ;;

  events)
    IP="${3:-}"
    [ -n "$IP" ] || die "usage: bash cf-rules.sh <site-dir> events <client-ip> [YYYY-MM-DD]"
    DAY="${4:-$(date -u +%Y-%m-%d)}"; NEXT="$(next_day "$DAY")"
    verify
    need_zone

    # Both datasets are capped at a 1-day window on non-Enterprise zones, hence one
    # day per call rather than a range. They answer different questions and you need
    # both: firewallEventsAdaptive logs ONLY requests something actioned, so a client
    # sailing through appears nowhere in it — absence there is not evidence of success.
    # httpRequestsAdaptiveGroups counts every request by response status, which is
    # what actually tells you whether the client is getting through.
    printf '=== %s on %s ===\n\n' "$IP" "$DAY"

    r="$(gql "{ viewer { zones(filter:{zoneTag:\"$CF_ZONE_ID\"}) { httpRequestsAdaptiveGroups(filter:{datetime_geq:\"${DAY}T00:00:00Z\",datetime_leq:\"${NEXT}T00:00:00Z\",clientIP:\"$IP\"},limit:50) { count dimensions { edgeResponseStatus } } } } }")"
    if [ -n "$(echo "$r" | jq -r '.errors[0].message // empty')" ]; then
      printf 'requests: ERROR %s\n' "$(echo "$r" | jq -r '.errors[0].message')"
    else
      echo "$r" | jq -r '.data.viewer.zones[0].httpRequestsAdaptiveGroups as $g
        | ($g | map(select(.dimensions.edgeResponseStatus < 400) | .count) | add // 0) as $ok
        | ($g | map(.count) | add // 0) as $tot
        | "requests: total=\($tot)  ok=\($ok)  " + ([$g[] | "\(.dimensions.edgeResponseStatus):\(.count)"] | join(" "))'
    fi

    r="$(gql "{ viewer { zones(filter:{zoneTag:\"$CF_ZONE_ID\"}) { firewallEventsAdaptive(filter:{datetime_geq:\"${DAY}T00:00:00Z\",datetime_leq:\"${NEXT}T00:00:00Z\",clientIP:\"$IP\"},limit:1000,orderBy:[datetime_DESC]) { datetime action source ruleId clientRequestPath userAgent } } } }")"
    if [ -n "$(echo "$r" | jq -r '.errors[0].message // empty')" ]; then
      printf 'actioned: ERROR %s\n' "$(echo "$r" | jq -r '.errors[0].message')"
      exit 0
    fi
    n="$(echo "$r" | jq '.data.viewer.zones[0].firewallEventsAdaptive | length')"
    printf 'actioned: %s events\n' "$n"
    [ "$n" = "0" ] && { printf '\nNothing challenged or blocked this client today.\n'; exit 0; }
    printf '\nby source/action:\n'
    echo "$r" | jq -r '.data.viewer.zones[0].firewallEventsAdaptive
      | group_by("\(.source)|\(.ruleId)|\(.action)")
      | sort_by(-length)[]
      | "   \(length)x  \(.[0].action)  src=\(.[0].source)  rule=\(.[0].ruleId)"'
    printf '\nmost recent:\n'
    echo "$r" | jq -r '.data.viewer.zones[0].firewallEventsAdaptive[:5][]
      | "   \(.datetime)  \(.action)  \(.clientRequestPath)"'
    ;;

  audit)
    verify
    need_account
    [ -n "${CF_ACCOUNT_ID:-}" ] || die "CF_ACCOUNT_ID needed for audit (token also needs Account > Audit Logs > Read)"
    # Default window: the last 7 days. Both bounds accept anything Cloudflare parses as
    # RFC3339 — a bare date (2026-08-04) is treated as midnight UTC.
    SINCE="${3:-$(date -u -v-7d +%Y-%m-%dT%H:%M:%SZ 2>/dev/null || date -u -d '7 days ago' +%Y-%m-%dT%H:%M:%SZ)}"
    BEFORE="${4:-$(date -u +%Y-%m-%dT%H:%M:%SZ)}"
    r="$(cf GET "/accounts/$CF_ACCOUNT_ID/audit_logs?since=$SINCE&before=$BEFORE&per_page=1000&direction=desc")"
    check "$r" "get audit logs"
    n="$(echo "$r" | jq '.result | length')"
    printf 'audit log  %s .. %s   (%s entries)\n\n' "$SINCE" "$BEFORE" "$n"
    if [ "$n" = "0" ]; then
      printf 'No configuration changes recorded in this window.\n'
      printf 'That rules out a change made from your account — NOT a change Cloudflare\n'
      printf 'rolled out themselves (managed rulesets, bot scoring). Check Security Events\n'
      printf 'for what is actually being actioned before concluding nothing changed.\n'
      exit 0
    fi
    echo "$r" | jq -r '
      .result[]
      | "\(.when)  \(.actor.email // .actor.type // "?")"
        + "\n     action:   \(.action.type // "?")\(if .action.result == false then "  (FAILED)" else "" end)"
        + "\n     resource: \(.resource.type // "?")\(if .resource.id then " " + .resource.id else "" end)"
        + (if (.metadata // {}) != {} then "\n     meta:     \(.metadata | tojson)" else "" end)
        + (if .oldValue and .oldValue != "" and .oldValue != null then "\n     from:     \(.oldValue | tostring | .[0:300])" else "" end)
        + (if .newValue and .newValue != "" and .newValue != null then "\n     to:       \(.newValue | tostring | .[0:300])" else "" end)
        + "\n"'
    ;;

  backup)
    verify
    need_zone
    ts="$(date -u +%Y%m%dT%H%M%SZ)"
    fetch_ruleset > "$OUT/ruleset-$ts.json"
    printf 'backed up to %s/ruleset-%s.json\n' "$OUT" "$ts"
    ;;

  apply)
    FILE="${3:-}"
    [ -n "$FILE" ] && [ -f "$FILE" ] || die "usage: bash cf-rules.sh <site-dir> apply <rules.json>"
    jq -e 'type == "array"' "$FILE" >/dev/null 2>&1 \
      || die "$FILE must be a JSON array of rule objects (the .result.rules array)"
    verify
    need_zone   # in this shell: ruleset_id runs in a subshell and can't set it here
    rid="$(ruleset_id)"

    # Always snapshot before a write: the record of what the rules were. A reference,
    # not a fallback; the change should already be right (memory/preferences/test-before-live.md).
    ts="$(date -u +%Y%m%dT%H%M%SZ)"
    fetch_ruleset > "$OUT/ruleset-before-$ts.json"

    printf '\nAbout to REPLACE all custom rules on zone %s.\n' "$CF_ZONE_ID"
    printf 'Rules before this change: %s/ruleset-before-%s.json\n\n' "$OUT" "$ts"
    printf 'Current order:\n'
    jq -r '.result.rules[]? | "  \(.action | ascii_upcase)  \(.description // "(none)")"' \
      "$OUT/ruleset-before-$ts.json"
    printf '\nNew order:\n'
    jq -r '.[] | "  \(.action | ascii_upcase)  \(.description // "(none)")"' "$FILE"
    printf '\nType APPLY to continue: '
    read -r confirm
    [ "$confirm" = "APPLY" ] || die "aborted"

    # PUT the whole array: atomic, and array order IS rule order. Safer than
    # per-rule position PATCHes, which can transiently leave a bad ordering live.
    body="$(jq -c '{rules: .}' "$FILE")"
    r="$(cf PUT "/zones/$CF_ZONE_ID/rulesets/$rid" "$body")"
    check "$r" "put ruleset"
    printf 'applied. new order:\n'
    echo "$r" | jq -r '.result.rules[]? | "  \(.action | ascii_upcase)  \(.description // "(none)")"'
    ;;

  *) die "unknown command: $CMD" ;;
esac
