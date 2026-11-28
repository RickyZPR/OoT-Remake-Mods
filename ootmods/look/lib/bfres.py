# BFRES reader, name lint and float/name patch helpers. Part of OoT Remake Mods.
"""BFRES v10 name reader and lint (copied from Test/research/bfres_names.py, verified on the 7,891 romfs Model files).
Reference reader for the names inside a BFRES v10 (Switch / Switch 2, e.g. OoT remake 0400486024DEC000) file:
model -> skeleton bone names in order (with parent index), shape (FSHP) names with their material/bone index,
material (FMAT) names with their texture references, and skeletal animations (FSKA) with their bone-anim names.

Layout source: KillzXGaming/LegacySwitchLibraries @ ce9b254 (the source of Switch Toolbox's
Syroot.NintenTools.NSW.Bfres.dll at Switch-Toolbox ffb3e5d), Syroot.NintenTools.Bfres/:
  ResFile.cs (header, 0xEE external flags, HoldsExternalStrings table), Core/ResFileLoader.cs (LoadString, external IDs),
  Model/Model.cs, Model/Skeleton/Skeleton.cs, Model/Skeleton/Bone.cs, Model/Shape/Shape.cs,
  Model/Material/MaterialParserV10.cs, Common/ResDict.cs, SkeletalAnim/SkeletalAnim.cs, SkeletalAnim/BoneAnim.cs.
External strings: Switch-Toolbox File_Format_Library/FileFormats/MeshCodec/MeshCodec.cs (GetExternalFlags, 0xEE/0xEF).

Strings: every name field is a u64. In a file with header byte 0xEE bit 1 (HasExternalString) a value that cannot be a
position inside the file is a 64-bit ID into romfs Shader/ExternalBinaryString.bfres (a file with 0xEE bit 2,
HoldsExternalStrings: a dict of names at header 0xC0 and an i64 ID per name at header 0xB8). Any other value is an
offset to a u16 length + zero-terminated string in the file's own string pool.
"""
import struct


EXT_UNINIT, EXT_HAS_STRINGS, EXT_HOLDS_STRINGS, EXT_GPU = 1, 2, 4, 8


class BfresError(Exception):
    pass


def _u16(b, o): return struct.unpack_from("<H", b, o)[0]
def _i16(b, o): return struct.unpack_from("<h", b, o)[0]
def _u32(b, o): return struct.unpack_from("<I", b, o)[0]
def _i32(b, o): return struct.unpack_from("<i", b, o)[0]
def _u64(b, o): return struct.unpack_from("<Q", b, o)[0]
def _i64(b, o): return struct.unpack_from("<q", b, o)[0]


def header(b):
    """the FRES header fields a packer checks (offsets per ResFile.cs IResData.Load/Save, verified on OoT files)"""
    if len(b) < 0xF0 or b[:4] != b"FRES":
        raise BfresError("not a FRES file (magic %r)" % b[:4])
    ver = _u32(b, 0x08)
    return {
        "magic": b[:8].decode("latin-1"),             # 0x00 'FRES' + 4 spaces
        "version": ver,                               # 0x08 u32: 0x000A0400 = v10.4 (major2.minor)
        "version_str": "%d.%d.%d.%d" % (ver >> 24, ver >> 16 & 255, ver >> 8 & 255, ver & 255),
        "bom": b[0x0C:0x0E].hex(),                    # 0x0C 'fffe' = little endian
        "alignment_log2": b[0x0E],                    # 0x0E (12 = 4096 for models with GPU buffers, 3 for anims)
        "target_address_size": b[0x0F],               # 0x0F
        "file_name_offset": _u32(b, 0x10),            # 0x10 u32 -> chars of the file name (length u16 just before)
        "flag": _u16(b, 0x14),                        # 0x14
        "block_offset": _u16(b, 0x16),                # 0x16
        "reloc_table_offset": _u32(b, 0x18),          # 0x18 u32 relocation table ('_RLT')
        "file_size": _u32(b, 0x1C),                   # 0x1C u32: must equal the decompressed length
        "name_ref": _u64(b, 0x20),                    # 0x20 u64 name (string ref)
        "model_array": _u64(b, 0x28), "model_dict": _u64(b, 0x30),
        "skel_anim_array": _u64(b, 0x58), "skel_anim_dict": _u64(b, 0x60),
        "memory_pool": _u64(b, 0xA8), "buffer_info": _u64(b, 0xB0),
        "external_file_array": _u64(b, 0xB8), "external_file_dict": _u64(b, 0xC0),
        "string_pool": _u64(b, 0xD0),                 # 0xD0 u64 -> first string (the '_STR' block starts 0x14 before)
        "string_pool_size": _u32(b, 0xD8),
        "num_model": _u16(b, 0xDC), "num_skel_anim": _u16(b, 0xE2), "num_mat_anim": _u16(b, 0xE4),
        "num_bone_vis_anim": _u16(b, 0xE6), "num_shape_anim": _u16(b, 0xE8), "num_scene_anim": _u16(b, 0xEA),
        "num_external_file": _u16(b, 0xEC),
        "external_flags": b[0xEE],                    # 0xEE: 2 = HasExternalString, 4 = HoldsExternalStrings, 8 = ExternalGPU
        "save_mark": b[0xEF],                         # 0xEF: Toolbox/BfresLibrary writes 1 on every save; vanilla 0
    }


class Names:
    """string resolver for one file"""

    def __init__(self, b, ext=None):
        self.b, self.n = b, len(b)
        self.uses_ext = bool(b[0xEE] & EXT_HAS_STRINGS) and (_u32(b, 0x08) >> 16 & 255) >= 10
        self.ext = ext or {}
        self.unresolved = set()
        self.ext_used = 0
        self.int_used = 0

    def at(self, off):
        """an inline pool string: u16 length, chars, NUL"""
        if off + 2 > self.n:
            raise BfresError("string offset 0x%x outside the file" % off)
        ln = _u16(self.b, off)
        end = off + 2 + ln
        if end >= self.n or self.b[end] != 0:
            raise BfresError("string at 0x%x: length %d not followed by NUL" % (off, ln))
        return self.b[off + 2:end].decode("utf-8")

    def ref(self, value):
        """resolve a u64 name field (ResFileLoader.LoadString + IsUnresolvedExternalStringID)"""
        if value == 0:
            return None
        signed = value - (1 << 64) if value >= 1 << 63 else value
        if self.uses_ext and (signed < 0 or value >= self.n):
            self.ext_used += 1
            if value in self.ext:
                return self.ext[value]
            self.unresolved.add(value)
            return "ExtStr_%016X" % value
        self.int_used += 1
        return self.at(value)

    def field(self, off):
        return self.ref(_u64(self.b, off))


def dict_keys(b, nm, off):
    """ResDict (Common/ResDict.cs): u32 0, i32 count (excl. root), then 16-byte nodes {u32 ref bit, u16 left,
    u16 right, u64 key}; returns the keys of nodes 1..count in stored order"""
    if not off:
        return []
    cnt = _i32(b, off + 4)
    if cnt < 0 or off + 8 + 16 * (cnt + 1) > len(b):
        raise BfresError("bad dict at 0x%x" % off)
    return [nm.field(off + 8 + 16 * i + 8) for i in range(1, cnt + 1)]


def external_table(path_or_bytes):
    """{id: name} from ExternalBinaryString.bfres (ResFile.cs: HoldsExternalStrings branch)"""
    b = bytes(path_or_bytes)
    h = header(b)
    if not h["external_flags"] & EXT_HOLDS_STRINGS:
        raise BfresError("not an external string table (0xEE = %d)" % h["external_flags"])
    nm = Names(b)
    nm.uses_ext = False
    keys = dict_keys(b, nm, h["external_file_dict"])
    arr = h["external_file_array"]
    out = {}
    for i, k in enumerate(keys):
        out[_u64(b, arr + 8 * i)] = k
    return out


def _skeleton(b, nm, off):
    if b[off:off + 4] != b"FSKL":
        raise BfresError("no FSKL at 0x%x" % off)
    bone_dict, bone_arr = _u64(b, off + 0x08), _u64(b, off + 0x10)
    nbone = _u16(b, off + 0x38)
    bones = []
    for i in range(nbone):
        p = bone_arr + 0x58 * i                                     # Bone v10: 0x58 bytes
        bones.append({"name": nm.field(p), "index": _u16(b, p + 0x20), "parent": _i16(b, p + 0x22),
                      "smooth_matrix": _i16(b, p + 0x24), "rigid_matrix": _i16(b, p + 0x26)})
    return {"bones": bones, "dict_keys": dict_keys(b, nm, bone_dict),
            "num_smooth": _u16(b, off + 0x3A), "num_rigid": _u16(b, off + 0x3C)}


def _model(b, nm, off):
    if b[off:off + 4] != b"FMDL":
        raise BfresError("no FMDL at 0x%x" % off)
    m = {"name": nm.field(off + 0x08), "path": nm.field(off + 0x10)}
    m["skeleton"] = _skeleton(b, nm, _u64(b, off + 0x18))
    shp_arr, shp_dict = _u64(b, off + 0x28), _u64(b, off + 0x30)
    mat_arr, mat_dict = _u64(b, off + 0x38), _u64(b, off + 0x40)
    nvb, nshp, nmat = _u16(b, off + 0x68), _u16(b, off + 0x6A), _u16(b, off + 0x6C)
    m["num_vertex_buffers"] = nvb
    shapes = []
    for i in range(nshp):
        p = shp_arr + 0x60 * i                                      # Shape v10: 0x60 bytes
        if b[p:p + 4] != b"FSHP":
            raise BfresError("no FSHP at 0x%x" % p)
        shapes.append({"name": nm.field(p + 0x08), "index": _u16(b, p + 0x50), "material": _u16(b, p + 0x52),
                       "bone": _u16(b, p + 0x54), "vertex_buffer": _u16(b, p + 0x56),
                       "skin_count": b[p + 0x5A], "meshes": b[p + 0x5B]})
    mats = []
    for i in range(nmat):
        p = mat_arr + 0xB0 * i                                      # Material v10: 0xB0 bytes
        if b[p:p + 4] != b"FMAT":
            raise BfresError("no FMAT at 0x%x" % p)
        ntex, tex_names = b[p + 0xA3], _u64(b, p + 0x20)
        mats.append({"name": nm.field(p + 0x08), "index": _u16(b, p + 0xA0), "num_sampler": b[p + 0xA2],
                     "textures": [nm.field(tex_names + 8 * k) for k in range(ntex)] if tex_names else []})
    m["shapes"], m["materials"] = shapes, mats
    m["shape_dict_keys"], m["material_dict_keys"] = dict_keys(b, nm, shp_dict), dict_keys(b, nm, mat_dict)
    return m


def _skel_anim(b, nm, off):
    if b[off:off + 4] != b"FSKA":
        raise BfresError("no FSKA at 0x%x" % off)
    nba, arr = _u16(b, off + 0x4C), _u64(b, off + 0x28)
    return {"name": nm.field(off + 0x08), "frames": _i32(b, off + 0x40),
            "bone_anims": [nm.field(arr + 0x38 * i) for i in range(nba)]}  # BoneAnim v10: 0x38 bytes


def rlt_problems(b, off):
    """checks of the '_RLT' relocation table at `off` (layout checked on 43 vanilla Player_* model and texture files:
    '_RLT', u32 own offset, u32 section count, u32 0, count x 0x18-byte sections {u64 ptr, u32 pos, u32 size,
    u32 first entry, u32 entry count}, then 8-byte entries; in vanilla files it ends exactly at the end of the file)"""
    n = len(b)
    if off + 16 > n:
        return ["the relocation table offset 0x%x is outside the file (%d bytes): the file is cut short" % (off, n)]
    if b[off:off + 4] != b"_RLT":
        return ["no relocation table ('_RLT') at 0x%x: the file is damaged or cut short" % off]
    if _u32(b, off + 4) != off:
        return ["the relocation table at 0x%x says it sits at 0x%x" % (off, _u32(b, off + 4))]
    count = _u32(b, off + 8)
    sec_end = off + 16 + 0x18 * count
    if count > 64 or sec_end > n:
        return ["the relocation table lists %d sections, more than fit in the file" % count]
    entries = 0
    for i in range(count):
        s = off + 16 + 0x18 * i
        pos, size, first, num = _u32(b, s + 8), _u32(b, s + 12), _u32(b, s + 16), _u32(b, s + 20)
        if pos + size > n:
            return ["relocation section %d (0x%x + 0x%x) runs past the end of the file" % (i, pos, size)]
        entries = max(entries, first + num)
    if sec_end + 8 * entries > n:
        return ["the relocation table's %d entries run past the end of the file: the file is cut short" % entries]
    return []


def nn_header_problems(b, h):
    """byte order mark and relocation table of a FRES or BNTX header dict"""
    out = []
    if h["bom"] != "fffe":
        out.append("byte order mark %s, the game's files are little-endian (fffe)" % h["bom"])
    return out + rlt_problems(b, h["reloc_table_offset"])


def names_moved_inline(orig_header, mod_header):
    """True when the game's file reads its names from the shared string list (0xEE bit 1) and the mod does not"""
    return bool(orig_header["external_flags"] & EXT_HAS_STRINGS) and not mod_header["external_flags"] & EXT_HAS_STRINGS


def external_ids_left(b, ids):
    """offsets of the 8-byte-aligned values in b that are IDs of the game's shared string list (ids: a set). A file
    whose 0xEE bit 1 is clear reads every name field as an offset, so such a value would be read as garbage."""
    if not ids:
        return []
    n = len(b) - len(b) % 8
    vals = memoryview(bytes(b[:n])).cast("Q")         # little-endian on Windows (x86/ARM64)
    return [8 * i for i, v in enumerate(vals) if v in ids]


def load(path_or_bytes, ext=None):
    """-> dict with header, models, skeletal_anims, problems (list of strings), string usage"""
    b = bytes(path_or_bytes)
    h = header(b)
    problems = []
    if h["version"] >> 16 & 255 != 10:
        problems.append("version %s is not v10" % h["version_str"])
    if h["file_size"] != len(b):
        problems.append("header file size %d != data length %d" % (h["file_size"], len(b)))
    problems += nn_header_problems(b, h)
    nm = Names(b, ext)
    out = {"header": h, "name": nm.field(0x20), "models": [], "skeletal_anims": []}
    stride_m = 0x78                                                  # FMDL v10 record size (array stride)
    for i in range(h["num_model"]):
        out["models"].append(_model(b, nm, h["model_array"] + stride_m * i))
    for i in range(h["num_skel_anim"]):
        out["skeletal_anims"].append(_skel_anim(b, nm, h["skel_anim_array"] + 0x50 * i))  # FSKA v10: 0x50 bytes
    out["model_dict_keys"] = dict_keys(b, nm, h["model_dict"])
    out["skel_anim_dict_keys"] = dict_keys(b, nm, h["skel_anim_dict"])
    # self-consistency: every dict must list the same names in the same order as its array
    if out["model_dict_keys"] != [m["name"] for m in out["models"]]:
        problems.append("model dict keys differ from model names")
    if out["skel_anim_dict_keys"] != [a["name"] for a in out["skeletal_anims"]]:
        problems.append("skeletal anim dict keys differ from anim names")
    for m in out["models"]:
        sk = m["skeleton"]
        if sk["dict_keys"] != [x["name"] for x in sk["bones"]]:
            problems.append("%s: bone dict differs from bone array" % m["name"])
        for i, bo in enumerate(sk["bones"]):
            if bo["index"] != i or not -1 <= bo["parent"] < i:
                problems.append("%s: bone %d %s index %d parent %d" % (m["name"], i, bo["name"], bo["index"], bo["parent"]))
        if m["shape_dict_keys"] != [s["name"] for s in m["shapes"]]:
            problems.append("%s: shape dict differs from shape array" % m["name"])
        if m["material_dict_keys"] != [x["name"] for x in m["materials"]]:
            problems.append("%s: material dict differs from material array" % m["name"])
        for i, s in enumerate(m["shapes"]):
            if s["index"] != i or s["material"] >= len(m["materials"]) or s["bone"] >= len(sk["bones"]) \
                    or s["vertex_buffer"] >= m["num_vertex_buffers"]:
                problems.append("%s: shape %d %s has bad indices %r" % (m["name"], i, s["name"], s))
        for i, x in enumerate(m["materials"]):
            if x["index"] != i:
                problems.append("%s: material %d index %d" % (m["name"], i, x["index"]))
    if nm.unresolved:   # names checked here are inline in every vanilla file; only shader names use the table
        problems.append("%d names are external string IDs %s" % (
            len(nm.unresolved), "not in the table" if ext else "(no ExternalBinaryString table given: pass --ext)"))
    placeholders = sorted({n for n in _all_names(out) if n.startswith("ExtStr_")})
    if placeholders:    # what Toolbox writes when it opened the file without the string table (ResFileLoader.cs:499-520)
        problems.append("placeholder names %s (saved without the external string table)" % placeholders[:5])
    out["strings"] = {"external_refs": nm.ext_used, "inline_refs": nm.int_used, "unresolved": len(nm.unresolved)}
    out["problems"] = problems
    return out


def _all_names(r):
    for m in r["models"]:
        yield m["name"]
        yield from (x["name"] for x in m["skeleton"]["bones"])
        yield from (s["name"] for s in m["shapes"])
        for x in m["materials"]:
            yield x["name"]
            yield from x["textures"]
    for a in r["skeletal_anims"]:
        yield a["name"]
        yield from a["bone_anims"]


def lint(orig, mod):
    """name lint of a modified model against the original: (errors, warnings), lists of strings"""
    err = ["original: " + p for p in orig["problems"]] + ["modified: " + p for p in mod["problems"]]
    warn = []
    oh, mh = orig["header"], mod["header"]
    # 0xEF 0 -> 1 is Switch Toolbox's save mark (check.py adds a note for it); 0xEE bit 1 set -> clear means the
    # names were moved into the file, which check.py verifies (no shared-string IDs may be left). Each byte is
    # reported on its own, and only for what is not checked elsewhere.
    if oh["save_mark"] != mh["save_mark"] and (oh["save_mark"], mh["save_mark"]) != (0, 1):
        warn.append("header byte 0xEF %d -> %d (not a change Switch Toolbox makes)" % (oh["save_mark"], mh["save_mark"]))
    oe, me = oh["external_flags"], mh["external_flags"]
    if oe != me and not (oe & EXT_HAS_STRINGS and oe & ~EXT_HAS_STRINGS == me):
        warn.append("header byte 0xEE (string flags) %d -> %d" % (oe, me))
    om = {m["name"]: m for m in orig["models"]}
    mm = {m["name"]: m for m in mod["models"]}
    if list(om) != list(mm):
        err.append("model names %s -> %s" % (list(om), list(mm)))
    for name, a in om.items():
        z = mm.get(name)
        if not z:
            continue
        ab = [x["name"] for x in a["skeleton"]["bones"]]
        zb = [x["name"] for x in z["skeleton"]["bones"]]
        if ab != zb:
            miss = [x for x in ab if x not in zb]
            extra = [x for x in zb if x not in ab]
            if miss or extra:
                err.append("%s: bones missing %s, added %s" % (name, miss[:10], extra[:10]))
            else:
                err.append("%s: bone order changed (first at %d)" % (name, next(i for i, (p, q) in enumerate(zip(ab, zb)) if p != q)))
        elif [x["parent"] for x in a["skeleton"]["bones"]] != [x["parent"] for x in z["skeleton"]["bones"]]:
            err.append("%s: bone parents changed" % name)
        an = [m["name"] for m in a["materials"]]
        zn = [m["name"] for m in z["materials"]]
        if an != zn:
            (err if set(an) - set(zn) else warn).append("%s: materials %s -> %s" % (name, sorted(set(an) - set(zn)), sorted(set(zn) - set(an))))
        ash = [s["name"] for s in a["shapes"]]
        zsh = [s["name"] for s in z["shapes"]]
        if ash != zsh:
            warn.append("%s: shapes removed %s, added %s" % (name, sorted(set(ash) - set(zsh))[:10], sorted(set(zsh) - set(ash))[:10]))
        at = {t for m in a["materials"] for t in m["textures"]}
        zt = {t for m in z["materials"] for t in m["textures"]}
        if zt - at:
            warn.append("%s: new texture references %s (each needs a Tex/<name>.bntx.zs)" % (name, sorted(zt - at)))
    return err, warn


# ------------------------------------------------------------------ patch helpers (OoT Remake Mods)
EXTERNAL_STRINGS_REL = "Shader/ExternalBinaryString.bfres.zs"
PARAM_TYPES = ["Bool", "Bool2", "Bool3", "Bool4", "Int", "Int2", "Int3", "Int4", "UInt", "UInt2", "UInt3", "UInt4",
               "Float", "Float2", "Float3", "Float4", "Reserved2", "Float2x2", "Float2x3", "Float2x4", "Reserved3",
               "Float3x2", "Float3x3", "Float3x4", "Reserved4", "Float4x2", "Float4x3", "Float4x4", "Srt2D", "Srt3D",
               "TexSrt", "TexSrtEx"]
PARAM_SIZE = {"Bool": 4, "Bool2": 8, "Bool3": 12, "Bool4": 16, "Int": 4, "Int2": 8, "Int3": 12, "Int4": 16,
              "UInt": 4, "UInt2": 8, "UInt3": 12, "UInt4": 16, "Float": 4, "Float2": 8, "Float3": 12, "Float4": 16,
              "Float2x2": 16, "Float2x3": 24, "Float2x4": 32, "Float3x2": 24, "Float3x3": 36, "Float3x4": 48,
              "Float4x2": 32, "Float4x3": 48, "Float4x4": 64, "Srt2D": 20, "Srt3D": 36, "TexSrt": 24, "TexSrtEx": 32}


def pool_string(b, off):
    """string whose u16 length prefix sits at off (NUL-terminated)"""
    n = _u16(b, off)
    if not (off + 2 + n < len(b) and b[off + 2 + n] == 0):
        raise BfresError("string at 0x%X is not NUL-terminated" % off)
    return b[off + 2:off + 2 + n].decode("ascii")


def ref_bit(name):
    """bit a one-entry ResDict tests: lowest set bit of the key, counted from the LSB of its last byte"""
    raw = name.encode("ascii")
    for i in range(len(raw) * 8):
        if (raw[len(raw) - 1 - i // 8] >> (i % 8)) & 1:
            return i
    raise BfresError("empty key")


def slots_u64(b, value, end):
    """offsets of the 8-aligned u64 fields before `end` that hold `value`"""
    n = end // 8
    vals = memoryview(bytes(b[:8 * n])).cast("Q")
    return {8 * i for i, v in enumerate(vals) if v == value}


def str_patch(b, off, old, new):
    """a same-length rename of the pool string at off"""
    if len(old) != len(new):
        raise BfresError("rename %r -> %r changes the length" % (old, new))
    if pool_string(b, off) != old:
        raise BfresError("expected %r at 0x%X, found %r" % (old, off, pool_string(b, off)))
    return {"offset": off, "old": old, "new": new}


def apply(b, patches):
    """apply str_patch results and {"offset", "new_bytes"} patches"""
    out = bytearray(b)
    for p in patches:
        if "new_bytes" in p:
            out[p["offset"]:p["offset"] + len(p["new_bytes"])] = p["new_bytes"]
        else:
            o = p["offset"] + 2
            if bytes(out[o:o + len(p["old"])]) != p["old"].encode():
                raise BfresError("patch base moved at 0x%X" % o)
            out[o:o + len(p["new"])] = p["new"].encode()
    return bytes(out)


def material_params(b, ext=None):
    """[{material, param, type, offset (absolute, of the value), size}] of every shader param of every material of
    every model (FMAT v10: shader assign = *(*(mat+0x10)); param list at sa+0x20, 0x18-byte entries with the name at
    +8, data offset u16 at +0x10, type u16 at +0x12; values at *(mat+0x58); count u16 at sa+0x4A; block size sa+0x4C).
    Param names may be IDs into Shader/ExternalBinaryString.bfres: pass its external_table() as ext."""
    h = header(b)
    nm = Names(b, ext)
    out = []
    for mi in range(h["num_model"]):
        mo = h["model_array"] + 0x78 * mi
        if b[mo:mo + 4] != b"FMDL":
            raise BfresError("no FMDL at 0x%x" % mo)
        mat_arr, nmat = _u64(b, mo + 0x38), _u16(b, mo + 0x6C)
        for i in range(nmat):
            p = mat_arr + 0xB0 * i
            if b[p:p + 4] != b"FMAT":
                raise BfresError("no FMAT at 0x%x" % p)
            mname = nm.field(p + 0x08)
            sa = _u64(b, _u64(b, p + 0x10))
            pl, src = _u64(b, sa + 0x20), _u64(b, p + 0x58)
            npar, psize = _u16(b, sa + 0x4A), _u16(b, sa + 0x4C)
            for k in range(npar):
                e = pl + 0x18 * k
                doff, typ = _u16(b, e + 0x10), _u16(b, e + 0x12)
                tname = PARAM_TYPES[typ] if typ < len(PARAM_TYPES) else str(typ)
                size = PARAM_SIZE.get(tname, 4)
                if doff + size > psize:
                    raise BfresError("%s: param %d outside the param block" % (mname, k))
                out.append({"material": mname, "param": nm.field(e + 8), "type": tname, "offset": src + doff,
                            "size": size})
    return out


def find_params(b, param, ext=None, materials=None):
    """{material: entry} for every material that has the shader param `param` (optionally only `materials`)"""
    got = {}
    for e in material_params(b, ext):
        if e["param"] == param and (materials is None or e["material"] in materials):
            if e["material"] in got:
                raise BfresError("material %s lists param %s twice" % (e["material"], param))
            got[e["material"]] = e
    return got
