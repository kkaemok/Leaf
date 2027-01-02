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

# Model an upstream release independently converging on the same 26.4.1 trees.
# Build the fixture from existing commits, without editing generated patches.
ported=c6e6d3d44397146dac00f1506fe0b58dd86ead09
if git merge-base --is-ancestor "$ported" HEAD; then
    git clone --quiet --no-checkout "$root" "$work/future"
    (
        cd "$work/future"
        git switch -q --detach "$ported"
        git config user.name test
        git config user.email test@example.invalid
        git config "url.file://$work/future.insteadOf" https://github.com/Winds-Studio/Leaf.git

        tree=$(
            export GIT_INDEX_FILE="$work/future-index"
            git read-tree "$ported"
            git ls-files -z scripts/upstreams '.github/workflows/downstream-*' |
                git update-index -z --force-remove --stdin
            addition=$(printf 'simulated upstream addition\n' | git hash-object -w --stdin)
            git update-index --add --cacheinfo "100644,$addition,upstream-only.md"
            git write-tree
        )
        future=$(git commit-tree "$tree" -p "$next" -m "Simulate official 26.4.1 port")
        printf 'downstream addition\n' > downstream-only.md
        printf '\nDownstream documentation\n' >> README.md
        git add downstream-only.md README.md
        git commit -qm "Add downstream-only changes"
        python3 -B "$root/scripts/upstreams/sync.py" prepare leaf "$future"
        git diff --exit-code HEAD -- . ':(exclude)scripts/upstreams/sources.json' ':(exclude)upstream-only.md'
        grep -q "$future" scripts/upstreams/sources.json
        grep -q 'simulated upstream addition' upstream-only.md
        echo 'Verified simulated 26.4.1 replay'
    )
fi
