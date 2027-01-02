"""Inspect pinned sources. Prepare exactly one review in a disposable checkout."""
import argparse
import concurrent.futures
import json
import os
from pathlib import Path
import re
import subprocess
import sys

LOCK = Path("scripts/upstreams/sources.json")
PROPS = Path("gradle.properties")
SHA = re.compile("[0-9a-f]{40}")
LAYERS = ("leaf-api/paper-patches", "leaf-server/paper-patches", "leaf-server/minecraft-patches")


def git(*args, data=None):
    return subprocess.run(["git", *args], input=data, stdout=subprocess.PIPE,
                          check=True, timeout=300).stdout


def prop(text, key):
    match = re.search(r"(?m)^" + key + r"[ \t]*=[ \t]*(\S+)", text)
    return match[1] if match else None


def url(source):
    return f"https://{source.get('host', 'github.com')}/{source['repo']}.git"


def revision(name, source):
    if name == "paper":
        return prop(PROPS.read_text(), "paperCommit")
    return source.get("revision", source.get("observed"))


def latest(source):
    ref = "refs/heads/" + source["branch"] if "branch" in source else "HEAD"
    lines = git("ls-remote", "--exit-code", url(source), ref).decode().splitlines()
    result = [line.split()[0] for line in lines if line.endswith("\t" + ref)]
    if len(result) != 1 or not SHA.fullmatch(result[0]):
        raise ValueError(f"Ambiguous result for {ref}")
    return result[0]


def scan(sources):
    changes, failed = [], []
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        tasks = {name: pool.submit(latest, source) for name, source in sources.items()}
        for name, task in tasks.items():
            old = revision(name, sources[name])
            try:
                new = task.result()
            except (ValueError, subprocess.SubprocessError) as exc:
                print(f"{name}: unavailable ({exc})", file=sys.stderr)
                if old:
                    failed.append(name)
                continue
            if old != new:
                print(f"{name}: {old} -> {new}", file=sys.stderr)
                changes.append({"name": name, "sha": new})
    print(json.dumps(changes))
    if failed:
        raise ValueError("Failed checks: " + ", ".join(failed))


def patch_id(content):
    result = git("patch-id", "--stable", data=content).split()
    return result[0] if result else None


def inheritance(old, new):
    """Only label evidence. Equal diffs do not prove runtime equivalence."""
    local = {}
    for layer in LAYERS:
        for path in Path(layer).rglob("*.patch"):
            content = path.read_bytes()
            local.setdefault(patch_id(content), []).append(str(path))
    for path in git("diff", "--name-only", "-z", old, new, "--", "*.patch").split(b"\0"):
        if not path:
            continue
        spec = new + ":" + os.fsdecode(path)
        if subprocess.run(["git", "cat-file", "-e", spec], stderr=subprocess.DEVNULL).returncode:
            continue
        fingerprint = patch_id(git("show", spec))
        if fingerprint and fingerprint in local:
            print(f"Matching patch ID: {ascii(os.fsdecode(path))} -> {local[fingerprint]}")
    recorded = git("log", "-100", "--format=%B", "HEAD").decode(errors="replace")
    for commit in git("rev-list", old + ".." + new).decode().splitlines():
        if re.search(r"@" + commit[:8] + r"\b", recorded):
            print(f"Previously cited commit prefix (verify repository): {commit}")


def leaf_delta(old, new):
    # A version port may already have performed the same deletes and renames.
    # Compare tree entries, including their modes. Treat each side of a rename
    # independently so a changed local source still triggers a delete conflict.
    def changed(base):
        paths = git("diff", "--no-renames", "--name-only", "-z", base, new, "--", ".",
                    ":(exclude).github/workflows/**", ":(exclude)gradle.properties",
                    ":(exclude)scripts/upstreams/**")
        return set(paths.split(b"\0")) - {b""}

    incoming = changed(old)
    pending = incoming & changed("HEAD")
    print(f"Leaf paths already identical: {len(incoming - pending)} of {len(incoming)}")
    if not pending:
        return b""
    return git("--literal-pathspecs", "diff", "--no-renames", "--binary", "--full-index",
               old, new, "--", *map(os.fsdecode, sorted(pending)))


def prepare(name, new, sources):
    source = sources[name]
    old = revision(name, source)
    if not (SHA.fullmatch(new) and old and SHA.fullmatch(old)):
        raise ValueError("A full SHA and a reviewed starting point are required")
    if git("status", "--porcelain"):
        raise ValueError("Use a clean, disposable checkout")
    if old == new:
        raise ValueError("Already current")
    git("fetch", "--no-tags", url(source), old, new)
    git("merge-base", "--is-ancestor", old, new)
    target = prop(PROPS.read_text(), "mcVersion")
    files = git("ls-tree", "--name-only", new).splitlines()
    properties = git("show", new + ":gradle.properties").decode() if b"gradle.properties" in files else ""
    version = prop(properties, "mcVersion") or prop(properties, "minecraft_version")
    print(f"{source['repo']} {old} -> {new}, Minecraft {version} (target {target})")
    if not target or version != target:
        raise ValueError("Unknown or incompatible Minecraft version. Manual review required.")
    inheritance(old, new)
    paper = prop(properties, "paperCommit")
    if paper:
        current = prop(PROPS.read_text(), "paperCommit")
        print(f"Paper base: {paper} (downstream {current})")
        if paper == current:
            print("Already shares the pinned Paper base")
    if name == "paper":
        PROPS.write_text(PROPS.read_text().replace("paperCommit=" + old, "paperCommit=" + new))
        if prop(PROPS.read_text(), "paperCommit") != new:
            raise ValueError("Unexpected paperCommit format")
        git("add", "--", str(PROPS))
        return
    if name == "leaf":
        # Replay Leaf's delta only. Downstream owns Paper selection and CI.
        diff = leaf_delta(old, new)
        if diff:
            git("apply", "--3way", "--index", "-", data=diff)
        print("Review separately:", git("diff", "--stat", old, new, "--",
              ".github/workflows", "gradle.properties", "scripts/upstreams").decode())
        source["revision"] = new
    else:
        # A donor proposal is deliberately incomplete until a maintainer ports or
        # accounts for it. Never merge an independent fork's tree.
        source["candidate"] = new
    LOCK.write_text(json.dumps(sources, indent=2) + "\n")
    git("add", "--", str(LOCK))


def main():
    sources = json.loads(LOCK.read_text())
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["scan", "prepare", "check"])
    parser.add_argument("name", nargs="?", choices=sources)
    parser.add_argument("sha", nargs="?")
    args = parser.parse_args()
    if args.command == "scan":
        scan({args.name: sources[args.name]} if args.name else sources)
    elif args.command == "prepare":
        if not args.name or not args.sha:
            parser.error("prepare requires NAME SHA")
        prepare(args.name, args.sha, sources)
    else:
        for name, source in sources.items():
            if "candidate" in source:
                raise ValueError(f"{name} requires a manual patch review")
            pin = revision(name, source)
            if pin is not None and not SHA.fullmatch(pin):
                raise ValueError(f"Invalid revision for {name}")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, subprocess.SubprocessError) as error:
        sys.exit(str(error))
