import shutil
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parent.parent

pytestmark = pytest.mark.skipif(
    shutil.which("g++") is None,
    reason="g++ not available",
)


@pytest.fixture(autouse=True)
def _skip_windows():
    if sys.platform == "win32":
        pytest.skip("SHM requires POSIX")


def _compile_and_run(payload, header="concore.hpp"):
    with tempfile.TemporaryDirectory(prefix="concore_shm_test_") as temp_dir:
        temp_path = Path(temp_dir)
        (temp_path / "concore.oport").write_text('{"1": "1"}', encoding="utf-8")

        source_file = temp_path / "shm_abort_test.cpp"
        binary_file = temp_path / "shm_abort_test"
        source_file.write_text(
            textwrap.dedent(
                f"""
                #include "{header}"
                #include <exception>
                #include <filesystem>
                #include <string>
                #include <vector>

                int main() {{
                    try {{
                        Concore concore;
                        std::filesystem::create_directories("out/1");
                        concore.delay = 0;
                        concore.simtime = 0;
                        concore.write(1, "payload", {payload});
                        if (std::filesystem::exists("out/1/payload")) {{
                            std::cerr << "write used the file path instead of shared memory" << std::endl;
                            return 2;
                        }}
                        return 0;
                    }} catch (const std::exception& error) {{
                        std::cerr << error.what() << std::endl;
                        return 1;
                    }}
                }}
                """
            ).lstrip(),
            encoding="utf-8",
        )

        compile_result = subprocess.run(
            [
                "g++",
                "-std=c++17",
                "-I",
                str(REPO_ROOT),
                "-o",
                str(binary_file),
                str(source_file),
            ],
            capture_output=True,
            text=True,
            timeout=60,
            cwd=temp_path,
        )
        if compile_result.returncode != 0:
            pytest.fail(f"g++ compile failed:\n{compile_result.stderr}")

        return subprocess.run(
            [str(binary_file)],
            capture_output=True,
            text=True,
            timeout=10,
            cwd=temp_path,
        )


def _string(size):
    return f"std::string({size}, 'a')"


def _vector(size):
    # Sent as "[0,1,1,...,1]": 3 + 2 * count characters, a 10 adds one more.
    count = (size - 3) // 2
    last = 1 if size % 2 else 10
    return (
        f"[] {{ std::vector<double> v({count}, 1.0); v.back() = {last}; return v; }}()"
    )


def test_oversized_payload_throws():
    result = _compile_and_run(_string(5000))
    assert result.returncode != 0
    assert "Aborting" in result.stderr
    assert "truncated" not in result.stderr.lower()


def test_within_limit_succeeds():
    result = _compile_and_run(_string(100))
    assert result.returncode == 0
    assert "Aborting" not in result.stderr
    assert "write used the file path instead of shared memory" not in result.stderr


# The segment is 4096 bytes: 8 for the sequence number, 1 for the final NUL.
WRITES = [
    ("concore.hpp", _string),
    ("concore.hpp", _vector),
    ("concoredocker.hpp", _vector),
]


@pytest.mark.parametrize(("header", "payload"), WRITES)
def test_exactly_at_limit_succeeds(header, payload):
    result = _compile_and_run(payload(4087), header)
    assert result.returncode == 0
    assert result.stderr == ""


@pytest.mark.parametrize("size", [4088, 4095, 4096])
@pytest.mark.parametrize(("header", "payload"), WRITES)
def test_over_limit_throws(header, payload, size):
    result = _compile_and_run(payload(size), header)
    assert result.returncode == 1
    assert f"payload ({size} bytes)" in result.stderr
    assert "Aborting" in result.stderr
    assert "truncated" not in result.stderr.lower()
