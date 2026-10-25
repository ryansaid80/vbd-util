#
# Copyright (c) 2025 Vaisala
# SPDX-License-Identifier: MIT
#
import struct
import zlib

import numpy as np
import pytest

from vbd_util import (
    VBChannel, VBData, encode_metadata, read_all, read_file, read_header, read_metadata, read_window,
    write_file,
)
from vbd_util.io import METADATA_MAGIC

FS = 100_000
START_INDEX = 1_752_270_600 * FS
META = {"sensor_id": "quasar", "prefix": "processed", "lat": 39.96995}


def make_record(start_index, n, seed=0):
    rng = np.random.default_rng(seed)
    d = VBData(FS, start_index)
    for _ in range(2):
        d.add_channel(VBChannel(data=rng.standard_normal(n)))
    return d


def test_magic_can_never_be_a_record():
    (fs,) = struct.unpack(">i", METADATA_MAGIC[:4])
    assert fs < 0
    assert METADATA_MAGIC[:7] != b"VAISALA"


def test_bare_suffix(tmp_path):
    d = make_record(START_INDEX, 1000)
    write_file(tmp_path / "s.vbd", d)
    write_file(tmp_path / "m.vbd", d, metadata=META)
    plain, with_meta = (tmp_path / "s.vbd").read_bytes(), (tmp_path / "m.vbd").read_bytes()
    assert with_meta.startswith(plain)                       # record is byte-identical; block is a pure suffix
    (r,) = list(read_file(tmp_path / "m.vbd"))
    assert r.metadata == META
    np.testing.assert_array_equal(r.channel(0), next(read_file(tmp_path / "s.vbd")).channel(0))
    assert read_metadata(tmp_path / "m.vbd") == META
    assert read_metadata(tmp_path / "s.vbd") == {}
    assert read_header(tmp_path / "m.vbd").n_samples == 1000


def test_framed_metadata_packet(tmp_path):
    recs = [make_record(START_INDEX + i * 100, 100, seed=i) for i in range(3)]
    write_file(tmp_path / "c.vbd", recs, framed=True, metadata=META)
    buf = (tmp_path / "c.vbd").read_bytes()
    assert buf[:7] == b"VAISALA" and buf[11:19] == METADATA_MAGIC
    got = list(read_file(tmp_path / "c.vbd"))
    assert len(got) == 3 and all(r.metadata == META for r in got)
    h = read_header(tmp_path / "c.vbd")
    assert h is not None and h.start_sample_index == START_INDEX and h.n_samples == 100
    assert read_all(tmp_path / "c.vbd").metadata == META
    assert read_window(tmp_path / "c.vbd", got[1].datetime, 0.001).metadata == META


def test_concatenated_bare_records_with_suffix(tmp_path):
    a, b = make_record(START_INDEX, 10), make_record(START_INDEX + 10, 10, seed=1)
    write_file(tmp_path / "m.vbd", [a, b], metadata=META)
    got = list(read_file(tmp_path / "m.vbd"))
    assert [r.start_sample_index for r in got] == [START_INDEX, START_INDEX + 10]
    assert all(r.metadata == META for r in got)


def test_later_blocks_override_earlier(tmp_path):
    d = make_record(START_INDEX, 10)
    write_file(tmp_path / "m.vbd", d, metadata={"sensor_id": "a", "x": 1})
    with open(tmp_path / "m.vbd", "ab") as fh:
        fh.write(encode_metadata({"sensor_id": "b"}))
    assert read_metadata(tmp_path / "m.vbd") == {"sensor_id": "b", "x": 1}


def block(version, payload, crc=None):
    crc = zlib.crc32(payload) if crc is None else crc
    return METADATA_MAGIC + struct.pack(">II", version, len(payload)) + payload + struct.pack(">I", crc)


@pytest.mark.parametrize("bad", [
    block(2, b'{"future": true}'),                  # unknown version
    block(1, b'{"sensor_id": "x"}', crc=0),         # checksum mismatch
    block(1, b'not json'),
    block(1, b'[1, 2]'),                            # JSON but not an object
])
def test_unreadable_metadata_never_blocks_samples(tmp_path, bad):
    d = make_record(START_INDEX, 10)
    write_file(tmp_path / "s.vbd", d)
    (tmp_path / "s.vbd").write_bytes((tmp_path / "s.vbd").read_bytes() + bad)
    with pytest.warns(UserWarning, match="Ignoring metadata"):
        (r,) = list(read_file(tmp_path / "s.vbd"))
    assert r.metadata == {} and r.n_samples == 10


def test_truncated_metadata_is_an_error(tmp_path):
    write_file(tmp_path / "s.vbd", make_record(START_INDEX, 10), metadata=META)
    (tmp_path / "s.vbd").write_bytes((tmp_path / "s.vbd").read_bytes()[:-3])
    with pytest.raises(ValueError, match="truncated"):
        list(read_file(tmp_path / "s.vbd"))
