# vsetb (effect file BYML root) reader: Esets list and the PtclBin location. Part of OoT Remake Mods.
"""Minimal reader for the vsetb BYML root, only what the look stages need.

BYML v7 little endian; the root dictionary holds "PtclBin" (node 0xA2 = binary with alignment: u32 size, u32
alignment, data; 0xA1 = binary: u32 size, data) and "Esets" (array of strings). The PtclBin is located (offset,
size) inside the decompressed BYML so it can be patched in place (same size).
"""
import struct

T_STR, T_BIN, T_BINA, T_ARR, T_DICT, T_STRTAB = 0xA0, 0xA1, 0xA2, 0xC0, 0xC1, 0xC2


class VsetbError(ValueError):
    pass


class Vsetb:
    def __init__(self, d):
        self.d = d
        if d[:2] != b"YB":
            raise VsetbError("not a little-endian BYML")
        self.version = struct.unpack_from("<H", d, 2)[0]
        ko, so, ro = struct.unpack_from("<III", d, 4)
        self.keys = self._table(ko)
        self.strings = self._table(so)
        t, n = self._head(ro)
        if t != T_DICT:
            raise VsetbError("root is not a dictionary")
        self.root = {}
        for i in range(n):
            at = ro + 4 + 8 * i
            key = d[at] | d[at + 1] << 8 | d[at + 2] << 16
            self.root[self.keys[key]] = (d[at + 3], struct.unpack_from("<I", d, at + 4)[0])
        if "PtclBin" not in self.root:
            raise VsetbError("no PtclBin")
        kind, v = self.root["PtclBin"]
        if kind == T_BINA:
            size, align = struct.unpack_from("<II", d, v)
            self.ptcl_off, self.ptcl_size, self.ptcl_align = v + 8, size, align
        elif kind == T_BIN:
            self.ptcl_off, self.ptcl_size, self.ptcl_align = v + 4, struct.unpack_from("<I", d, v)[0], None
        else:
            raise VsetbError("PtclBin has node type %#x" % kind)
        if self.ptcl_off + self.ptcl_size > len(d):
            raise VsetbError("PtclBin runs past the end of the file")
        kind, v = self.root.get("Esets", (None, None))
        self.esets = self._str_array(v) if kind == T_ARR else None

    def _head(self, at):
        b = self.d[at:at + 4]
        return b[0], b[1] | b[2] << 8 | b[3] << 16

    def _table(self, at):
        t, n = self._head(at)
        if t != T_STRTAB:
            raise VsetbError("string table expected at %#x" % at)
        out = []
        for i in range(n):
            s = at + struct.unpack_from("<I", self.d, at + 4 + 4 * i)[0]
            out.append(self.d[s:self.d.index(b"\0", s)].decode("utf-8"))
        return out

    def _str_array(self, v):
        t, n = self._head(v)
        kinds = self.d[v + 4:v + 4 + n]
        base = v + 4 + ((n + 3) & ~3)
        return [self.strings[struct.unpack_from("<I", self.d, base + 4 * i)[0]] if kinds[i] == T_STR else None
                for i in range(n)]

    def ptcl(self):
        return bytes(self.d[self.ptcl_off:self.ptcl_off + self.ptcl_size])
