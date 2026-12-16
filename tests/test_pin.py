"""Copyright (c) 2026 Edward Chalk <edward.chalk@sapientronic.ai>. MIT licence; see LICENSE.

The pin: check_pin.py holds on the release and fails, in a sentence naming the cause, for each of: home absent;
manifest absent; manifest changed; a file missing; a file's bytes changed.

The package, the tools and the releases are copied to a temporary folder, and every fault is planted there. The real
files are never altered. The same checks are made on the library as an installed package, in a temporary folder that
imitates site-packages, with the manifest under certified_maths_releases/ beside certified_maths/. Where the
manifest of the package's release exists it is copied and checked as it stands. Where it does not, the copy makes a
release of the same name from the copied files with the copied make_release.py.

The checks run in processes of their own that do not see the packages installed on the machine (python -S), so a copy of
certified-maths that happens to be installed there cannot be found in place of the one a test has set up.
"""
import hashlib
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

import support
from certified_maths import RELEASE

CHECK_PIN = support.ROOT / "tools" / "check_pin.py"
REAL_MANIFEST = support.ROOT / "releases" / (RELEASE + ".json")


def _ignore(folder, names):
    return [n for n in names if n == "__pycache__" or n.endswith(".pyc")]


class Pin(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        """One pristine copy with its release; each test works on its own copy of it."""
        cls.pristine_tmp = pathlib.Path(tempfile.mkdtemp(prefix="certified-maths-pin-pristine-"))
        home = cls.pristine_tmp / "home"
        home.mkdir()
        shutil.copytree(support.ROOT / "certified_maths", home / "certified_maths", ignore=_ignore)
        shutil.copytree(support.ROOT / "tools", home / "tools", ignore=_ignore)
        (home / "releases").mkdir()
        if REAL_MANIFEST.exists():
            shutil.copy2(REAL_MANIFEST, home / "releases" / REAL_MANIFEST.name)
            cls.made_here = False
        else:
            r = subprocess.run([sys.executable, "-B", str(home / "tools" / "make_release.py"), RELEASE],
                               capture_output=True, cwd=str(home), env=support.python_env(), timeout=60)
            if r.returncode:
                raise RuntimeError(r.stderr.decode("utf-8", "replace"))
            cls.made_here = True
        cls.pristine = home

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.pristine_tmp, ignore_errors=True)

    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="certified-maths-pin-"))
        self.home = self.tmp / "home"
        shutil.copytree(self.pristine, self.home)
        self.manifest = self.home / "releases" / (RELEASE + ".json")
        self.pin = self.tmp / "certified-maths.pin.json"
        self.write_pin(self.home)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write_pin(self, home, release=RELEASE, sha=None):
        sha = sha or hashlib.sha256(self.manifest.read_bytes()).hexdigest()
        self.pin.write_text(json.dumps({"home": str(home), "release": release, "release_sha256": sha}),
                            encoding="utf-8")

    def check(self, **env):
        return subprocess.run([sys.executable, "-S", "-B", str(CHECK_PIN), str(self.pin)], capture_output=True,
                              cwd=str(self.tmp), env=support.python_env(**env), timeout=60)

    def assertFails(self, r, *words):
        self.assertNotEqual(0, r.returncode)
        said = r.stderr.decode("utf-8").strip()
        self.assertTrue(said.endswith("."), said)
        for w in words:
            self.assertIn(w, said)
        return said

    def test_the_pin_holds_on_the_release(self):
        r = self.check()
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertIn("The pin holds", r.stdout.decode("utf-8"))
        files = json.loads(self.manifest.read_text(encoding="utf-8"))["files"]
        self.assertIn("certified_maths/certify.py", files)
        self.assertFalse([f for f in files if "__pycache__" in f or not f.startswith("certified_maths/")])

    def test_the_real_release_matches_the_package(self):
        if not REAL_MANIFEST.exists():
            self.skipTest("the release is made last; this check runs once it exists")
        self.assertFalse(self.made_here)
        r = self.check()
        self.assertEqual(0, r.returncode, r.stderr)

    def test_home_absent(self):
        self.write_pin(self.tmp / "no-such-home")
        self.assertFails(self.check(), "is not there", "no-such-home")

    def test_manifest_absent(self):
        sha = hashlib.sha256(self.manifest.read_bytes()).hexdigest()
        self.manifest.unlink()
        self.write_pin(self.home, sha=sha)
        self.assertFails(self.check(), "The release %s is not in" % RELEASE)

    def test_manifest_changed(self):
        sha = hashlib.sha256(self.manifest.read_bytes()).hexdigest()
        self.manifest.write_bytes(self.manifest.read_bytes() + b" ")
        self.write_pin(self.home, sha=sha)
        self.assertFails(self.check(), "The manifest of release %s has sha256" % RELEASE, sha)

    def test_a_file_missing(self):
        (self.home / "certified_maths" / "certify.py").unlink()
        self.assertFails(self.check(), "certified_maths/certify.py", "is missing")

    def test_a_file_s_bytes_changed(self):
        p = self.home / "certified_maths" / "text.py"
        p.write_bytes(p.read_bytes() + b"# one line more\n")
        self.assertFails(self.check(), "certified_maths/text.py", "bytes differ")

    def test_the_environment_names_another_home(self):
        self.write_pin(self.tmp / "no-such-home")
        r = self.check(CERTIFIED_MATHS_HOME=str(self.home))
        self.assertEqual(0, r.returncode, r.stderr)

    def test_load_imports_from_the_pinned_home_and_refuses_one_read_elsewhere(self):
        code = ("import sys; sys.path.insert(0, %r); import check_pin; m = check_pin.load(%r); print(m.__file__)"
                % (str(support.ROOT / "tools"), str(self.pin)))
        r = subprocess.run([sys.executable, "-S", "-B", "-c", code], capture_output=True, cwd=str(self.tmp),
                           env=support.python_env(), timeout=60)
        self.assertEqual(0, r.returncode, r.stderr)
        got = pathlib.Path(r.stdout.decode("utf-8").strip()).resolve()
        self.assertTrue(str(got).startswith(str(self.home.resolve())), (got, self.home.resolve()))
        code = ("import sys; sys.path.insert(0, %r); sys.path.insert(0, %r); import certified_maths, check_pin; "
                "check_pin.load(%r)" % (str(support.ROOT), str(support.ROOT / "tools"), str(self.pin)))
        r = subprocess.run([sys.executable, "-S", "-B", "-c", code], capture_output=True, cwd=str(self.tmp),
                           env=support.python_env(), timeout=60)
        self.assertNotEqual(0, r.returncode)
        self.assertIn("already read from", r.stderr.decode("utf-8"))

    def test_a_release_is_never_rewritten(self):
        r = subprocess.run([sys.executable, "-B", str(self.home / "tools" / "make_release.py"), RELEASE],
                           capture_output=True, cwd=str(self.home), env=support.python_env(), timeout=60)
        self.assertNotEqual(0, r.returncode)
        self.assertIn("never rewritten", r.stderr.decode("utf-8"))


LOAD_SCRIPT = """
import json, sys
sys.path.insert(0, %(tools)r)
sys.path.insert(%(where)s, %(site)r)
%(first)s
before = list(sys.path)
import check_pin
out = {}
try:
    m = check_pin.load(%(pin)r)
    out.update(file=m.__file__, release=m.RELEASE, verified=str(check_pin.verify(%(pin)r)))
except check_pin.PinError as e:
    out.update(error=str(e))
out.update(same_path=sys.path == before, imported="certified_maths" in sys.modules)
print(json.dumps(out))
"""


class InstalledPin(unittest.TestCase):
    """The library as an installed package: certified_maths/ in a folder that imitates site-packages, with the manifests
    beside it as certified_maths_releases/. Each test runs check_pin.load in a process of its own."""

    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="certified-maths-pin-installed-"))
        self.site = self.tmp / "site-packages"
        self.site.mkdir()
        shutil.copytree(support.ROOT / "certified_maths", self.site / "certified_maths", ignore=_ignore)
        (self.site / "certified_maths_releases").mkdir()
        self.manifest = self.site / "certified_maths_releases" / (RELEASE + ".json")
        shutil.copy2(REAL_MANIFEST, self.manifest)
        self.pin = self.tmp / "certified-maths.pin.json"
        self.pin.write_text(json.dumps({"release": RELEASE, "release_sha256": hashlib.sha256(
            REAL_MANIFEST.read_bytes()).hexdigest()}), encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def load(self, first="", where="len(sys.path)"):
        code = LOAD_SCRIPT % {"tools": str(support.ROOT / "tools"), "site": str(self.site), "pin": str(self.pin),
                              "first": first, "where": where}
        r = subprocess.run([sys.executable, "-I", "-S", "-B", "-c", code], capture_output=True, cwd=str(self.tmp),
                           env=support.python_env(), timeout=60)
        self.assertEqual(0, r.returncode, r.stderr.decode("utf-8", "replace"))
        return json.loads(r.stdout.decode("utf-8"))

    def assertRefused(self, got, *words):
        self.assertIn("error", got, got)
        self.assertTrue(got["error"].endswith("."), got["error"])
        for w in words:
            self.assertIn(w, got["error"])
        self.assertFalse(got["imported"], got)

    def test_the_pin_holds_on_the_installed_package(self):
        got = self.load()
        self.assertNotIn("error", got, got)
        self.assertEqual(RELEASE, got["release"])
        self.assertTrue(pathlib.Path(got["file"]).resolve().is_relative_to((self.site / "certified_maths").resolve()), got)
        self.assertEqual(self.site.resolve(), pathlib.Path(got["verified"]).resolve())

    def test_sys_path_is_unchanged_after_load(self):
        got = self.load()
        self.assertNotIn("error", got, got)
        self.assertTrue(got["same_path"], got)

    def test_a_home_that_is_not_there_gives_way_to_the_installed_package(self):
        self.pin.write_text(json.dumps({"home": str(self.tmp / "no-such-home"), "release": RELEASE,
                                        "release_sha256": hashlib.sha256(REAL_MANIFEST.read_bytes()).hexdigest()}),
                            encoding="utf-8")
        got = self.load()
        self.assertNotIn("error", got, got)
        self.assertEqual(self.site.resolve(), pathlib.Path(got["verified"]).resolve())

    def test_a_changed_file_is_refused(self):
        p = self.site / "certified_maths" / "text.py"
        p.write_bytes(p.read_bytes() + b"# one line more\n")
        self.assertRefused(self.load(), "certified_maths/text.py", "bytes differ")

    def test_a_missing_file_is_refused(self):
        (self.site / "certified_maths" / "certify.py").unlink()
        self.assertRefused(self.load(), "certified_maths/certify.py", "is missing")

    def test_a_changed_manifest_is_refused(self):
        self.manifest.write_bytes(self.manifest.read_bytes() + b" ")
        self.assertRefused(self.load(), "The manifest of release %s has sha256" % RELEASE)

    def test_a_wrong_package_first_on_the_path_is_refused_and_never_used(self):
        wrong = self.tmp / "wrong"
        (wrong / "certified_maths").mkdir(parents=True)
        marker = self.tmp / "the-wrong-package-ran"
        (wrong / "certified_maths" / "__init__.py").write_text(
            "open(%r, 'w').close()\nRELEASE = %r\n" % (str(marker), RELEASE), encoding="utf-8")
        got = self.load(first="sys.path.insert(0, %r)" % str(wrong))
        self.assertRefused(got, "has no release manifests beside it")
        self.assertFalse(marker.exists())
        self.assertTrue(got["same_path"], got)


if __name__ == "__main__":
    unittest.main()
