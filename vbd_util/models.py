#
# Copyright (c) 2025 Vaisala
# SPDX-License-Identifier: MIT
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
    def __init__(self, num_samples=0, data=None):
        """
        Initialize a VBChannel object.

        Args:
            num_samples (int): Number of samples (ignored if data is given).
            data (np.ndarray): Optional sample values to use directly.
        """
        self.data = np.zeros(num_samples) if data is None else data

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
    Container for one record of broadband data: a sample rate, the absolute
    index of the first sample, one or more equal-rate channels, and the
    file's optional metadata (a dict, empty if the file has none).
    """
    def __init__(self, sample_frequency, start_sample_index):
        """
        Initialize a VBData object.

        Args:
            sample_frequency (int): Sample frequency in Hz.
            start_sample_index (int): Index of the first sample, counted in
                samples since 1970-01-01T00:00:00Z at sample_frequency.
        """
        self.sample_frequency = sample_frequency
        self.start_sample_index = start_sample_index
        self.channels = []
        self.metadata = {}

    @property
    def datetime(self):
        """UTC datetime of the first sample."""
        return datetime.fromtimestamp(self.start_sample_index / self.sample_frequency, tz=timezone.utc)

    @property
    def n_channels(self):
        """Number of channels."""
        return len(self.channels)

    @property
    def n_samples(self):
        """Number of samples per channel (0 if there are no channels)."""
        return len(self.channels[0].data) if self.channels else 0

    @property
    def end_sample_index(self):
        """Index one past the last sample (start of the next contiguous record)."""
        return self.start_sample_index + self.n_samples

    def channel(self, index):
        """
        Get one channel's samples.

        Args:
            index (int): Channel index.

        Returns:
            np.ndarray: Sample values.
        """
        return self.channels[index].data

    def times(self):
        """
        Absolute time of every sample.

        Returns:
            np.ndarray: Seconds since 1970-01-01T00:00:00Z (float64).
        """
        return (self.start_sample_index + np.arange(self.n_samples)) / self.sample_frequency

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

    def __str__(self):
        return self.to_string()
