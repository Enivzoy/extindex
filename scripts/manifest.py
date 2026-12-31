"""Build the static catalog, including hashes for pre-manifest AniLife installations."""
import base64
import hashlib
import json
from pathlib import Path
import re
import subprocess


def git(*args):
    return subprocess.check_output(["git", *args])


def digest(data):
    return hashlib.sha256(data).hexdigest()


def build():
    path = Path("manifest.json")
    previous = json.loads(path.read_text(encoding="utf8")) if path.exists() else []
    history = {item["name"]: set(item["previous"]) | {item["sha256"]} for item in previous}
    if not previous:
        # Only needed once. Future runs carry previous hashes forward in the manifest.
        seen = set()
        for commit in git("log", "--format=%H", "--", "data/").decode().splitlines():
            for line in git("ls-tree", commit, "data/").decode().splitlines():
                metadata, filename = line.split("\t", 1)
                blob = metadata.split()[-1]
                if filename.endswith(".wasm") and (filename, blob) not in seen:
                    seen.add((filename, blob))
                    history.setdefault(Path(filename).name, set()).add(digest(git("cat-file", "blob", blob)))
    catalog = []
    for file in sorted(Path("data").iterdir()):
        if not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9._-]*\.(wasm|json|pb)", file.name):
            continue
        if file.is_symlink() or not file.is_file():
            raise ValueError(file.name)
        raw = file.read_bytes()
        if file.suffix == ".json":
            raw = base64.b64decode(json.loads(raw)["data"], validate=True)
        if file.suffix == ".wasm" and (not raw.startswith(b"\x00asm") or not 8 <= len(raw) <= 4 * 1024**2):
            raise ValueError(file.name)
        sha = digest(raw)
        catalog.append(dict(name=file.name, sha256=sha, previous=sorted(history.get(file.name, set()) - {sha})))
    if not catalog:
        raise ValueError("No providers found")
    path.write_text(json.dumps(catalog, indent=2) + "\n", encoding="utf8", newline="\n")


if __name__ == "__main__":
    build()
