#
# Copyright (c) 2025 Vaisala
# SPDX-License-Identifier: MIT
#
"""
VBD Util

Read and write VBD (Vaisala Broadband Data) waveform files: both the framed
continuous files a sensor records and the bare snippets its HTTP API returns.
"""

from .models import VBChannel, VBData
from .io import (
    VBDHeader,
    concatenate,
    encode_metadata,
    read_all,
    read_file,
    read_header,
    read_metadata,
    read_packet,
    read_window,
    write_file,
)
from .plotting import plot_spectrogram

__version__ = "1.1.0"
__all__ = [
    'VBChannel', 'VBData', 'VBDHeader',
    'read_file', 'read_all', 'read_window', 'read_header', 'read_metadata', 'read_packet',
    'concatenate', 'encode_metadata', 'write_file', 'plot_spectrogram',
]
