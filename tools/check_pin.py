"""Copyright (c) 2026 Edward Chalk <edward.chalk@sapientronic.ai>. MIT licence; see LICENSE.

Verify a pin of certified-maths, and import certified_maths only from the place the pin verifies. Standard library only.

A pin is a JSON file with the fields "release" and "release_sha256", and optionally "home". "release_sha256" is the
sha256 of the release manifest <release>.json, which lists every file of the release with its own sha256.

The library is read from one of three places, in this order:

1. the folder named by the environment variable CERTIFIED_MATHS_HOME, and no other when it is set;
2. the folder named by the pin's "home", when the pin has one and the folder is there;
3. the installed package, found with importlib.util.find_spec without being imported, and accepted only when the
   folder holding certified_maths/ also holds certified_maths_releases/, where the installed package keeps its manifests.

A folder of the first two kinds holds certified_maths/ and releases/<release>.json. A relative folder is read from the folder
that contains the pin file. The check is the same in each place: the manifest must have the sha256 the pin names, and
every file the manifest names must be there with the bytes it names.

verify(pin_path) returns the place as a path when the pin holds. Otherwise it raises PinError with a sentence that
names the cause: the pin cannot be read, the library is in none of the places, the manifest is absent or differs from
the pin, a file is missing, or a file's bytes differ.

load(pin_path) checks the pin and then imports certified_maths from the verified place and returns it. For a folder, the
folder is put first on sys.path for the import and taken off again. For the installed package, sys.path is left as it
is. It refuses a certified_maths that has already been read from somewhere else, a certified_maths read from outside the verified
place, and a package that does not say it is the release the pin names.

Usage: check_pin.py PIN.json
"""
import hashlib
import importlib
import importlib.util
import json
import os
import pathlib
import sys

PACKAGE = "certified_maths"
ENVIRONMENT = "CERTIFIED_MATHS_HOME"
MANIFESTS_FOLDER = "releases"              # in a folder that holds the library
MANIFESTS_INSTALLED = "certified_maths_releases"  # in the installed package, beside certified_maths/


class PinError(Exception):
    pass


def _read(pin_path):
    """(pin path, home or None, release, release_sha256), checked."""
    pin_path = pathlib.Path(pin_path)
    try:
        pin = json.loads(pin_path.read_text(encoding="utf-8"))
        home, release, want = pin.get("home"), pin["release"], pin["release_sha256"]
        if not isinstance(release, str) or not isinstance(want, str) or not (home is None or isinstance(home, str)):
            raise TypeError("its fields are not strings")
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        raise PinError("The pin of certified-maths, %s, cannot be read: %s." % (pin_path, e))
    return pin_path, home, release, want


def _folder(name, pin_path):
    home = pathlib.Path(name)
    if not home.is_absolute():
        home = (pin_path.parent / home).resolve()
    return home


def _spec():
    try:
        return importlib.util.find_spec(PACKAGE)
    except (ImportError, ValueError):
        return None


def _installed():
    """The folder that holds an installed certified_maths with certified_maths_releases beside it, or None. Nothing is imported."""
    spec = _spec()
    if spec is None or not spec.origin:
        return None
    try:
        home = pathlib.Path(spec.origin).resolve().parents[1]
    except (OSError, IndexError):
        return None
    return home if (home / MANIFESTS_INSTALLED).is_dir() else None


def _locate(pin_path, home_named):
    """(the place, the folder of its manifests, whether it is the installed package)."""
    named = os.environ.get(ENVIRONMENT)
    if named:
        home = _folder(named, pin_path)
        if not home.is_dir():
            raise PinError("The home of certified-maths, %s, named by the environment variable %s, is not there." % (
                home, ENVIRONMENT))
        return home, home / MANIFESTS_FOLDER, False
    if home_named is not None:
        home = _folder(home_named, pin_path)
        if home.is_dir():
            return home, home / MANIFESTS_FOLDER, False
    installed = _installed()
    if installed is not None:
        return installed, installed / MANIFESTS_INSTALLED, True
    spec = _spec()
    found = ("the package %s found at %s has no release manifests beside it" % (PACKAGE, spec.origin)
             if spec is not None and spec.origin else "no installed package certified-maths was found")
    if home_named is not None:
        raise PinError("The pin %s names the home %s, which is not there, and %s." % (
            pin_path, _folder(home_named, pin_path), found))
    raise PinError("The pin %s names no home, and %s." % (pin_path, found))


def _verify(pin_path):
    """(the place, whether it is the installed package, the release)."""
    pin_path, home_named, release, want = _read(pin_path)
    home, manifests, installed = _locate(pin_path, home_named)
    man = manifests / (release + ".json")
    if not man.is_file():
        raise PinError("The release %s is not in %s." % (release, manifests))
    raw = man.read_bytes()
    got = hashlib.sha256(raw).hexdigest()
    if got != want:
        raise PinError("The manifest of release %s has sha256 %s. The pin %s names %s." % (release, got, pin_path,
                                                                                            want))
    try:
        files = json.loads(raw.decode("utf-8"))["files"]
    except (ValueError, KeyError, TypeError) as e:
        raise PinError("The manifest of release %s cannot be read: %s." % (release, e))
    for rel, sha in sorted(files.items()):
        f = home / rel
        if not f.is_file():
            raise PinError("The file %s of release %s is missing from %s." % (rel, release, home))
        if hashlib.sha256(f.read_bytes()).hexdigest() != sha:
            raise PinError("The file %s in %s does not match release %s, because its bytes differ." % (
                rel, home, release))
    return home, installed, release


def verify(pin_path):
    """The verified place of the library, as a path. Raises PinError naming the cause."""
    return _verify(pin_path)[0]


def _inside(path, folder):
    try:
        pathlib.Path(path).resolve().relative_to(pathlib.Path(folder).resolve())
        return True
    except (ValueError, TypeError, OSError):
        return False


def load(pin_path):
    """Verify the pin, then import certified_maths from the verified place and return the module."""
    home, installed, release = _verify(pin_path)
    package_folder = home / PACKAGE
    already = sys.modules.get(PACKAGE)
    if already is not None:
        where = getattr(already, "__file__", None)
        if not (where and _inside(where, package_folder)):
            raise PinError("certified-maths was already read from %s, which is outside the pinned home %s." % (where, home))
        module = already
    elif installed:
        module = importlib.import_module(PACKAGE)
    else:
        sys.path.insert(0, str(home))
        try:
            module = importlib.import_module(PACKAGE)
        finally:
            if sys.path and sys.path[0] == str(home):
                sys.path.pop(0)
    where = getattr(module, "__file__", None)
    if not (where and _inside(where, package_folder)):
        raise PinError("certified-maths was read from %s, which is outside the pinned home %s." % (where, home))
    if getattr(module, "RELEASE", None) != release:
        raise PinError("The package in %s says it is release %s. The pin names %s." % (
            home, getattr(module, "RELEASE", None), release))
    return module


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: check_pin.py PIN.json.")
    try:
        print("The pin holds:", verify(sys.argv[1]))
    except PinError as e:
        sys.exit(str(e))
