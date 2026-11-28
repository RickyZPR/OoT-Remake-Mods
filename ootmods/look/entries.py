# Look generator: size-table entries for the shipped files (ootmod's rules). Part of OoT Remake Mods.
"""One size-table entry per shipped file and per pack-inner extra entry (design section 1.4).

The rules are ootmod's (Tools/ootmodlib check.analyze / pack._apply_sizes), so a build gives the same table as
ootmod packing the same files:
  - entry = estimate.estimate(key, new_size, vanilla_size (when the key has its own vanilla entry), vanilla_entry,
    extra), against the VANILLA table (the host's base table only matters when the table is merged, hosttable.py)
  - extra = estimate.structure_extra(bfres_counts(vanilla), bfres_counts(ours)) for a FRES file; 0 for a new bfres
  - streamed types (bwav) and the size table itself get no entry
  - a new key whose crc32 is already in the table: the crc owner scan (port of pack._crc_finder, plus the inner
    names of the packs we ship) finds the key that owns it; both then become named entries (colliding key first)
"""
from dataclasses import dataclass

from .lib import bfres, estimate, sarc
from .lib.restbl import Restbl
from .stage import LookError

TABLE_REL = "System/Resource/ResourceSizeTable.Product.111.Nin_Ounce_NVN2.rsizetable.zs"


@dataclass
class Entry:
    rel: str                # romfs rel (files) or pack-inner key (extras)
    key: str                # size-table key
    entry: int              # None: no entry (streamed)
    orig_entry: int         # the vanilla table's own entry for this key (None: none / new)
    orig_size: int          # vanilla decompressed size (None: new path)
    source: str             # file | extra | collide
    rule: str
    colliding_key: str = None
    note: str = ""


def bfres_counts(parsed):
    """structure counts of a parsed bfres (lib/bfres.load), as ootmodlib check.bfres_counts"""
    c = {"materials": 0, "shapes": 0, "vertex_buffers": 0, "bones": 0, "skel_anims": 0, "bone_anims": 0}
    for m in parsed["models"]:
        c["materials"] += len(m["materials"])
        c["shapes"] += len(m["shapes"])
        c["vertex_buffers"] += m["num_vertex_buffers"]
        c["bones"] += len(m["skeleton"]["bones"])
    for a in parsed["skeletal_anims"]:
        c["skel_anims"] += 1
        c["bone_anims"] += len(a["bone_anims"])
    return c


def fres_extra(data, orig_data):
    """structure extra for a FRES file (0 for a new one, as ootmod: no vanilla counts)"""
    if orig_data is None:
        return 0
    try:
        return estimate.structure_extra(bfres_counts(bfres.load(orig_data)), bfres_counts(bfres.load(data)))
    except (bfres.BfresError, ValueError, IndexError, KeyError, UnicodeDecodeError) as e:
        raise LookError("entries: cannot read the model structure for its size-table entry: %s" % e) from None


def entry_for(rel, data, orig_data, table, colliding_key=None):
    """the Entry for one shipped file. orig_data: the vanilla decompressed bytes or None (new path)"""
    key = Restbl.key(rel)
    crc = Restbl.crc32(key)
    orig_entry = None
    note = ""
    if orig_data is not None or key in table.named:
        orig_entry = table.get(key)
    elif crc in table.crc and estimate.kind(key) != "none":
        if colliding_key:
            note = "crc32 shared with %s: both become named entries" % colliding_key
        else:
            note = "crc32 already used by another key's entry (%d): that entry is raised" % table.crc[crc]
    extra = fres_extra(data, orig_data) if data[:4] == b"FRES" else 0
    orig_size = len(orig_data) if orig_data is not None else None
    e = estimate.estimate(key, len(data), orig_size if orig_entry is not None else None, orig_entry, extra)
    if e is not None and e < len(data):
        raise LookError("entries: %s: entry %d below the size %d" % (rel, e, len(data)))
    return Entry(rel, key, e, orig_entry, orig_size, "collide" if colliding_key else "file",
                 estimate.rule_text(key), colliding_key, note)


class CrcOwners:
    """crc32 -> keys of the romfs (lazy: one walk of the whole romfs, only when a new key's crc is taken) and of the
    inner files of the packs we ship. owner(key) gives the other key that has an entry, or None (port of
    ootmodlib pack._crc_finder)."""

    def __init__(self, names_fn, pack_bytes=()):
        self._names_fn = names_fn
        self._packs = list(pack_bytes)
        self._map = None

    def _build(self):
        m = {}
        for rel in self._names_fn():
            k = Restbl.key(rel)
            m.setdefault(Restbl.crc32(k), set()).add(k)
        for data in self._packs:
            try:
                names = sarc.read(data)
            except Exception:       # noqa: BLE001 - a pack that cannot be read lists nothing
                continue
            for n in names:
                k = Restbl.key(n)
                m.setdefault(Restbl.crc32(k), set()).add(k)
        self._map = m

    def owner(self, key):
        if self._map is None:
            self._build()
        others = sorted(k for k in self._map.get(Restbl.crc32(key), ()) if k != key and estimate.kind(k) != "none")
        return others[0] if others else None


def compute(files, vanilla_of, table, names_fn, extra_entries=None):
    """files {rel: decompressed bytes}; vanilla_of(rel) -> vanilla decompressed bytes or None (new path);
    table: the VANILLA Restbl; names_fn() -> every romfs rel; extra_entries {key: (entry, rule, stage)}.
    -> [Entry] (files sorted by rel, then extras sorted by key)"""
    packs = [d for r, d in sorted(files.items()) if r.endswith(".pack.zs") and d[:4] == b"SARC"]
    owners = CrcOwners(names_fn, packs)
    out = []
    for rel in sorted(files):
        if Restbl.key(rel) == Restbl.key(TABLE_REL):
            raise LookError("entries: %s: the size table is never a shipped file" % rel)
        data = files[rel]
        orig = vanilla_of(rel)
        key = Restbl.key(rel)
        coll = None
        if orig is None and key not in table.named and Restbl.crc32(key) in table.crc \
                and estimate.kind(key) != "none":
            coll = owners.owner(key)
        out.append(entry_for(rel, data, orig, table, coll))
    for key in sorted(extra_entries or {}):
        entry, rule, stage = extra_entries[key]
        k = Restbl.key(key)
        coll = None
        if k not in table.named and Restbl.crc32(k) in table.crc:
            coll = owners.owner(k)       # None when the crc's entry is this key's own (or the owner is unknown)
        out.append(Entry(key, k, entry, table.get(k), None, "extra", "%s (%s)" % (rule, stage), coll))
    return out


def raise_all(table, entries):
    """raise table to every entry (colliding keys first, as ootmod install's merged_table); -> [(key, old, new)]"""
    todo = [e for e in entries if e.entry is not None]
    changes = []
    for e in sorted(todo, key=lambda e: not e.colliding_key):
        old, new = table.raise_to(e.key, e.entry, e.colliding_key)
        if table.get(e.key) is None or table.get(e.key) < e.entry:
            raise LookError("entries: %s: size-table entry %s below %d" % (e.key, table.get(e.key), e.entry))
        changes.append((e.key, old, new))
    return changes
