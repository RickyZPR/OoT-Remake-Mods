# RESTBL size-table entry estimates. Part of OoT Remake Mods.
"""Size-table entry estimator (reused from Test/research/estimate_ref.py; evidence in DESIGN.md).

Sizes are DECOMPRESSED sizes. Never returns less than the vanilla entry.
  exact types   entry = max(vanilla, ceil32(size) + C)          C per type, exact on 91,843 vanilla rows
  bfres         vanilla + max(0, ceil32(new) - ceil32(old)) + margin (+ structure additions)
  proportional  max(ceil(new * vanilla / old), vanilla + new - old) + 4 KiB (unchanged size keeps vanilla)
  other         vanilla + max(0, new - old) + 4 KiB
  new path      exact types ceil32 + C, else the envelope a*ceil32(size) + b that covers every vanilla entry
  bwav / webm   no entry (streamed)
"""
import math

CONST = {
    "bntx": 264, "pack": 312, "bphsh": 368, "bphnm": 304, "baev": 272, "bfevfl": 272, "bklight": 304,
    "bfsha": 256, "blarc": 4144, "bphhf": 296, "bpheb": 416, "genvb": 312,
    "extm": 264, "hght": 264, "mate": 264, "bpvsts": 264, "bphcl": 264, "flnt": 264, "bkprmb": 264, "tscb": 264,
    "bfotf": 264, "bfttf": 264, "bfarc": 264, "txt": 264, "belnk": 264, "wbr": 264, "dat": 264, "bslnk": 264,
    "baatarc": 264, "bagst": 264,
}
UI_BNTX = 8264
SHADER_BFRES = 272
PROPORTIONAL = {"bcul", "bkprb", "bkres", "bkprcb", "bbox", "asb", "bgyml", "byml", "ainb", "bars", "sarc", "bphsc"}
NO_ENTRY = {"bwav", "webm"}
NEW_PATH = {"model": (4, 128 << 10), "anim": (2, 8 << 10), "skeleton": (2, 8 << 10), "bfres": (2, 8 << 10),
            "unknown": (4, 128 << 10), "bgyml": (8, 160 << 10), "byml": (2, 4 << 10), "ainb": (2, 4 << 10),
            "asb": (2, 4 << 10), "bars": (2, 4 << 10), "bbox": (2, 4 << 10), "bcul": (8, 4 << 10),
            "bkprb": (4, 4 << 10), "bkprcb": (4, 4 << 10), "bkres": (4, 8 << 10), "bphsc": (1.5, 4 << 10),
            "sarc": (1, 8 << 10)}
MARGIN = {"model": 64 << 10, "anim": 16 << 10, "skeleton": 1 << 10, "bfres": 64 << 10, "prop": 4 << 10}
# structure added to a bfres (research R1-Q3b recommendation)
PER_MATERIAL = 16 << 10
PER_SHAPE = 8 << 10           # per shape and per vertex buffer
PER_BONE = 64
PER_ANIM = 2 << 10            # per added skeletal animation (FSKA) ~ 35 B * ... rounded up generously
PER_BONE_ANIM = 64


def ceil32(n):
    return (n + 31) & ~31


def _strip(key):
    k = key.replace("\\", "/").lstrip("/")
    if k.endswith(".zs") or k.endswith(".mc"):
        k = k[:-3]
    return k


def ext_of(key):
    leaf = _strip(key).rsplit("/", 1)[-1]
    return leaf.rsplit(".", 1)[-1] if "." in leaf else ""


def kind(key):
    k = _strip(key)
    top, leaf, e = k.split("/", 1)[0], k.rsplit("/", 1)[-1], ext_of(k)
    if e in NO_ENTRY:
        return "none"
    if e == "bntx":
        return "const-ui" if top == "UI" else "const"
    if e == "bfres":
        if top == "Shader":
            return "const-shader"
        if top == "Model":
            if leaf.endswith(".Skeleton.bfres"):
                return "skeleton"
            if leaf.endswith(".anim.bfres"):
                return "anim"
            return "model"
        return "bfres"
    if e in CONST:
        return "const"
    if e in PROPORTIONAL:
        return "prop"
    return "unknown"


def const_entry(key, size):
    k = kind(key)
    c = UI_BNTX if k == "const-ui" else SHADER_BFRES if k == "const-shader" else CONST[ext_of(key)]
    return ceil32(size) + c


def structure_extra(orig_counts, new_counts):
    """bytes to add for structure a bfres gained: counts are dicts from formats.bfres_counts()"""
    if not orig_counts or not new_counts:
        return 0

    def up(k):
        return max(0, new_counts.get(k, 0) - orig_counts.get(k, 0))
    return (up("materials") * PER_MATERIAL + (up("shapes") + up("vertex_buffers")) * PER_SHAPE
            + up("bones") * PER_BONE + up("skel_anims") * PER_ANIM + up("bone_anims") * PER_BONE_ANIM)


def estimate(key, new_size, orig_size=None, orig_entry=None, extra=0):
    """entry for `key` whose decompressed size becomes new_size; None for streamed types"""
    k = kind(key)
    if k == "none":
        return None
    if k.startswith("const"):
        return max(const_entry(key, new_size), orig_entry or 0)
    if orig_entry is None or orig_size is None:
        # no vanilla file to compare with (a new path; also a new path whose crc entry belongs to another file,
        # orig_entry then being that entry): the envelope, never below an entry that already exists
        a, b = NEW_PATH.get(ext_of(key) if k == "prop" else k, NEW_PATH["unknown"])
        return max(math.ceil(a * ceil32(new_size)) + b + extra, orig_entry or 0)
    if k in ("model", "anim", "skeleton", "bfres"):
        return orig_entry + max(0, ceil32(new_size) - ceil32(orig_size)) + MARGIN[k] + extra
    if new_size <= orig_size:
        return orig_entry
    if k == "prop" and orig_size:
        return max(math.ceil(new_size * orig_entry / orig_size), orig_entry + new_size - orig_size) + MARGIN["prop"]
    return orig_entry + (new_size - orig_size) + MARGIN["prop"]


def rule_text(key):
    k = kind(key)
    if k == "none":
        return "streamed type: no entry"
    if k.startswith("const"):
        c = UI_BNTX if k == "const-ui" else SHADER_BFRES if k == "const-shader" else CONST[ext_of(key)]
        return "exact: ceil32(size) + %d" % c
    if k in MARGIN:
        return "bfres %s: vanilla + growth + %d KiB margin" % (k, MARGIN[k] >> 10)
    if k == "prop":
        return "proportional to the vanilla ratio + 4 KiB"
    return "vanilla + growth + 4 KiB"
