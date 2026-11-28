# Look generator: the orchestrator (options -> stages -> shipped files). Part of OoT Remake Mods.
"""build(source, options) -> Result (design section 1.2). No file I/O apart from reading the romfs through Ctx.

1. opts = options.resolve()
2. names = stages.plan(opts); every planned stage is loaded first and its NEEDS checked (MissingDependency before
   any work, so there is never a partial build)
3. each stage: changed |= apply(ctx, opts); every returned rel must have been put() by that stage
4. shipped = {rel in changed: new path, or its bytes differ from vanilla}
The size table is not made here (writer.py).
"""
import time
from dataclasses import dataclass, field

from . import stages as _stages
from .options import LookOptions
from .stage import BASE_NEEDS, Ctx, LookError, MissingDependency, find_missing


@dataclass
class Result:
    files: dict                    # {rel: decompressed bytes} shipped set only
    changed: list                  # sorted rels the shipped set came from
    extra_entries: dict            # {key: (entry, rule, stage)} pack-inner size-table entries
    stages: list                   # stage names that ran, in order
    report: dict                   # {stage: dict} written by the stages, plus "_build" (seconds, peaks)
    options: object                # the ResolvedOptions
    vanilla: object                # the Ctx (vanilla bytes, raw frames, dicts) for the writer
    owners: dict = field(default_factory=dict)   # {rel: [stage, ...]}

    def stages_of(self, rel):
        return list(self.owners.get(rel, ()))


def source_romfs(source):
    """a Source (ootmods.source), a path (open_source), or a romfs object with read()/names() -> the romfs object"""
    if isinstance(source, str):
        from ..source import open_source
        try:
            source = open_source(source)
        except OSError as e:
            raise LookError("build: %s: cannot read the game source: %s" % (source, e)) from None
        except Exception as e:                                   # install.InstallError: not a romfs / game / .nup
            if type(e).__name__ != "InstallError":
                raise
            raise LookError("build: %s" % e) from None
    romfs = getattr(source, "romfs", source)
    if romfs is None:
        raise LookError("build: the game source has no romfs folder")
    if not (hasattr(romfs, "read") and hasattr(romfs, "names")):
        raise LookError("build: %r is not a romfs (needs read() and names())" % (romfs,))
    return romfs


def missing_needs(mods):
    """MissingDependency for the planned stages whose NEEDS (plus stage.BASE_NEEDS, which every build needs: the
    Ctx and the writer use zstandard) cannot be imported, or None. With no stage planned the base packages are
    reported for "build"."""
    pk, who = [], []
    base = find_missing(BASE_NEEDS)
    if base:
        pk += base
        who += [name for name, _ in mods] or ["build"]
    for name, mod in mods:
        for p in find_missing(getattr(mod, "NEEDS", ())):
            pk.append(p)
            who.append(name)
    return MissingDependency(pk, who) if pk else None


def load_stages(names):
    """[(name, module)] for the planned stages; raises StageUnavailable or MissingDependency"""
    try:
        mods = [(n, _stages.load(n)) for n in names]
    except MissingDependency as e:                   # a stage's module-top import: name the base packages too
        base = find_missing(BASE_NEEDS)
        if not base:
            raise
        raise MissingDependency(tuple(e.packages) + tuple(base), tuple(e.stages) + tuple(names)) from None
    miss = missing_needs(mods)
    if miss:
        raise miss
    return mods


def build(source, options=None, report=None, *, ctx=None, fingerprints=None, strict_fingerprints=True,
          measure_memory=False):
    """source: Source / path / romfs object; options: LookOptions (resolved here); report: optional callable(text)
    for progress lines; ctx: an existing Ctx to reuse its vanilla cache (its working set must be empty).
    measure_memory: tracemalloc peak per stage in result.report["_build"]["peak"] (slower)."""
    opts = (options or LookOptions()).resolve()
    names = _stages.plan(opts)
    mods = load_stages(names)
    if ctx is None:
        ctx = Ctx(source_romfs(source), fingerprints=fingerprints, strict_fingerprints=strict_fingerprints)
    elif ctx.files or ctx.owners or ctx.extra_entries or ctx.report:
        raise LookError("build: the given Ctx was already used for a build (its working set is not empty)")
    say = report if callable(report) else (lambda text: None)
    seconds, peaks = {}, {}
    changed = set()
    tm = None
    started = False
    if measure_memory:
        import tracemalloc as tm
        if not tm.is_tracing():
            tm.start()
            started = True
    t_all = time.perf_counter()
    for name, mod in mods:
        say("stage %s" % name)
        if tm:
            tm.reset_peak()
        t = time.perf_counter()
        got = mod.apply(ctx, opts)
        seconds[name] = round(time.perf_counter() - t, 3)
        if tm:
            peaks[name] = tm.get_traced_memory()[1]
        if got is None:
            raise LookError("%s: apply() returned None, not a list of changed paths" % name)
        for rel in got:
            if rel not in ctx.files:
                raise LookError("%s: %s: returned as changed but not in the working set" % (name, rel))
            if name not in ctx.owners.get(rel, ()):
                raise LookError("%s: %s: returned as changed but not put() by this stage" % (name, rel))
            changed.add(rel)
    if started:
        tm.stop()
    shipped = {}
    for rel in sorted(changed):
        data = ctx.files[rel]
        if not ctx.exists(rel) or data != ctx.vanilla(rel):
            shipped[rel] = data
    rep = dict(ctx.report)
    rep["_build"] = {"seconds": seconds, "total_seconds": round(time.perf_counter() - t_all, 3), "peak": peaks}
    return Result(files=shipped, changed=sorted(changed), extra_entries=dict(ctx.extra_entries), stages=list(names),
                  report=rep, options=opts, vanilla=ctx,
                  owners={rel: list(v) for rel, v in ctx.owners.items()})


def features(opts, stage_names=None):
    """the data features a build with these options carries (design section 2.5), sorted"""
    o = opts.resolve()
    names = set(_stages.plan(o) if stage_names is None else stage_names)
    out = set()
    if o.look:
        out |= {"look", "eyes"}
        if o.aura == "always" and "aura_prop" not in names:
            out.add("aura_always")
    if "aura_prop" in names:
        out.add("aura_prop")
    if o.glow == "low":
        out.add("glow_prop")
    elif o.glow == "always":
        out.add("glow_always")
    if o.navi != "game" and o.navi_preset is not None:
        out.add("navi:%s" % o.navi)
    return sorted(out)
