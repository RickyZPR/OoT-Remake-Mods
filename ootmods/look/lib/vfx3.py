# Vfx3 PtclBin walker (esets, emitters, property records) and SASS immediate sites. Part of OoT Remake Mods.
"""Minimal read-only Vfx3 PtclBin walker (layout learned from the game's effect files).

BFFH header; BFSI sections from 0xA8 ('Default' at 0x1000, 'StringPool' after it). Pointers are u64 offsets into
the PtclBin.
  Default+0x18  pointer to the string pool
  Default+0x30  list (u64 ptr, u32 count, u32 stride) of esets, stride 0x68
  eset          +0 name ptr, +8 list of emitter ptrs, +0x18/+0x28/+0x38 property-record lists
  emitter       +0 name ptr, +0x08/+0x18/+0x28 property-record lists A, B, C, +0x38 component list, +0x48 list E
  record        u64 hash, u32 a (low byte kind, rest field offset), u32 b (low byte type, bits 8-12 flags,
                bits 13+ small value); type 0x0D carries an inline float4 literal at +16
The graphics programs live in a BNSH blob inside the PtclBin: NVN SASS, 16-byte instructions with a 32-bit
immediate at +4; the opcode is u16 at +0 & 0xFFF.
"""
import struct

LITERAL = 0x0D
SASS_IMM_OPS = {0x820: "FMUL", 0x802: "MOV", 0x882: "UMOV"}


class PtclError(ValueError):
    pass


class Ptcl:
    def __init__(self, d):
        self.d = d
        if d[:4] != b"BFFH":
            raise PtclError("not a Vfx3 PtclBin (no BFFH)")
        self.sections = {}
        o = 0xA8
        while o < len(d) and d[o:o + 4] == b"BFSI":
            nxt, size = struct.unpack_from("<II", d, o + 4)
            name = d[o + 0x18:d.index(b"\0", o + 0x18)].decode()
            self.sections[name] = (o, nxt, size)
            if name == "StringPool":
                break
            o += 0x28
        self.D = 0x1000
        self.sp = self.u64(self.D + 0x18)

    def u64(self, o):
        return struct.unpack_from("<Q", self.d, o)[0]

    def u32(self, o):
        return struct.unpack_from("<I", self.d, o)[0]

    def s(self, o):
        """the string at o when o is a string start inside the pool, else None"""
        if self.sp <= o < len(self.d) and (o == self.sp or self.d[o - 1] == 0):
            return self.d[o:self.d.index(b"\0", o)].decode("utf-8", "replace")
        return None

    def lst(self, o):
        return self.u64(o), self.u32(o + 8), self.u32(o + 12)

    def ptrs(self, o):
        p, n, st = self.lst(o)
        if st != 8 or n == 0 or n > 100000:
            return []
        return [self.u64(p + 8 * i) for i in range(n)]

    def esets(self):
        out = []
        p, n, st = self.lst(self.D + 0x30)
        for i in range(n):
            e = p + st * i
            out.append(dict(at=e, name=self.s(self.u64(e)), emitters=self.ptrs(e + 8),
                            lists=[self.ptrs(e + 0x18), self.ptrs(e + 0x28), self.ptrs(e + 0x38)]))
        return out

    def emitter(self, e):
        return dict(at=e, name=self.s(self.u64(e)), A=self.ptrs(e + 8), B=self.ptrs(e + 0x18), C=self.ptrs(e + 0x28),
                    comps=self.ptrs(e + 0x38), E=self.ptrs(e + 0x48))

    def rec(self, r):
        h, a, b = self.u64(r), self.u32(r + 8), self.u32(r + 12)
        return dict(at=r, hash=h, kind=a & 0xFF, off=a >> 8, type=b & 0xFF, flags=(b >> 8) & 0x1F, val=b >> 13)

    def literals(self, emitter_at):
        """[(kind, field off, PtclBin offset of the float4, (x, y, z, w))] of the emitter's inline literal records
        in list order A, B, C"""
        em = self.emitter(emitter_at)
        out = []
        for lst in ("A", "B", "C"):
            for q in em[lst]:
                r = self.rec(q)
                if r["type"] == LITERAL:
                    out.append((r["kind"], r["off"], q + 16, struct.unpack_from("<4f", self.d, q + 16)))
        return out


def sass_op(d, imm_at):
    """opcode (u16 & 0xFFF) of the SASS instruction whose immediate is at imm_at (instruction at imm_at - 4)"""
    return struct.unpack_from("<H", d, imm_at - 4)[0] & 0xFFF
