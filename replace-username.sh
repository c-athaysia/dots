#!/usr/bin/env bash
set -euo pipefail

old="cathaysia"
new="${USER:-$(id -un)}"
root="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
self="$(basename "${BASH_SOURCE[0]}")"

if [ "$new" = "$old" ]; then
    echo "User is $old already; nothing to replace."
    exit 0
fi

esc_new=$(printf '%s' "$new" | sed 's/[\\&|]/\\&/g')

find "$root" -type f -name '*.pyc' -path '*/__pycache__/*' -print0 |
while IFS= read -r -d '' f; do
    if grep -aq "$old" "$f"; then
        rm -f -- "$f"
        echo "removed cache: ${f#"$root"/}"
    fi
done
# skip bins
grep -rIl --null "$old" "$root" |
while IFS= read -r -d '' f; do
    [ "$(basename "$f")" = "$self" ] && continue
    sed -i "s|$old|$esc_new|g" -- "$f"
    echo "updated: ${f#"$root"/}"
done

echo "done: $old -> $new"
