#
# Copyright (c) Vaisala Oyj. All rights reserved.
#
"""
File I/O functions for reading VBD (Vaisala Broadband Data) files.
"""

import struct
from .models import VBData, VBChannel

DELIMITER = 'VAISALA'


def read_packet(file_contents, offset):
    """
    Read a data packet from file contents.

    Args:
        file_contents (bytes): Full file contents.
        offset (int): Current offset.

    Returns:
        VBData: Parsed data packet.
    """

    sample_frequency = struct.unpack('>i',file_contents[offset:offset+4])[0]
    offset+=4
    # print(f"Sample frequency={sample_frequency}")

    sample_index = struct.unpack('>q',file_contents[offset:offset+8])[0]
    offset+=8
    # print(f"Sample index={sample_index}")

    data = VBData(sample_frequency, sample_index)

    num_channels = struct.unpack('>i',file_contents[offset:offset+4])[0]
    offset+=4
    # print(f"Channel count={num_channels}")


    for c in range(num_channels):

        num_samples = struct.unpack('>i',file_contents[offset:offset+4])[0]
        offset+=4
        # print(f"Ch {c}: Sample count={num_samples}")

        scale_factor = struct.unpack('>d',file_contents[offset:offset+8])[0]
        offset+=8
        # print(f"Ch {c} scale factor={scale_factor}")

        channel = VBChannel(num_samples)
        data.add_channel(channel)

        for i in range(num_samples):
            xi = struct.unpack('>h',file_contents[offset:offset+2])[0]
            offset += 2
            channel.set_sample(i, xi / scale_factor)
        
    return data


def read_file(file_name):
    """
    Yield VBData objects from a VBD file.

    Args:
        file_name (str): Path to the VBD file.

    Yields:
        VBData: Data object for each packet in the file.
    """
    with open(file_name, mode='rb') as file: 
        file_contents = file.read()

    # print(f"Total file size: {len(file_contents)}")

    offset = 0

    while(offset < len(file_contents)):
        
        delim = file_contents[offset:offset + len(DELIMITER)].decode("utf-8")

        offset += len(DELIMITER)
        if delim != DELIMITER:
            raise Exception(f"Incorrect delimiter: {delim}")
        

        packet_length = struct.unpack('>i',file_contents[offset:offset + 4])[0]
        offset += 4
        # print(f"Packet length: {packet_length}")
        yield read_packet(file_contents,offset)
        offset += packet_length