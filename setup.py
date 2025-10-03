#!/usr/bin/env python3
#
# Copyright (c) Vaisala Oyj. All rights reserved.
#

from setuptools import setup, find_packages

with open("README.md", "r", encoding="utf-8") as fh:
    long_description = fh.read()

setup(
    name="vbd_util",
    version="1.0.0",
    author="Vaisala Oyj",
    description="A package for reading and analyzing VBD (Vaisala Broadband Data) files",
    long_description=long_description,
    long_description_content_type="text/markdown",
    packages=find_packages(),
    classifiers=[
        "Development Status :: 3 - Alpha",
        "Intended Audience :: Developers",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.7",
        "Programming Language :: Python :: 3.8",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
    ],
    python_requires=">=3.7",
    install_requires=[
        "numpy",
        "matplotlib",
        "scipy",  # required for spectrogram
    ],
    entry_points={
        "console_scripts": [
            "vbd_util=main:main",
        ],
    },
)