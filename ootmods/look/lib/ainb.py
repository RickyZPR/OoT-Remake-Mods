# Minimal AINB 4.08 reader and same-size input-value writer. Part of OoT Remake Mods.
"""Just enough of the AINB 0x408 layout to find a node by name and change the stored value of one of its inputs
in place (the file keeps its size; nothing else moves).

  'AIB ', u32 version 0x408, then 27 u32 header fields from 0x08 (HEADER_FIELDS); string refs are offsets from the
  string pool at header 'sp'
  commands from 0x74 (0x18 each), then nnode node records (0x3C each): u16 type, s16 index, u16 attachment count,
  u8 flags, u8, u32 name ref (+8), u32 name hash, u32, u32 body offset (+0x14), ...
  node body +0x30 + 16*t: (input base, input count, output base, output count) for value type t
  io table at header 'io': 12 u32 = input start / output start for the six value types (int, bool, float, string,
  vec3, pointer); one input of types 0-3 is 16 bytes: u32 name ref, s16 source node, s16 source output, u32 flags,
  u32 value (+12)
"""
import struct

VERSION = 0x408
HEADER_SIZE = 0x74
COMMAND_SIZE = 0x18
NODE_SIZE = 0x3C
HEADER_FIELDS = ("filename", "ncmd", "nnode", "nquery", "natt", "nout", "bb", "sp", "enum", "prop", "trans", "io",
                 "multi", "att", "attidx", "expr", "repl", "query", "x50", "x54", "x58", "module", "catname",
                 "category", "action", "x6c", "bbid")
TYPES = ("int", "bool", "float", "string", "vec3", "pointer")
IN_SIZE = (16, 16, 16, 16, 24, 20)


class AinbError(ValueError):
    pass


class Ainb:
    def __init__(self, data):
        d = self.d = bytes(data)
        if d[:4] != b"AIB ":
            raise AinbError("not an AINB file")
        self.version = struct.unpack_from("<I", d, 4)[0]
        if self.version != VERSION:
            raise AinbError("AINB version %#x, expected %#x" % (self.version, VERSION))
        self.H = dict(zip(HEADER_FIELDS, struct.unpack_from("<27I", d, 8)))
        if not 0 < self.H["sp"] < len(d):
            raise AinbError("string pool offset out of range")
        self.iot = struct.unpack_from("<12I", d, self.H["io"])
        if self.iot[0] != self.H["io"] + 0x30:
            raise AinbError("io table not right after its header")
        self.nodes = []
        at = HEADER_SIZE + COMMAND_SIZE * self.H["ncmd"]
        for i in range(self.H["nnode"]):
            o = at + NODE_SIZE * i
            typ, idx = struct.unpack_from("<Hh", d, o)
            name = self.s(struct.unpack_from("<I", d, o + 8)[0])
            body = struct.unpack_from("<I", d, o + 0x14)[0]
            io = [struct.unpack_from("<4I", d, body + 0x30 + 16 * t) for t in range(6)]
            self.nodes.append({"index": i, "type": typ, "idx": idx, "name": name, "body": body, "io": io})

    def s(self, ref):
        o = self.H["sp"] + ref
        if not 0 <= o < len(self.d):
            raise AinbError("string ref %#x out of range" % ref)
        return self.d[o:self.d.index(b"\0", o)].decode("utf-8", "replace")

    def inputs(self, node, t=0):
        """[{name, src, srcout, flags, value, pos}] of node's inputs of value type t (0..3: 16-byte inputs); pos is
        the file position of the u32 value"""
        if not 0 <= t <= 3:
            raise AinbError("only input types 0-3 are handled")
        ib, ic = self.nodes[node]["io"][t][:2]
        start, end = self.iot[2 * t], self.iot[2 * t + 1]
        out = []
        for j in range(ib, ib + ic):
            at = start + IN_SIZE[t] * j
            if at + IN_SIZE[t] > end:
                raise AinbError("node %d input %d of type %s outside its table" % (node, j, TYPES[t]))
            name, src, sout, fl, v = struct.unpack_from("<IhhII", self.d, at)
            out.append({"name": self.s(name), "src": src, "srcout": sout, "flags": fl, "value": v, "pos": at + 12})
        return out

    def find(self, name):
        """indexes of the nodes named name"""
        return [n["index"] for n in self.nodes if n["name"] == name]


def set_input(data, node, name, old, new, t=0):
    """data with node's input `name` (value type t) changed from old to new (u32), same size; raises when the input
    is missing, not unique or does not hold old"""
    a = Ainb(data)
    hits = [p for p in a.inputs(node, t) if p["name"] == name]
    if len(hits) != 1:
        raise AinbError("node %d has %d %s inputs named %s" % (node, len(hits), TYPES[t], name))
    p = hits[0]
    if p["value"] != old:
        raise AinbError("node %d input %s holds %d, expected %d" % (node, name, p["value"], old))
    out = bytearray(a.d)
    struct.pack_into("<I", out, p["pos"], new & 0xFFFFFFFF)
    return bytes(out)
