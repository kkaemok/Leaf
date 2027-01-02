# Maintaining the Leaf downstream

Work on a review branch with JDK 25, Python 3.11+, Bash and Git. Use a real Git clone and configure your Git identity for the nested repositories. Run commands below from the repository root. Always use a new checkout for patch application and verification. Applying can discard nested edits.

## What the pins mean

* The only Paperweight upstream is Paper. Its revision lives in `gradle.properties`. The two single-file patches turn Paper's Gradle files into the Leaf builds. The API, Paper server and Minecraft feature stacks are independent nested Git histories. Keep Leaf-owned classes in their existing source trees.
* `sources.json` records Leaf's last integrated base and Purpur's last documented import. A donor's `observed` is a watch cursor only. It makes no claim about the revision Leaf used historically. A null cursor indicates unavailable history. Preserve the URLs and license notices even when a project disappears. The tracker follows default branches unless `branch` is set. Check for a branch move or history rewrite before accepting a new base.
* Export the current inventory with `python3 -B scripts/upstreams/inventory.py > ../patches.csv`. A header can credit multiple projects or cite an issue or dependency. The original header and history are authoritative. Inspect `git log --follow -- path/to/patch` and the referenced commit. Never infer a license or a replacement from a matching subject.
* Leaf's `scripts/checkUpstream.sh` checks individual source paths, including Lithium, VMP, C2ME and Carpet Fixes. Run it in a separate clean clone. Inspect every generated comparison and error. No metadata means no coverage by this scanner. Update the relevant SYNC SOURCE block in the applied commit message only after review. Preserve the track/exclude rules and licenses.

## Review cycle

1. Use `python3 scripts/upstreams/sync.py scan` (or append a source key) to compare remote heads. Read stderr for unavailable sources. Check a returned SHA against the project's branch and release. A new or restored source needs a reviewed starting point. For server forks inspect both the Minecraft version and the pinned Paper commit.
2. In a clean clone of the downstream integration branch, run the following with the exact key and full SHA from the scan.

   ```sh
   git switch -c "review/$source/$sha"
   python3 scripts/upstreams/sync.py prepare "$source" "$sha"
   git diff --cached --stat
   git diff --cached -- gradle.properties scripts/upstreams/sources.json
   ```

   The command rejects non-descendant revisions and missing or different Minecraft versions. For projects without server metadata, compare their recorded paths manually and document the mapping to this Minecraft version. Never waive this check by editing the version string.

3. Paper updates change the build pin. Leaf updates apply a three-way diff from the recorded Leaf base. Check the separately reported changes to properties, CI and maintenance tooling. Manually port any required settings and keep the downstream Paper pin until reviewed. If Leaf moves to 26.4.1, use the **same** Leaf cursor. Resolve overlapping patch edits in applied sources, keeping downstream behavior. If a conflict interrupts prepare, the old cursor remains. Resolve each path, stage only reviewed files and record the incoming revision after the entire delta has been accounted for. Do not replace the branch with a new clone of Leaf.
4. Purpur, Gale, Pufferfish and other donors produce a pending `candidate`. Inspect their commit range, Paper base, stable patch IDs, cited commits and Leaf's existing implementation. In particular compare the exclusions in the three Purpur import headers against separately owned patches. Matching IDs and commit prefixes are leads, and a shared Paper base only identifies inherited Paper code. Compare behavior, API contracts and configuration before deciding to skip an equivalent change. Record the reason, source URL, SHA, original author and license in the applied patch commit or review. After accounting for the entire range, remove `candidate` and advance `revision` for an integrated import or `observed` for monitoring. The verification job rejects pending candidates.
5. Apply with `./gradlew applyAllPatches`. For conflicts inspect the failing repository's status and current patch. Commit fixes in the correct nested repository. For an interrupted mail patch use `git am --show-current-patch=diff`, stage resolved paths and use `git am --continue`. Do not skip it. For an existing feature on a fully applied stack, follow the fixup/autosquash procedure in AGENTS.md. Compare the count and subjects in `git log --reverse --format=%s file..HEAD` with the feature directory before ordinary edits.

   | Applied repository | Regenerate from root |
   | --- | --- |
   | paper-api | `./gradlew rebuildPaperApiPatches` |
   | paper-server | `./gradlew rebuildPaperServerPatches` |
   | leaf-server/src/minecraft/java | `./gradlew rebuildMinecraftPatches` |
   | leaf-api and leaf-server build.gradle.kts | `./gradlew rebuildPaperSingleFilePatches` |

6. Inspect `git diff HEAD` for unexpected patch loss, ownership, attribution and ordering. Commit the root changes in logical units. In a second clean clone run `bash scripts/upstreams/verify.sh`. Require a clean regeneration, compilation, tests, Leaf suite and a new Leafclip JAR. Review test XML and server logs. Separately test a backed-up world, configuration migration, clients and plugins on isolated hardware before considering a merge.

## Automation and permissions

After review, the workflow files must be present on the default branch for scheduled and manual upstream checks. GitHub schedules run on that branch. A manual run targets the selected branch. Enable Actions and allow GitHub Actions to create pull requests in the fork settings. Require a human approving review, dismiss stale approvals and require the verification check via branch protection. No workflow approves, merges, publishes or deploys. Protect the default branch independently of the bot.

The scan runs weekly on Monday at 04:23 UTC or via **Check upstreams**. Each changed source gets its own job. Incompatible versions and application conflicts fail before pushing. Inspect the run summary, prepare output, and source-comparisons artifact. A compatible candidate opens one draft PR per revision. The write job never executes the proposed build. Verification checks out the exact commit with read-only permissions because a bot push may not trigger another workflow. Existing review branches are left alone. If PR creation fails after push, open the draft from that branch and rerun verification manually. Close or supersede obsolete drafts explicitly. Always recheck after edits and after another upstream lands.

Run `python3 -B -m unittest discover -s scripts/upstreams` for local fixtures. Run `bash scripts/upstreams/replay.sh` with full Leaf history to replay #1027 once cleanly and once with an intentional add/add conflict. Both must pass. These tests exercise Git and provenance handling only.

## Missing Maven metadata

If the Leaf repository returns HTTP 502 for QuantumLeaper 1.0.2, ConfigurationMaster or the pinned spark POMs, use the following optional recovery in a **new**, dedicated Gradle home. Keep the same environment for the build. It checks JAR hashes against Leaf 26.3 build 52 and builds the launcher and Gradle plugin at the upstream 1.0.2 source revision into that private cache. It uses artifact-only resolution for the three libraries, so normal POM-based resolution remains the preferred clean-build check. Revalidate the hashes, dependency graph and launcher version before using it with other pins. It never uploads a package.

```sh
export GRADLE_USER_HOME="$HOME/.gradle-leaf-recovery"
bash scripts/upstreams/leaf-cache.sh
bash scripts/upstreams/verify.sh
```

## Local runtime smoke test

Only after accepting the Minecraft EULA, use a fresh disposable directory containing your authorized `eula.txt`. Keep the server bound to loopback. Run `python3 scripts/upstreams/smoke.py /absolute/path/to/server.jar /absolute/path/to/directory 26.4.1`. The script creates server.properties exclusively and uses port 25580 unless you pass `--port`. It waits for startup, probes Java status, writes a scoreboard marker, flushes, stops, starts again, reads the marker and stops. Inspect first.log and second.log for exceptions. A successful status ping does not test login, proxy forwarding, chunk behavior or plugin compatibility.

For a protocol 779 gameplay check, pass `--gameplay` to the smoke command. Use a JDK and a new, isolated test directory. The runner supplies a minimal loader configuration with automatic updates disabled when no loader configuration exists. The gameplay option creates a local offline-mode server on IPv4 loopback with a one-entry allowlist, so never reuse its properties for a public server. It runs a synthetic Java client, handles compressed play traffic, summons a cow and zombie, teleports the player, checks entity and chunk packets, places a diamond block and verifies both the block and scoreboard after restart. A chunk forget packet only proves that the server told the client to drop a chunk. Check server-side unload events separately. The probe does not sign in to Microsoft, render the game or validate every packet. Recheck packet IDs and layouts against the pinned sources before using another Minecraft version.

## 26.4.1 migration notes

The reviewed starting point is Leaf `dd68f94b` with Paper `1f0289c0` and the Purpur import at `f819952d`. The target uses Paper `f882058a` as the sole Paperweight upstream. Its common ancestor with the old pin is `d03ab77e`. Purpur `15e52b88` uses that same target. The first Minecraft patch tracks the Purpur files and features with Leaf-specific exclusions recorded in the commit message. Preserve those exclusions when reimporting. Keep the old tag and applied histories available until test worlds have passed migration.

Six original hooks have archived copies under `leaf-archived-patches/removed/26.4.1`. The original numbers below identify the 26.3 sources before regeneration.

| Layer and original number | Reason and location to review |
| --- | --- |
| Paper server 0064 | CraftServer no longer supplies a biome zoom seed. WorldOptions and RandomState retain the cached value for ServerLevel and chunk generation. |
| Minecraft 0046 | LivingEntity.updateFrozenEffectMovementSpeedPenalty checks ticks directly. There is no landing block query to avoid. |
| Minecraft 0153 | OreFeature.doPlace now uses column bounds. The tested BitSet allocation is absent. |
| Minecraft 0161 | ServerStatsCounter.sendStats directly iterates the dirty set and clears it after collecting values. |
| Minecraft 0258 | Entity no longer normalizes a vector for a separate fall-distance ray cast. Review onInsideBlock and its center intersection predicate. |
| Minecraft 0290 | EntityFluidInteraction now keeps a reusable accumulator per fluid tracker. It no longer allocates the tag-keyed map. The retired two-fluid helper is archived alongside this patch. |

These are source comparisons. Check the affected behavior after every upstream change. In particular, 26.4 stores per-block biome values in chunk sections. The optional Leaf lookup uses loaded chunk data before falling back to the normal resolver. A 26.3 cache keyed by quart coordinates cannot represent those per-block values. Review configuration migrations against Paper's legacy Spigot and Bukkit import code. Use copies of worlds and preserve the original installation for rollback.

### Shared changes during a version upgrade

For Leaf, preparation compares each path changed since the recorded base with the incoming Git tree. Identical paths, including deletions already performed downstream, need no further application. The two sides of a rename are compared separately. A downstream edit to a file removed upstream still requires resolution. Inspect all reported excluded paths and the staged diff before accepting the new cursor. The 26.4.1 replay in `replay.sh` uses a synthetic descendant of the actual Leaf baseline, the initial port's patch trees and independent file changes. It checks that the shared changes converge while downstream files and tooling survive. Run the full build for the proposed integration as well.
