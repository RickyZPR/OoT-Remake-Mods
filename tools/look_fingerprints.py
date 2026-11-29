#!/usr/bin/env python3
"""Write ootmods/look/fingerprints.py and ootmods/look/expected.py (generated data, hashes only).

Players do not need this. fingerprints.py: (decompressed size, sha256) of every vanilla romfs file the look stages
may read (the union of each stage's INPUTS and inputs(opts) over every option set, navi.inputs for every Navi
preset, the size table, and every reference file that exists in vanilla). expected.py: per selftest level, the
reference pack's decompressed size/sha256 and size-table entry of each file, its extra entries and its table's
decompressed sha256.

From a reference ootmod.json only the decompressed fields are read (files[].path, decompressed_size,
decompressed_sha256, entry, extra_entries[], table.decompressed_sha256, base_table.sha256, which is the vanilla
table's DECOMPRESSED sha). An installed reference (ootmod-install.json, no ootmod.json) is decompressed with the
game's dictionaries and its entries are taken from the marker's entries[]; its table is not compared.

  python tools/look_fingerprints.py --romfs <game romfs> --ref v4.2=<pack folder> [--ref LEVEL=PATH ...]
                                    [--out <folder>]   (default: ootmods/look)
"""
import argparse
import hashlib
import itertools
import json
import os
import pprint
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from ootmods.look import navi, stages  # noqa: E402
from ootmods.look.entries import TABLE_REL  # noqa: E402
from ootmods.look.lib import zs  # noqa: E402
from ootmods.look.options import AURA, GLOW, GLOWFIX, LEVELS, NAVI, LookOptions, OptionError  # noqa: E402
from ootmods.look.stage import Ctx, LookError  # noqa: E402
from ootmods.source import FolderRomfs  # noqa: E402

LEVEL_NAMES = ("v2", "v3", "v4", "v4.1", "v4.2", "probe2", "probe3", "probe4", "v2.1")


def sha(b):
    return hashlib.sha256(b).hexdigest()


def option_sets():
    for look, aura, glow, navi_, upto, exp, fix, items, child in itertools.product(
            (True, False), AURA, GLOW, NAVI, LEVELS, (False, True), GLOWFIX, (False, True), (False, True)):
        try:
            yield LookOptions(look=look, aura=aura, glow=glow, navi=navi_, upto=upto, experimental=exp,
                              glowfix=fix, items=items, child=child).resolve()
        except OptionError:
            continue


def stage_inputs():
    """(rels, {stage: None or why it was not covered})"""
    rels, status = set(), {}
    mods = {}
    for name in stages.ORDER:
        try:
            mods[name] = stages.load(name)
            status[name] = None
        except LookError as e:              # StageUnavailable, MissingDependency
            status[name] = str(e)
    for name, mod in mods.items():
        rels |= set(getattr(mod, "INPUTS", ()))
    for o in option_sets():
        for name in stages.plan(o):
            if name in mods:
                rels |= set(stages.inputs(mods[name], o))
    return rels, status


def navi_inputs():
    out = set()
    for table in (navi.PRESETS, navi.TEST_PRESETS, getattr(navi, "BLACK_TRIALS", {})):
        for name in table:
            out |= set(navi.inputs(name))
    return out


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def level_from_pack(folder, vanilla_table_sha):
    d = read_json(os.path.join(folder, "ootmod.json"))
    files = {}
    for f in d["files"]:
        rel = f["path"]
        if rel == TABLE_REL:
            continue
        if rel.endswith(".zs") and f["decompressed_sha256"] == f.get("sha256"):
            raise SystemExit("%s: %s: decompressed_sha256 equals sha256 (wrong field?)" % (folder, rel))
        files[rel] = (f["decompressed_size"], f["decompressed_sha256"], f["entry"])
    extra = {e["path"]: e["entry"] for e in d.get("extra_entries") or ()}
    base = d["base_table"]["sha256"]                        # the vanilla table's DECOMPRESSED sha (naming quirk)
    if base != vanilla_table_sha:
        raise SystemExit("%s: base_table.sha256 %s is not the vanilla table's decompressed sha %s"
                         % (folder, base, vanilla_table_sha))
    return {"files": files, "extra": extra, "table": d["table"]["decompressed_sha256"], "base": base}


def level_from_install(folder, dicts):
    m = read_json(os.path.join(folder, "ootmod-install.json"))
    rels = [f["path"] if isinstance(f, dict) else f for f in m["files"]]
    zsha = {f["path"]: f.get("sha256") for f in m["files"] if isinstance(f, dict)}
    ent = {e["path"]: e["entry"] for e in m["entries"]}
    files = {}
    for rel in rels:
        if rel == TABLE_REL:
            continue
        with open(os.path.join(folder, "romfs", *rel.split("/")), "rb") as f:
            raw = f.read()
        dec = zs.decompress(raw, dicts) if rel.endswith(".zs") else raw
        h = sha(dec)
        if rel.endswith(".zs") and h == zsha.get(rel):
            raise SystemExit("%s: %s: the decompressed sha equals the marker's sha256" % (folder, rel))
        files[rel] = (len(dec), h, ent.get(rel))
    extra = {k: v for k, v in ent.items() if k not in files and k != TABLE_REL}
    return {"files": files, "extra": extra, "table": None, "base": None}


def level_from_look(folder, vanilla_table_sha):
    """a folder this generator wrote with --host vanilla (ootmods-look.json + MANIFEST.tsv + SIZES.tsv): the v2.1
    reference, a regression guard of the generator's own output"""
    from ootmods.look.lib.restbl import Restbl
    st = read_json(os.path.join(folder, "ootmods-look.json"))
    if st.get("kind") != "ootmods-look":
        raise SystemExit("%s: ootmods-look.json is not a look stamp" % folder)
    tb = st["table"]
    if tb.get("base") != "vanilla" or tb.get("base_dec_sha256") != vanilla_table_sha:
        raise SystemExit("%s: not built on the vanilla size table (--host vanilla)" % folder)

    def tsv(name):
        with open(os.path.join(folder, name), encoding="utf-8") as f:
            rows = [ln.rstrip("\n").split("\t") for ln in f if ln.strip()]
        return [dict(zip(rows[0], r)) for r in rows[1:]]
    size = {r["rel"]: int(r["size"]) for r in tsv("MANIFEST.tsv")}
    ent = {r["key"]: (int(r["entry"]), r["source"]) for r in tsv("SIZES.tsv")}
    files = {}
    for rel, f in st["files"].items():
        e = ent.get(Restbl.key(rel))
        files[rel] = (size[rel], f["dec_sha256"], e[0] if e else None)
    extra = {k: v[0] for k, v in ent.items() if v[1] == "extra"}
    if extra != {Restbl.key(k): v for k, v in st["extra_entries"].items()}:
        raise SystemExit("%s: SIZES.tsv extra entries differ from the stamp's" % folder)
    return {"files": files, "extra": extra, "table": tb["dec_sha256"], "base": tb["base_dec_sha256"]}


HEADER = "# Generated by tools/look_fingerprints.py: do not edit. Part of OoT Remake Mods.\n"


def write_py(path, doc, values):
    lines = [HEADER, '"""%s"""\n' % doc]
    for k, v in values:
        lines.append("%s = %s\n" % (k, pprint.pformat(v, width=118, sort_dicts=True)))
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--romfs", required=True)
    ap.add_argument("--ref", action="append", default=[], metavar="LEVEL=PATH")
    ap.add_argument("--out", default=os.path.join(ROOT, "ootmods", "look"))
    a = ap.parse_args(argv)
    refs = {}
    for r in a.ref:
        lvl, _, p = r.partition("=")
        if lvl not in LEVEL_NAMES or not p:
            raise SystemExit("--ref %s: give LEVEL=PATH with LEVEL in %s" % (r, ", ".join(LEVEL_NAMES)))
        refs[lvl] = p
    ctx = Ctx(FolderRomfs(a.romfs), fingerprints={}, strict_fingerprints=False)
    vt = ctx.vanilla(TABLE_REL)
    vt_sha = sha(vt)

    levels = {}
    for lvl in LEVEL_NAMES:
        p = refs.get(lvl)
        if not p:
            continue
        if os.path.isfile(os.path.join(p, "ootmod.json")):
            levels[lvl] = level_from_pack(p, vt_sha)
        elif os.path.isfile(os.path.join(p, "ootmod-install.json")):
            levels[lvl] = level_from_install(p, ctx.dicts)
            levels[lvl]["base"] = None
        elif os.path.isfile(os.path.join(p, "ootmods-look.json")):
            levels[lvl] = level_from_look(p, vt_sha)
        else:
            raise SystemExit("%s: neither ootmod.json, ootmod-install.json nor ootmods-look.json" % p)
        print("level %-6s %3d files, %d extra entries, table %s" % (lvl, len(levels[lvl]["files"]),
                                                                    len(levels[lvl]["extra"]),
                                                                    "compared" if levels[lvl]["table"] else "not compared"))

    rels, status = stage_inputs()
    rels |= navi_inputs()
    rels.add(TABLE_REL)
    for lv in levels.values():
        rels |= set(lv["files"])
    vanilla = {}
    skipped = []
    for rel in sorted(rels):
        if not ctx.exists(rel):
            skipped.append(rel)                 # a new path (only in a reference): nothing to fingerprint
            continue
        b = ctx.vanilla(rel)
        vanilla[rel] = (len(b), sha(b))
        ctx._vanilla.pop(rel, None)             # keep memory flat (the bwav set is large)
        ctx._raw.pop(rel, None)
    set_id = sha(json.dumps(sorted(vanilla.items()), separators=(",", ":")).encode("utf-8"))
    os.makedirs(a.out, exist_ok=True)
    missing = sorted(n for n, why in status.items() if why)
    write_py(os.path.join(a.out, "fingerprints.py"),
             "Vanilla v1.1.1 fingerprints {rel: (decompressed size, sha256)} of the files the look may read.\n\n"
             "STAGES_NOT_COVERED lists stages that were not available when this was generated (their inputs(opts) "
             "beyond\nthe reference files are missing): regenerate after they land.\n",
             [("SET_ID", set_id), ("STAGES_NOT_COVERED", missing), ("VANILLA", vanilla)])
    write_py(os.path.join(a.out, "expected.py"),
             "Selftest expectations per level from the reference packs' decompressed fields.\n\n"
             "LEVELS {level: {'files': {rel: (dec size, dec sha256, entry)}, 'extra': {key: entry},\n"
             "                'table': dec sha256 or None (not compared), 'base': base table dec sha256 or None}}\n",
             [("VANILLA_TABLE", (len(vt), vt_sha)), ("LEVELS", levels)])
    print("fingerprints.py: %d files (set %s), %d new paths skipped" % (len(vanilla), set_id[:12], len(skipped)))
    for n in missing:
        print("not covered: %s" % status[n])
    print("expected.py: levels %s" % ", ".join(levels) or "none")
    return 0


if __name__ == "__main__":
    sys.exit(main())
