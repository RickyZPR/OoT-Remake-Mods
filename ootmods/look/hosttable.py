# Look generator: the size table per host kind, the host's other mods, the winner check. Part of OoT Remake Mods.
"""Size table per host kind (design section 1.4) and what the other mods of a host do to ours.

  longshot  Longshot 3.x or another Hookshot-family port: <game>/mods/<folder>/romfs. Base = vanilla max-merged
            with <game>/prompts/rsizetable.zs when it is there (the port's own table, font entry 55376), then
            raise_to(ours). The port max-merges every mod's table itself.
  eden      Eden, Lichii, Eglantine ...: <data>/load/0400486024DEC000/<folder>/romfs. Base = vanilla, raise_to(ours),
            then merge_max with each other ENABLED folder's table (enabled = not listed in qt-config.ini
            [DisabledAddOns] for the game; folders in load-disabled are not in the load folder at all). Eden does not
            merge: the first folder by name (case-sensitive) wins the whole table, so ours must cover the others.
  vanilla   a plain output folder (selftest, --out): base = vanilla, raise_to(ours).

Winner rules (section 1.4): an enabled DarkLink or Nightmare folder next to ours is refused unless supersede (their
files and tables would mix with ours); a foreign mod that ships one of our files, or (eden) a foreign table that
sorts before ours, only gives a warning. %APPDATA%/Longshot/mods.json is read, never written.
"""
import json
import os
import re
from dataclasses import dataclass, field

from . import entries as _entries
from .lib.restbl import Restbl, RestblError
from .stage import LookError

KINDS = ("longshot", "eden", "vanilla")
TITLE = "0400486024DEC000"
TITLE_DEC = str(int(TITLE, 16))          # how Eden's qt-config.ini writes the title id
TABLE_REL = _entries.TABLE_REL
PROMPTS_TABLE = ("prompts", "rsizetable.zs")
SUPERSEDED = ("DarkLink", "Nightmare")   # hand-installed Dark Link packs the Look folder replaces
OFF_DIR = "load-disabled"


@dataclass
class HostMod:
    name: str                 # folder name as on disk
    path: str
    enabled: bool
    table: str = None         # path of its size table, or None
    ours: bool = False        # carries our stamp (an earlier Look folder)
    order: int = 0            # host order: 0 = first
    rels: set = field(default=None, repr=False)

    @property
    def plain(self):
        """the name without the port's '-' / '_' off prefix"""
        return self.name[1:] if self.name[:1] in "-_" else self.name

    def romfs_rels(self):
        """every file rel below its romfs (cached)"""
        if self.rels is None:
            out = set()
            top = os.path.join(self.path, "romfs")
            for folder, _, files in os.walk(top):
                rel = os.path.relpath(folder, top).replace(os.sep, "/")
                for n in files:
                    out.add(n if rel == "." else "%s/%s" % (rel, n))
            self.rels = out
        return self.rels


def load_table(src):
    try:
        return Restbl.load(src)
    except (OSError, RestblError) as e:
        raise LookError("hosttable: %s: cannot read the size table: %s" % (src, e)) from None


# ------------------------------------------------------------------ base and merged tables
def base_table(kind, vanilla_table, host_root=None):
    """(table, info) the host uses when no mod ships one. info: {"kind", "sources": [path], "dec_sha256" later}"""
    if kind not in KINDS:
        raise LookError("hosttable: unknown host kind %r (choose from %s)" % (kind, ", ".join(KINDS)))
    t = vanilla_table.copy()
    srcs = []
    if kind == "longshot" and host_root:
        p = os.path.join(host_root, *PROMPTS_TABLE)
        if os.path.isfile(p):
            t.merge_max(load_table(p))
            srcs.append(p)
    return t, {"kind": kind, "sources": srcs}


def table_for(kind, vanilla_table, ours, others=(), host_root=None):
    """the table we ship: base for the host kind, raise_to(ours) (colliding keys first), then (eden) merge_max of
    every other table given. ours: [entries.Entry]; others: [Restbl or path]. -> (table, info)"""
    t, info = base_table(kind, vanilla_table, host_root)
    info["base_dec_sha256"] = _sha(t.dump())
    info["raised"] = _entries.raise_all(t, ours)
    merged = []
    if kind == "eden":
        for o in others:
            name = None
            if isinstance(o, tuple):
                name, o = o
            tb = o if isinstance(o, Restbl) else load_table(o)
            t.merge_max(tb)
            merged.append([name or (o if isinstance(o, str) else "?"), _sha(tb.dump())])
    info["merged"] = merged
    return t, info


def _sha(b):
    import hashlib
    return hashlib.sha256(b).hexdigest()


# ------------------------------------------------------------------ host scans
def eden_disabled(data_dir):
    """folder names qt-config.ini [DisabledAddOns] turns off for the game (read-only)"""
    p = os.path.join(data_dir, "config", "qt-config.ini")
    if not os.path.isfile(p):
        return set()
    sect, rows = None, []
    with open(p, encoding="utf-8", errors="replace") as f:
        for line in f:
            s = line.rstrip("\r\n")
            if s.startswith("["):
                sect = s.strip()
            elif sect == "[DisabledAddOns]":
                rows.append(s)
    idx = None
    for s in rows:
        m = re.match(r"^(\d+)\\title_id=(\d+)$", s)
        if m and m.group(2) == TITLE_DEC:
            idx = m.group(1)
    if idx is None:
        return set()
    out = set()
    for s in rows:
        m = re.match(r"^%s\\disabled\\(\d+)\\d=(.*)$" % idx, s)
        if m:
            v = m.group(2)
            if len(v) >= 2 and v[0] == v[-1] == '"':
                v = v[1:-1]
            out.add(v)
    return out


def default_mods_json():
    appdata = os.environ.get("APPDATA")
    return os.path.join(appdata, "Longshot", "mods.json") if appdata else None


def read_mods_json(path):
    """[(folder, enabled)] in the file's order from Longshot's mods.json ({"mods": [{"id": "local/<folder>",
    "enabled": bool}]}); [] when missing or unreadable (read-only)"""
    if not path or not os.path.isfile(path):
        return []
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return []
    out = []
    for m in d.get("mods", []) if isinstance(d, dict) else []:
        if not isinstance(m, dict) or not isinstance(m.get("id"), str):
            continue
        mid = m["id"]
        folder = mid.split("/", 1)[1] if mid.startswith("local/") else mid
        out.append((folder, m.get("enabled", True) is not False))
    return out


def _stricmp_key(s):
    return s.lower()


def is_ours(path, stamp_name):
    p = os.path.join(path, stamp_name)
    if not os.path.isfile(p):
        return False
    try:
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return False
    return isinstance(d, dict) and d.get("kind") == "ootmods-look"


def scan(kind, mods_dir, host_root=None, mods_json=None, stamp_name="ootmods-look.json"):
    """the host's mod folders in host order (first = winner of the table on eden; on longshot the LAST one wins a
    file): [HostMod]. host_root: the Eden data folder (default: two levels above mods_dir) or the Longshot game
    folder (default: above mods_dir); mods_json: Longshot's mods.json (default %APPDATA%/Longshot/mods.json)."""
    if kind == "vanilla" or not os.path.isdir(mods_dir):
        return []
    names = sorted(n for n in os.listdir(mods_dir) if os.path.isdir(os.path.join(mods_dir, n)))
    mods = []
    if kind == "eden":
        data = host_root or os.path.dirname(os.path.dirname(os.path.abspath(mods_dir)))
        off = eden_disabled(data)
        for n in sorted(names):                                  # std::string order: code points, case-sensitive
            if n.startswith("."):
                continue                                         # our staging folder (no romfs inside)
            p = os.path.join(mods_dir, n)
            mods.append(HostMod(n, p, n not in off))
    elif kind == "longshot":
        listed = read_mods_json(mods_json if mods_json is not None else default_mods_json())
        on_of = {f: on for f, on in listed}
        pos = {f: i for i, (f, _) in enumerate(listed)}
        for n in names:
            if n.startswith("."):
                continue                                         # the port skips '.' folders
            p = os.path.join(mods_dir, n)
            enabled = n[:1] not in "-_" and on_of.get(n, True)
            mods.append(HostMod(n, p, enabled))
        mods.sort(key=lambda m: (0, pos[m.name], "") if m.name in pos else (1, 0, _stricmp_key(m.name)))
    else:
        raise LookError("hosttable: unknown host kind %r" % kind)
    for i, m in enumerate(mods):
        m.order = i
        tp = os.path.join(m.path, "romfs", *TABLE_REL.split("/"))
        m.table = tp if os.path.isfile(tp) else None
        m.ours = is_ours(m.path, stamp_name)
    return mods


def check_winner(kind, mods, name, our_rels, supersede=False):
    """(refuse, warnings, to_disable): refuse = [HostMod] DarkLink/Nightmare folders that block us without supersede;
    to_disable = the same folders when supersede is set (place/writer turns them off before the swap)."""
    refuse, warns, disable = [], [], []
    ours_set = set(our_rels)
    me = [m for m in mods if m.name == name]
    my_order = me[0].order if me else None
    for m in mods:
        if m.name == name or not m.enabled:
            continue
        if m.plain in SUPERSEDED:
            (disable if supersede else refuse).append(m)
            continue
        if m.ours:
            warns.append("another Look folder '%s' is enabled next to ours" % m.name)
        if kind == "eden" and m.table and m.name < name:
            warns.append("the mod '%s' sorts before '%s' and ships a size table: Eden uses that table for the "
                         "whole game (its entries are merged into ours, but ours is not the one in use)"
                         % (m.name, name))
        shared = sorted(ours_set & m.romfs_rels())
        if shared:
            if kind == "longshot" and my_order is not None and my_order < m.order:
                warns.append("Longshot's mods.json lists '%s' before '%s', so '%s' wins %d of our file(s) (%s)"
                             % (name, m.name, m.name, len(shared), shared[0]))
            elif kind == "eden" and m.name < name:
                warns.append("the mod '%s' ships %d of our file(s) (%s); it sorts first" % (m.name, len(shared),
                                                                                           shared[0]))
            else:
                warns.append("the mod '%s' also ships %d of our file(s) (%s)" % (m.name, len(shared), shared[0]))
    return refuse, warns, disable


def disable(kind, mods_dir, mod, host_root=None):
    """turn a mod off the way the GUI does: longshot renames it with '_' (targets.Hookshot.switch); eden moves it
    to <data>/load-disabled/<title>/ (targets.Emulator.switch). -> the new path"""
    if kind == "longshot":
        dst = os.path.join(mods_dir, "_" + mod.plain)
    elif kind == "eden":
        data = host_root or os.path.dirname(os.path.dirname(os.path.abspath(mods_dir)))
        dst = os.path.join(data, OFF_DIR, TITLE, mod.name)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
    else:
        raise LookError("hosttable: nothing to turn off on a %s host" % kind)
    if os.path.exists(dst):
        raise LookError("hosttable: cannot turn off '%s': %s already exists" % (mod.name, dst))
    try:
        os.rename(mod.path, dst)
    except OSError as e:
        raise LookError("hosttable: cannot turn off '%s' (is the game running?): %s" % (mod.name, e)) from None
    return dst
