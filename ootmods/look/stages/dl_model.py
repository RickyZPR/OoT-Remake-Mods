# Look stage dl_model: Dark Link's body as adult Link's model. Part of OoT Remake Mods.
"""Model/Player_Adult.Player_Adult.bfres.zs <- the game's Model/Player_Adult_Dark.Player_Adult_Dark.bfres.zs with its
model name and file name renamed in place (port of the Dark Link recipe build/make_spec.py + apply_patches.py; the
patch list is computed from the player's own files, never shipped).

Patches (offsets found in the Dark file, cross-checked against Link's file):
  - the model name string (FMDL +8 and the model ResDic key)  Player_Adult_Dark -> Player_Adult
  - the file name string (header u64 0x20; u32 0x10 points 2 bytes past it)  -> Player_Adult.Player_Adult
    (a shorter name: u16 length + chars + NUL, zero-padded to the old string's length)
  - the model ResDic node 1 reference bit: ref_bit(old) -> ref_bit(new)
Every u64 slot before the relocation table that holds either string offset must be one of the 3 known slots.
"""
import struct

from ..lib import bfres
from ..stage import LookError

NAME = "dl_model"
SRC = "Model/Player_Adult_Dark.Player_Adult_Dark.bfres.zs"
DST = "Model/Player_Adult.Player_Adult.bfres.zs"
OLD_MODEL, NEW_MODEL = "Player_Adult_Dark", "Player_Adult"
INPUTS = (SRC, DST)
NEEDS = ()


def _need(cond, rel, msg):
    if not cond:
        raise LookError("%s: %s: %s" % (NAME, rel, msg))


def _u32(b, o): return struct.unpack_from("<I", b, o)[0]
def _s32(b, o): return struct.unpack_from("<i", b, o)[0]
def _u16(b, o): return struct.unpack_from("<H", b, o)[0]
def _u64(b, o): return struct.unpack_from("<Q", b, o)[0]


def _string(b, off, rel):
    try:
        return bfres.pool_string(b, off)
    except (bfres.BfresError, UnicodeDecodeError, IndexError, struct.error) as e:
        raise LookError("%s: %s: %s" % (NAME, rel, e)) from None


def _dict_nodes(b, off):
    """ResDic: u32 magic, s32 count, then count+1 nodes of (s32 ref bit, u16 left, u16 right, u64 key)"""
    count = _s32(b, off + 4)
    nodes = []
    for i in range(count + 1):
        o = off + 8 + 16 * i
        nodes.append({"at": o, "bit": _s32(b, o), "left": _u16(b, o + 4), "right": _u16(b, o + 6),
                      "key": _u64(b, o + 8)})
    return b[off:off + 4], count, nodes


def _string_patch(b, off, old, new, rel):
    _need(_string(b, off, rel) == old, rel, "expected %r at 0x%X" % (old, off))
    old_bytes = struct.pack("<H", len(old)) + old.encode("ascii") + b"\0"
    new_bytes = struct.pack("<H", len(new)) + new.encode("ascii") + b"\0"
    _need(len(new_bytes) <= len(old_bytes), rel, "rename %r -> %r grows the string" % (old, new))
    return off, old_bytes, new_bytes + b"\0" * (len(old_bytes) - len(new_bytes))


def patches(dark, link):
    """[(offset, old bytes, new bytes)] turning Dark's file into one loaded as Link's model"""
    for rel, b in ((SRC, dark), (DST, link)):
        _need(b[:4] == b"FRES" and _u32(b, 8) == 0x000A0400, rel, "not a BFRES v10.4")
        _need(_u32(b, 0x1C) == len(b), rel, "header file size %d != %d" % (_u32(b, 0x1C), len(b)))
    file_new = "%s.%s" % (NEW_MODEL, NEW_MODEL)
    # Link's own file: the names and dictionary shape the game expects
    link_fmdl = _u64(link, 0x28)
    link_magic, link_count, link_nodes = _dict_nodes(link, _u64(link, 0x30))
    _need(_string(link, _u64(link, 0x20), DST) == file_new, DST, "file name")
    _need(link[_u32(link, 0x10):_u32(link, 0x10) + len(file_new)].decode("ascii", "replace") == file_new, DST,
          "file name (0x10)")
    _need(_string(link, _u64(link, link_fmdl + 8), DST) == NEW_MODEL, DST, "model name")
    _need(link_count == 1 and _string(link, link_nodes[1]["key"], DST) == NEW_MODEL, DST, "model dictionary")
    _need(link_nodes[1]["bit"] == bfres.ref_bit(NEW_MODEL), DST, "model dictionary bit %d" % link_nodes[1]["bit"])
    # Dark's file: the same fields
    name_off = _u64(dark, 0x20)
    fname = _string(dark, name_off, SRC)
    _need(fname == "%s.%s" % (OLD_MODEL, OLD_MODEL), SRC, "file name %r" % fname)
    _need(_u32(dark, 0x10) == name_off + 2, SRC, "header 0x10 does not point at the file name")
    fmdl = _u64(dark, 0x28)
    _need(dark[fmdl:fmdl + 4] == b"FMDL", SRC, "model array does not point at an FMDL")
    model_name_off = _u64(dark, fmdl + 8)
    magic, count, nodes = _dict_nodes(dark, _u64(dark, 0x30))
    _need(magic == link_magic and count == 1, SRC, "model dictionary %r count %d" % (magic, count))
    _need(nodes[1]["key"] == model_name_off, SRC, "dictionary key is not the model name")
    _need(nodes[1]["bit"] == bfres.ref_bit(OLD_MODEL), SRC, "dictionary bit %d" % nodes[1]["bit"])
    _need((nodes[0]["bit"], nodes[0]["left"], nodes[0]["right"]) ==
          (link_nodes[0]["bit"], link_nodes[0]["left"], link_nodes[0]["right"]), SRC, "dictionary root node shape")
    _need((nodes[1]["left"], nodes[1]["right"]) == (link_nodes[1]["left"], link_nodes[1]["right"]), SRC,
          "dictionary node 1 shape")
    rlt = _u32(dark, 0x18)
    known = {0x20, fmdl + 8, nodes[1]["at"] + 8}
    hits = bfres.slots_u64(dark, name_off, rlt) | bfres.slots_u64(dark, model_name_off, rlt)
    _need(hits == known and len(known) == 3, SRC, "string slots %s, expected %s"
          % (sorted(hex(h) for h in hits), sorted(hex(k) for k in known)))
    out = [_string_patch(dark, model_name_off, OLD_MODEL, NEW_MODEL, SRC),
           _string_patch(dark, name_off, fname, file_new, SRC)]
    at = nodes[1]["at"]
    out.append((at, struct.pack("<i", bfres.ref_bit(OLD_MODEL)), struct.pack("<i", bfres.ref_bit(NEW_MODEL))))
    return out


def apply_patches(src, plist):
    buf = bytearray(src)
    spans = []
    for off, old, new in plist:
        _need(len(old) == len(new) and old, SRC, "patch at 0x%X: old and new differ in length" % off)
        _need(bytes(buf[off:off + len(old)]) == old, SRC, "patch at 0x%X: base bytes differ" % off)
        _need(all(not (off < e and s < off + len(old)) for s, e in spans), SRC, "patch at 0x%X overlaps" % off)
        spans.append((off, off + len(old)))
        buf[off:off + len(new)] = new
    return bytes(buf)


def apply(ctx, opts):
    dark = ctx.vanilla(SRC)
    link = ctx.vanilla(DST)
    plist = patches(dark, link)
    data = apply_patches(dark, plist)
    try:
        orig, mod = bfres.load(dark), bfres.load(data)
    except Exception as e:      # noqa: BLE001  (any parse failure of our own output)
        raise LookError("%s: %s: the patched model does not parse (%s)" % (NAME, DST, e)) from None
    new_problems = sorted(set(mod["problems"]) - set(orig["problems"]))
    _need(not new_problems, DST, "patched model problems %s" % new_problems)
    names = [m["name"] for m in mod["models"]]
    _need(names == [NEW_MODEL], DST, "model names %s" % names)
    ctx.put(DST, data, NAME)
    ctx.report[NAME] = {"from": SRC, "patches": [{"offset": o, "old": a.hex(), "new": n.hex()} for o, a, n in plist],
                        "size": len(data)}
    return [DST]
