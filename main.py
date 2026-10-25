#!/usr/bin/env python3
#
# Copyright (c) 2025 Vaisala
# SPDX-License-Identifier: MIT
#
"""
Run the vbd_util command line interface from a source checkout.

Equivalent to `vbd_util ...` (when installed) or `python -m vbd_util ...`.
"""

from vbd_util.cli import main

if __name__ == '__main__':
    main()
