# RESTBL size table reader. Part of OoT Remake Mods.
"""RESTBL v1 resource size table (reused from Test/research/restbl_ref.py, verified; key() now also drops '.mc').

Decompressed layout, little-endian:
  char[6] 'RESTBL', u32 version (1), u32 name_len (160), u32 crc_count, u32 name_count,
  crc_count x {u32 crc32(key), u32 size}  strictly ascending by crc,
  name_count x {char[name_len] key NUL-padded, u32 size}  sorted by key bytes. No trailer.
Key = romfs-relative path, forward slashes, case as on disk, minus a trailing '.zs' or '.mc'.
Named entries hold keys whose crc32 collides with another key; both keys of a pair are named and their crc is
absent from the crc list. Lookup checks the named list first.
"""
import struct
import zlib

from . import zs              # zs.zstd(): zstandard, imported only when a table is (de)compressed

MAX_TABLE = 1 << 28

HEADER = struct.Struct("<6sIIII")
ENTRY = struct.Struct("<II")


class RestblError(Exception):
    pass


class Restbl:
    def __init__(self, version=1, name_len=160, crc=None, named=None):
        self.version = version
        self.name_len = name_len
        self.crc = dict(crc or {})       # crc32 -> size
        self.named = dict(named or {})   # key -> size

    @staticmethod
    def key(rel):
        k = rel.replace("\\", "/").lstrip("/")
        if k.startswith("romfs/"):
            k = k[6:]
        if k.endswith(".zs") or k.endswith(".mc"):
            k = k[:-3]
        return k

    @staticmethod
    def crc32(key):
        return zlib.crc32(key.encode("utf-8")) & 0xFFFFFFFF

    @classmethod
    def parse(cls, t):
        if len(t) < HEADER.size:
            raise RestblError("size table too short")
        magic, ver, name_len, ncrc, nname = HEADER.unpack_from(t, 0)
        if magic != b"RESTBL":
            raise RestblError("not a RESTBL size table")
        if ver != 1:
            raise RestblError("RESTBL version %d not supported" % ver)
        if len(t) != HEADER.size + 8 * ncrc + (name_len + 4) * nname:
            raise RestblError("size table length does not match its counts")
        off = HEADER.size
        crc = {}
        prev = -1
        for c, s in ENTRY.iter_unpack(t[off:off + 8 * ncrc]):
            if c <= prev:
                raise RestblError("crc list not strictly ascending")
            prev = c
            crc[c] = s
        off += 8 * ncrc
        named = {}
        prev = None
        for _ in range(nname):
            raw = t[off:off + name_len]
            name = raw.split(b"\0", 1)[0]
            if raw[len(name):].strip(b"\0"):
                raise RestblError("garbage in a named entry's padding")
            if not name:
                raise RestblError("a named entry has an empty name")
            if prev is not None and name <= prev:
                raise RestblError("named entries not sorted or listed twice (%r after %r)" % (name, prev))
            prev = name
            try:
                key = name.decode("utf-8")
            except UnicodeDecodeError:
                raise RestblError("a named entry is not UTF-8 text") from None
            if cls.crc32(key) in crc:
                raise RestblError("the crc of the named entry %s is also in the crc list" % key)
            named[key], = struct.unpack_from("<I", t, off + name_len)
            off += name_len + 4
        return cls(ver, name_len, crc, named)

    @classmethod
    def load(cls, src):
        b = src if isinstance(src, (bytes, bytearray)) else open(src, "rb").read()
        if b[:4] == b"\x28\xb5\x2f\xfd":
            z = zs.zstd()
            try:
                h = zs.parse_header(b)
                if not 0 <= h.content_size <= MAX_TABLE:
                    raise RestblError("the size table's zstd frame %s" % (
                        "does not store its size" if h.content_size < 0 else
                        "says it holds %d bytes, more than %d" % (h.content_size, MAX_TABLE)))
                b = z.ZstdDecompressor().decompress(b, max_output_size=MAX_TABLE)
            except (zs.ZsError, z.ZstdError) as e:
                raise RestblError("the size table cannot be decompressed: %s" % e) from None
        return cls.parse(b)

    def copy(self):
        return Restbl(self.version, self.name_len, self.crc, self.named)

    def dump(self):
        out = bytearray(HEADER.pack(b"RESTBL", self.version, self.name_len, len(self.crc), len(self.named)))
        out += b"".join(ENTRY.pack(c, self.crc[c]) for c in sorted(self.crc))
        for n in sorted(self.named, key=lambda s: s.encode("utf-8")):
            nb = n.encode("utf-8")
            if len(nb) >= self.name_len:
                raise RestblError("name too long for the %d-byte field: %s" % (self.name_len, n))
            out += nb.ljust(self.name_len, b"\0") + struct.pack("<I", self.named[n])
        return bytes(out)

    def compress(self, level=19):
        """zstd like the vanilla table: no dictionary, content size stored, no checksum (FHD 0xA0)"""
        return zs.zstd().ZstdCompressor(level=level, write_content_size=True, write_checksum=False,
                                        write_dict_id=False).compress(self.dump())

    def __eq__(self, other):
        return isinstance(other, Restbl) and (self.version, self.name_len, self.crc, self.named) == \
            (other.version, other.name_len, other.crc, other.named)

    def get(self, rel):
        k = self.key(rel)
        if k in self.named:
            return self.named[k]
        return self.crc.get(self.crc32(k))

    def set(self, rel, size):
        k = self.key(rel)
        if k in self.named:
            self.named[k] = size
            return
        c = self.crc32(k)
        if c not in self.crc:
            raise KeyError("no entry for %s" % k)
        self.crc[c] = size

    def insert(self, rel, size, colliding_key=None):
        """add an entry for a key without one. If its crc is used by another key, colliding_key (that key's path)
        moves both to the named list; without it a ValueError is raised."""
        k = self.key(rel)
        if k in self.named:
            raise KeyError("%s already named" % k)
        c = self.crc32(k)
        if any(self.crc32(n) == c for n in self.named):
            # the crc already belongs to named keys (and is absent from the crc list): this key joins them
            self.named[k] = size
            return "named"
        if c not in self.crc:
            self.crc[c] = size
            return "crc"
        if colliding_key is None:
            raise ValueError("crc %08x of %s already used by another key" % (c, k))
        other = self.key(colliding_key)
        if self.crc32(other) != c or other == k:
            raise ValueError("colliding_key does not share the crc")
        self.named[other] = self.crc.pop(c)
        self.named[k] = size
        return "named"

    def raise_to(self, rel, size, colliding_key=None):
        """entry = max(current, size); a key without its own entry is inserted (named when colliding_key is
        given and the crc is taken; otherwise a taken crc is raised, which is safe: entries are upper bounds).
        Returns (old, new); old is None for a new key."""
        k = self.key(rel)
        if k not in self.named and colliding_key and self.crc32(k) in self.crc:
            self.insert(k, size, colliding_key)
            return None, size
        old = self.get(k)
        if old is None:
            self.insert(k, size)
            return None, size
        if size > old:
            self.set(k, size)
            return old, size
        return old, old

    def merge_max(self, other):
        """raise every entry to max(self, other); keys of other that are missing are added. A named key of other
        stays named when self has no crc entry for its crc; when self does have one (self does not know the
        collision), that crc entry is raised to max instead, so every key using the crc still gets at least the
        larger size (entries are upper bounds). A crc entry of other whose crc belongs to named keys of self
        raises those named entries."""
        for n, s in other.named.items():
            if n in self.named:
                self.named[n] = max(self.named[n], s)
            else:
                c = self.crc32(n)
                if c in self.crc:
                    # self still has the shared crc: keep it as max for every key that uses it
                    self.crc[c] = max(self.crc[c], s)
                else:
                    self.named[n] = s
        named_crc = {}
        for n in self.named:
            named_crc.setdefault(self.crc32(n), []).append(n)
        for c, s in other.crc.items():
            if c in self.crc:
                self.crc[c] = max(self.crc[c], s)
            elif c in named_crc:
                for n in named_crc[c]:
                    self.named[n] = max(self.named[n], s)
            else:
                self.crc[c] = s
        return self

    def diff(self, other):
        """[(what, key_or_crc, self_size, other_size)] for entries that differ"""
        out = []
        for c in sorted(set(self.crc) | set(other.crc)):
            a, b = self.crc.get(c), other.crc.get(c)
            if a != b:
                out.append(("crc", "%08x" % c, a, b))
        for n in sorted(set(self.named) | set(other.named)):
            a, b = self.named.get(n), other.named.get(n)
            if a != b:
                out.append(("named", n, a, b))
        return out
