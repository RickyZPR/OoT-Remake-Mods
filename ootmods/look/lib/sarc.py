# SARC archive reader and writer. Part of OoT Remake Mods.
"""SARC reader + writer (little endian, as TotK-engine games ship them).

Layout written (measured on the vanilla actor packs):
  SARC header 0x14: magic, u16 0x14, BOM FF FE, u32 file size, u32 data offset, u16 version 0x0100, u16 0
  SFAT 0x0C: magic, u16 0x0C, u16 count, u32 hash key 0x65; then count nodes {hash, attr, start, end}
            sorted by hash (then name); attr = (collision index starting at 1) << 24 | name offset / 4
  SFNT 0x08: magic, u16 8, u16 0; names NUL-terminated, each padded with zeros to 4 bytes
  data: starts at the name table end aligned up to the largest file alignment; files in node order, each start
        aligned (relative to the file start) to its alignment; no padding after the last file.
Alignment per file: 8 for every file in the vanilla actor packs (bgyml and ainb, all 527 + 216 files checked);
files that carry the NX binary header (FRES, BNTX, ... with the alignment exponent at 0x0E) get max(8, 1 << exp),
others 8, unless the caller passes `align={name_or_.ext: n}`.
"""
import struct

HASH_KEY = 0x65
DEFAULT_ALIGN = 8
NX_MAGICS = (b"FRES", b"BNTX", b"BNSH", b"BFSH")


class SarcError(Exception):
    pass


def name_hash(name, key=HASH_KEY):
    h = 0
    for c in name.encode("utf-8"):
        if c >= 0x80:
            c -= 0x100          # the game hashes signed chars
        h = (h * key + c) & 0xFFFFFFFF
    return h


def read(data):
    """bytes -> dict {name: bytes} in node order (sorted by hash)"""
    return read_full(data)["files"]


def read_full(data):
    data = bytes(data)
    if data[:4] != b"SARC":
        raise SarcError("not a SARC archive")
    hl, bom = struct.unpack_from("<HH", data, 4)
    if bom != 0xFEFF:
        raise SarcError("big-endian SARC is not supported")
    fsize, data_at, ver = struct.unpack_from("<IIH", data, 8)
    if data[hl:hl + 4] != b"SFAT":
        raise SarcError("SFAT missing")
    sfat_hl, n, key = struct.unpack_from("<HHI", data, hl + 4)
    nodes = hl + sfat_hl
    sfnt = nodes + 16 * n
    if data[sfnt:sfnt + 4] != b"SFNT":
        raise SarcError("SFNT missing")
    names_at = sfnt + struct.unpack_from("<H", data, sfnt + 4)[0]
    files, meta = {}, []
    for i in range(n):
        h, attr, s, e = struct.unpack_from("<IIII", data, nodes + 16 * i)
        if not attr >> 24:
            raise SarcError("nameless SARC entries are not supported")
        o = names_at + (attr & 0xFFFFFF) * 4
        nm = data[o:data.index(b"\0", o)].decode("utf-8")
        if name_hash(nm, key) != h:
            raise SarcError("hash mismatch for %s" % nm)
        if nm in files:
            raise SarcError("duplicate name %s" % nm)
        files[nm] = data[data_at + s:data_at + e]
        meta.append({"name": nm, "hash": h, "attr": attr, "start": data_at + s, "end": data_at + e})
    return {"files": files, "meta": meta, "data_at": data_at, "size": fsize, "version": ver, "key": key}


def file_align(name, blob, align=None):
    if align:
        if name in align:
            return align[name]
        ext = "." + name.rsplit(".", 1)[-1] if "." in name else ""
        if ext in align:
            return align[ext]
    a = DEFAULT_ALIGN
    if blob[:4] in NX_MAGICS and len(blob) > 0x10:
        a = max(a, 1 << blob[0x0E])
    return a


def _au(x, a):
    return (x + a - 1) // a * a


def write(files, align=None, key=HASH_KEY):
    """dict {name: bytes} (any order) -> SARC bytes"""
    ents = sorted(((name_hash(nm, key), nm, bytes(b)) for nm, b in files.items()), key=lambda t: (t[0], t[1]))
    n = len(ents)
    if n >= 1 << 16:
        raise SarcError("too many files")
    names = bytearray()
    attrs = []
    prev_h, coll = None, 0
    for h, nm, _ in ents:
        coll = coll + 1 if h == prev_h else 1
        prev_h = h
        attrs.append(coll << 24 | len(names) // 4)
        names += nm.encode("utf-8") + b"\0"
        names += b"\0" * (-len(names) % 4)
    if len(names) // 4 >= 1 << 24:
        raise SarcError("name table too big")
    aligns = [file_align(nm, b, align) for _, nm, b in ents]
    hdr_end = 0x14 + 0x0C + 16 * n + 8 + len(names)
    data_at = _au(hdr_end, max(aligns) if aligns else DEFAULT_ALIGN)
    body = bytearray()
    ranges = []
    for (h, nm, b), a in zip(ents, aligns):
        pad = _au(data_at + len(body), a) - (data_at + len(body))
        body += b"\0" * pad
        ranges.append((len(body), len(body) + len(b)))
        body += b
    out = bytearray()
    out += b"SARC" + struct.pack("<HHIIHH", 0x14, 0xFEFF, data_at + len(body), data_at, 0x100, 0)
    out += b"SFAT" + struct.pack("<HHI", 0x0C, n, key)
    for (h, nm, b), attr, (s, e) in zip(ents, attrs, ranges):
        out += struct.pack("<IIII", h, attr, s, e)
    out += b"SFNT" + struct.pack("<HH", 8, 0) + names
    out += b"\0" * (data_at - len(out))
    out += body
    return bytes(out)
