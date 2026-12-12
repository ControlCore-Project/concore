import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="needs bash")


def _getgraph(tmp_path):
    downloads = tmp_path / "Downloads"
    downloads.mkdir()
    (downloads / "a.graphml").write_text("a")
    (downloads / "b.graphml").write_text("b")
    cwd = tmp_path / "cwd"
    cwd.mkdir()

    def run():
        return subprocess.run(
            ["bash", str(REPO / "getgraph")],
            cwd=cwd,
            env=dict(os.environ, HOME=str(tmp_path)),
            capture_output=True,
        )

    return downloads, cwd, run


def test_moves_graphs_out_of_downloads(tmp_path):
    downloads, cwd, run = _getgraph(tmp_path)
    assert run().returncode == 0
    assert (cwd / "a.graphml").read_text() == "a"
    assert (cwd / "b.graphml").read_text() == "b"
    assert list(downloads.iterdir()) == []


def test_keeps_downloads_when_a_copy_fails(tmp_path):
    downloads, cwd, run = _getgraph(tmp_path)
    # a directory with the same name makes cp fail, even when run as root
    (cwd / "a.graphml").mkdir()
    assert run().returncode != 0
    assert (downloads / "a.graphml").read_text() == "a"
