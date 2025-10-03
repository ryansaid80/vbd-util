#
# Copyright (c) Vaisala Oyj. All rights reserved.
#
"""
Bolide Search Package

A package for reading and analyzing VBD (Vaisala Broadband Data) files.
"""

from .models import VBChannel, VBData
from .io import read_file, read_packet
from .plotting import plot_spectrogram

__version__ = "1.0.0"
__all__ = ['VBChannel', 'VBData', 'read_file', 'read_packet', 'plot_spectrogram']