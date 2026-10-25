#!/usr/bin/env python3
"""
Plot a spectrogram of the first few records of a VBD file.

    python examples/05_spectrogram.py [path/to/file.vbd]
"""

import sys
from itertools import islice
from pathlib import Path

from vbd_util import plot_spectrogram, read_file

path = sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parent / "data" / "continuous.vbd"

chunks = list(islice(read_file(path), 4))
plot_spectrogram(chunks, channel_index=0, save_root="./plots/", nperseg=256, fmax_khz=20)
print("saved spectrogram in ./plots/")
