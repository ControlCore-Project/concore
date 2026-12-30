"""Query parameters of /build and /clear must not reach cmd.exe unchecked."""

import os
import sys
from unittest.mock import patch

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

pytest.importorskip(
    "flask", reason="flask not installed — skipping server endpoint tests"
)


@pytest.fixture
def server():
    with patch.dict(os.environ, {"FLASK_SECRET_KEY": "test-flask-secret-key"}):
        import fri.server.main as mod

    mod.app.config["TESTING"] = True
    calls = []

    def fake_call(args, **kwargs):
        calls.append(args)
        return 0

    with patch.object(mod.platform, "uname", return_value=("Windows",)):
        with patch.object(mod, "call", fake_call):
            with patch.object(mod.subprocess, "check_output", return_value=b""):
                with mod.app.test_client() as client:
                    yield client, calls


@pytest.mark.parametrize(
    "query",
    ["maxtime=100%26calc", "maxtime=abc", "params=a%3D1%26calc", "params=a%3D1|calc"],
)
def test_clear_rejects_unsafe_args(server, query):
    client, calls = server
    resp = client.post(f"/clear/study?{query}")
    assert resp.status_code == 400
    assert calls == []


@pytest.mark.parametrize(
    "query",
    [
        "fetch=sample%26calc",
        "fetch=sample&outdir=out%26calc",
        "fetch=sample&apikey=k%26calc",
        "fetch=sample&maxtime=100%26calc",
        "fetch=sample&params=a%3D1%26calc",
    ],
)
def test_build_rejects_unsafe_args(server, query):
    client, calls = server
    resp = client.post(f"/build/study?{query}")
    assert resp.status_code == 400
    assert calls == []


def test_clear_passes_valid_args(server):
    client, calls = server
    resp = client.post("/clear/study?maxtime=100&params=a%3D1%3Bb%3D[1,2]")
    assert resp.status_code == 201
    assert ["maxtime", "100"] in calls
    assert ["params", "a=1;b=[1,2]"] in calls
