"""Copyright (c) 2026 Edward Chalk <edward.chalk@sapientronic.ai>. MIT licence; see LICENSE.

Check a built package (a wheel, or a source archive) against the release it says it is. Standard library only.

It holds when: the archive carries the manifest of its release, with the bytes of releases/<release>.json in this
repository; every file the manifest names is in the archive with the sha256 the manifest gives; the archive holds no
file under certified_maths/ that the manifest does not name; and certified_maths/__init__.py says the same release as the
archive's version. Otherwise it stops with a sentence naming the first thing that failed.

Usage: check_package.py ARCHIVE [ARCHIVE ...]
"""
import hashlib
import json
import pathlib
import re
import sys
import tarfile
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]


def members(path):
    """The files of an archive as {name: bytes}, and the folder inside it where the manifests are."""
    path = pathlib.Path(path)
    if path.suffix == ".whl":
        with zipfile.ZipFile(path) as z:
            return {n: z.read(n) for n in z.namelist() if not n.endswith("/")}, "certified_maths_releases/"
    with tarfile.open(path) as t:
        out = {}
        for m in t.getmembers():
            if m.isfile():
                out[m.name.split("/", 1)[1]] = t.extractfile(m).read()
        return out, "releases/"


def check(path):
    version = re.match(r"certified[-_]maths-([0-9.]+?)(?:-py3.*\.whl|\.tar\.gz)$", pathlib.Path(path).name)
    if not version:
        return "The name of %s does not give a version." % path
    release = "certified-maths-" + version.group(1)
    files, where = members(path)
    ours = ROOT / "releases" / (release + ".json")
    if not ours.is_file():
        return "This repository holds no manifest of release %s." % release
    raw = files.get(where + release + ".json")
    if raw is None:
        return "%s does not carry the manifest of release %s." % (path, release)
    if raw != ours.read_bytes():
        return "The manifest of release %s in %s is not the one in this repository." % (release, path)
    named = json.loads(raw.decode("utf-8"))["files"]
    for rel, sha in sorted(named.items()):
        if rel not in files:
            return "The file %s of release %s is missing from %s." % (rel, release, path)
        if hashlib.sha256(files[rel]).hexdigest() != sha:
            return "The file %s in %s is not the file of release %s, because its bytes differ." % (rel, path, release)
    extra = sorted(n for n in files if n.startswith("certified_maths/") and n not in named)
    if extra:
        return "%s holds %s, which release %s does not name." % (path, extra[0], release)
    said = re.search(r'^RELEASE = "([^"]+)"', files["certified_maths/__init__.py"].decode("utf-8"), re.M)
    if not said or said.group(1) != release:
        return "certified_maths/__init__.py in %s says release %s. The archive's version gives %s." % (
            path, said and said.group(1), release)
    print("%s holds: release %s, %d files, manifest sha256 %s." % (
        pathlib.Path(path).name, release, len(named), hashlib.sha256(raw).hexdigest()))
    return None


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("Usage: check_package.py ARCHIVE [ARCHIVE ...]")
    for a in sys.argv[1:]:
        failed = check(a)
        if failed:
            sys.exit(failed)
