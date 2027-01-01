#!/usr/bin/env bash
# Only run in a disposable checkout. Applying resets the nested repositories.
set -euo pipefail
test -z "$(git status --porcelain)" || { echo 'Expected clean checkout'; exit 1; }
./gradlew applyAllPatches
for layer in PaperApi PaperServer Minecraft; do
    ./gradlew "rebuild${layer}Patches"
done
./gradlew rebuildPaperSingleFilePatches
git diff --exit-code HEAD --
test -z "$(git ls-files --others --exclude-standard)"
./gradlew :leaf-api:compileJava :leaf-server:compileJava
./gradlew check :leaf-server:runLeafTests
python3 scripts/upstreams/sync.py check
./gradlew createLeafclipJar
