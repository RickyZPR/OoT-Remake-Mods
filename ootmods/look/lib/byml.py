# BYML reader and writer. Part of OoT Remake Mods.
"""BYML reader + writer (versions 2-7, little and big endian) with type-preserving values.

Value model (parse() returns these; write() accepts them):
  dict (str keys)  -> 0xC1 dictionary          list         -> 0xC0 array
  Hash32Dict       -> 0x20 dict keyed by u32    Hash64Dict   -> 0x21 dict keyed by u64
  str              -> 0xA0 string               Bin (bytes)  -> 0xA1 binary
  bool             -> 0xD0                      None         -> 0xFF null
  I32 / plain int  -> 0xD1 int                  U32          -> 0xD3 uint
  F32 / plain float-> 0xD2 float                I64, U64, F64-> 0xD4, 0xD5, 0xD6 (stored out of line)
(A plain int outside the i32 range becomes I64 / U64.)

Writer layout (matches the game's files): 16-byte header, key table, string table (both
sorted by UTF-8 bytes, 4-aligned), then a pool of the 64-bit values (deduplicated, in the order the containers
meet them), then the root container; each container writes its items (dictionary items sorted by key bytes), then
its out-of-line children depth-first: arrays in item order, hash dicts by hash, dictionaries in child_key() order
(case-insensitive, '_' first). An out-of-line child equal (type-strict) to one already written is not written
again: its offset is reused. Containers and 64-bit values are 4-aligned.

JSON helpers: to_json(v, typed=False) and from_json(j, template=None). Typed JSON tags: {"!u32": n}, {"!i32": n},
{"!f32": x}, {"!i64": n}, {"!u64": n}, {"!f64": x}, {"!bin": "hex"}, {"!hash32": {"#hex": v}}, {"!hash64": {...}}.
With a template (the old value at the same place), untagged numbers keep the template's type, so editing a vanilla
U32 with a plain JSON number keeps it U32 and a float field given as 1 stays F32.
"""
import math
import struct

__all__ = ["I32", "U32", "F32", "I64", "U64", "F64", "Bin", "Hash32Dict", "Hash64Dict", "BymlError",
           "parse", "write", "same", "to_json", "from_json", "get_ptr", "apply_ops", "Byml"]


class BymlError(Exception):
    pass


class I32(int):
    __slots__ = ()


class U32(int):
    __slots__ = ()


class I64(int):
    __slots__ = ()


class U64(int):
    __slots__ = ()


class F32(float):
    __slots__ = ()


class F64(float):
    __slots__ = ()


class Bin(bytes):
    pass


class Hash32Dict(dict):
    pass


class Hash64Dict(dict):
    pass


T_HASH32, T_HASH64 = 0x20, 0x21
T_STR, T_BIN = 0xA0, 0xA1
T_ARR, T_DICT, T_STRTAB = 0xC0, 0xC1, 0xC2
T_BOOL, T_INT, T_FLOAT, T_UINT, T_INT64, T_UINT64, T_DOUBLE = 0xD0, 0xD1, 0xD2, 0xD3, 0xD4, 0xD5, 0xD6
T_NULL = 0xFF
CONTAINERS = (T_ARR, T_DICT, T_HASH32, T_HASH64)
OUT_OF_LINE = CONTAINERS + (T_BIN, T_INT64, T_UINT64, T_DOUBLE)


# ---------------------------------------------------------------- reading

class Byml:
    """parsed file: .root (value), .version, .endian ('<' or '>')"""

    def __init__(self, data):
        data = bytes(data)
        if data[:2] == b"YB":
            self.endian = "<"
        elif data[:2] == b"BY":
            self.endian = ">"
        else:
            raise BymlError("not a BYML file")
        self.d = data
        e = self.endian
        self.version, ko, so, ro = struct.unpack_from(e + "HIII", data, 2)
        if not 1 <= self.version <= 10:
            raise BymlError("unsupported BYML version %d" % self.version)
        self.keys = self._table(ko) if ko else []
        self.strings = self._table(so) if so else []
        self.root = self._node(data[ro], ro) if ro else None

    def _u32(self, at):
        return struct.unpack_from(self.endian + "I", self.d, at)[0]

    def _head(self, at):
        """(type byte, 24-bit count) of a node header"""
        b = self.d[at:at + 4]
        if self.endian == "<":
            return b[0], b[1] | b[2] << 8 | b[3] << 16
        return b[0], b[1] << 16 | b[2] << 8 | b[3]

    def _table(self, at):
        t, n = self._head(at)
        if t != T_STRTAB:
            raise BymlError("string table expected at 0x%x" % at)
        out = []
        for i in range(n):
            s = at + self._u32(at + 4 + 4 * i)
            out.append(self.d[s:self.d.index(b"\0", s)].decode("utf-8"))
        return out

    def _node(self, t, v):
        d, e = self.d, self.endian
        if t == T_STR:
            return self.strings[v]
        if t == T_BOOL:
            return bool(v)
        if t == T_INT:
            return I32(v - (1 << 32) if v >> 31 else v)
        if t == T_UINT:
            return U32(v)
        if t == T_FLOAT:
            return F32(struct.unpack("<f", struct.pack("<I", v))[0])
        if t == T_NULL:
            return None
        if t == T_INT64:
            return I64(struct.unpack_from(e + "q", d, v)[0])
        if t == T_UINT64:
            return U64(struct.unpack_from(e + "Q", d, v)[0])
        if t == T_DOUBLE:
            return F64(struct.unpack_from(e + "d", d, v)[0])
        if t == T_BIN:
            n = self._u32(v)
            return Bin(d[v + 4:v + 4 + n])
        if t in CONTAINERS:
            ht, n = self._head(v)
            if ht != t:
                raise BymlError("node at 0x%x has type %x, parent says %x" % (v, ht, t))
            if t == T_ARR:
                kinds = d[v + 4:v + 4 + n]
                base = v + 4 + ((n + 3) & ~3)
                return [self._node(kinds[i], self._u32(base + 4 * i)) for i in range(n)]
            if t == T_DICT:
                out = {}
                for i in range(n):
                    at = v + 4 + 8 * i
                    if e == "<":
                        key, kind = d[at] | d[at + 1] << 8 | d[at + 2] << 16, d[at + 3]
                    else:
                        key, kind = d[at] << 16 | d[at + 1] << 8 | d[at + 2], d[at + 3]
                    out[self.keys[key]] = self._node(kind, self._u32(at + 4))
                return out
            ks = 4 if t == T_HASH32 else 8
            out = Hash32Dict() if t == T_HASH32 else Hash64Dict()
            kinds = v + 4 + n * (ks + 4)
            for i in range(n):
                at = v + 4 + i * (ks + 4)
                key = struct.unpack_from(e + ("I" if ks == 4 else "Q"), d, at)[0]
                out[key] = self._node(d[kinds + i], self._u32(at + ks))
            return out
        raise BymlError("unsupported BYML node type 0x%02x" % t)


def parse(data):
    return Byml(data).root


def info(data):
    b = Byml(data)
    return {"version": b.version, "endian": b.endian}


# ---------------------------------------------------------------- typing helpers

def node_type(v):
    if isinstance(v, bool):
        return T_BOOL
    if v is None:
        return T_NULL
    if isinstance(v, str):
        return T_STR
    if isinstance(v, Bin):
        return T_BIN
    if isinstance(v, (bytes, bytearray)):
        return T_BIN
    if isinstance(v, Hash32Dict):
        return T_HASH32
    if isinstance(v, Hash64Dict):
        return T_HASH64
    if isinstance(v, dict):
        return T_DICT
    if isinstance(v, (list, tuple)):
        return T_ARR
    if isinstance(v, U32):
        return T_UINT
    if isinstance(v, I64):
        return T_INT64
    if isinstance(v, U64):
        return T_UINT64
    if isinstance(v, I32):
        return T_INT
    if isinstance(v, int):
        if -(1 << 31) <= v < (1 << 31):
            return T_INT
        if -(1 << 63) <= v < (1 << 63):
            return T_INT64
        if 0 <= v < (1 << 64):
            return T_UINT64
        raise BymlError("integer %d does not fit in 64 bits" % v)
    if isinstance(v, F64):
        return T_DOUBLE
    if isinstance(v, float):
        return T_FLOAT
    raise BymlError("cannot store a %s in BYML" % type(v).__name__)


def _fbits(x, t):
    return struct.pack("<f", x) if t == T_FLOAT else struct.pack("<d", x)


def ident(v):
    """hashable, type-strict identity of a value (floats by bit pattern)"""
    t = node_type(v)
    if t == T_DICT:
        return (t, tuple((k, ident(x)) for k, x in sorted(v.items())))
    if t in (T_HASH32, T_HASH64):
        return (t, tuple((k, ident(x)) for k, x in sorted(v.items())))
    if t == T_ARR:
        return (t, tuple(ident(x) for x in v))
    if t in (T_FLOAT, T_DOUBLE):
        return (t, _fbits(v, t))
    if t == T_BIN:
        return (t, bytes(v))
    if t in (T_INT, T_UINT, T_INT64, T_UINT64):
        return (t, int(v))
    return (t, v)


def same(a, b):
    """type-strict deep equality (dict key order ignored, floats compared by bits)"""
    return ident(a) == ident(b)


# ---------------------------------------------------------------- writing

class _W:
    def __init__(self, endian):
        self.e = endian
        self.buf = bytearray()

    def tell(self):
        return len(self.buf)

    def align(self, a):
        self.buf += b"\0" * (-len(self.buf) % a)

    def u32(self, v):
        self.buf += struct.pack(self.e + "I", v & 0xFFFFFFFF)

    def put_u32(self, at, v):
        struct.pack_into(self.e + "I", self.buf, at, v)

    def head(self, t, n):
        if n >= 1 << 24:
            raise BymlError("container with %d items is too big" % n)
        if self.e == "<":
            self.buf += bytes((t, n & 0xFF, n >> 8 & 0xFF, n >> 16))
        else:
            self.buf += bytes((t, n >> 16, n >> 8 & 0xFF, n & 0xFF))


def _collect(v, keys, strings):
    t = node_type(v)
    if t == T_STR:
        strings.add(v)
    elif t == T_DICT:
        for k, x in v.items():
            if not isinstance(k, str):
                raise BymlError("dictionary key %r is not a string" % (k,))
            keys.add(k)
            _collect(x, keys, strings)
    elif t in (T_HASH32, T_HASH64):
        for x in v.values():
            _collect(x, keys, strings)
    elif t == T_ARR:
        for x in v:
            _collect(x, keys, strings)


def _sorted_table(items):
    return sorted(items, key=lambda s: s.encode("utf-8"))


def write(root, version=7, endian="<"):
    if root is not None and node_type(root) not in CONTAINERS:
        raise BymlError("the root must be a container")
    keys, strings = set(), set()
    if root is not None:
        _collect(root, keys, strings)
    keys, strings = _sorted_table(keys), _sorted_table(strings)
    w = _W(endian)
    w.buf += (b"YB" if endian == "<" else b"BY") + struct.pack(endian + "H", version) + b"\0" * 12
    if keys:
        w.put_u32(4, w.tell())
        _write_table(w, keys)
    if strings:
        w.put_u32(8, w.tell())
        _write_table(w, strings)
    st = _State(w, {k: i for i, k in enumerate(keys)}, {s: i for i, s in enumerate(strings)})
    if root is not None:
        # 64-bit values first, as one deduplicated pool in the order the containers are written (2 vanilla files
        # with u64 values, Player_Adult BSA/*VerbAttributesSetting, are laid out like this; 4-aligned)
        w.align(4)
        for v in _wide_values(root):
            key = ident(v)
            if key not in st.seen:
                st.seen[key] = w.tell()
                w.buf += struct.pack(w.e + {T_INT64: "q", T_UINT64: "Q", T_DOUBLE: "d"}[node_type(v)], v)
        w.align(4)
        w.put_u32(12, w.tell())
        st.container(root)
    w.align(4)
    return bytes(w.buf)


def child_key(k):
    """write order of a dictionary's out-of-line children: ASCII case-insensitive with '_' before every other
    character, ties by bytes. Measured on the 50,570 unique BYML files in all vanilla actor packs: byte order misses
    630; case-insensitive order fixes 629 of them; '_' lowest fixes the last one (Volvagia's BoneModifierParam:
    Tail_Sub_Twist before Tail1417); no file that byte order matched is lost (16,644-file sample re-checked)."""
    b = k.encode("utf-8")
    return (b.lower().replace(b"_", b"\x01"), b)


CHILD_KEY = child_key     # module hook (order_probe.py swaps it to test other rules)


def _sorted_items(v, t):
    if t == T_ARR:
        return list(v)
    if t == T_DICT:
        return [x for _, x in sorted(v.items(), key=lambda kv: CHILD_KEY(kv[0]))]
    return [x for _, x in sorted(v.items())]


def _wide_values(root):
    """64-bit values in the order the writer meets them: containers in write order (pre-order, a container equal
    to one already visited is skipped), items in written order"""
    out, seen = [], set()

    def visit(c):
        t = node_type(c)
        kids = []
        for x in _sorted_items(c, t):
            xt = node_type(x)
            if xt in (T_INT64, T_UINT64, T_DOUBLE):
                out.append(x)
            elif xt in CONTAINERS:
                kids.append(x)
        for x in kids:
            k = ident(x)
            if k in seen:
                continue
            seen.add(k)
            visit(x)

    visit(root)
    return out


def _write_table(w, items):
    start = w.tell()
    w.head(T_STRTAB, len(items))
    blobs = [s.encode("utf-8") + b"\0" for s in items]
    off = 4 + 4 * (len(items) + 1)
    for b in blobs:
        w.u32(off)
        off += len(b)
    w.u32(off)
    for b in blobs:
        w.buf += b
    w.align(4)
    assert w.tell() - start >= off


class _State:
    def __init__(self, w, kidx, sidx):
        self.w, self.kidx, self.sidx = w, kidx, sidx
        self.seen = {}

    def inline(self, v, t):
        if t == T_STR:
            return self.sidx[v]
        if t == T_BOOL:
            return 1 if v else 0
        if t == T_INT:
            if not -(1 << 31) <= v < (1 << 31):
                raise BymlError("int %d out of i32 range" % v)
            return v & 0xFFFFFFFF
        if t == T_UINT:
            if not 0 <= v < (1 << 32):
                raise BymlError("uint %d out of u32 range" % v)
            return v
        if t == T_FLOAT:
            return struct.unpack("<I", struct.pack("<f", v))[0]
        if t == T_NULL:
            return 0
        raise AssertionError(t)

    def container(self, v):
        w = self.w
        t = node_type(v)
        w.align(4)
        pending = []
        if t == T_ARR:
            items = list(v)
            w.head(t, len(items))
            w.buf += bytes(node_type(x) for x in items)
            w.align(4)
            for x in items:
                self._item(x, pending)
        elif t == T_DICT:
            items = sorted(v.items(), key=lambda kv: self.kidx[kv[0]])
            w.head(t, len(items))
            for k, x in items:
                ki, xt = self.kidx[k], node_type(x)
                if w.e == "<":
                    w.buf += bytes((ki & 0xFF, ki >> 8 & 0xFF, ki >> 16, xt))
                else:
                    w.buf += bytes((ki >> 16, ki >> 8 & 0xFF, ki & 0xFF, xt))
                self._item(x, pending, k)
        else:
            items = sorted(v.items())
            w.head(t, len(items))
            for k, x in items:
                w.buf += struct.pack(w.e + ("I" if t == T_HASH32 else "Q"), k)
                self._item(x, pending)
            w.buf += bytes(node_type(x) for _, x in items)
            w.align(4)
        if t == T_DICT:
            # out-of-line children go in case-insensitive key order while the items stay byte-sorted: 629 of the
            # 630 unique vanilla actor-pack BYML files that plain byte order missed are laid out this way
            pending.sort(key=lambda p: CHILD_KEY(p[2]))
        for at, x, _ in pending:
            key = ident(x)
            if key in self.seen:
                w.put_u32(at, self.seen[key])
                continue
            w.align(4)
            off = w.tell()
            w.put_u32(at, off)
            self.seen[key] = off
            xt = node_type(x)
            if xt in CONTAINERS:
                self.container(x)
            elif xt == T_BIN:
                w.u32(len(x))
                w.buf += bytes(x)
                w.align(4)
            else:
                w.buf += struct.pack(w.e + {T_INT64: "q", T_UINT64: "Q", T_DOUBLE: "d"}[xt], x)

    def _item(self, x, pending, name=None):
        t = node_type(x)
        if t in OUT_OF_LINE:
            pending.append((self.w.tell(), x, name))
            self.w.u32(0)
        else:
            self.w.u32(self.inline(x, t))


# ---------------------------------------------------------------- JSON

_TAGS = {"!i32": I32, "!u32": U32, "!f32": F32, "!i64": I64, "!u64": U64, "!f64": F64}


def to_json(v, typed=False):
    t = node_type(v)
    if t == T_DICT:
        return {k: to_json(x, typed) for k, x in v.items()}
    if t in (T_HASH32, T_HASH64):
        d = {"#%x" % k: to_json(x, typed) for k, x in v.items()}
        return {("!hash32" if t == T_HASH32 else "!hash64"): d} if typed else d
    if t == T_ARR:
        return [to_json(x, typed) for x in v]
    if t == T_BIN:
        return {"!bin": bytes(v).hex()} if typed else bytes(v).hex()
    if t in (T_FLOAT, T_DOUBLE):
        f = float(v)
        if not math.isfinite(f):
            raise BymlError("non-finite float cannot go to JSON")
        if typed and t == T_DOUBLE:
            return {"!f64": f}
        return f
    if t in (T_INT, T_UINT, T_INT64, T_UINT64):
        i = int(v)
        if typed and t != T_INT:
            return {{T_UINT: "!u32", T_INT64: "!i64", T_UINT64: "!u64"}[t]: i}
        return i
    return v


def _hkey(k):
    if isinstance(k, int):
        return k
    if isinstance(k, str) and k.startswith("#"):
        return int(k[1:], 16)
    raise BymlError("hash dictionary key %r must look like '#1a2b'" % (k,))


def from_json(j, template=None):
    """JSON value -> typed value. `template` (an old typed value) picks number types and hash-dict kinds."""
    if isinstance(j, dict) and len(j) == 1:
        (k, x), = j.items()
        if k in _TAGS:
            c = _TAGS[k]
            if c in (F32, F64):
                return c(float(x))
            if isinstance(x, bool) or not isinstance(x, int):
                raise BymlError("%s needs an integer, got %r" % (k, x))
            return _ranged(c, x)
        if k == "!bin":
            return Bin(bytes.fromhex(x))
        if k in ("!hash32", "!hash64"):
            out = Hash32Dict() if k == "!hash32" else Hash64Dict()
            for hk, hv in x.items():
                key = _hkey(hk)
                out[key] = from_json(hv, None)
            return out
    if j is None or isinstance(j, (bool, str)):
        return j
    if isinstance(j, (int, float)):
        tt = node_type(template) if template is not None and not isinstance(template, (bool, str)) else None
        if tt in (T_FLOAT, T_DOUBLE):
            return (F32 if tt == T_FLOAT else F64)(float(j))
        if isinstance(j, int):
            if tt in (T_INT, T_UINT, T_INT64, T_UINT64):
                return _ranged({T_INT: I32, T_UINT: U32, T_INT64: I64, T_UINT64: U64}[tt], j)
            nt = node_type(j)
            return {T_INT: I32, T_INT64: I64, T_UINT64: U64}[nt](j)
        return F32(j)
    if isinstance(j, list):
        tl = template if isinstance(template, list) else None
        out = []
        for i, x in enumerate(j):
            tp = (tl[i] if i < len(tl) else (tl[-1] if tl else None)) if tl is not None else None
            out.append(from_json(x, tp))
        return out
    if isinstance(j, dict):
        if isinstance(template, (Hash32Dict, Hash64Dict)):
            out = type(template)()
            sibling = next(iter(template.values()), None)     # hash dicts hold one kind of value
            for hk, hv in j.items():
                key = _hkey(hk)
                out[key] = from_json(hv, template.get(key, sibling))
            return out
        td = template if isinstance(template, dict) else {}
        return {k: from_json(x, td.get(k)) for k, x in j.items()}
    raise BymlError("cannot convert %r" % (j,))


def _ranged(c, x):
    lo, hi = {I32: (-(1 << 31), 1 << 31), U32: (0, 1 << 32), I64: (-(1 << 63), 1 << 63), U64: (0, 1 << 64)}[c]
    if not lo <= x < hi:
        raise BymlError("%d does not fit in %s" % (x, c.__name__))
    return c(x)


# ---------------------------------------------------------------- JSON-pointer edits

def _ptr_parts(ptr):
    if ptr == "":
        return []
    if not ptr.startswith("/"):
        raise BymlError("JSON pointer %r must start with '/'" % ptr)
    return [p.replace("~1", "/").replace("~0", "~") for p in ptr[1:].split("/")]


def _step(node, part, ptr):
    if isinstance(node, (Hash32Dict, Hash64Dict)):
        return _hkey(part)
    if isinstance(node, dict):
        return part
    if isinstance(node, list):
        if part == "-":
            return len(node)
        if not part.isdigit():
            raise BymlError("%r: %r is not an array index" % (ptr, part))
        return int(part)
    raise BymlError("%r: cannot step into a %s" % (ptr, type(node).__name__))


def get_ptr(root, ptr):
    node = root
    for p in _ptr_parts(ptr):
        node = node[_step(node, p, ptr)]
    return node


def apply_ops(root, ops):
    """ops: [{"op": "set"|"delete"|"insert", "path": "/a/0/b", "value": <json>}] applied in order on a copy.
    set replaces (or adds a dict key / appends at index == len or '-'); insert puts a new array item before the index;
    delete removes a dict key or array item. Values keep the old value's types where they line up."""
    import copy
    root = copy.deepcopy(root)
    for op in ops:
        kind, ptr = op.get("op"), op.get("path")
        parts = _ptr_parts(ptr)
        if not parts:
            if kind != "set":
                raise BymlError("only 'set' can target the root")
            root = from_json(op["value"], root)
            continue
        parent = root
        for p in parts[:-1]:
            parent = parent[_step(parent, p, ptr)]
        k = _step(parent, parts[-1], ptr)
        if kind == "set":
            old = None
            if isinstance(parent, list):
                old = parent[k] if k < len(parent) else (parent[-1] if parent else None)
            else:
                old = parent.get(k)
            v = from_json(op["value"], old)
            if isinstance(parent, list):
                if k == len(parent):
                    parent.append(v)
                elif k < len(parent):
                    parent[k] = v
                else:
                    raise BymlError("%r: index %d past the end" % (ptr, k))
            else:
                parent[k] = v
        elif kind == "insert":
            if not isinstance(parent, list) or k > len(parent):
                raise BymlError("%r: insert needs an array index up to its length" % ptr)
            tp = parent[min(k, len(parent) - 1)] if parent else None
            parent.insert(k, from_json(op["value"], tp))
        elif kind == "delete":
            if isinstance(parent, list):
                if k >= len(parent):
                    raise BymlError("%r: no such index" % ptr)
                del parent[k]
            else:
                if k not in parent:
                    raise BymlError("%r: no such key" % ptr)
                del parent[k]
        else:
            raise BymlError("unknown op %r" % kind)
    return root
