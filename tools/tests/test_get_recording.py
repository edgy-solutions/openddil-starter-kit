"""Refuse paths of tools/get-recording.sh, run in a temp copy of the kit with a stub gh first on PATH.

No network and no port: the stub gh copies a prepared tarball and logs that it was called.
"""
import hashlib
import io
import os
import shutil
import subprocess
import tarfile

import pytest

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(TOOLS, "get-recording.sh")
BASH = shutil.which("bash")
pytestmark = pytest.mark.skipif(BASH is None, reason="no bash to run the script with")

INNER = b"edge one bytes"
STUB = """#!/bin/sh
echo "$@" >> "$STUB_LOG"
cp "$STUB_TAR" data-edge-01.tar
"""


def _tar_bytes():
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as t:
        info = tarfile.TarInfo("data/edge-01/a.gz")
        info.size = len(INNER)
        t.addfile(info, io.BytesIO(INNER))
    return buf.getvalue()


@pytest.fixture
def kit(tmp_path):
    root = tmp_path / "kit"
    (root / "tools").mkdir(parents=True)
    shutil.copy(SCRIPT, root / "tools" / "get-recording.sh")
    tar = _tar_bytes()
    (tmp_path / "good.tar").write_bytes(tar)
    sums = (f"{hashlib.sha256(tar).hexdigest()} *data-edge-01.tar\n"
            f"{hashlib.sha256(INNER).hexdigest()} *data/edge-01/a.gz\n")
    (root / "SHA256SUMS").write_text(sums, newline="\n")
    bindir = tmp_path / "bin"
    bindir.mkdir()
    gh = bindir / "gh"
    gh.write_text(STUB, newline="\n")
    gh.chmod(0o755)
    log = tmp_path / "gh.log"
    env = dict(os.environ, PATH=f"{bindir}{os.pathsep}{os.environ['PATH']}",
               STUB_LOG=str(log), STUB_TAR=str(tmp_path / "good.tar"))
    return {"root": root, "env": env, "log": log}


def _run(kit, *args):
    return subprocess.run([BASH, str(kit["root"] / "tools" / "get-recording.sh"), *args],
                          env=kit["env"], capture_output=True, text=True, timeout=60)


def _listing(root):
    return sorted(str(p.relative_to(root)) for p in root.rglob("*"))


def test_the_default_release_downloads_unpacks_and_checks(kit):
    r = _run(kit)
    assert r.returncode == 0, r.stderr
    assert "OK" in r.stdout
    assert (kit["root"] / "data/edge-01/a.gz").read_bytes() == INNER


def test_an_unknown_release_is_refused_with_nothing_written(kit):
    before = _listing(kit["root"])
    r = _run(kit, "recording-rev99")
    assert r.returncode == 2
    assert "no SHA256SUMS.recording-rev99 in this kit" in r.stderr
    assert "refusing" in r.stderr
    assert _listing(kit["root"]) == before
    assert not kit["log"].exists()  # gh was never called


def test_an_existing_data_directory_is_refused_with_nothing_written(kit):
    (kit["root"] / "data").mkdir()
    (kit["root"] / "data" / "keep.txt").write_text("mine")
    before = _listing(kit["root"])
    r = _run(kit)
    assert r.returncode == 2
    assert "data/ already exists" in r.stderr
    assert _listing(kit["root"]) == before
    assert (kit["root"] / "data" / "keep.txt").read_text() == "mine"
    assert not kit["log"].exists()


def _alter_sum(kit):
    sums = kit["root"] / "SHA256SUMS"
    lines = sums.read_text().splitlines()
    lines[1] = "0" * 64 + lines[1][64:]  # the unpacked file's sum
    sums.write_text("\n".join(lines) + "\n", newline="\n")


def test_an_altered_sum_fails_the_check(kit):
    _alter_sum(kit)
    r = _run(kit)
    assert r.returncode == 1
    assert "CHECK FAILED" in r.stderr
    assert "OK" not in r.stdout


def test_known_gap_an_altered_sum_leaves_the_unpacked_data(kit):
    # KNOWN GAP: a failed check should leave no data/ behind, so the next run is not
    # refused for "data/ already exists" and bad data is not left to be used. Today the
    # script has unpacked into data/ before it checks, and leaves it; the message tells
    # the user to delete it. This pins today's behaviour.
    _alter_sum(kit)
    r = _run(kit)
    assert r.returncode == 1
    assert (kit["root"] / "data" / "edge-01" / "a.gz").exists()
    r2 = _run(kit)
    assert r2.returncode == 2 and "data/ already exists" in r2.stderr
