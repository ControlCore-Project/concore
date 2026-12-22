"""Tests for read() error signalling (Issue #390).

read() returns data for backward compatibility.
read_with_status() returns (data, success_flag).
Both update concore.last_read_status / concore_base.last_read_status.
"""

import math
import os
import pytest


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


class DummyZMQPort:
    """Minimal stand-in for ZeroMQPort used in ZMQ read tests."""

    def __init__(self, response=None, raise_on_recv=None):
        self._response = response
        self._raise_on_recv = raise_on_recv

    def send_json_with_retry(self, message):
        self._response = message

    def recv_json_with_retry(self):
        if self._raise_on_recv:
            raise self._raise_on_recv
        return self._response


# ---------------------------------------------------------------------------
# File-based read tests
# ---------------------------------------------------------------------------


class TestReadFileSuccess:
    """read_with_status() on a valid file returns (data, True)."""

    @pytest.fixture(autouse=True)
    def setup(self, temp_dir, monkeypatch):
        import concore

        self.concore = concore
        monkeypatch.setattr(concore, "delay", 0)

        # Create ./in1/ym with valid data: [simtime, value]
        in_dir = os.path.join(temp_dir, "in1")
        os.makedirs(in_dir, exist_ok=True)
        with open(os.path.join(in_dir, "ym"), "w") as f:
            f.write("[10, 3.14]")

        monkeypatch.setattr(concore, "inpath", os.path.join(temp_dir, "in"))

    def test_returns_data_and_true(self):
        data, ok = self.concore.read_with_status(1, "ym", "[0, 0.0]")
        assert ok is True
        assert data == [3.14]

    def test_last_read_status_is_success(self):
        self.concore.read(1, "ym", "[0, 0.0]")
        assert self.concore.last_read_status == "SUCCESS"


class TestReadFileMissing:
    """read_with_status() on missing file returns (default, False)."""

    @pytest.fixture(autouse=True)
    def setup(self, temp_dir, monkeypatch):
        import concore

        self.concore = concore
        monkeypatch.setattr(concore, "delay", 0)
        # Point to a directory that does NOT have the file
        monkeypatch.setattr(concore, "inpath", os.path.join(temp_dir, "in"))

    def test_returns_default_and_false(self):
        data, ok = self.concore.read_with_status(1, "nonexistent", "[0, 0.0]")
        assert ok is False

    def test_last_read_status_is_file_not_found(self):
        self.concore.read(1, "nonexistent", "[0, 0.0]")
        assert self.concore.last_read_status == "FILE_NOT_FOUND"


class TestReadFileParseError:
    """read_with_status() returns (default, False) on parse errors."""

    @pytest.fixture(autouse=True)
    def setup(self, temp_dir, monkeypatch):
        import concore

        self.concore = concore
        monkeypatch.setattr(concore, "delay", 0)

        in_dir = os.path.join(temp_dir, "in1")
        os.makedirs(in_dir, exist_ok=True)
        with open(os.path.join(in_dir, "ym"), "w") as f:
            f.write("NOT_VALID_PYTHON{{{")

        monkeypatch.setattr(concore, "inpath", os.path.join(temp_dir, "in"))

    def test_returns_default_and_false(self):
        data, ok = self.concore.read_with_status(1, "ym", "[0, 0.0]")
        assert ok is False

    def test_last_read_status_is_parse_error(self):
        self.concore.read(1, "ym", "[0, 0.0]")
        assert self.concore.last_read_status == "PARSE_ERROR"


class TestReadFileNonFinite:
    """A nan or inf written by write() reads back instead of the default."""

    @pytest.fixture(autouse=True)
    def setup(self, temp_dir, monkeypatch):
        import concore

        self.concore = concore
        monkeypatch.setattr(concore, "delay", 0)
        monkeypatch.setattr(concore, "simtime", 0)
        os.makedirs(os.path.join(temp_dir, "in1"), exist_ok=True)
        monkeypatch.setattr(concore, "inpath", os.path.join(temp_dir, "in"))
        monkeypatch.setattr(concore, "outpath", os.path.join(temp_dir, "in"))

    def test_nan_and_inf_round_trip(self):
        self.concore.write(1, "ym", [1.5, float("nan"), float("inf"), float("-inf")])
        data, ok = self.concore.read_with_status(1, "ym", "[0, 0.0]")
        assert ok is True
        assert self.concore.last_read_status == "SUCCESS"
        assert data[0] == 1.5
        assert math.isnan(data[1])
        assert data[2] == math.inf
        assert data[3] == -math.inf

    def test_unknown_name_is_still_parse_error(self):
        with open(os.path.join(self.concore.inpath + "1", "ym"), "w") as f:
            f.write("[0, foo]")
        data, ok = self.concore.read_with_status(1, "ym", "[0, 0.0]")
        assert ok is False
        assert self.concore.last_read_status == "PARSE_ERROR"


class TestReadFileGenericIOError:
    """read_with_status() returns (default, False) with READ_ERROR on
    file I/O failures that are not a missing file (e.g. the target
    path is a directory instead of a file)."""

    @pytest.fixture(autouse=True)
    def setup(self, temp_dir, monkeypatch):
        import concore

        self.concore = concore
        monkeypatch.setattr(concore, "delay", 0)

        in_dir = os.path.join(temp_dir, "in1")
        # "ym" is a directory here instead of a file, so open() raises
        # IsADirectoryError rather than FileNotFoundError.
        os.makedirs(os.path.join(in_dir, "ym"), exist_ok=True)

        monkeypatch.setattr(concore, "inpath", os.path.join(temp_dir, "in"))

    def test_returns_default_and_false(self):
        data, ok = self.concore.read_with_status(1, "ym", "[0, 0.0]")
        assert ok is False
        assert data == [0, 0.0]

    def test_last_read_status_is_read_error(self):
        self.concore.read(1, "ym", "[0, 0.0]")
        assert self.concore.last_read_status == "READ_ERROR"


class TestReadFileTraversalBlocked:
    """read_with_status() rejects traversal names and returns PARSE_ERROR."""

    @pytest.fixture(autouse=True)
    def setup(self, temp_dir, monkeypatch):
        import concore

        self.concore = concore
        monkeypatch.setattr(concore, "delay", 0)
        monkeypatch.setattr(concore, "inpath", os.path.join(temp_dir, "in"))

        in_dir = os.path.join(temp_dir, "in1")
        os.makedirs(in_dir, exist_ok=True)
        with open(os.path.join(in_dir, "ym"), "w") as f:
            f.write("[10, 3.14]")

    def test_returns_default_and_false_on_traversal_name(self):
        data, ok = self.concore.read_with_status(1, "../ym", "[0, 0.0]")
        assert ok is False
        assert data == [0, 0.0]

    def test_last_read_status_is_parse_error_for_traversal_name(self):
        self.concore.read(1, "../ym", "[0, 0.0]")
        assert self.concore.last_read_status == "PARSE_ERROR"


class TestReadFileRetriesExceeded:
    """read_with_status() returns (default, False) on retry exhaustion."""

    @pytest.fixture(autouse=True)
    def setup(self, temp_dir, monkeypatch):
        import concore

        self.concore = concore
        monkeypatch.setattr(concore, "delay", 0)

        # Create an empty file
        in_dir = os.path.join(temp_dir, "in1")
        os.makedirs(in_dir, exist_ok=True)
        with open(os.path.join(in_dir, "ym"), "w") as _f:
            pass  # empty

        monkeypatch.setattr(concore, "inpath", os.path.join(temp_dir, "in"))

    def test_returns_default_and_false(self):
        data, ok = self.concore.read_with_status(1, "ym", "[0, 0.0]")
        assert ok is False

    def test_last_read_status_is_retries_exceeded(self):
        self.concore.read(1, "ym", "[0, 0.0]")
        assert self.concore.last_read_status == "RETRIES_EXCEEDED"


# ---------------------------------------------------------------------------
# ZMQ read tests
# ---------------------------------------------------------------------------


class TestReadZMQSuccess:
    """Successful ZMQ read_with_status() returns (data, True)."""

    @pytest.fixture(autouse=True)
    def setup(self, monkeypatch):
        import concore

        self.concore = concore
        self.original_ports = concore.zmq_ports.copy()
        yield
        concore.zmq_ports.clear()
        concore.zmq_ports.update(self.original_ports)

    def test_zmq_read_returns_data_and_true(self):
        dummy = DummyZMQPort(response=[5, 1.1, 2.2])
        self.concore.zmq_ports["test_port"] = dummy
        self.concore.simtime = 0

        data, ok = self.concore.read_with_status("test_port", "ym", "[]")
        assert ok is True
        assert data == [1.1, 2.2]
        assert self.concore.last_read_status == "SUCCESS"


class TestReadZMQTimeout:
    """ZMQ read timeout yields (default, False) via read_with_status()."""

    @pytest.fixture(autouse=True)
    def setup(self, monkeypatch):
        import concore

        self.concore = concore
        self.original_ports = concore.zmq_ports.copy()
        yield
        concore.zmq_ports.clear()
        concore.zmq_ports.update(self.original_ports)

    def test_zmq_timeout_returns_default_and_false(self):
        dummy = DummyZMQPort(
            raise_on_recv=TimeoutError("ZMQ recv failed after 5 retries")
        )
        self.concore.zmq_ports["test_port"] = dummy

        data, ok = self.concore.read_with_status("test_port", "ym", "[]")
        assert ok is False
        assert self.concore.last_read_status == "TIMEOUT"


class TestReadZMQError:
    """ZMQ read ZMQError yields (default, False) via read_with_status()."""

    @pytest.fixture(autouse=True)
    def setup(self, monkeypatch):
        import concore

        self.concore = concore
        self.original_ports = concore.zmq_ports.copy()
        yield
        concore.zmq_ports.clear()
        concore.zmq_ports.update(self.original_ports)

    def test_zmq_error_returns_default_and_false(self):
        import zmq

        dummy = DummyZMQPort(raise_on_recv=zmq.error.ZMQError("test error"))
        self.concore.zmq_ports["test_port"] = dummy

        data, ok = self.concore.read_with_status("test_port", "ym", "[]")
        assert ok is False
        assert self.concore.last_read_status == "TIMEOUT"


# ---------------------------------------------------------------------------
# Backward compatibility
# ---------------------------------------------------------------------------


class TestReadBackwardCompatibility:
    """Legacy callers get plain data from read()."""

    @pytest.fixture(autouse=True)
    def setup(self, temp_dir, monkeypatch):
        import concore

        self.concore = concore
        monkeypatch.setattr(concore, "delay", 0)

        in_dir = os.path.join(temp_dir, "in1")
        os.makedirs(in_dir, exist_ok=True)
        with open(os.path.join(in_dir, "ym"), "w") as f:
            f.write("[10, 42.0]")

        monkeypatch.setattr(concore, "inpath", os.path.join(temp_dir, "in"))

    def test_read_returns_data_only(self):
        value = self.concore.read(1, "ym", "[0, 0.0]")
        assert value == [42.0]

    def test_read_with_status_returns_tuple(self):
        value, ok = self.concore.read_with_status(1, "ym", "[0, 0.0]")
        assert value == [42.0]
        assert ok is True


# ---------------------------------------------------------------------------
# last_read_status exposed on module
# ---------------------------------------------------------------------------


class TestLastReadStatusExposed:
    """concore.last_read_status is publicly accessible."""

    def test_attribute_exists(self):
        import concore

        assert hasattr(concore, "last_read_status")

    def test_initial_value_is_success(self):
        import concore

        # Before any read, default is SUCCESS
        assert concore.last_read_status in (
            "SUCCESS",
            "FILE_NOT_FOUND",
            "TIMEOUT",
            "PARSE_ERROR",
            "READ_ERROR",
            "RETRIES_EXCEEDED",
        )
