# zstd .zs frames with the game's dictionaries (read and write like the game). Part of OoT Remake Mods.
"""zstd '.zs' frames as the game ships them (reused from Test/research/zs_ref.py, verified).

Vanilla rules (155,938 romfs frames): content size always stored, never a checksum, a 1-byte dictionary id when a
dictionary is used, single-segment up to 8 MiB and an 8 MiB window above. Level 19 with the vanilla file's
dictionary reproduces those headers exactly (byte-identical compressed output is not reachable).
Dictionary ids: 1 zs.zsdic, 2 bkprb.zsdic, 3 bcett.byml.zsdic, 4 pack.zsdic, 0 = none.
"""
import struct
from dataclasses import dataclass

try:                         # imported here when present; the look generator checks for it before any work
    import zstandard        # (stage.require -> MissingDependency, exit 3), so this module imports without it
except ImportError:
    zstandard = None

MAGIC = b"\x28\xb5\x2f\xfd"
DICT_MAGIC = 0xEC30A437
LEVEL = 19
MAX_OUTPUT = 1 << 30
DICT_FILES = {1: "zs.zsdic", 2: "bkprb.zsdic", 3: "bcett.byml.zsdic", 4: "pack.zsdic"}


class ZsError(Exception):
    pass


def zstd():
    """the zstandard module; ModuleNotFoundError (name "zstandard") when it is not installed"""
    if zstandard is None:
        raise ModuleNotFoundError("No module named 'zstandard' (pip install zstandard)", name="zstandard")
    return zstandard


@dataclass
class FrameHeader:
    fhd: int
    single_segment: bool
    checksum: bool
    dict_id: int
    dict_id_bytes: int
    content_size: int      # -1 when absent
    window_size: int
    header_len: int


def is_zstd(raw):
    return raw[:4] == MAGIC


def parse_header(raw):
    if raw[:4] != MAGIC:
        raise ZsError("not a zstd frame")
    if len(raw) < 6:
        raise ZsError("zstd frame cut short")
    fhd = raw[4]
    fcs_flag, single, chk, did_flag = fhd >> 6, bool(fhd & 0x20), bool(fhd & 0x04), fhd & 3
    if fhd & 0x08:
        raise ZsError("reserved bit set in the zstd frame header")
    at = 5
    window = None
    if not single:
        wd = raw[at]
        at += 1
        base = 1 << (10 + (wd >> 3))
        window = base + (base // 8) * (wd & 7)
    dbytes = (0, 1, 2, 4)[did_flag]
    did = int.from_bytes(raw[at:at + dbytes], "little")
    at += dbytes
    fbytes = (1 if single else 0, 2, 4, 8)[fcs_flag]
    fcs = int.from_bytes(raw[at:at + fbytes], "little") if fbytes else -1
    if fbytes == 2:
        fcs += 256
    at += fbytes
    if at > len(raw):
        raise ZsError("zstd frame header cut short")
    if single:
        window = fcs
    return FrameHeader(fhd, single, chk, did, dbytes, fcs, window, at)


def dict_from_bytes(blob):
    magic, did = struct.unpack_from("<II", blob, 0)
    if magic != DICT_MAGIC:
        raise ZsError("not a zstd dictionary")
    z = zstd()
    d = z.ZstdCompressionDict(blob, dict_type=z.DICT_TYPE_FULLDICT)
    if d.dict_id() != did:
        raise ZsError("dictionary id mismatch")
    return d


def sarc_files(b):
    """{name: bytes} of a SARC archive (ZsDic.pack)"""
    if b[:4] != b"SARC":
        raise ZsError("not a SARC archive")
    hl, = struct.unpack_from("<H", b, 4)
    data_at, = struct.unpack_from("<I", b, 12)
    n, = struct.unpack_from("<H", b, hl + 6)
    names = hl + 12 + 16 * n + 8
    out = {}
    for i in range(n):
        _h, attr, start, end = struct.unpack_from("<IIII", b, hl + 12 + 16 * i)
        o = names + (attr & 0xFFFFFF) * 4
        out[b[o:b.index(b"\0", o)].decode()] = b[data_at + start:data_at + end]
    return out


def dicts_from_pack(raw_pack_zs):
    """{dict_id: raw dictionary bytes} out of romfs Pack/ZsDic.pack.zs bytes"""
    packed = zstd().ZstdDecompressor().decompress(raw_pack_zs, max_output_size=1 << 26)
    out = {}
    for name, blob in sarc_files(packed).items():
        if name.endswith(".zsdic"):
            out[dict_from_bytes(blob).dict_id()] = blob
    return out


def decompress(raw, dicts, allow_no_size=False):
    """bytes of one frame -> decompressed bytes; dictionary chosen by the frame's own id (0 = none).
    Raises ZsError for unknown dictionaries, a missing content size, corrupt data or trailing bytes.
    allow_no_size: also read a frame that does not store its content size (a work file saved by another zstd tool;
    the game's own files always store it). Such a frame is read piece by piece and stopped at MAX_OUTPUT bytes."""
    h = parse_header(raw)
    if h.content_size < 0 and not allow_no_size:
        raise ZsError("the zstd frame does not store its content size")
    if h.content_size > MAX_OUTPUT:
        raise ZsError("the zstd frame says it holds %d bytes, more than the %d this tool accepts"
                      % (h.content_size, MAX_OUTPUT))
    if h.dict_id and h.dict_id not in dicts:
        raise ZsError("the frame needs dictionary id %d, which the game does not have" % h.dict_id)
    z = zstd()
    d = z.ZstdDecompressor(dict_data=dicts[h.dict_id]) if h.dict_id else z.ZstdDecompressor()
    if h.content_size < 0:
        return _decompress_capped(d, raw)
    try:
        out = d.decompress(raw, max_output_size=MAX_OUTPUT, allow_extra_data=False)
    except z.ZstdError as e:
        raise ZsError("corrupt zstd data: %s" % e) from None
    if len(out) != h.content_size:
        raise ZsError("decompressed %d bytes, frame says %d" % (len(out), h.content_size))
    return out


STREAM_CHUNK = 1024      # input bytes per step: one step can give at most ~45 MB, so the cap is checked often


def _decompress_capped(d, raw):
    """one frame without a content size: read in small steps, refuse more than MAX_OUTPUT bytes, a frame that is
    cut short, and bytes after the frame"""
    z = zstd()
    o = d.decompressobj()
    parts, n, at = [], 0, 0
    try:
        while at < len(raw) and not o.eof:
            part = o.decompress(raw[at:at + STREAM_CHUNK])
            at += STREAM_CHUNK
            n += len(part)
            if n > MAX_OUTPUT:
                raise ZsError("the zstd frame holds more than the %d bytes this tool accepts" % MAX_OUTPUT)
            parts.append(part)
    except z.ZstdError as e:
        raise ZsError("corrupt zstd data: %s" % e) from None
    if not o.eof:
        raise ZsError("the zstd frame is cut short")
    if o.unused_data or at < len(raw):
        raise ZsError("there are bytes after the zstd frame")
    return b"".join(parts)


def compress(data, dict_id, dicts, level=LEVEL):
    """a frame like the game's: content size stored, no checksum, dict id written when a dictionary is used"""
    kw = dict(level=level, write_content_size=True, write_checksum=False, write_dict_id=True)
    if dict_id:
        kw["dict_data"] = dicts[dict_id]
    return zstd().ZstdCompressor(**kw).compress(data)


def compress_like(data, ref, dicts, level=LEVEL):
    """compress so the frame mirrors the vanilla frame `ref` (bytes or FrameHeader): same dictionary, same flags"""
    h = ref if isinstance(ref, FrameHeader) else parse_header(ref)
    kw = dict(level=level, write_content_size=True, write_checksum=h.checksum, write_dict_id=bool(h.dict_id_bytes))
    if h.dict_id:
        kw["dict_data"] = dicts[h.dict_id]
    return zstd().ZstdCompressor(**kw).compress(data)


def same_flags(a, b):
    ha, hb = (x if isinstance(x, FrameHeader) else parse_header(x) for x in (a, b))
    return (ha.dict_id, ha.checksum, ha.content_size >= 0, ha.dict_id_bytes, ha.fhd) == \
           (hb.dict_id, hb.checksum, hb.content_size >= 0, hb.dict_id_bytes, hb.fhd)


def dict_id_for_new(rel):
    """dictionary for a path with no vanilla file (R1-Q5a type rules; the System files atbl.byml, HeapDef.byml and
    Pack/ZsDic.pack use none, checked on the v1.1.1 romfs)"""
    k = rel.replace("\\", "/")
    leaf = k.rsplit("/", 1)[-1].lower()
    top = k.split("/", 1)[0]
    if leaf.endswith(".zs"):
        leaf = leaf[:-3]
    if leaf.endswith((".bntx", ".bars", ".bcul", ".rsizetable", ".atbl.byml", ".heapdef.byml")) or top == "RSDB" \
            or leaf == "zsdic.pack":
        return 0
    if leaf.endswith(".bkprb"):
        return 2
    if leaf.endswith(".bcett.byml"):
        return 3
    if leaf.endswith(".pack"):
        return 4
    return 1


SINGLE_SEGMENT_MAX = 8 << 20


def frame_ok(new, ref):
    """the game's frame rules for a frame replacing `ref`: same dictionary (id and id-field size), same checksum
    choice, content size stored, single-segment exactly when the content is at most 8 MiB. The FHD byte itself
    may differ from ref's when the size crosses a content-size field boundary."""
    hn, hr = (x if isinstance(x, FrameHeader) else parse_header(x) for x in (new, ref))
    return (hn.dict_id == hr.dict_id and hn.dict_id_bytes == hr.dict_id_bytes and hn.checksum == hr.checksum
            and hn.content_size >= 0 and hn.single_segment == (hn.content_size <= SINGLE_SEGMENT_MAX))


ZSDIC_REL = "Pack/ZsDic.pack.zs"


def load_dicts(romfs):
    """{dict_id: ZstdCompressionDict} read from the player's own romfs (Pack/ZsDic.pack.zs)"""
    import os
    p = os.path.join(romfs, *ZSDIC_REL.split("/"))
    if not os.path.isfile(p):
        raise ZsError("%s not found in %s (is this the game's romfs folder?)" % (ZSDIC_REL, romfs))
    with open(p, "rb") as f:
        blobs = dicts_from_pack(f.read())
    if sorted(blobs) != sorted(DICT_FILES):
        raise ZsError("%s holds dictionaries %s, expected %s" % (ZSDIC_REL, sorted(blobs), sorted(DICT_FILES)))
    return {i: dict_from_bytes(b) for i, b in blobs.items()}
