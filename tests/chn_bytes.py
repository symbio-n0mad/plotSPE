"""Build ORTEC ``.chn`` bytes for the tests — independent of the reader.

Written straight from the format description in the A003 order (ORTEC
"Software File Structure Manual", CHN): every field is packed here on its
own, byte offsets spelled out, without importing ``plotspe.core.chn``. So a
reader that gets the layout wrong cannot pass by sharing a mistake with the
test.

``python tests/chn_bytes.py`` (re)writes ``tests/fixtures/mini.chn``: the
spectrum of ``tests/fixtures/mini.spe`` (8 channels 1..8, live 100 s, real
110 s, 01/01/2024 00:00:00, E = 0 + 1*ch, shape 1 0 0, detector 1).
"""
import os
import struct

FIXTURE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "fixtures", "mini.chn")


def header(n_channels, *, file_id=-1, detector=1, segment=1, seconds=b"00",
           real_ticks=0, live_ticks=0, date=b"01JAN241", time=b"0000",
           channel_offset=0):
    """The 32-byte header, field by field (little-endian)."""
    out = b""
    out += struct.pack("<h", file_id)         # 0  file id
    out += struct.pack("<h", detector)        # 2  MCA / detector number
    out += struct.pack("<h", segment)         # 4  segment
    out += seconds[:2].ljust(2, b" ")         # 6  start seconds, ASCII
    out += struct.pack("<I", real_ticks)      # 8  real time, 20 ms ticks
    out += struct.pack("<I", live_ticks)      # 12 live time, 20 ms ticks
    out += date[:8].ljust(8, b" ")            # 16 DDMMMYY + century char
    out += time[:4].ljust(4, b" ")            # 24 HHMM
    out += struct.pack("<H", channel_offset)  # 28 channel offset
    out += struct.pack("<H", n_channels)      # 30 number of channels
    assert len(out) == 32
    return out


def trailer(*, trailer_id=-102, energy=(0.0, 1.0, 0.0), shape=(1.0, 0.0, 0.0),
            detector_desc=b"", sample_desc=b""):
    """The 512-byte trailer, field by field (little-endian)."""
    out = b""
    out += struct.pack("<h", trailer_id)      # 0   -101 / -102
    out += struct.pack("<h", 0)               # 2   reserved
    for value in energy:                      # 4   energy zero, slope, quad
        out += struct.pack("<f", value)
    for value in shape:                       # 16  shape zero, slope, quad
        out += struct.pack("<f", value)
    out += b"\0" * 228                        # 28  reserved
    assert len(out) == 256
    out += bytes([len(detector_desc)]) + detector_desc[:63].ljust(63, b"\0")   # 256
    out += bytes([len(sample_desc)]) + sample_desc[:63].ljust(63, b"\0")       # 320
    out += b"\0" * 128                        # 384 reserved
    assert len(out) == 512
    return out


def chn_bytes(counts, *, with_trailer=True, trailer_kwargs=None, **header_kwargs):
    """A whole file: header + uint32 counts (+ trailer)."""
    out = header(len(counts), **header_kwargs)
    for c in counts:
        out += struct.pack("<I", c)
    if with_trailer:
        out += trailer(**(trailer_kwargs or {}))
    return out


def mini_chn_bytes():
    """The spectrum of tests/fixtures/mini.spe as .chn bytes."""
    return chn_bytes(
        [1, 2, 3, 4, 5, 6, 7, 8],
        detector=1, segment=1, seconds=b"00",
        real_ticks=110 * 50, live_ticks=100 * 50,   # 50 ticks of 20 ms = 1 s
        date=b"01JAN241", time=b"0000",
        trailer_kwargs=dict(trailer_id=-102, energy=(0.0, 1.0, 0.0),
                            shape=(1.0, 0.0, 0.0), sample_desc=b"mini"))


if __name__ == "__main__":
    with open(FIXTURE, "wb") as f:
        f.write(mini_chn_bytes())
    print("wrote", FIXTURE)
