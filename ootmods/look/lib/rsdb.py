# Look generator: ActorInfo rows and actor-pack edits. Part of OoT Remake Mods.
"""Two helpers the gear stages share (design sections 3.2 and 6.4).

ActorInfo (RSDB/ActorInfo.Product.111.rstbl.byml.zs) is a BYML list of rows keyed by "__RowId". Rows() parses it,
checks it re-serializes exactly, and writes it back canonically with the same version and endian. Field values keep
their BYML types (copied rows are deep copies, so an F32 stays an F32), which is why the edits compose in any order.

edit_pack() rebuilds an actor pack (SARC) with edited inner files, with the same rules as the recipes' build_pack:
  {"$ops": [...]}   JSON-pointer edits on the vanilla BYML (byml.apply_ops; values keep the old types)
  {"$file": bytes}  raw inner bytes (added when the path is new)
  <value>           the new content of a BYML file (new paths are written as BYML v7, little endian)
An edit that leaves the content type-strictly equal to vanilla keeps the vanilla bytes. The pack must re-serialize
byte-identically before any edit (else RsdbError), and the result is read back and checked like build_pack's verify.
Pure functions on bytes: no file I/O.
"""
import copy

from . import byml, sarc


class RsdbError(Exception):
    pass


def _need(cond, msg):
    if not cond:
        raise RsdbError(msg)


# ---------------------------------------------------------------------------------------------- ActorInfo rows
class Rows:
    """parsed ActorInfo: .rows (list, file order), .byid {__RowId: row}; write() -> canonical bytes"""

    def __init__(self, data):
        data = bytes(data)
        self.info = byml.info(data)
        self.rows = byml.parse(data)
        _need(isinstance(self.rows, list), "ActorInfo root is not a list")
        _need(byml.write(self.rows, self.info["version"], self.info["endian"]) == data,
              "ActorInfo does not re-serialize byte-identically")
        self.byid = {r["__RowId"]: r for r in self.rows if isinstance(r, dict) and "__RowId" in r}
        _need(len(self.byid) == len(self.rows), "ActorInfo has rows without a unique __RowId (%d of %d)"
              % (len(self.byid), len(self.rows)))

    def row(self, rid):
        _need(rid in self.byid, "ActorInfo has no row %r" % rid)
        return self.byid[rid]

    def set_names(self, rid, name):
        """FmdbName and ModelProjectName of one row -> name"""
        r = self.row(rid)
        r["FmdbName"] = name
        r["ModelProjectName"] = name

    def copy_fields(self, rid, src_rid, keys):
        """deep copies (types kept) of src row's fields into row rid"""
        r, s = self.row(rid), self.row(src_rid)
        for k in keys:
            _need(k in s, "ActorInfo row %r has no %s" % (src_rid, k))
            r[k] = copy.deepcopy(s[k])

    def write(self):
        out = byml.write(self.rows, self.info["version"], self.info["endian"])
        chk = byml.parse(out)
        _need(len(chk) == len(self.rows), "ActorInfo row count changed on write")
        return out


def changed_keys(a, b):
    """keys whose values differ (type-strict) between two rows"""
    return {k for k in set(a) | set(b) if not (k in a and k in b and byml.same(a[k], b[k]))}


# ---------------------------------------------------------------------------------------------- actor packs
def read_pack(dec):
    """decompressed pack -> {inner: bytes}; raises when it does not re-serialize byte-identically (gate)"""
    files = sarc.read(dec)
    _need(sarc.write(files) == bytes(dec), "the vanilla pack does not re-serialize byte-identically")
    return files


def _is_byml(blob):
    return blob[:2] in (b"YB", b"BY")


def edit_pack(dec, edits):
    """dec: the pack's current decompressed bytes. edits: {inner: edit} (see module doc).
    -> (new decompressed bytes, {"added": [...], "edited": [...], "kept": [...]})"""
    old = read_pack(dec)
    new = dict(old)
    intended = {}
    rep = {"added": [], "edited": [], "kept": []}
    for name, e in edits.items():
        prev = old.get(name)
        if isinstance(e, dict) and set(e) == {"$file"}:
            raw = bytes(e["$file"])
            new[name] = raw
            intended[name] = ("raw", raw)
            rep["added" if prev is None else "edited"].append(name)
            continue
        if prev is not None:
            _need(_is_byml(prev), "%s is not a BYML file" % name)
            inf, vanilla = byml.info(prev), byml.parse(prev)
        else:
            inf, vanilla = {"version": 7, "endian": "<"}, None
        if isinstance(e, dict) and set(e) == {"$ops"}:
            _need(vanilla is not None, "%s: $ops needs a file to edit" % name)
            value = byml.apply_ops(vanilla, e["$ops"])
        else:
            value = byml.from_json(e, vanilla)
        if vanilla is not None and byml.same(value, vanilla):
            intended[name] = ("byml", vanilla)
            rep["kept"].append(name)
            continue
        new[name] = byml.write(value, inf["version"], inf["endian"])
        intended[name] = ("byml", value)
        rep["added" if prev is None else "edited"].append(name)
    out = sarc.write(new)
    # read back (build_pack verify)
    back = sarc.read(out)
    _need(set(back) == set(old) | set(intended), "file list differs after the edit")
    for name, blob in back.items():
        if name in intended:
            kind, val = intended[name]
            if kind == "byml":
                _need(byml.same(byml.parse(blob), val), "%s does not parse to the intended value" % name)
            else:
                _need(blob == val, "%s is not the given raw file" % name)
        else:
            _need(blob == old[name], "%s changed although it was not edited" % name)
    _need(sarc.write(back) == out, "the new pack is not in canonical layout")
    return out, rep
