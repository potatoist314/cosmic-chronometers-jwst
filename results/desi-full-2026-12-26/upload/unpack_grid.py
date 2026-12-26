"""On the rental: published grid + packed difference = nebular grid. python3 unpack_grid.py PUBLISHED OUT LENGTH PIECE..."""
import lzma
import sys

published, out, length, *pieces = sys.argv[1:]
with open(published, "rb") as old, open(out, "wb") as new:
    for piece in sorted(pieces):
        planes = lzma.decompress(open(piece, "rb").read())
        n = len(planes) // 8
        change = bytearray(len(planes))
        for i in range(8):
            change[i::8] = planes[i * n:(i + 1) * n]
        base = old.read(len(change)).ljust(len(change), b"\0")
        new.write((int.from_bytes(base, "little") ^ int.from_bytes(change, "little")).to_bytes(len(change), "little"))
    new.truncate(int(length))
