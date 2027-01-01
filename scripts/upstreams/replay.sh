#!/usr/bin/env bash
# Network-free replay of Winds-Studio/Leaf#1027 against its real parent.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
next=dd68f94b2bf3a5d5de36597a34c6b494364e668d
old=$(git rev-parse "$next^")
player=leaf-server/src/main/java/org/dreeam/leaf/config/modules/gameplay/PlayerTracking.java
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
for scenario in clean conflict; do
    git clone --quiet --no-checkout "$root" "$work/$scenario"
    (
        cd "$work/$scenario"
        git switch -q --detach "$old"
        git config user.name test
        git config user.email test@example.invalid
        git config "url.file://$root.insteadOf" https://github.com/Winds-Studio/Leaf.git
        mkdir -p scripts/upstreams
        printf '{"leaf":{"repo":"Winds-Studio/Leaf","revision":"%s"}}\n' "$old" > scripts/upstreams/sources.json
        git add scripts/upstreams/sources.json
        if [[ $scenario == conflict ]]; then
            printf 'independent downstream implementation\n' > "$player"
            git add "$player"
        fi
        git commit -qm "Prepare $scenario replay"
        if python3 "$root/scripts/upstreams/sync.py" prepare leaf "$next"; then
            test "$scenario" = clean
            git diff --exit-code --cached "$next" -- leaf-server
            grep -q "$next" scripts/upstreams/sources.json
        else
            test "$scenario" = conflict
            test -n "$(git ls-files -u -- "$player")"
            grep -q "$old" scripts/upstreams/sources.json
        fi
        echo "Verified $scenario replay"
    )
done
