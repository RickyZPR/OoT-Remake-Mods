# Look generator: the ladder selftest against the hand-built Dark Link packs (expected.py). Part of OoT Remake Mods.
"""python -m ootmods.look selftest (design section 4).

Rungs (expected.LEVELS holds each reference's decompressed size/sha256 and entries):
  v2, v3, v4, v4.1     look on, upto at that level
  v4.2                 the defaults (look on, aura always, glow off, navi auto)
  probe2               look on, aura low, glow low, glowfix s5; aura off must build the same files
  probe3               probe2 with glowfix flare (an installed reference: files and entries, no table)
  probe4               probe2 with glowfix slash (an installed reference: files and entries, no table)
  v2.1                 look 2.1: aura low, glow low, glowfix slash, items and child on (the reference is this
                       generator's own build, kept as a regression guard: the in-game look is not yet confirmed)
Every rung above except v2.1 pins items and child off (the 2.1 parts did not exist in those references).
Checks without a reference (items and child off unless named):
  items-only           the defaults with items on: the files differing from v4.2 are exactly stages/items.py's
                       OUTPUTS, the models keep their vanilla length, in ActorInfo only the Deku Shield row
                       differs (FmdbName), and the new ModelInfo has its extra size-table entry
  child-only           the defaults with child on (glow off, so no Kokiri Sword glow): the files differing from v4.2
                       are exactly stages/dl_child.py's OUTPUTS and the child models keep their vanilla length
  glow-always          look on, aura low, glow always, glowfix s5: only the Weapon_Sword_Master pack differs from
                       probe2, inside it only the root AINB, inside that only N4's 4-byte FalseValue (re-read
                       0 -> 1); the pack's entry equals probe2's (same size, pack rule)
  lookoff-glow         look off, glow always (glowfix slash): exactly two files, probe4's vsetb and the game's
                       Weapon_Sword_Master pack with only that AINB value changed (glow low needs the look)
  lookoff-navi         look off, navi red: navi.apply(TEST_PRESETS["red-v42"]) on the vanilla inputs
Each rung builds, prepares the vanilla-host table and the frames (writer.prepare: every frame is decompressed again),
and compares DECOMPRESSED bytes only. A line is exact, tolerant (textures and voice, section 4.2; never with
strict) or FAIL. A rung whose stages are not all available is "unavailable", not failed.
"""
import hashlib
import math
import os
import time

from . import stages as _stages
from . import writer
from .build import build
from .options import LookOptions
from .stage import PACK_SWORD_MASTER, Ctx, LookError, MissingDependency

OFF21 = dict(items=False, child=False)          # the 2.1 parts, off for the references made before them
RUNGS = {
    "v2": dict(OFF21, upto="v2"),
    "v3": dict(OFF21, upto="v3"),
    "v4": dict(OFF21, upto="v4"),
    "v4.1": dict(OFF21, upto="v4.1"),
    "v4.2": dict(OFF21),
    "probe2": dict(OFF21, aura="low", glow="low", glowfix="s5"),
    "probe3": dict(OFF21, aura="low", glow="low", glowfix="flare"),
    "probe4": dict(OFF21, aura="low", glow="low", glowfix="slash"),
    "v2.1": dict(aura="low", glow="low", glowfix="slash", items=True, child=True),
}
CHECKS = {
    "glow-always": dict(OFF21, aura="low", glow="always", glowfix="s5"),
    "lookoff-glow": dict(OFF21, look=False, glow="always", glowfix="slash"),
    "lookoff-navi": dict(OFF21, look=False, navi="red"),
    "items-only": dict(items=True, child=False),
    "child-only": dict(items=False, child=True),
}
PART_CHECKS = {"items-only": "items", "child-only": "dl_child"}     # check -> the stage whose OUTPUTS may differ
ORDER = tuple(RUNGS) + tuple(CHECKS)
SWORD_AINB = "AI/Weapon_Sword_Master.root.ainb"
VSETB_SWORD = "Effect/Weapon_Sword_Master.Nin_Ounce_NVN2.vsetb.byml.zs"


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def tolerant_class(rel):
    if ".bntx" in rel:
        return "texture"
    if rel.endswith((".bars.zs", ".bwav")):
        return "voice"
    return None


def options_for(name):
    return LookOptions(**(RUNGS[name] if name in RUNGS else CHECKS[name])).resolve()


def unavailable(opts):
    """the stage-unavailable reasons for these options ({} when every planned stage loads). A missing pip package
    is not "unavailable": MissingDependency propagates (the CLI exits 3)."""
    out = {}
    for n in _stages.plan(opts):
        try:
            _stages.load(n)
        except MissingDependency:
            raise
        except LookError as e:
            out[n] = str(e)
    return out


def _load_expected():
    try:
        from . import expected
    except ImportError:
        return None
    return expected


def _ref_dec(folder, rel, dicts):
    from .lib import zs
    p = os.path.join(folder, "romfs", *rel.split("/"))
    if not os.path.isfile(p):
        return None
    with open(p, "rb") as f:
        raw = f.read()
    return zs.decompress(raw, dicts) if rel.endswith(".zs") else raw


def texture_compare(ours, ref, min_psnr=45.0, max_abs=8):
    """section 4.2 decoded comparison of two BNTX files -> list of problems (empty = pass)"""
    import numpy as np
    from .lib import bntx, tex
    probs = []
    a, b = bntx.load(ours), bntx.load(ref)
    if len(a["textures"]) != len(b["textures"]):
        return ["texture count %d != %d" % (len(a["textures"]), len(b["textures"]))]
    for ta, tb in zip(a["textures"], b["textures"]):
        la, lb = tex.mip_layout(ta), tex.mip_layout(tb)
        if [(m["start"], m["size"]) for m in la] != [(m["start"], m["size"]) for m in lb]:
            probs.append("%s: mip layout differs" % ta["name"])
            continue
        for ma, mb in zip(la, lb):
            x = tex.decode_level(ours, ma).astype(np.int32)
            y = tex.decode_level(ref, mb).astype(np.int32)
            d = np.abs(x - y)
            mse = float((d.astype(np.float64) ** 2).mean())
            psnr = math.inf if mse == 0 else 10 * math.log10(255.0 ** 2 / mse)
            if psnr < min_psnr or int(d.max()) > max_abs:
                probs.append("%s mip %d: PSNR %.1f dB, max diff %d" % (ta["name"], ma["level"], psnr, int(d.max())))
    return probs


class Rung:
    def __init__(self, name):
        self.name = name
        self.status = "pass"
        self.lines = []             # (verdict, rel, note)
        self.notes = []
        self.seconds = 0.0
        self.peak = 0

    def add(self, verdict, rel, note=""):
        self.lines.append((verdict, rel, note))
        if verdict == "FAIL":
            self.status = "fail"

    def fail(self, note):
        self.add("FAIL", "-", note)

    def counts(self):
        c = {"exact": 0, "tolerant": 0, "FAIL": 0}
        for v, _, _ in self.lines:
            c[v] = c.get(v, 0) + 1
        return c


def _compare_level(r, result, prep, exp, strict, ref_folder, dicts):
    files = result.files
    ef = exp["files"]
    for rel in sorted(set(ef) - set(files)):
        r.add("FAIL", rel, "missing (the reference ships it)")
    for rel in sorted(set(files) - set(ef)):
        r.add("FAIL", rel, "extra (the reference does not ship it)")
    ent = {e.rel: e.entry for e in prep.entries if e.source != "extra"}
    voice_ours, voice_ref = {}, {}
    for rel in sorted(set(files) & set(ef)):
        size, sha, entry = ef[rel]
        d = files[rel]
        bad_entry = entry != ent.get(rel)
        if len(d) == size and _sha(d) == sha:
            if bad_entry:
                r.add("FAIL", rel, "bytes exact, entry %s != reference %s" % (ent.get(rel), entry))
            else:
                r.add("exact", rel)
            continue
        cls = tolerant_class(rel)
        note = "%d bytes sha %s, reference %d bytes sha %s" % (len(d), _sha(d)[:12], size, sha[:12])
        if strict or cls is None or len(d) != size:
            r.add("FAIL", rel, note + ("" if cls is None or strict else " (size differs)"))
            continue
        if bad_entry:
            r.add("FAIL", rel, "entry %s != reference %s" % (ent.get(rel), entry))
            continue
        ref = _ref_dec(ref_folder, rel, dicts) if ref_folder else None
        if ref is None or _sha(ref) != sha:
            r.add("tolerant", rel, "%s (no reference)" % cls)
        elif cls == "texture":
            probs = texture_compare(d, ref)
            r.add("FAIL" if probs else "tolerant", rel, "; ".join(probs[:3]) or "texture decode within 4.2 limits")
        else:
            voice_ours[rel], voice_ref[rel] = d, ref
            r.add("tolerant", rel, "voice (checked as a group)")
    if voice_ours:
        try:
            from .stages import voice
            probs = voice.tolerance(voice_ours, voice_ref)
        except (ImportError, AttributeError) as e:
            probs = ["voice tolerance check not available: %s" % e]
        if probs:
            r.fail("voice: " + "; ".join(probs[:3]))
    ours_x = {e.key: e.entry for e in prep.entries if e.source == "extra"}
    want_x = {k.rsplit(".zs", 1)[0] if k.endswith(".zs") else k: v for k, v in exp["extra"].items()}
    if ours_x != want_x:
        r.fail("extra entries %s != reference %s" % (ours_x, want_x))
    else:
        r.add("exact", "(extra entries)", "%d" % len(ours_x))
    if exp.get("table"):
        t = _sha(prep.table.dump())
        if t == exp["table"]:
            r.add("exact", writer.TABLE_REL, "size table")
        else:
            r.add("FAIL", writer.TABLE_REL, "size table dec sha %s, reference %s" % (t[:12], exp["table"][:12]))
    if exp.get("base") and prep.table_info.get("base_dec_sha256") != exp["base"]:
        r.fail("base table %s != reference %s" % (prep.table_info.get("base_dec_sha256", "")[:12], exp["base"][:12]))


AINB_NODE = "QuerySelectS32ByBool"      # design 2.1 / 4.1 step 4: node N4, FalseValue 0 -> 1
AINB_NODE_INDEX = 4
AINB_INPUT = "FalseValue"


def ainb_always_problems(old, new):
    """design 4.1 step 4: the AINBs differ only in the 4-byte FalseValue of N4, which reads back 0 -> 1"""
    from .lib.ainb import Ainb, AinbError
    if len(old) != len(new):
        return ["AINB size %d -> %d" % (len(old), len(new))]
    try:
        a, b = Ainb(old), Ainb(new)
        if a.find(AINB_NODE) != [AINB_NODE_INDEX] or b.find(AINB_NODE) != [AINB_NODE_INDEX]:
            return ["%s not found once at node %d" % (AINB_NODE, AINB_NODE_INDEX)]
        ia, ib = a.inputs(AINB_NODE_INDEX, 0), b.inputs(AINB_NODE_INDEX, 0)
    except (AinbError, ValueError, IndexError) as e:
        return ["AINB does not read back: %s" % e]
    fa = [p for p in ia if p["name"] == AINB_INPUT]
    fb = [p for p in ib if p["name"] == AINB_INPUT]
    if len(fa) != 1 or len(fb) != 1:
        return ["%d / %d %s inputs" % (len(fa), len(fb), AINB_INPUT)]
    probs = []
    if (fa[0]["value"], fb[0]["value"]) != (0, 1):
        probs.append("%s %d -> %d, expected 0 -> 1" % (AINB_INPUT, fa[0]["value"], fb[0]["value"]))
    pos = fa[0]["pos"]
    diff = [i for i in range(len(old)) if old[i] != new[i]]
    if not diff or any(not pos <= i < pos + 4 for i in diff):
        probs.append("bytes changed outside the 4-byte %s at %#x: %s" % (AINB_INPUT, pos, [hex(i) for i in diff[:6]]))
    others = [(p["name"], p["value"]) for p in ia if p["name"] != AINB_INPUT]
    if others != [(p["name"], p["value"]) for p in ib if p["name"] != AINB_INPUT]:
        probs.append("other inputs of node %d changed" % AINB_NODE_INDEX)
    return probs


def part_check(r, name, base, res, prep):
    """items-only / child-only against the v4.2 build (see the module doc)"""
    from .lib import byml, rsdb
    from .stage import ACTORINFO
    mod = _stages.load(PART_CHECKS[name])
    want = sorted(set(mod.OUTPUTS))
    d = _diff_rels(base.files, res.files)
    r.add("exact" if d == want else "FAIL", "(files differing from v4.2)",
          "%d = %s OUTPUTS" % (len(d), mod.NAME) if d == want
          else "extra %s, missing %s" % (sorted(set(d) - set(want))[:4], sorted(set(want) - set(d))[:4]))
    van = res.vanilla
    grown = [rel for rel in want if rel.startswith("Model/") and van.exists(rel)
             and len(res.files.get(rel, b"")) != len(van.vanilla(rel))]
    r.add("FAIL" if grown else "exact", "(model lengths)", "changed: %s" % grown[:3] if grown else "vanilla")
    if name == "items-only":
        a, b = rsdb.Rows(base.files[ACTORINFO]), rsdb.Rows(res.files[ACTORINFO])
        rows = sorted(rid for rid in b.byid if rid not in a.byid or not byml.same(a.byid[rid], b.byid[rid]))
        row = mod.DEKU["row"]
        ok = rows == [row] and {k for k in b.row(row) if not byml.same(b.row(row).get(k), a.row(row).get(k))}             == {"FmdbName"} and b.row(row)["FmdbName"] == mod.DEKU["dark"]
        r.add("exact" if ok else "FAIL", ACTORINFO, "only %s FmdbName" % row if ok else "rows differing: %s" % rows[:4])
        extra = {e.key: e.entry for e in prep.entries if e.source == "extra"}
        key = mod.DEKU["mi_new"]
        r.add("exact" if extra.get(key) == mod.EXTRA_ENTRY else "FAIL", "(extra entry)",
              "%s %s" % (key, extra.get(key)))


def _boundary_eps():
    try:
        from .lib import dsp
        return dsp.BOUNDARY_EPS
    except ImportError:                 # numpy missing: the voice stage did not run either
        return 1e-9


def _diff_rels(a, b):
    return sorted(rel for rel in set(a) | set(b) if a.get(rel) != b.get(rel))


def run(romfs, levels=None, *, refs=None, strict=False, log=print, keep=None, fingerprints=None,
        strict_fingerprints=True, measure_memory=True):
    """romfs: Source / path / romfs object; levels: names from ORDER (default all); refs {level: reference folder}
    for the decoded texture / voice comparison. -> {name: Rung}"""
    say = log if callable(log) else (lambda text: None)
    exp_mod = _load_expected()
    names = list(levels or ORDER)
    for n in names:
        if n not in ORDER:
            raise LookError("selftest: unknown level %r (choose from %s)" % (n, ", ".join(ORDER)))
    refs = refs or {}
    out = {}
    cache = {}

    def get(name, opts):
        key = repr(sorted(opts.as_dict().items()))
        if key not in cache:
            t = time.perf_counter()
            res = build(romfs, opts, fingerprints=fingerprints, strict_fingerprints=strict_fingerprints,
                        measure_memory=measure_memory)
            prep = writer.prepare(res, "vanilla")
            peak = max(res.report["_build"]["peak"].values() or [0])
            cache[key] = (res, prep, round(time.perf_counter() - t, 2), peak)
        return cache[key]

    for name in names:
        r = Rung(name)
        out[name] = r
        opts = options_for(name)
        miss = unavailable(opts)
        need = []
        if name == "glow-always" or name == "lookoff-glow":
            need = [options_for("probe2")] if name == "glow-always" else []
        elif name in PART_CHECKS:
            need = [options_for("v4.2")]
        for o in need:
            miss.update(unavailable(o))
        if miss:
            r.status = "unavailable"
            r.notes = ["%s" % why for why in miss.values()]
            say("%-12s unavailable: %s" % (name, "; ".join(sorted(miss))))
            continue
        try:
            res, prep, secs, peak = get(name, opts)
            r.seconds, r.peak = secs, peak
            near = res.report.get("voice", {}).get("boundary")
            if near:                    # design 4.2: gains within 1e-9 of a rounding boundary may differ on other CPUs
                r.notes.append("voice clips near a gain rounding boundary: %s" % (near,))
                say("%-12s note: %d voice clip(s) within %s of a gain rounding boundary: %s"
                    % (name, len(near), _boundary_eps(), ", ".join(str(x) for x in near[:8])))
            if name in RUNGS:
                if exp_mod is None or name not in exp_mod.LEVELS:
                    r.status = "unavailable"
                    r.notes = ["no expected.LEVELS[%r] (run tools/look_fingerprints.py with its reference)" % name]
                    say("%-12s unavailable: no expectation" % name)
                    continue
                _compare_level(r, res, prep, exp_mod.LEVELS[name], strict, refs.get(name), res.vanilla.dicts)
                if name == "probe2":
                    alt = options_for("probe2").validate()
                    off = LookOptions(**dict(alt.as_dict(), aura="off")).resolve()
                    res2 = get("probe2-aura-off", off)[0]
                    d = _diff_rels(res.files, res2.files)
                    r.add("FAIL" if d else "exact", "(aura off = aura low)", ", ".join(d[:3]))
            elif name == "glow-always":
                base = get("probe2", options_for("probe2"))[0]
                d = _diff_rels(base.files, res.files)
                if d != [PACK_SWORD_MASTER]:
                    r.fail("files differing from probe2: %s (only %s may)" % (d[:5], PACK_SWORD_MASTER))
                else:
                    from .lib import sarc
                    a = sarc.read(base.vanilla.vanilla(PACK_SWORD_MASTER) if PACK_SWORD_MASTER not in base.files
                                  else base.files[PACK_SWORD_MASTER])
                    b = sarc.read(res.files[PACK_SWORD_MASTER])
                    inner = _diff_rels(a, b)
                    if inner != [SWORD_AINB]:
                        r.add("FAIL", PACK_SWORD_MASTER, "inner files differing: %s" % inner)
                    else:
                        probs = ainb_always_problems(a[SWORD_AINB], b[SWORD_AINB])
                        r.add("FAIL" if probs else "exact", SWORD_AINB,
                              "; ".join(probs) or "only %s N%d %s 0 -> 1" % (AINB_NODE, AINB_NODE_INDEX, AINB_INPUT))
                    pp = exp_mod.LEVELS.get("probe2", {}).get("files", {}).get(PACK_SWORD_MASTER) if exp_mod else None
                    ent = {e.rel: e.entry for e in prep.entries if e.source != "extra"}.get(PACK_SWORD_MASTER)
                    if pp is None:
                        r.add("FAIL" if strict else "tolerant", "(pack entry)",
                              "no probe2 expectation for %s" % PACK_SWORD_MASTER)
                    else:
                        # same size as probe2's pack, so the pack rule must give probe2's entry
                        ok = len(res.files[PACK_SWORD_MASTER]) == pp[0] and ent == pp[2]
                        r.add("exact" if ok else "FAIL", "(pack entry)",
                              "" if ok else "%d bytes entry %s, probe2 pack %d bytes entry %s"
                              % (len(res.files[PACK_SWORD_MASTER]), ent, pp[0], pp[2]))
            elif name == "lookoff-glow":
                want = exp_mod.LEVELS.get("probe4", {}).get("files", {}).get(VSETB_SWORD) if exp_mod else None
                if sorted(res.files) != sorted((VSETB_SWORD, PACK_SWORD_MASTER)):
                    r.fail("ships %s, expected only %s and %s" % (sorted(res.files)[:5], VSETB_SWORD,
                                                                  PACK_SWORD_MASTER))
                else:
                    if want is None:
                        r.add("FAIL" if strict else "tolerant", VSETB_SWORD, "no probe4 expectation to compare with")
                    else:
                        d = res.files[VSETB_SWORD]
                        ok = (len(d), _sha(d)) == tuple(want[:2])
                        r.add("exact" if ok else "FAIL", VSETB_SWORD, "" if ok else "differs from probe4's vsetb")
                    from .lib import sarc
                    a = sarc.read(res.vanilla.vanilla(PACK_SWORD_MASTER))
                    b = sarc.read(res.files[PACK_SWORD_MASTER])
                    inner = _diff_rels(a, b)
                    if inner != [SWORD_AINB]:
                        r.add("FAIL", PACK_SWORD_MASTER, "inner files differing from the game's: %s" % inner)
                    else:
                        probs = ainb_always_problems(a[SWORD_AINB], b[SWORD_AINB])
                        r.add("FAIL" if probs else "exact", SWORD_AINB,
                              "; ".join(probs) or "only %s N%d %s 0 -> 1" % (AINB_NODE, AINB_NODE_INDEX, AINB_INPUT))
            elif name in PART_CHECKS:
                base = get("v4.2", options_for("v4.2"))[0]
                part_check(r, name, base, res, prep)
            elif name == "lookoff-navi":
                from . import navi
                p = navi.TEST_PRESETS["red-v42"]
                ctx = Ctx(res.vanilla.romfs, fingerprints=res.vanilla.fingerprints,
                          strict_fingerprints=res.vanilla.strict_fingerprints)
                v = {rel: ctx.vanilla(rel) for rel in navi.inputs(p)}
                van = dict(v)
                navi.apply(v, p)
                want = {rel: b for rel, b in v.items() if van.get(rel) != b}
                d = _diff_rels(want, res.files)
                r.add("FAIL" if d else "exact", "(navi red-v42 on vanilla)",
                      ("differs: %s" % d[:4]) if d else "%d files" % len(want))
            if keep:
                writer.write(res, os.path.join(keep, name), "vanilla", log=None,
                             remove=lambda p: os.replace(p, p + ".old-%d" % time.time_ns()) or "moved")
        except MissingDependency:
            raise
        except LookError as e:
            r.fail(str(e))
        c = r.counts()
        say("%-12s %-11s %d exact, %d tolerant, %d failed  (%.1f s, peak %.0f MB)"
            % (name, r.status, c["exact"], c["tolerant"], c["FAIL"], r.seconds, r.peak / 1e6))
        for v, rel, note in r.lines:
            if v != "exact":
                say("    %-8s %s %s" % (v, rel, note))
    return out


def summary(rungs):
    """(failed names, unavailable names)"""
    return ([n for n, r in rungs.items() if r.status == "fail"],
            [n for n, r in rungs.items() if r.status == "unavailable"])
