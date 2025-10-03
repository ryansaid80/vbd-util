# VBD Util

A package for reading and analyzing multi-channel VBD (Vaisala Broadband Data) files from GLD360 sensors.

## Installation

```bash
pip install -e .
```

## Usage

```python
from vbd_util import read_file, plot_time_series

# Read VBD file
for data in read_file("path/to/file.vbd"):
    print(data.to_string())
    plot_time_series(data, "./output/")
```

Or use the command line interface:

```bash
python main.py -f path/to/file.vbd
```

## Spectrogram (CLI)

Generate a spectrogram from the first N chunks (default 4) for a channel (default 0):

```bash
python main.py -f path/to/file.vbd -n 4 -c 0 --nperseg 1024 --save-root ./out/
```

Arguments:
- -f / --file: input VBD file (required)
- -n / --num-chunks: number of chunks to concatenate
- -c / --channel-index: channel index
- --nperseg: STFT window length
- --no-log: disable dB scaling
- --save-root: output directory / prefix
- --min-start-time: minimum start time in ISO format YYYY-MM-DDTHH:MM:SS

The output file name includes the start timestamp:
`spectrogram_ch<idx>_<YYYY-MM-DD_HHMMSS...>.png`

Color scale:
- If vmin/vmax not passed to plot_spectrogram they are auto-set to 1st / 99th percentiles.
- In main.py they are currently fixed to -100 .. 0 dB (edit main.py to change).

Programmatic example:

```python
from vbd_util.io import read_file
from vbd_util.plotting import plot_spectrogram

chunks = []
for d in read_file("path/to/file.vbd"):
    chunks.append(d)
    if len(chunks) == 4:
        plot_spectrogram(chunks, channel_index=0, save_root="./out/", vmin=-100, vmax=0)
        break
```

## Structure

- `vbd_util/models.py`: Data models (VBChannel, VBData)
- `vbd_util/io.py`: File I/O functions
- `vbd_util/plotting.py`: Visualization functions
- `main.py`: Command line interface