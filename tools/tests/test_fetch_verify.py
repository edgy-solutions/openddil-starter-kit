"""fetch_recording in tools/new-algo-repo.sh: check the archives first, unpack only safe ones.

The function is cut out of the script and run on its own over tarballs built in
tmp_path (the --recording-from route), so there is no network and no port.
"""
from __future__ import annotations

import hashlib
import io
import os
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "new-algo-repo.sh"
BASH = shutil.which("bash")
pytestmark = pytest.mark.skipif(BASH is None, reason="no bash to run the script with")

HARNESS = r'''
set -uo pipefail
die() { echo "new-algo-repo: $*" >&2; exit 1; }
native() { printf '%s' "$1"; }
PY=("$PYTHON")
SUMCHECK=(sha256sum -c --quiet)
recording_from="$SRC"
recording=test-recording
WORK=$(mktemp -d)
eval "$(sed -n '/^fetch_recording() {$/,/^}$/p' "$SCRIPT")"
cd "$TARGET"
fetch_recording
'''


def _tar(members) -> bytes:
    """members: list of (name, kind, payload); kind is file, sym, hard, dev, fifo or dir."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.GNU_FORMAT) as t:
        for name, kind, payload in members:
            info = tarfile.TarInfo(name)
            info.mtime = 0
            if kind == "file":
                info.size = len(payload)
                t.addfile(info, io.BytesIO(payload))
                continue
            info.type = {"sym": tarfile.SYMTYPE, "hard": tarfile.LNKTYPE,
                         "dev": tarfile.CHRTYPE, "fifo": tarfile.FIFOTYPE,
                         "dir": tarfile.DIRTYPE}[kind]
            if kind in ("sym", "hard"):
                info.linkname = payload
            t.addfile(info)
    return buf.getvalue()


def _run(tmp_path, tar_bytes, sum_override=None, list_tar=True):
    digest = sum_override or hashlib.sha256(tar_bytes).hexdigest()
    return _go(tmp_path, tar_bytes, f"{digest} *data-x.tar\n" if list_tar else "")


def _go(tmp_path, tar_bytes, sums_text):
    src, target = tmp_path / "src", tmp_path / "target"
    src.mkdir()
    target.mkdir()
    (src / "data-x.tar").write_bytes(tar_bytes)
    (src / "SHA256SUMS").write_text(sums_text, newline="\n")
    env = dict(os.environ, SCRIPT=str(SCRIPT), TARGET=str(target), SRC=str(src),
               PYTHON=sys.executable, KIT_API="", api="")
    r = subprocess.run([BASH, "-c", HARNESS], env=env, capture_output=True, text=True, timeout=60)
    return r, target



def test_a_good_archive_unpacks_as_before(tmp_path):
    body = b"edge bytes"
    good = _tar([("data/edge-01/a.gz", "file", body)])
    # the sums name the tar and the file inside it, as the kit's SHA256SUMS does
    r, target = _go(tmp_path, good,
                    f"{hashlib.sha256(good).hexdigest()} *data-x.tar\n"
                    f"{hashlib.sha256(body).hexdigest()} *data/edge-01/a.gz\n")
    assert r.returncode == 0, r.stderr
    assert (target / "data/edge-01/a.gz").read_bytes() == body
    assert not (target / "data-x.tar").exists()


def test_a_dot_slash_member_under_data_unpacks(tmp_path):
    body = b"edge bytes"
    r, target = _run(tmp_path, _tar([("./data/edge-01/a.gz", "file", body)]))
    assert r.returncode == 0, r.stderr
    assert (target / "data/edge-01/a.gz").read_bytes() == body


@pytest.mark.parametrize("members,why", [
    ([("../outside.txt", "file", b"x")], "leaves the target"),
    ([("/abs-outside.txt", "file", b"x")], "absolute"),
    ([("data/../../outside.txt", "file", b"x")], "leaves the target"),
    ([("data/link", "sym", "../../.."), ("data/link/pwn.txt", "file", b"x")], "points outside"),
    ([("data/link", "sym", "/etc"), ("data/link/pwn.txt", "file", b"x")], "absolute"),
    ([("data/hard", "hard", "../../x")], "points outside"),
    ([("data/ok.gz", "file", b"fine"), ("data/dev", "dev", "")], "special"),
    ([("data/pipe", "fifo", "")], "special"),
    # Each link alone stays inside; together "data/d/e" is the folder above.
    ([("data/d", "sym", "."), ("data/d/e", "sym", ".."),
      ("data/d/e/outside.txt", "file", b"x")], "sits under a link"),
    ([("data/in", "sym", "sub"), ("data/in/ok.gz", "file", b"x")], "sits under a link"),
    # Inside the checkout but not in data/: the sums come with the archive and
    # would not catch these.
    ([("data/ok.gz", "file", b"fine"), (".git/hooks/post-commit", "file", b"#!/bin/sh\n")], "outside data/"),
    ([("tools/new-algo-repo.sh", "file", b"#!/bin/sh\n")], "outside data/"),
    ([("database/x.gz", "file", b"x")], "outside data/"),
    ([("data/up", "sym", "../tools")], "points outside data/"),
    ([("data/h", "hard", ".git/config")], "points outside data/"),
    # data itself as a link: everything "under data/" would land where it points.
    ([("data", "sym", "tools"), ("data/x.gz", "file", b"x")], "points outside data/"),
    # A "./" entry for the archive's root is not in data/, so it stops the fetch too.
    ([("./", "dir", ""), ("./data/x.gz", "file", b"x")], "outside data/"),
], ids=["dotdot", "absolute", "inner-dotdot", "symlink-up-then-file", "symlink-abs",
        "hardlink-out", "device-after-good-member", "fifo", "link-chain-out",
        "file-under-inside-link", "git-hook", "over-a-tracked-file", "data-prefix-lookalike",
        "symlink-to-sibling", "hardlink-to-git-config", "data-is-a-symlink", "dot-root-entry"])
def test_a_hostile_archive_is_refused_whole_and_nothing_is_written(tmp_path, members, why):
    r, target = _run(tmp_path, _tar(members))
    assert r.returncode == 1
    assert why in r.stderr and "nothing was unpacked" in r.stderr
    assert sorted(p.name for p in target.iterdir()) == ["data-x.tar"]
    assert not (tmp_path / "outside.txt").exists()


def test_a_sum_mismatch_never_opens_the_archive(tmp_path):
    # Not even a tar: if it were opened it would fail differently.
    r, target = _run(tmp_path, b"not a tar at all", sum_override="0" * 64)
    assert r.returncode == 1
    assert "doesn't match its sum" in r.stderr and "nothing was unpacked" in r.stderr
    assert sorted(p.name for p in target.iterdir()) == ["data-x.tar"]


def test_a_mismatch_is_caught_before_a_hostile_member_could_land(tmp_path):
    r, target = _run(tmp_path, _tar([("../outside.txt", "file", b"x")]), sum_override="f" * 64)
    assert r.returncode == 1 and "doesn't match its sum" in r.stderr
    assert not (tmp_path / "outside.txt").exists()


def test_an_archive_with_no_sum_is_refused(tmp_path):
    r, target = _run(tmp_path, _tar([("data/a.gz", "file", b"x")]), list_tar=False)
    assert r.returncode == 1 and "has no sum" in r.stderr
    assert not (target / "data").exists()
