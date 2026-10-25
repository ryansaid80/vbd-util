#
# Copyright (c) 2025 Vaisala
# SPDX-License-Identifier: MIT
#
import struct
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest

from vbd_util import (
    VBChannel, VBData, concatenate, read_all, read_file, read_header, read_window, write_file,
)

FS = 100_000
START_INDEX = 1_752_270_600 * FS   # 2025-07-11T21:50:00Z
EXAMPLES = Path(__file__).parent.parent / "examples" / "data"


def make_record(start_index, n, n_channels=2, seed=0):
    rng = np.random.default_rng(seed)
    d = VBData(FS, start_index)
    for _ in range(n_channels):
        d.add_channel(VBChannel(data=rng.standard_normal(n)))
    return d


def assert_close(a, b):
    """Equal to within int16 quantization."""
    assert a.sample_frequency == b.sample_frequency
    assert a.start_sample_index == b.start_sample_index
    assert a.n_channels == b.n_channels
    for x, y in zip(a.channels, b.channels):
        tol = np.max(np.abs(x.data)) / 32767
        np.testing.assert_allclose(y.data, x.data, atol=tol)


def test_bare_roundtrip(tmp_path):
    d = make_record(START_INDEX, 1000)
    write_file(tmp_path / "s.vbd", d)
    assert (tmp_path / "s.vbd").stat().st_size == 16 + 2 * (12 + 2 * 1000)
    (r,) = list(read_file(tmp_path / "s.vbd"))
    assert_close(d, r)
    assert r.datetime == datetime(2025, 7, 11, 21, 50, tzinfo=timezone.utc)


def test_framed_roundtrip_and_read_all(tmp_path):
    recs = [make_record(START_INDEX + i * 500, 500, seed=i) for i in range(4)]
    write_file(tmp_path / "c.vbd", recs, framed=True)
    assert (tmp_path / "c.vbd").read_bytes()[:7] == b"VAISALA"
    got = list(read_file(tmp_path / "c.vbd"))
    assert len(got) == 4
    for a, b in zip(recs, got):
        assert_close(a, b)
    joined = read_all(tmp_path / "c.vbd")
    assert joined.n_samples == 2000
    np.testing.assert_allclose(joined.channel(1)[500:1000], got[1].channel(1))


def test_concatenated_bare_records(tmp_path):
    recs = [make_record(START_INDEX, 10, 1), make_record(START_INDEX + 10, 10, 1, seed=1)]
    write_file(tmp_path / "m.vbd", recs)
    assert len(list(read_file(tmp_path / "m.vbd"))) == 2


def test_framed_override_matches_detection(tmp_path):
    write_file(tmp_path / "c.vbd", make_record(START_INDEX, 10), framed=True)
    assert len(list(read_file(tmp_path / "c.vbd", framed=True))) == 1
    with pytest.raises(ValueError):
        list(read_file(tmp_path / "c.vbd", framed=False))


def test_empty_file(tmp_path):
    (tmp_path / "e.vbd").write_bytes(b"")
    assert list(read_file(tmp_path / "e.vbd")) == []
    assert read_header(tmp_path / "e.vbd") is None
    with pytest.raises(ValueError, match="no data"):
        read_all(tmp_path / "e.vbd")


@pytest.mark.parametrize("framed", [False, True])
def test_truncated_file(tmp_path, framed):
    write_file(tmp_path / "t.vbd", make_record(START_INDEX, 100), framed=framed)
    buf = (tmp_path / "t.vbd").read_bytes()
    (tmp_path / "t.vbd").write_bytes(buf[:-10])
    with pytest.raises(ValueError, match="truncated"):
        list(read_file(tmp_path / "t.vbd"))


def test_not_vbd(tmp_path):
    (tmp_path / "x.vbd").write_text("this is not a vbd file at all")
    assert read_header(tmp_path / "x.vbd") is None
    with pytest.raises(ValueError):
        list(read_file(tmp_path / "x.vbd"))


def test_gap_detected():
    a = make_record(START_INDEX, 10)
    b = make_record(START_INDEX + 11, 10)
    with pytest.raises(ValueError, match="not contiguous"):
        concatenate([a, b])


@pytest.mark.parametrize("framed", [False, True])
def test_read_header(tmp_path, framed):
    write_file(tmp_path / "h.vbd", make_record(START_INDEX, 123, 2), framed=framed)
    h = read_header(tmp_path / "h.vbd")
    assert h is not None
    assert h.framed == framed
    assert (h.sample_frequency, h.start_sample_index, h.n_channels, h.n_samples) == (FS, START_INDEX, 2, 123)


def test_read_window_across_records(tmp_path):
    recs = [make_record(START_INDEX + i * 1000, 1000, seed=i) for i in range(5)]
    write_file(tmp_path / "c.vbd", recs, framed=True)
    start = datetime(2025, 7, 11, 21, 50) + timedelta(microseconds=15_000)   # sample 1500
    w = read_window(tmp_path / "c.vbd", start, 0.02)                        # 2000 samples
    assert w.start_sample_index == START_INDEX + 1500
    assert w.n_samples == 2000
    full = read_all(tmp_path / "c.vbd")
    np.testing.assert_array_equal(w.channel(0), full.channel(0)[1500:3500])


def test_nan_and_inf_encoding(tmp_path):
    d = VBData(FS, START_INDEX)
    d.add_channel(VBChannel(data=np.array([1.0, np.nan, np.inf, -np.inf, -2.0])))
    write_file(tmp_path / "n.vbd", d)
    raw = np.frombuffer((tmp_path / "n.vbd").read_bytes()[28:], dtype=">i2")
    np.testing.assert_array_equal(raw, [16384, 0, 32767, -32767, -32767])


def test_scale_matches_sensor_rule(tmp_path):
    d = VBData(FS, START_INDEX)
    d.add_channel(VBChannel(data=np.array([0.5, -2.0, 1.0])))
    write_file(tmp_path / "s.vbd", d)
    (scale,) = struct.unpack_from(">d", (tmp_path / "s.vbd").read_bytes(), 20)
    assert scale == pytest.approx(32767 / 2.0)


@pytest.mark.skipif(not EXAMPLES.exists(), reason="example data not generated")
def test_example_files():
    snippet = read_all(EXAMPLES / "snippet.vbd")
    continuous = read_all(EXAMPLES / "continuous.vbd")
    assert len(list(read_file(EXAMPLES / "continuous.vbd"))) == 10
    w = read_window(EXAMPLES / "continuous.vbd", snippet.datetime, snippet.n_samples / FS)
    assert w.start_sample_index == snippet.start_sample_index
    np.testing.assert_allclose(w.channel(0), snippet.channel(0), atol=2 * np.max(np.abs(continuous.channel(0))) / 32767)
