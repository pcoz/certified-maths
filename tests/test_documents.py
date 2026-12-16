"""The documents and the examples.

Copyright (c) 2026 Edward Chalk <edward.chalk@sapientronic.ai>. MIT licence; see LICENSE.

Every Python block of a document that is followed by "It prints:" is run in a process of its own, and what it prints
is compared with the page, character for character.  So is every program of examples/ with the page of the guide that
shows it.  Links between the documents lead to files and headings that exist, and the version, the changelog and the
release agree.
"""
import pathlib
import re
import subprocess
import sys

import pytest

import support
from certified_maths import RELEASE, __version__

ROOT = support.ROOT
DOCUMENTS = [ROOT / "README.md", ROOT / "CHANGELOG.md"] + sorted((ROOT / "docs").glob("*.md")) \
    + sorted((ROOT / "ebook").rglob("*.md"))
FENCE = re.compile(r"^```(\w*)\n(.*?)^```\n", re.S | re.M)
PUBLIC = "https://github.com/pcoz/certified-maths/blob/main/"
IMAGES = "https://raw.githubusercontent.com/pcoz/certified-maths/main/"


def _name(path):
    return path.relative_to(ROOT).as_posix()


def _run(args):
    r = subprocess.run([sys.executable, "-B"] + args, capture_output=True, cwd=str(ROOT),
                       env=support.python_env(PYTHONPATH=str(ROOT), PYTHONIOENCODING="utf-8"), timeout=300)
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
    return r.stdout.decode("utf-8").replace("\r\n", "\n")


def _examples():
    out = []
    for doc in DOCUMENTS:
        text = doc.read_text(encoding="utf-8")
        found = list(FENCE.finditer(text))
        for i, m in enumerate(found):
            if m.group(1) == "python":
                assert i + 1 < len(found), "%s ends with a block that shows no output" % doc.name
                gap = text[m.end():found[i + 1].start()].strip()
                assert gap == "It prints:", "%s: a Python block is not followed by its output" % doc.name
                out.append((_name(doc), len(out), m.group(2), found[i + 1].group(2)))
    return out


EXAMPLES = _examples()


def test_the_documents_have_their_examples():
    by = {}
    for name, *_ in EXAMPLES:
        by[name] = by.get(name, 0) + 1
    assert by["README.md"] == 1 and by["docs/quickstart.md"] == 2 and by["docs/guide.md"] >= 15
    assert sum(n for name, n in by.items() if name.startswith("ebook/")) >= 3


@pytest.mark.parametrize("name,number,code,shown", EXAMPLES, ids=["%s-%d" % e[:2] for e in EXAMPLES])
def test_each_example_prints_what_its_page_shows(name, number, code, shown):
    assert _run(["-c", code]) == shown


def test_each_program_prints_what_the_guide_shows():
    guide = (ROOT / "docs" / "guide.md").read_text(encoding="utf-8")
    shown = re.findall(r"^`examples/(\w+)\.py` prints:\n\n```\n(.*?)^```\n", guide, re.S | re.M)
    assert sorted(n for n, _ in shown) == sorted(p.stem for p in (ROOT / "examples").glob("*.py"))
    for name, page in shown:
        assert _run([str(ROOT / "examples" / (name + ".py"))]) == page, name


def _anchor(heading):
    return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


def test_every_link_leads_somewhere():
    checked = 0
    for doc in DOCUMENTS:
        text = FENCE.sub("", doc.read_text(encoding="utf-8"))
        for target in re.findall(r"\]\(([^)\s]+)\)", text):
            if target.startswith(PUBLIC):
                target, base = target[len(PUBLIC):], ROOT
            elif target.startswith(IMAGES):
                target, base = target[len(IMAGES):], ROOT
            elif target.startswith("http"):
                continue
            else:
                base = doc.parent
                assert doc.name != "README.md", "README.md has a relative link, %s" % target
            path, _, anchor = target.partition("#")
            to = (base / path).resolve() if path else doc
            assert to.is_file(), "%s links to %s" % (_name(doc), target)
            if anchor:
                heads = {_anchor(h) for h in re.findall(r"^#+ (.+)$", to.read_text(encoding="utf-8"), re.M)}
                assert anchor in heads, "%s links to the heading %s" % (_name(doc), target)
            checked += 1
    assert checked > 60


def test_the_version_the_changelog_and_the_release_agree():
    assert RELEASE == "certified-maths-" + __version__
    project = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert re.search(r'(?m)^version = "([^"]+)"$', project).group(1) == __version__
    assert re.search(r"(?m)^## %s$" % re.escape(__version__), (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))
    assert (ROOT / "releases" / (RELEASE + ".json")).is_file()


def test_no_document_names_a_folder_of_one_machine():
    for path in DOCUMENTS + sorted((ROOT / "examples").glob("*.py")):
        assert not re.search(r"[A-Za-z]:\\|/c/|\\temp|Users[\\/]", path.read_text(encoding="utf-8")), _name(path)
