"""Copyright (c) 2026 Edward Chalk <edward.chalk@sapientronic.ai>. MIT licence; see LICENSE.

Write a release manifest, which lists every file under certified_maths/ with the sha256 of its bytes. Files in __pycache__
and compiled files are left out. A release that has been made is never rewritten. Usage: make_release.py NAME
"""
import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
if len(sys.argv) != 2:
    sys.exit("Usage: make_release.py NAME.")
name = sys.argv[1]
files = {}
for p in sorted((ROOT / "certified_maths").rglob("*")):
    if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc":
        files[p.relative_to(ROOT).as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
out = ROOT / "releases" / (name + ".json")
if out.exists():
    sys.exit("The release %s already exists. A release is never rewritten." % name)
out.parent.mkdir(exist_ok=True)
out.write_bytes((json.dumps({"release": name, "files": files}, indent=1, sort_keys=True) + "\n").encode("utf-8"))
print(name, len(files), "files", "manifest sha256", hashlib.sha256(out.read_bytes()).hexdigest())
