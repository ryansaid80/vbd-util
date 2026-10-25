#
# Copyright (c) 2025 Vaisala
# SPDX-License-Identifier: MIT
#
"""
File I/O functions for reading and writing VBD (Vaisala Broadband Data) files.

A VBD file holds one or more records. Each record is (all big-endian):

    int32    sample frequency (Hz)
    int64    start sample index (samples since the Unix epoch at that rate)
    int32    number of channels
    per channel:
      int32      number of samples N
      float64    scale
      int16 x N  round(x * scale); the reader recovers x = sample / scale

Files come in two layouts, which read_file tells apart automatically:

    framed  every record is preceded by the 7 ASCII bytes "VAISALA" and an
            int32 record length (continuous recording files on the sensor)
    bare    records with no framing, normally exactly one (snippets downloaded
            from the sensor's HTTP API)

Either layout may also hold optional metadata blocks (see METADATA_MAGIC). A
record always starts with a positive int32 sample frequency, so its first byte
is below 0x80; a metadata block starts with 0x89. In a bare file a block
follows the record(s) as a suffix; in a framed file it is the payload of its
own "VAISALA" packet. Readers skip blocks they do not understand.

See README.md for the full description.
"""

import json
import struct
import warnings
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import NamedTuple

import numpy as np

from .models import VBData, VBChannel

DELIMITER = b'VAISALA'
FRAME_HEADER_SIZE = len(DELIMITER) + 4
RECORD_HEADER_SIZE = 16
CHANNEL_HEADER_SIZE = 12

# Bounds used to recognize a record header. Far above anything a real sensor
# produces, so they only reject bytes that are not a VBD header at all.
MAX_PLAUSIBLE_FS = 1_000_000_000
MAX_PLAUSIBLE_CHANNELS = 64
MAX_PLAUSIBLE_SAMPLES = 100_000_000

# Optional metadata block:
#     magic    8 bytes   METADATA_MAGIC
#     version  uint32    format of the payload (1: UTF-8 JSON object)
#     length   uint32    payload bytes
#     payload  length bytes
#     crc32    uint32    zlib.crc32 of the payload
# The first byte, 0x89, read as the top byte of a record's int32 sample
# frequency would make it negative, so a block can never be mistaken for a
# record. The \r\n\x1a tail catches text-mode corruption, as in PNG.
METADATA_MAGIC = b'\x89VBDM\r\n\x1a'
METADATA_VERSION = 1
METADATA_OVERHEAD = len(METADATA_MAGIC) + 12


class VBDHeader(NamedTuple):
    """The fixed part of a record header, plus the first channel's length."""
    framed: bool
    sample_frequency: int
    start_sample_index: int
    n_channels: int
    n_samples: int

    @property
    def datetime(self):
        """UTC datetime of the first sample."""
        return datetime.fromtimestamp(self.start_sample_index / self.sample_frequency, tz=timezone.utc)


def _unpack(fmt, buf, offset, what):
    """struct.unpack_from with an error that says which field ran off the end."""
    try:
        return struct.unpack_from(fmt, buf, offset)
    except struct.error:
        raise ValueError(f"File is truncated: {what} at byte {offset} runs past the end ({len(buf)} bytes)") from None


def _is_metadata(buf, offset):
    """Whether the bytes at offset start a metadata block rather than a record."""
    return offset < len(buf) and buf[offset] == METADATA_MAGIC[0]


def _read_metadata(buf, offset):
    """
    Parse the metadata block at offset.

    Returns:
        tuple: (dict, offset just past the block). The dict is empty, with a
        warning, if the block is a version this reader does not know or fails
        its checksum: unreadable metadata never stops the samples being read.
    """
    if buf[offset:offset + len(METADATA_MAGIC)] != METADATA_MAGIC:
        raise ValueError(f"Bad metadata block at byte {offset}: magic {buf[offset:offset + 8]!r}")
    version, length = _unpack('>II', buf, offset + len(METADATA_MAGIC), "metadata header")
    start = offset + len(METADATA_MAGIC) + 8
    end = start + length + 4
    if end > len(buf):
        raise ValueError(f"File is truncated: metadata block at byte {offset} needs {end - offset} bytes")
    payload = buf[start:start + length]
    (crc,) = struct.unpack_from('>I', buf, start + length)
    if zlib.crc32(payload) != crc:
        warnings.warn(f"Ignoring metadata block at byte {offset}: checksum mismatch")
        return {}, end
    if version != METADATA_VERSION:
        warnings.warn(f"Ignoring metadata block at byte {offset}: unknown version {version}")
        return {}, end
    try:
        meta = json.loads(payload.decode('utf-8'))
    except (UnicodeDecodeError, ValueError):
        warnings.warn(f"Ignoring metadata block at byte {offset}: payload is not JSON")
        return {}, end
    if not isinstance(meta, dict):
        warnings.warn(f"Ignoring metadata block at byte {offset}: payload is not a JSON object")
        return {}, end
    return meta, end


def encode_metadata(metadata):
    """
    Encode a dict as a metadata block.

    Args:
        metadata (dict): JSON-serializable key/value pairs, e.g. {"sensor_id": "quasar"}.

    Returns:
        bytes: The encoded block.
    """
    payload = json.dumps(metadata, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
    return (METADATA_MAGIC + struct.pack('>II', METADATA_VERSION, len(payload))
            + payload + struct.pack('>I', zlib.crc32(payload)))


def _record_end(buf, offset):
    """Offset just past the record at offset, from its headers alone."""
    (num_channels,) = _unpack('>i', buf, offset + 12, "record header")
    offset += RECORD_HEADER_SIZE
    for c in range(max(num_channels, 0)):
        (num_samples,) = _unpack('>i', buf, offset, f"channel {c} header")
        offset += CHANNEL_HEADER_SIZE + 2 * num_samples
    return offset


def _walk(buf, framed):
    """
    Yield ('record', offset) or ('metadata', dict) for each item in the file.

    Reads headers only; the record at a yielded offset is parsed by the caller.
    """
    offset = 0
    while offset < len(buf):
        if framed:
            delim = buf[offset:offset + len(DELIMITER)]
            if delim != DELIMITER:
                raise ValueError(f"Expected 'VAISALA' delimiter at byte {offset}, found {delim!r}")
            (packet_length,) = _unpack('>i', buf, offset + len(DELIMITER), "record length")
            offset += FRAME_HEADER_SIZE
            if _is_metadata(buf, offset):
                yield 'metadata', _read_metadata(buf, offset)[0]
            else:
                yield 'record', offset
            offset += packet_length
        elif _is_metadata(buf, offset):
            meta, offset = _read_metadata(buf, offset)
            yield 'metadata', meta
        else:
            yield 'record', offset
            offset = _record_end(buf, offset)


def read_packet(file_contents, offset):
    """
    Parse one record (without framing) starting at offset.

    Args:
        file_contents (bytes): Full file contents.
        offset (int): Byte offset of the record's sample-frequency field.

    Returns:
        VBData: Parsed record.
    """
    return _read_record(file_contents, offset)[0]


def _read_record(file_contents, offset):
    """Parse one record at offset; return (VBData, offset just past it)."""
    sample_frequency, sample_index, num_channels = _unpack('>iqi', file_contents, offset, "record header")
    if not 0 < sample_frequency <= MAX_PLAUSIBLE_FS or not 0 < num_channels <= MAX_PLAUSIBLE_CHANNELS:
        raise ValueError(
            f"Not a VBD record at byte {offset}: sample frequency {sample_frequency}, {num_channels} channels"
        )
    offset += RECORD_HEADER_SIZE

    data = VBData(sample_frequency, sample_index)
    for c in range(num_channels):
        num_samples, scale_factor = _unpack('>id', file_contents, offset, f"channel {c} header")
        offset += CHANNEL_HEADER_SIZE
        end = offset + 2 * num_samples
        if num_samples < 0 or end > len(file_contents):
            raise ValueError(
                f"File is truncated: channel {c} needs {num_samples} samples ending at byte {end}, "
                f"file is {len(file_contents)} bytes"
            )
        raw = np.frombuffer(file_contents, dtype='>i2', count=num_samples, offset=offset)
        data.add_channel(VBChannel(data=raw / scale_factor))
        offset = end

    return data, offset


def read_file(file_name, framed=None):
    """
    Yield every record in a VBD file, in file order.

    Works on both layouts: framed continuous files (many records) and bare
    API snippets (usually one record, sometimes several back to back). An
    empty file yields nothing; the sensor's API returns an empty body when it
    has no data for the requested range.

    Metadata blocks are skipped as data; their contents, merged in file order,
    are attached to every record as ``.metadata`` (empty dict if none).

    Args:
        file_name (str or Path): Path to the VBD file.
        framed (bool): Force the layout. None (default) detects it from the
            first bytes.

    Yields:
        VBData: One object per record.
    """
    file_contents = Path(file_name).read_bytes()
    if framed is None:
        framed = file_contents[:len(DELIMITER)] == DELIMITER

    # Metadata may come after the records (a bare file's suffix), so collect it
    # in a header-only pass before decoding any samples.
    metadata = {}
    offsets = []
    for kind, value in _walk(file_contents, framed):
        if kind == 'metadata':
            metadata.update(value)
        else:
            offsets.append(value)

    for offset in offsets:
        data = read_packet(file_contents, offset)
        data.metadata = dict(metadata)
        yield data


def read_metadata(file_name, framed=None):
    """
    Read a file's metadata without decoding any samples.

    Args:
        file_name (str or Path): Path to the VBD file.
        framed (bool): Force the layout; None detects it.

    Returns:
        dict: All metadata blocks merged in file order; empty if there are none.
    """
    buf = Path(file_name).read_bytes()
    if framed is None:
        framed = buf[:len(DELIMITER)] == DELIMITER
    metadata = {}
    for kind, value in _walk(buf, framed):
        if kind == 'metadata':
            metadata.update(value)
    return metadata


def concatenate(records):
    """
    Join time-contiguous records into one VBData.

    Args:
        records (iterable of VBData): Records in time order.

    Returns:
        VBData: One record covering the whole span.

    Raises:
        ValueError: If there are no records, or they differ in sample rate or
            channel count, or are not contiguous (a gap or overlap).
    """
    records = list(records)
    if not records:
        raise ValueError("No records to concatenate")
    first = records[0]
    for prev, d in zip(records, records[1:]):
        if d.sample_frequency != first.sample_frequency or d.n_channels != first.n_channels:
            raise ValueError(
                f"Record at {d.datetime} has {d.n_channels} channels at {d.sample_frequency} Hz, "
                f"expected {first.n_channels} at {first.sample_frequency} Hz"
            )
        if d.start_sample_index != prev.end_sample_index:
            raise ValueError(
                f"Records are not contiguous at {d.datetime}: "
                f"{d.start_sample_index - prev.end_sample_index:+d} samples between them"
            )
    if len(records) == 1:
        return first

    out = VBData(first.sample_frequency, first.start_sample_index)
    out.metadata = dict(first.metadata)
    for i in range(first.n_channels):
        out.add_channel(VBChannel(data=np.concatenate([d.channel(i) for d in records])))
    return out


def read_all(file_name, framed=None):
    """
    Read a whole VBD file into one continuous VBData.

    Args:
        file_name (str or Path): Path to the VBD file.
        framed (bool): Force the layout; None detects it.

    Returns:
        VBData: Every record in the file joined end to end.

    Raises:
        ValueError: If the file is empty or its records are not contiguous.
    """
    records = list(read_file(file_name, framed=framed))
    if not records:
        raise ValueError(f"{file_name} contains no data (empty file)")
    return concatenate(records)


def read_window(file_name, start, duration_s, framed=None):
    """
    Read the samples between start and start + duration_s from a VBD file.

    Only the records that overlap the window are kept, so this is the offline
    equivalent of downloading a snippet from the sensor.

    Args:
        file_name (str or Path): Path to the VBD file.
        start (datetime): Window start; naive datetimes are taken as UTC.
        duration_s (float): Window length in seconds.
        framed (bool): Force the layout; None detects it.

    Returns:
        VBData: The window, starting at the first sample at or after start and
        holding round(duration_s * fs) samples (fewer if the file ends first).

    Raises:
        ValueError: If the file has no data in the window, or a gap inside it.
    """
    if start.tzinfo is None:
        start = start.replace(tzinfo=timezone.utc)
    # Integer microseconds, so window edges land on exact sample indices.
    start_us = (start - datetime(1970, 1, 1, tzinfo=timezone.utc)) // timedelta(microseconds=1)

    records = []
    first = last = None
    for d in read_file(file_name, framed=framed):
        if first is None:
            fs = d.sample_frequency
            first = -(-start_us * fs // 1_000_000)      # first sample at or after start
            last = first + round(duration_s * fs)
        if d.end_sample_index <= first:
            continue
        if d.start_sample_index >= last:
            break
        records.append(d)
    if not records:
        raise ValueError(f"{file_name} has no data between {start} and +{duration_s} s")

    joined = concatenate(records)
    fs = joined.sample_frequency
    i0 = max(0, first - joined.start_sample_index)
    i1 = min(joined.n_samples, last - joined.start_sample_index)
    out = VBData(fs, joined.start_sample_index + i0)
    out.metadata = dict(joined.metadata)
    for ch in joined.channels:
        out.add_channel(VBChannel(data=ch.data[i0:i1].copy()))
    return out


def read_header(file_name):
    """
    Read just the first record's header, without loading any samples.

    Useful for indexing a folder of files by time. Reads 35 bytes, plus any
    metadata packets ahead of the first record in a framed file.

    Args:
        file_name (str or Path): Path to the VBD file.

    Returns:
        VBDHeader or None: None if the file is empty, truncated, or does not
        look like a VBD file.
    """
    want = FRAME_HEADER_SIZE + RECORD_HEADER_SIZE + 4
    try:
        with open(file_name, 'rb') as fh:
            buf = fh.read(want)
            framed = buf[:len(DELIMITER)] == DELIMITER
            # skip metadata packets (a bare file's metadata comes after its record)
            for _ in range(16):
                if not (framed and len(buf) >= FRAME_HEADER_SIZE + 1 and _is_metadata(buf, FRAME_HEADER_SIZE)):
                    break
                (packet_length,) = struct.unpack_from('>i', buf, len(DELIMITER))
                fh.seek(fh.tell() - len(buf) + FRAME_HEADER_SIZE + packet_length)
                buf = fh.read(want)
    except OSError:
        return None
    offset = FRAME_HEADER_SIZE if framed else 0
    if len(buf) < offset + RECORD_HEADER_SIZE + 4 or (framed and buf[:len(DELIMITER)] != DELIMITER):
        return None
    fs, start_sample_index, n_channels, n_samples = struct.unpack_from('>iqii', buf, offset)
    if not (0 < fs <= MAX_PLAUSIBLE_FS and 0 < n_channels <= MAX_PLAUSIBLE_CHANNELS
            and 0 <= n_samples <= MAX_PLAUSIBLE_SAMPLES and start_sample_index > 0):
        return None
    return VBDHeader(framed, fs, start_sample_index, n_channels, n_samples)


def encode_record(data):
    """
    Encode one VBData as a bare record, using the sensor's scaling rule.

    Each channel is scaled by 32767 / max|x| so it uses the full int16 range
    (scale 1 if the channel is all zero). NaN is written as 0 and +/-inf as
    +/-32767.

    Args:
        data (VBData): Record to encode.

    Returns:
        bytes: The encoded record.
    """
    parts = [struct.pack('>iqi', data.sample_frequency, data.start_sample_index, data.n_channels)]
    for ch in data.channels:
        x = np.asarray(ch.data, dtype=float)
        finite = x[np.isfinite(x)]
        peak = np.max(np.abs(finite)) if finite.size else 0.0
        scale = 32767.0 / peak if peak > 0 else 1.0
        with np.errstate(over='ignore', invalid='ignore'):
            samples = np.clip(np.round(np.nan_to_num(x, nan=0.0) * scale), -32767, 32767).astype('>i2')
        parts.append(struct.pack('>id', len(samples), scale))
        parts.append(samples.tobytes())
    return b''.join(parts)


def write_file(file_name, records, framed=False, metadata=None):
    """
    Write records to a VBD file.

    Args:
        file_name (str or Path): Output path.
        records (VBData or iterable of VBData): Record(s) to write.
        framed (bool): True writes the framed layout of the sensor's
            continuous files; False (default) writes bare records, like an
            API snippet.
        metadata (dict): Optional metadata, e.g. {"sensor_id": "quasar"}.
            Written as its own packet ahead of the records when framed, and as
            a suffix after them when bare. None or {} writes no block.
    """
    if isinstance(records, VBData):
        records = [records]
    block = encode_metadata(metadata) if metadata else None
    with open(file_name, 'wb') as fh:
        if framed and block:
            fh.write(DELIMITER + struct.pack('>i', len(block)) + block)
        for d in records:
            body = encode_record(d)
            if framed:
                fh.write(DELIMITER + struct.pack('>i', len(body)))
            fh.write(body)
        if not framed and block:
            fh.write(block)
