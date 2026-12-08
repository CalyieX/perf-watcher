"""Remove the Authenticode signature of a PE file: python strip_signature.py file.exe

setup/build.ps1 makes perf-watcher.exe from python.org's signed pythonw.exe and changes its version strings and icon;
that breaks the signature, and a broken signature is worse than none. This takes the certificate table out (it
sits at the end of the file) and clears its directory entry."""
import struct
import sys


def strip(path):
    with open(path, "r+b") as f:
        data = f.read()
        pe = struct.unpack_from("<I", data, 0x3C)[0]
        if data[pe:pe + 4] != b"PE\0\0":
            raise ValueError("not a PE file")
        opt = pe + 24
        magic = struct.unpack_from("<H", data, opt)[0]
        dirs = opt + (112 if magic == 0x20B else 96)   # PE32+ / PE32
        entry = dirs + 4 * 8                           # IMAGE_DIRECTORY_ENTRY_SECURITY
        offset, size = struct.unpack_from("<II", data, entry)
        if not size:
            return False
        if offset + size != len(data):
            raise ValueError("certificate table is not at the end of the file")
        f.seek(entry)
        f.write(struct.pack("<II", 0, 0))
        f.truncate(offset)
        return True


if __name__ == "__main__":
    print("signature removed" if strip(sys.argv[1]) else "not signed")
