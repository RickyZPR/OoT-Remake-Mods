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

Winner rules (section 1.4): an enabled DarkLink folder next to ours is refused unless supersede (its files and table
would mix with ours), and so is Nightmare on Eden and on a port that keeps no list of mods (Hookshot, ReLink).

On Longshot a Nightmare made on top of the look is a companion (2.0.1) and may stay on: it must ship the look's files
unchanged and keep every ActorInfo row of ours (it adds its own row), and it must load after ours. Longshot loads the
mods its list (mods.json) names first, in the file's order, then the others by name, and the later mod wins a file, so
the writer puts the Look folder's entry right before Nightmare's (plan_order, apply_list). The file is read as
strictly as the game reads it (mods_list.c) and written the way the game writes it: the other entries, the cheats and
any other keys stay as they are. A companion that does not fit is refused, or turned off with companions_off.

A foreign mod that ships one of our files, or (eden) a foreign table that sorts before ours, only gives a warning.
"""
import json
import os
import re
import time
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
COMPANIONS = ("Nightmare",)              # ... except where it may stay on top of the look (Longshot, 2.0.1)
BASES = ("DarkLink",)                    # a companion also works on top of these instead of the look
OFF_DIR = "load-disabled"


def companions(kind, listed=True):
    """the hand-installed mods that may stay on next to the Look folder: Nightmare on Longshot, whose list of mods
    loads it after ours; none on Eden or on a port without that list (listed=False)"""
    return COMPANIONS if kind == "longshot" and listed else ()


def superseded(kind, listed=True):
    """the hand-installed mods the Look folder replaces (turns off) on this host"""
    keep = companions(kind, listed)
    return tuple(n for n in SUPERSEDED if n not in keep)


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


# ------------------------------------------------------------------ Longshot's list of mods (mods.json)
LIST_NAME = "mods.json"
LIST_MAX = 1 << 20          # a file of this size or more is not a list (mods_list.h)
LIST_DEPTH = 64             # arrays and objects inside each other, at most
LOCAL = "local/"            # a folder's id is "local/<folder name>", compared byte for byte
LIST_TMP = ".ootmods-new"   # our temp file next to the list while it is replaced (the game's own is ".new")


class ListError(ValueError):
    """the file is not a list Longshot reads: the game then names nothing and loads every mod, by name"""


class _Pairs(list):
    """a JSON object as its (key, value) pairs in the file's order, so that a key that is there twice is seen"""


def _no_constant(name):
    raise ListError("%s is not JSON" % name)


def _strict(value, depth=1):
    if isinstance(value, str):
        if any(c == "\0" or "\ud800" <= c <= "\udfff" for c in value):
            raise ListError("a NUL or half a surrogate pair in a string")
    elif isinstance(value, list):
        if depth > LIST_DEPTH:
            raise ListError("arrays and objects too deep inside each other")
        for item in value:
            for part in (item if isinstance(value, _Pairs) else (item,)):
                _strict(part, depth + 1)


def _decode(raw):
    """(text, top value) of the list's bytes, as strictly as the game reads them; ListError otherwise"""
    if len(raw) >= LIST_MAX:
        raise ListError("it is too large")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ListError("it is not UTF-8 text") from None
    try:
        top = json.loads(text, object_pairs_hook=_Pairs, parse_constant=_no_constant,
                         parse_int=lambda digits: 0, parse_float=lambda digits: 0.0)
    except RecursionError:
        raise ListError("arrays and objects too deep inside each other") from None
    except ListError:
        raise
    except ValueError as e:
        raise ListError("it is not JSON (%s)" % e) from None
    _strict(top)
    return text, top


def _entries_of(top):
    if not isinstance(top, _Pairs):
        raise ListError("it is not a JSON object")
    keys = [k for k, _ in top]
    if keys.count("mods") > 1 or keys.count("cheats") > 1:
        raise ListError('"mods" or "cheats" twice')
    members = dict(top)
    if "cheats" in members and not isinstance(members["cheats"], _Pairs):
        raise ListError('"cheats" is not an object')
    mods = members.get("mods", [])
    if type(mods) is not list:
        raise ListError('"mods" is not an array')
    out = []
    for entry in mods:
        if not isinstance(entry, _Pairs):
            raise ListError('an entry of "mods" is not an object')
        ks = [k for k, _ in entry]
        fields = dict(entry)
        if ks.count("id") != 1 or type(fields["id"]) is not str:
            raise ListError('an entry of "mods" without one "id" that is a string')
        on = fields.get("enabled", True)
        if ks.count("enabled") > 1 or (on is not True and on is not False):
            raise ListError('a mod\'s "enabled" is not true or false, once')
        out.append((fields["id"], on))
    return out


def parse_list(raw):
    """[(id, enabled)] of Longshot's mods.json bytes in the file's order ("enabled" missing = on), read as strictly
    as the game reads it; ListError when the game would not take the file as a list"""
    return _entries_of(_decode(raw)[1])


def name_key(name):
    """Longshot's order for the mods its list does not name (_stricmp): the UTF-8 bytes with A-Z made lower case"""
    try:
        raw = name.encode("utf-8", "surrogateescape")
    except UnicodeEncodeError:
        raw = name.encode("utf-8", "surrogatepass")
    return bytes(c + 32 if 65 <= c <= 90 else c for c in raw)


def list_order(entries):
    """{folder: (position, enabled)} of the list's "local/<folder>" entries; the first entry of an id counts"""
    out = {}
    for i, (mid, on) in enumerate(entries):
        if mid.startswith(LOCAL) and mid[len(LOCAL):] not in out:
            out[mid[len(LOCAL):]] = (i, on)
    return out


def _key(order, folder):
    """where a folder loads: the named ones first in the list's order, then the others by name"""
    o = order.get(folder)
    return (0, o[0], b"") if o is not None else (1, 0, name_key(folder))


def default_mods_json():
    """the list a launcher-started Longshot reads: %APPDATA%/Longshot/mods.json, or the one beside HOS_OPTIONS_FILE
    while that is set (the game keeps its list beside its settings file, gameini.path_for). Read, never written:
    the writer only changes a list its caller names (mods_json)."""
    given = os.environ.get("HOS_OPTIONS_FILE")
    if given:
        return os.path.join(os.path.dirname(os.path.abspath(given)), LIST_NAME)
    appdata = os.environ.get("APPDATA")
    return os.path.join(appdata, "Longshot", LIST_NAME) if appdata else None


def carry_of(path, host_root):
    """the <game>/mods.json that Longshot copies to path on its next start while path is not there (mods.c
    carry_state); None when that cannot happen: no game folder, HOS_OPTIONS_FILE set, or path is that file"""
    if not path or not host_root or os.environ.get("HOS_OPTIONS_FILE"):
        return None
    beside = os.path.join(host_root, LIST_NAME)
    if os.path.normcase(os.path.abspath(beside)) == os.path.normcase(os.path.abspath(path)):
        return None
    return beside


def _read_bytes(path):
    """the file's bytes, or None when it is not there (OSError when it cannot be read)"""
    try:
        with open(path, "rb") as f:
            return f.read()
    except FileNotFoundError:
        return None


@dataclass
class ModsList:
    path: str                 # the list the game reads (None: not known)
    entries: list             # [(id, enabled)]; [] when there is no list
    raw: bytes = None         # the bytes the entries came from: path's, or the carried file's
    source: str = None        # where raw came from
    old: bytes = None         # path's bytes now (None: not there)
    error: str = None         # path is there but is not a list the game reads (why)
    carry_error: str = None   # path is not there and the file the game carries could not be read (why)


def read_list(path, carry=None):
    """Longshot's list of mods as the game reads it on its next start (read-only)"""
    out = ModsList(path, [])
    if not path:
        return out
    if os.path.isdir(path):
        out.error = "it is a folder"
        return out
    try:
        out.old = _read_bytes(path)
    except OSError as e:
        out.error = "it cannot be read (%s)" % e
        return out
    if out.old is not None:
        out.raw, out.source = out.old, path
        try:
            out.entries = parse_list(out.old)
        except ListError as e:
            out.error = str(e)
        return out
    if carry:
        try:
            raw = _read_bytes(carry)
            if raw is not None:
                out.entries, out.raw, out.source = parse_list(raw), raw, carry
        except ListError:
            pass                                     # the game does not carry it: no list
        except OSError as e:                         # no list on this start; the game may carry it on a later one
            out.carry_error = "%s cannot be read (%s)" % (carry, e)
    return out


# the list rewritten the way the game writes it (mods_list.c mods_list_write), each kept value as its text in the file
_WS = re.compile(r"[ \t\n\r]*")
_SCAN = json.JSONDecoder(parse_constant=_no_constant, parse_int=lambda digits: 0, parse_float=lambda digits: 0.0)


def _skip(text, i):
    return _WS.match(text, i).end()


def _raw_members(text, i):
    """[(key, the value's text)] of the object that starts at text[i] (text already checked), and where it ends"""
    i = _skip(text, i + 1)
    out = []
    if text[i] == "}":
        return out, i + 1
    while True:
        key, i = _SCAN.raw_decode(text, i)
        i = _skip(text, _skip(text, i) + 1)          # past the ':'
        end = _SCAN.raw_decode(text, i)[1]
        out.append((key, text[i:end]))
        i = _skip(text, end)
        if text[i] == "}":
            return out, i + 1
        i = _skip(text, i + 1)                       # past the ','


def _raw_items(text, i):
    """[where each value starts] of the array that starts at text[i] (text already checked), and where it ends"""
    i = _skip(text, i + 1)
    out = []
    if text[i] == "]":
        return out, i + 1
    while True:
        out.append(i)
        i = _skip(text, _SCAN.raw_decode(text, i)[1])
        if text[i] == "]":
            return out, i + 1
        i = _skip(text, i + 1)


def _raw_list(raw):
    """the parts of a list for a rewrite: (mods [(id, enabled, [(key, text)])], cheats [(key, text)] or None,
    other keys [(key, text)]), every kept value as its text in the file; raw None = no list yet"""
    if raw is None:
        return [], None, []
    text, top = _decode(raw)
    _entries_of(top)
    members, _ = _raw_members(text, _skip(text, 0))
    mods, cheats, extras = [], None, []
    for key, val in members:
        if key == "mods":
            for start in _raw_items(val, 0)[0]:
                mid, on, more = None, True, []
                for k, v in _raw_members(val, start)[0]:
                    if k == "id":
                        mid = json.loads(v)
                    elif k == "enabled":
                        on = v == "true"
                    else:
                        more.append((k, v))
                mods.append((mid, on, more))
        elif key == "cheats":
            cheats = _raw_members(val, 0)[0]
        else:
            extras.append((key, val))
    return mods, cheats, extras


def _put_string(s):
    """a JSON string the way the game writes one: the quote and the backslash escaped, the control characters as
    \\u00xx, everything else (UTF-8 too) as it is"""
    out = ['"']
    for c in s:
        if c in '"\\':
            out.append("\\" + c)
        elif ord(c) < 0x20:
            out.append("\\u%04x" % ord(c))
        else:
            out.append(c)
    out.append('"')
    return "".join(out)


def write_list_text(mods, cheats=None, extras=()):
    """the list's bytes, laid out as the game lays them out: mods [(id, enabled, [(key, text)])], cheats [(key,
    text)] or None (no "cheats"), extras [(key, text)] (other keys, after "mods" and "cheats")"""
    t = ['{\n  "mods": [\n' if mods else '{\n  "mods": [']
    for i, (mid, on, more) in enumerate(mods):
        t.append('    { "id": ' + _put_string(mid) + (', "enabled": true' if on else ', "enabled": false'))
        for k, v in more:
            t.append(", " + _put_string(k) + ": " + v)
        t.append(" },\n" if i + 1 < len(mods) else " }\n")
    t.append("  ]" if mods else "]")
    if cheats is not None:
        t.append(',\n  "cheats": {\n' if cheats else ',\n  "cheats": {')
        for i, (k, v) in enumerate(cheats):
            t.append("    " + _put_string(k) + ": " + v + (",\n" if i + 1 < len(cheats) else "\n"))
        t.append("  }" if cheats else "}")
    for k, v in extras:
        t.append(",\n  " + _put_string(k) + ": " + v)
    t.append("\n}\n")
    return "".join(t).encode("utf-8")


@dataclass
class ListPlan:
    path: str                                   # the list the game reads; the change is written there
    old: bytes = None                           # its bytes when the plan was made (None: not there)
    new: bytes = None                           # the bytes to write (None: nothing to change)
    entries: list = None                        # [(id, enabled)] the game reads after the change
    late: list = field(default_factory=list)    # companion folders that load before ours without the change
    error: str = None                           # why the order cannot be fixed
    notes: list = field(default_factory=list)


def plan_order(path, carry, name, companion_names, write=True):
    """the change of Longshot's list that makes the folder name load before every companion folder (the later mod
    wins a file, and a companion's ActorInfo holds ours): our entry (or a new one, on) goes right before the first
    companion entry, or last when no companion is named. Every other entry, the cheats and the other keys stay as
    they are. companion_names: the plain names of the companion folders there, on or off. write=False: the caller
    did not name the list, so a needed change is an error (plan.error), never planned. -> ListPlan"""
    cur = read_list(path, carry)
    plan = ListPlan(path, cur.old, entries=cur.entries)
    order = list_order(cur.entries)
    mine = LOCAL + name
    if name in order and not order[name][1]:
        plan.notes.append("Longshot's list of mods (%s) has '%s' turned off, so the game does not load it: turn it "
                          "on in Longshot's own Mods menu" % (path, name))
    plan.late = [c for c in companion_names if _key(order, c) < _key(order, name)]
    if not plan.late:
        return plan
    if not path:
        plan.error = "Longshot's list of mods (mods.json) was not found"
        return plan
    if not os.path.isdir(os.path.dirname(os.path.abspath(path))):
        plan.error = "the folder of Longshot's list of mods (%s) is not there" % path
        return plan
    if cur.error:
        plan.error = "%s is not a list Longshot reads (%s)" % (path, cur.error)
        return plan
    if cur.carry_error:         # a list made now would stop the game from ever carrying that file
        plan.error = "Longshot's list of mods (%s) is not there yet, and %s" % (path, cur.carry_error)
        return plan
    if not write:
        plan.error = ("Longshot's list of mods (%s) would have to change, and only a list the caller names is "
                      "changed (mods_json, --mods-json)" % path)
        return plan
    try:
        mods, cheats, extras = _raw_list(cur.raw)
    except (ListError, ValueError, IndexError) as e:
        plan.error = "%s could not be taken apart (%s)" % (cur.source, e)
        return plan
    ours = [m for m in mods if m[0] == mine]
    on, more = (ours[0][1], ours[0][2]) if ours else (True, [])
    rest = [m for m in mods if m[0] != mine]
    ids = {LOCAL + c for c in companion_names}
    at = next((i for i, m in enumerate(rest) if m[0] in ids), len(rest))
    rest.insert(at, (mine, on, more))
    new = write_list_text(rest, cheats, extras)
    try:
        got = parse_list(new)
    except ListError as e:
        plan.error = "the changed list would not read back (%s)" % e
        return plan
    after = list_order(got)
    if (any(_key(after, c) < _key(after, name) for c in companion_names) or after.get(name, (0, None))[1] != on
            or [e for e in got if e[0] != mine] != [e for e in cur.entries if e[0] != mine]):
        plan.error = "the changed list would not keep the other mods as they are"
        return plan
    plan.new, plan.entries = new, got
    return plan


def _replace(path, data, tries=8):
    """write data to path the way the game does: a temp file next to it, then a replace, tried again a few times
    while another program holds the file"""
    tmp = path + LIST_TMP
    with open(tmp, "wb") as f:
        f.write(data)
    err = None
    for _ in range(tries):
        try:
            os.replace(tmp, path)
            return
        except OSError as e:
            err = e
            time.sleep(0.015)
    try:
        os.remove(tmp)
    except OSError:
        pass
    raise err


def apply_list(plan):
    """write plan.new to plan.path; LookError (nothing written) when the file changed since the plan was made"""
    try:
        now = _read_bytes(plan.path)
    except OSError as e:
        raise LookError("hosttable: cannot read %s: %s" % (plan.path, e)) from None
    if now != plan.old:
        raise LookError("hosttable: %s changed while the look was made: nothing was written, try again" % plan.path)
    try:
        _replace(plan.path, plan.new)
    except OSError as e:
        raise LookError("hosttable: cannot write %s: %s" % (plan.path, e)) from None


def restore_list(plan):
    """put plan.path back as it was before apply_list, when it holds what apply_list wrote (nothing to do when
    apply_list wrote nothing; left alone when another program changed it since) -> [problem text]"""
    try:
        now = _read_bytes(plan.path)
        if now == plan.old:
            return []
        if now != plan.new:
            return ["%s was changed by another program and is left as it is" % plan.path]
        if plan.old is None:
            os.remove(plan.path)
        else:
            _replace(plan.path, plan.old)
    except OSError as e:
        return ["%s could not be put back as it was (%s)" % (plan.path, e)]
    return []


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


def scan(kind, mods_dir, host_root=None, mods_json=None, stamp_name="ootmods-look.json", entries=None):
    """the host's mod folders in host order (first = winner of the table on eden; on longshot the LAST one wins a
    file): [HostMod]. host_root: the Eden data folder (default: two levels above mods_dir) or the Longshot game
    folder (default: above mods_dir); mods_json: Longshot's list (default: default_mods_json(); '' = the port keeps
    none, as Hookshot and ReLink); entries: [(id, enabled)] to use instead of the file (a planned change)."""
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
        if entries is None:
            path = mods_json if mods_json is not None else default_mods_json()
            entries = read_list(path, carry_of(path, host_root or os.path.dirname(os.path.abspath(mods_dir)))).entries
        order = list_order(entries)
        for n in names:
            if n.startswith("."):
                continue                                         # the port skips '.' folders
            o = order.get(n)
            mods.append(HostMod(n, os.path.join(mods_dir, n), n[:1] not in "-_" and (o is None or o[1])))
        mods.sort(key=lambda m: _key(order, m.name))
    else:
        raise LookError("hosttable: unknown host kind %r" % kind)
    for i, m in enumerate(mods):
        m.order = i
        tp = os.path.join(m.path, "romfs", *TABLE_REL.split("/"))
        m.table = tp if os.path.isfile(tp) else None
        m.ours = is_ours(m.path, stamp_name)
    return mods


def check_winner(kind, mods, name, our_rels, supersede=False, listed=True):
    """(refuse, warnings, to_disable): refuse = [HostMod] superseded folders (DarkLink; Nightmare where it cannot be
    a companion) that block us without supersede; to_disable = the same folders when supersede is set (place/writer
    turns them off before the swap). Companions are left to check_companions."""
    refuse, warns, disable = [], [], []
    ours_set = set(our_rels)
    gone, keep = superseded(kind, listed), companions(kind, listed)
    me = [m for m in mods if m.name == name]
    my_order = me[0].order if me else None
    for m in mods:
        if m.name == name or not m.enabled:
            continue
        if m.plain in gone:
            (disable if supersede else refuse).append(m)
            continue
        if m.plain in keep:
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


def companion_fit(mod, ours, ctx):
    """(True, None) when the companion folder mod works on top of ours: every file both ship is the same, except the
    size table (Longshot max-merges those) and ActorInfo, where it must keep every row of ours (the look's table, or
    the game's when ours ships none) and may add rows of its own. ours: {rel: decompressed bytes}; ctx: the build's
    stage.Ctx (dicts, vanilla). -> (fits, why not)"""
    from .lib import rsdb, zs
    from .stage import ACTORINFO
    theirs = mod.romfs_rels()
    rels = sorted(set(ours) & (theirs - {TABLE_REL}))
    if ACTORINFO in theirs and ACTORINFO not in rels:
        rels.append(ACTORINFO)
    for rel in rels:
        p = os.path.join(mod.path, "romfs", *rel.split("/"))
        try:
            with open(p, "rb") as f:
                raw = f.read()
            dec = zs.decompress(raw, ctx.dicts) if rel.endswith(".zs") else raw
        except (OSError, zs.ZsError) as e:
            return False, "its %s cannot be read (%s)" % (rel, e)
        mine = ours[rel] if rel in ours else ctx.vanilla(rel)
        if dec == mine:
            continue
        if rel != ACTORINFO:
            return False, "it changes %s otherwise" % rel
        try:
            a, b = rsdb.Rows(mine), rsdb.Rows(dec)
        except Exception as e:                           # rsdb.RsdbError, or byml's own errors on broken data
            return False, "its %s cannot be read (%s)" % (rel, e)
        for rid, row in a.byid.items():
            other = b.byid.get(rid)
            if other is None:
                return False, "its %s has no row %s" % (rel, rid)
            ck = rsdb.changed_keys(row, other)
            if ck:
                return False, "its %s sets %s of %s otherwise" % (rel, ", ".join(sorted(ck)), rid)
    return True, None


def check_companions(kind, mods, name, ours, ctx, companions_off=False, listed=True, order_error=None):
    """what becomes of each enabled companion next to ours: kept when it fits (companion_fit) and Longshot's list
    can load ours first (order_error None); refused otherwise, or turned off with companions_off.
    -> (refuse [(HostMod, why)], disable [(HostMod, why)], keep [HostMod])"""
    names = companions(kind, listed)
    refuse, disable, keep = [], [], []
    for m in mods:
        if m.name == name or not m.enabled or m.plain not in names:
            continue
        ok, why = companion_fit(m, ours, ctx)
        if not ok:
            why = "it does not fit the look as chosen (%s)" % why
        elif order_error:
            ok, why = False, "%s, so it would load before the look" % order_error
        if ok:
            keep.append(m)
        else:
            (disable if companions_off else refuse).append((m, why))
    return refuse, disable, keep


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
