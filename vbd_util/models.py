#
# Copyright (c) Vaisala Oyj. All rights reserved.
#
"""
Data models for VBD (Vaisala Broadband Data) files.
"""

import numpy as np
from datetime import datetime, timezone


class VBChannel:
    """
    Container for a single channel.
    """
    def __init__(self, num_samples):
        """
        Initialize a VBChannel object.

        Args:
            num_samples (int): Number of samples.
        """
        self.data = np.zeros(num_samples)

    def set_sample(self, index, value):
        """
        Set a single sample value.

        Args:
            index (int): Sample index.
            value (float): Sample value.
        """
        self.data[index] = value


class VBData:
    """
    Container for broadband data.
    """
    def __init__(self, sample_frequency, start_sample_index):
        """
        Initialize a VBData object.

        Args:
            sample_frequency (int): Sample frequency.
            start_sample_index (int): Start sample index.
        """
        self.sample_frequency = sample_frequency
        self.start_sample_index = start_sample_index
        self.datetime = datetime.fromtimestamp(start_sample_index / (1.0*sample_frequency), tz=timezone.utc)
        self.channels = []

    def add_channel(self, channel):
        """
        Add a channel.

        Args:
            channel (VBChannel): Channel data object.
        """
        self.channels.append(channel)

    def to_string(self):
        """
        Get a summary string.

        Returns:
            str: Status string.
        """
        out = f"fs = {self.sample_frequency} start time = {self.datetime} num ch = {len(self.channels)}"
        for ch in self.channels:
            out += f"\n  ch length: {len(ch.data)}"
        return out