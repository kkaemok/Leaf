"""Export review evidence from the active stack. Do not infer missing licenses."""
import csv
import hashlib
import json
import re
import sys
from pathlib import Path

from sync import LAYERS, LOCK


def main():
    sources = json.loads(LOCK.read_text())
    repos = {item["repo"].lower(): name for name, item in sources.items()}
    output = csv.writer(sys.stdout)
    output.writerow(["patch", "sha256", "author", "subject", "licenses in header",
                     "source keys (mentions)", "source links", "recorded sync revisions"])
    for layer in LAYERS:
        for path in sorted(Path(layer).rglob("*.patch")):
            raw = path.read_bytes()
            header = raw.decode().split("diff --git", 1)[0]
            links = sorted(set(re.findall(r"https://(?:github.com|gitlab.com)/[^\s)<>]+", header)))
            keys = set()
            for link in links:
                repo = "/".join(link.split("/")[3:5]).removesuffix(".git")
                keys.add(repos.get(repo.lower(), repo))
            if "galemc.org" in header:
                keys.add("gale")
            fields = dict(re.findall(r"^(From|Subject): (.*)", header, re.M))
            licenses = re.findall(r"(?im)^.*licens(?:e|ed)(?: under)?: .*", header)
            output.writerow([path, hashlib.sha256(raw).hexdigest(), fields.get("From"),
                             fields.get("Subject"), " | ".join(licenses), " ".join(sorted(keys)),
                             " ".join(links), " ".join(re.findall(r"(?m)^rev: (\w+)", header))])


if __name__ == "__main__":
    main()
