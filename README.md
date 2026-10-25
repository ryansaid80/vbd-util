# VBD Util

A small Python package for reading (and writing) `.vbd` broadband waveform files from Vaisala
lightning sensors. It handles both kinds of file you are likely to have:

- **continuous recording files** stored on the sensor (many records, framed), and
- **snippets** downloaded from the sensor's HTTP API (one bare record).

`read_file` detects which one it was given. The only dependency for reading is numpy;
matplotlib and scipy are used for plotting.

## Installation

```bash
pip install git+https://github.com/ryansaid80/vbd-util.git
```

From a clone, for development:

```bash
pip install -e ".[test]"       # or: uv pip install -e ".[test]"
pytest
```

## Quick start

```python
from vbd_util import read_all

d = read_all("snippet.vbd")          # whole file as one continuous record
print(d.sample_frequency, d.datetime, d.n_channels, d.n_samples)

x = d.channel(0)                     # numpy array of samples
t = d.times()                        # absolute time of each sample, seconds since 1970 (UTC)
```

For large continuous files, iterate record by record instead of loading everything:

```python
from vbd_util import read_file

for record in read_file("processed.2025-07-11T21-50-00.vbd"):
    print(record.datetime, record.n_samples)
```

To cut out a time window (the offline equivalent of downloading a snippet):

```python
from datetime import datetime
from vbd_util import read_window, write_file

w = read_window("processed.2025-07-11T21-50-00.vbd", datetime(2025, 7, 11, 21, 50, 0, 700000), 0.05)
write_file("window.vbd", w)          # saved as a bare snippet
```

## Which file do I have?

| You got it from… | Typical name / size | Layout | Records |
|---|---|---|---|
| The sensor's storage directory | `processed.2025-07-11T21-50-00.vbd` or `raw.…vbd`, 100s of MB | framed | many, one per acquisition buffer |
| The HTTP API (`/data/continuous/time/binary`) | whatever you saved it as, KB to MB | bare | one |
| The HTTP API, for a time range with no data | 0 bytes | — | none |

`read_file`, `read_all`, `read_window` and `read_header` all accept every layout.

Note that the API's `prefix=raw` / `prefix=processed` parameter (and the `raw.` / `processed.`
file name prefix) selects the **signal stage**, before or after the sensor's filters. It has
nothing to do with the file layout. A `prefix=raw` download is still a bare snippet.

## File format

Everything is **big-endian**. There is no file header, version number or checksum.

### Record

| Field | Type | Meaning |
|---|---|---|
| sample frequency | int32 | Hz |
| start sample index | int64 | index of the first sample, counted in samples since 1970-01-01T00:00:00Z at the sample frequency |
| channel count | int32 | number of channel blocks that follow |
| *per channel:* | | |
| sample count N | int32 | samples in this channel |
| scale | float64 | per-channel, per-record scale factor |
| samples | int16 × N | stored values |

- **Values:** `x = stored / scale`. The writer picks `scale = 32767 / max|x|` for each channel
  of each record, so each record uses the full int16 range. NaN is stored as 0, ±infinity as
  ±32767.
- **Time:** the first sample is at `start_sample_index / fs` seconds since the Unix epoch (UTC).
  Sample `i` is at `(start_sample_index + i) / fs`.
- **Size:** a record is `16 + Σ(12 + 2·Nᵢ)` bytes.

### Layouts

**Bare** (API snippets): one record, nothing else. Some tools write several bare records back
to back; `read_file` yields each of them.

```
<record>
```

**Framed** (continuous files on the sensor): each record is preceded by the 7 ASCII bytes
`VAISALA` and an int32 giving the record's length in bytes.

```
"VAISALA" | int32 length | <record>
"VAISALA" | int32 length | <record>
...
```

Consecutive records in a continuous file are contiguous: each starts at the previous record's
`start_sample_index + N`. `read_all` checks this and raises if there is a gap. The time in a
continuous file's name is the start of the file's time window, not necessarily its first sample.

To tell the two layouts apart, check whether the first 7 bytes are `VAISALA`. A bare record
can't start that way, because that would mean a sample frequency of about 1.45 GHz.

### Optional metadata block

Either layout may carry optional metadata, such as the ID of the sensor that recorded the data.
It is stored as a self-describing block:

| Field | Type | Meaning |
|---|---|---|
| magic | 8 bytes | `89 56 42 44 4D 0D 0A 1A` (`\x89VBDM\r\n\x1a`) |
| version | uint32 | payload format; `1` = UTF-8 JSON object |
| length | uint32 | payload length in bytes |
| payload | bytes | e.g. `{"sensor_id": "quasar"}` |
| crc32 | uint32 | CRC-32 (zlib/PNG polynomial) of the payload |

- **Bare files:** the block comes after the record, as a suffix. Readers that read one record and
  stop never see it.
- **Framed files:** the block is the payload of its own `VAISALA` packet, normally the first one
  in the file.

**Rule for readers:** at a record boundary (or at the start of a framed packet's payload), a
first byte of `0x89` means a metadata block, not samples. A record can never start with that
byte, because it begins with a positive int32 sample frequency, whose first byte is always below
`0x80`. Skip blocks you don't need: skip by the frame length when framed, or by `20 + length`
bytes when bare. Treat an unknown version as "skip".

`vbd_util` attaches the metadata to every record as `.metadata` (an empty dict if there is
none). `read_metadata(path)` returns it without reading samples, and
`write_file(..., metadata={...})` writes it.

### Minimal reader without this package

```python
import struct
import numpy as np

def read_records(path):
    buf = open(path, "rb").read()
    framed = buf[:7] == b"VAISALA"
    off = 0
    while off < len(buf):
        if framed:
            (length,) = struct.unpack_from(">i", buf, off + 7)
            off += 11                                    # skip "VAISALA" + int32 length
            end = off + length
        if buf[off] == 0x89:                             # metadata block, not samples: skip it
            (n,) = struct.unpack_from(">I", buf, off + 12)
            off = end if framed else off + 20 + n
            continue
        fs, start, nch = struct.unpack_from(">iqi", buf, off); off += 16
        channels = []
        for _ in range(nch):
            n, scale = struct.unpack_from(">id", buf, off); off += 12
            channels.append(np.frombuffer(buf, ">i2", n, off) / scale); off += 2 * n
        if framed:
            off = end
        yield fs, start, channels
```

## Examples

The `examples/` folder has short scripts that run against synthetic sample files in
`examples/data/`. Regenerate the samples with `python examples/make_sample_data.py`.

| Script | Shows |
|---|---|
| `01_read_snippet.py` | read an API snippet and plot both channels against time |
| `02_read_continuous.py` | iterate through a continuous file record by record |
| `03_extract_window.py` | cut a time window out of a continuous file and save it as a snippet |
| `04_download_snippet.py` | download a snippet from a sensor (`pip install requests`; needs a reachable sensor) |
| `05_spectrogram.py` | spectrogram of the first few records |

Each one takes an optional path to your own file, e.g. `python examples/01_read_snippet.py my.vbd`.

## Downloading snippets from a sensor

```bash
curl "http://<sensor>:8888/data/continuous/time/binary?prefix=processed&startTime=20250711T215000.400Z&durationMillis=150" > snippet.vbd
```

- `startTime` is UTC in the format `yyyyMMddTHHmmss.SSSZ`.
- An empty response means the sensor has no data for that range.
- Requests that are too long are rejected with HTTP 400 (about 60 s of two-channel 100 kHz
  data at most). Fetch longer stretches in pieces.

## Spectrogram (CLI)

Installing the package adds a `vbd_util` command. From a clone you can also run
`python main.py` or `python -m vbd_util`. It plots a spectrogram of the first N records:

```bash
vbd_util -f path/to/file.vbd -n 4 -c 0 --nperseg 1024 --save-root ./out/
```

Arguments:

- `-f` / `--file`: input VBD file (required)
- `-n` / `--num-chunks`: number of records to concatenate (default 4)
- `-c` / `--channel-index`: channel index (default 0)
- `--nperseg`: STFT window length (default 1024)
- `--no-log`: disable dB scaling
- `--vmin` / `--vmax`: color scale limits (default -50 / 10 dB)
- `--fmax-khz`: upper frequency limit of the plot (default 10 kHz)
- `--save-root`: output directory / prefix (default `./`)
- `--min-start-time`: skip records before this UTC time, `YYYY-MM-DDTHH:MM:SS`

The output file name includes the start time: `spectrogram_ch<idx>_<YYYY-MM-DD_HHMMSS...>.png`.

From Python, `plot_spectrogram(chunks, channel_index, save_root, ...)` does the same. If `vmin`
and `vmax` are not given, they default to the 1st and 99th percentiles.

## API summary

| Function | Purpose |
|---|---|
| `read_file(path, framed=None)` | generator of `VBData`, one per record |
| `read_all(path)` | the whole file as one `VBData` (records must be contiguous) |
| `read_window(path, start, duration_s)` | samples in `[start, start + duration)` |
| `read_header(path)` | first record's header without reading samples; `None` for empty or invalid files |
| `read_metadata(path)` | the file's optional metadata as a dict (empty if none) |
| `concatenate(records)` | join contiguous `VBData` records |
| `write_file(path, records, framed=False, metadata=None)` | write records with the sensor's scaling rule, plus optional metadata |
| `VBData` | `.sample_frequency`, `.start_sample_index`, `.datetime`, `.n_channels`, `.n_samples`, `.channel(i)`, `.times()`, `.metadata` |

## Structure

- `vbd_util/io.py`: reading and writing
- `vbd_util/models.py`: data models (`VBChannel`, `VBData`)
- `vbd_util/plotting.py`: spectrogram plotting
- `vbd_util/cli.py`: command line interface
- `examples/`: example scripts and synthetic sample data
- `tests/`: pytest suite

## License

MIT, see [LICENSE](LICENSE).
