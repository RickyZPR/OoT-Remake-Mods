# ELink2 (XLNK v0x24) edit helpers shared by the aura stages. Part of OoT Remake Mods.
"""Small building blocks for growing one ELink user and moving the rest of the file (design section 6.3).

Every helper works on decompressed bytes and returns new bytes; nothing is edited in place. The layout rules are
the ones the Dark Link recipes measured on the game file (lib/xlink2.py reads it):
  * a user = 0x38 header, local property name refs (u64), user params (u32), sorted u16 call-table index padded to
    4 (relative to the file start), call tables (0x30), containers, then the trigger region (action slots ...
    always triggers) at header +0x30 (relative to the user start)
  * users are packed back to back on 4-byte alignment; when a user grows, everything after it must keep its
    position mod 8, so the growth du is a multiple of 8
  * new strings go at the end of the name table; the file ends 8-aligned with zero padding
"""
import struct
import zlib

NONE_OFF = (0xFFFFFFFF, 0xFFFFFFFFFFFFFFFF)
CT_SIZE = 0x30

# user header fields (offsets from the user start)
UH_NUM_LOCAL_PROP = 4        # s16
UH_NUM_CALL_TABLE = 8        # u32
UH_NUM_ASSET = 0xC
UH_NUM_PROPERTY = 0x20
UH_NUM_PROP_TRIGGER = 0x24
UH_NUM_ALWAYS = 0x28
UH_TRIGGER_TABLE = 0x30      # u64, relative to the user start

# file header fields
FH_DATA_SIZE = 4
FH_NUM_RES_PARAM = 0xC
FH_NUM_RES_ASSET_PARAM = 0x10
FH_NUM_LOCAL_PROP_NAMES = 0x28
FILE_POS = {"triggerOverwriteParamTablePos": 0x18, "localPropertyNameRefTablePos": 0x20, "exRegionPos": 0x40,
            "conditionTablePos": 0x50, "nameTablePos": 0x58}


class EditError(Exception):
    """a layout assumption of the edit does not hold for this file"""


def need(cond, msg, *args):
    if not cond:
        raise EditError(msg % args if args else msg)


def u32(b, o):
    return struct.unpack_from("<I", b, o)[0]


def u64(b, o):
    return struct.unpack_from("<Q", b, o)[0]


class NameTable:
    """the file's name table (nameTablePos .. dataSize) with append-on-demand; offsets are relative to its start"""

    def __init__(self, x):
        h = x.h
        self.blob = bytearray(x.d[h["nameTablePos"]:h["dataSize"]])
        self.off = {}
        self.added = []
        p = 0
        while p < len(self.blob):
            e = self.blob.index(0, p)
            self.off.setdefault(self.blob[p:e].decode("utf-8", "replace"), p)
            p = e + 1

    def __contains__(self, s):
        return s in self.off

    def noff(self, s):
        """offset of s, appending it (NUL-terminated) when the table does not have it yet"""
        if s not in self.off:
            self.off[s] = len(self.blob)
            self.blob.extend(s.encode() + b"\0")
            self.added.append(s)
        return self.off[s]

    def padded(self, end_pos):
        """the table padded with zeros so that end_pos + its length is a multiple of 8 (end_pos = where it starts
        in the new file)"""
        return bytes(self.blob) + b"\0" * ((-(end_pos + len(self.blob))) % 8)


class Guids:
    """new guid = crc32(seed + name), bumped while it collides or is 0 / 0xFFFFFFFF"""

    def __init__(self, seed, used):
        self.seed = seed
        self.used = set(used)

    def new(self, name):
        g = zlib.crc32((self.seed + name).encode())
        while g in self.used or g in (0, 0xFFFFFFFF):
            g = (g + 1) & 0xFFFFFFFF
        self.used.add(g)
        return g


def key_hash(name):
    return zlib.crc32(name.encode())


def sorted_insert(order, names, new_indexes):
    """the stored sorted call-table index with new_indexes inserted by name (UTF-8 bytes, after equal names); the
    stored order of ties is kept"""
    order = list(order)
    for i in new_indexes:
        key = names[i].encode()
        pos = 0
        while pos < len(order) and names[order[pos]].encode() <= key:
            pos += 1
        order.insert(pos, i)
    need([names[i].encode() for i in order] == sorted(n.encode() for n in names),
         "sorted call-table index does not sort the names")
    need(sorted(order) == list(range(len(names))), "sorted call-table index is not a permutation")
    return order


def header_end(x, u):
    """file position after the user's header, local property refs and user params (= sorted index start)"""
    return u["offset"] + 0x38 + 8 * u["header"]["numLocalProperty"] + 4 * len(x.user_param_defs)


def user_prefix(head, B, order):
    """head (user header .. user params) + the sorted index, padded so the call tables start 4-aligned"""
    pre = bytearray(head) + struct.pack("<%dH" % len(order), *order)
    pre += b"\0" * ((-(B + len(pre))) % 4)
    return pre


def pad_user(newuser, old_span):
    """newuser padded to 4 and then to a growth du that is a multiple of 8; -> (bytes, du)"""
    newuser = bytearray(newuser)
    newuser += b"\0" * ((-len(newuser)) % 4)
    du = len(newuser) - old_span
    if du % 8:
        newuser += b"\0" * 4
        du += 4
    need(du % 8 == 0, "user growth %d is not a multiple of 8", du)
    return bytes(newuser), du


def fix_file(out, x, B, du, S=0, shift_keys=()):
    """file-level fix-ups after S bytes were inserted somewhere before every user and user B grew by du:
    the header positions in shift_keys move by S; the condition and name tables by S + du; every user offset by S
    (+ du after B); dataSize = len(out). out is a bytearray, changed in place and returned."""
    h = x.h
    for key in shift_keys:
        struct.pack_into("<Q", out, FILE_POS[key], h[key] + S)
    for key in ("conditionTablePos", "nameTablePos"):
        struct.pack_into("<Q", out, FILE_POS[key], h[key] + S + du)
    uo = (0x60 + 4 * h["numUser"] + 7) & ~7
    for i, o in enumerate(x.user_offsets):
        struct.pack_into("<Q", out, uo + 8 * i, o + S + (du if o > B else 0))
    struct.pack_into("<I", out, FH_DATA_SIZE, len(out))
    return out


def record_values(x, off):
    """(mask, [packed u32 ...]) of the asset-param record at region offset off"""
    o = x.asset_param_pos + off
    m = x.u64(o)
    return m, [x.u32(o + 8 + 4 * k) for k in range(bin(m).count("1"))]


def build_record_add(mask, vals, add):
    """record bytes: the template (mask, vals) with the bits in add ({bit: packed}) inserted in bit order; a bit that
    is already set raises"""
    cur = {}
    k = 0
    for i in range(64):
        if mask >> i & 1:
            cur[i] = vals[k]
            k += 1
    for b, v in add.items():
        need(b not in cur, "bit %d already set in the template record", b)
        cur[b] = v
    m = 0
    for b in cur:
        m |= 1 << b
    return struct.pack("<Q", m) + b"".join(struct.pack("<I", cur[b]) for b in sorted(cur))


def direct_index(x, value):
    """first index of the f32 value in the direct value table (a ref type 0 packed value is that index)"""
    want = struct.unpack("<I", struct.pack("<f", value))[0]
    for j in range(x.h["numDirectValueTable"]):
        if x.u32(x.direct_pos + 4 * j) == want:
            return j
    raise EditError("value %r is not in the direct value table" % value)


def file_guids(users):
    """every call-table and trigger guid of the given read_user() dicts -> {guid: count}"""
    cnt = {}
    for u in users:
        for c in u["callTables"]:
            cnt[c["guid"]] = cnt.get(c["guid"], 0) + 1
        for t in u["actionTriggers"] + u["propertyTriggers"] + u["alwaysTriggers"]:
            cnt[t["guid"]] = cnt.get(t["guid"], 0) + 1
    return cnt


def local_index_fields(x, users):
    """(pos, kind, property name, user index) of every stored file-level local property index: local curves,
    local Switch / BlendBy containers (not global, not action), both Grid properties"""
    out, d = [], x.d
    for j in range(x.h["numCurveTable"]):
        o = x.curve_pos + 0x18 * j
        if struct.unpack_from("<H", d, o + 6)[0] == 0:
            out.append((o + 0x14, "curve", x.name(u64(d, o + 8)), None))
    for i, u in enumerate(users):
        L = u["_layout"]
        for c in u["callTables"]:
            co = c.get("container")
            if not co:
                continue
            pos = L["containers"] + c["_paramOff"]
            if "switchVar" in co and not co["isGlobal"] and not co["isAction"]:
                out.append((pos + 0x1C, "switch", co["switchVar"], i))
            elif co["type"] == "Grid":
                out.append((pos + 0x20, "grid", co["prop1"], i))
                out.append((pos + 0x22, "grid", co["prop2"], i))
    return out
