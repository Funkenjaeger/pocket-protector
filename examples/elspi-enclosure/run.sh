#!/bin/bash
# run.sh SCRIPT.py [GROUP] : prepend the skill's helper library (and common.py for the part scripts,
# and GROUP = "...") to SCRIPT.py, then run it in Fusion through tools/fx.py.
set -e
here=$(cd "$(dirname "$0")" && pwd)
skill=$(cd "$here/../.." && pwd)
out=$(mktemp "${TMPDIR:-/tmp}/fusion-XXXXXX.py")
{ cat "$skill/lib/fusion_helpers.py"
  case "$(basename "$1")" in tray.py|box.py) cat "$here/common.py";; esac
  [ -n "$2" ] && printf '\nGROUP = "%s"\n' "$2"
  cat "$here/$1"; } > "$out"
python3 "$skill/tools/fx.py" run "$out" | python3 -c "import sys, json
t = sys.stdin.read()
try:
    d = json.loads(t); print(d.get('message') or d.get('error'))
except Exception:
    print(t)"
rm -f "$out"
