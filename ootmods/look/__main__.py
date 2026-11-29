# Look generator command line: build, plan, selftest. Part of OoT Remake Mods.
"""python -m ootmods.look {build,plan,selftest} (design section 1.6).

  build    --romfs <romfs | game folder | .nup> --out <mods dir> [--host longshot|eden|vanilla] [--host-root DIR]
           [--mods-json FILE] [--look on|off] [--aura off|always|low] [--glow off|always|low]
           [--navi auto|game|red|...] [--items on|off] [--child on|off] [--supersede] [--companions-off]
           [--dry-run]
  plan     the same options: every stage with run/skip and why, availability and inputs (no build)
  selftest --romfs <romfs> [--ref LEVEL=PATH ...] [--level L ...] [--strict] [--keep DIR]

Exit codes: 0 ok, 1 build or check error (LookError), 2 bad options, 3 a pip package is missing (re-run through the
port builder's Python, or another installed Python that has the packages, when there is one). selftest gives 1 for a failed rung, and also for an unavailable one with
--strict or when the rungs are named with --level. build with every option off removes our folder (design 1.5).
"""
import argparse
import os
import subprocess
import sys

from . import stages as _stages
from .options import AURA, GLOW, GLOWFIX, LEVELS, NAVI, OptionError, parse
from .stage import LookError, MissingDependency

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HELPER_ENV = "OOTMODS_HELPER"


def _options_args(p):
    p.add_argument("--look", choices=("on", "off"))
    p.add_argument("--aura", choices=AURA)
    p.add_argument("--glow", choices=GLOW)
    p.add_argument("--navi", choices=NAVI)
    p.add_argument("--items", choices=("on", "off"), help="his other items dark grey (needs the look)")
    p.add_argument("--child", choices=("on", "off"), help="young Link dark too (needs the look)")
    p.add_argument("--glowfix", choices=GLOWFIX, help=argparse.SUPPRESS)
    p.add_argument("--upto", choices=LEVELS, help=argparse.SUPPRESS)
    p.add_argument("--experimental", action="store_const", const=True, default=None, help=argparse.SUPPRESS)


def parser():
    ap = argparse.ArgumentParser(prog="python -m ootmods.look", description="OoT Mods look generator")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="build the Look folder")
    b.add_argument("--romfs", required=True)
    b.add_argument("--out", required=True, help="the mods folder the Look folder goes into")
    b.add_argument("--host", choices=("longshot", "eden", "vanilla"), default="vanilla")
    b.add_argument("--host-root")
    b.add_argument("--mods-json", help="Longshot's list of mods (default: in a Longshot game folder, the one its "
                   "game reads; elsewhere none is changed); the look's entry goes before the mods made on top of it "
                   "there")
    b.add_argument("--supersede", action="store_true")
    b.add_argument("--companions-off", action="store_true", help="turn off a mod made on top of the look "
                   "(Nightmare, Longshot) that does not fit it, or that a removal would leave without it")
    b.add_argument("--dry-run", action="store_true")
    _options_args(b)
    p = sub.add_parser("plan", help="list the stages these options run")
    p.add_argument("--romfs")
    _options_args(p)
    s = sub.add_parser("selftest", help="rebuild the reference Dark Link packs and compare")
    s.add_argument("--romfs", required=True)
    s.add_argument("--ref", action="append", default=[], metavar="LEVEL=PATH")
    s.add_argument("--level", action="append")
    s.add_argument("--strict", action="store_true")
    s.add_argument("--keep")
    return ap


def _opts(a):
    return parse(a)


def cmd_plan(a):
    opts = _opts(a).resolve()
    for r in opts.reasons:
        print("note: %s" % r)
    rows = _stages.explain(opts)
    av = _stages.availability()
    if a.romfs:
        from .build import source_romfs
        from .stage import Ctx
        Ctx(source_romfs(a.romfs), fingerprints={}, strict_fingerprints=False)      # a romfs with the dictionaries
    print("options: %s" % ", ".join("%s=%s" % kv for kv in sorted(opts.as_dict().items())))
    print("%d stages, %d run:" % (len(rows), sum(1 for _, runs, _ in rows if runs)))
    for i, (name, runs, why) in enumerate(rows, 1):
        state = "available" if av[name] is None else "NOT AVAILABLE (%s)" % av[name].split(": ", 1)[-1]
        n_in = ""
        if av[name] is None:
            try:
                n_in = ", %d inputs" % len(_stages.inputs(_stages.load(name), opts))
            except LookError:
                pass
        print("%2d %-12s %-4s %s  [%s%s]" % (i, name, "run" if runs else "skip", why, state, n_in))
    from .build import features
    print("features: %s" % (", ".join(features(opts)) or "none"))
    return 0


def _longshot_list(a):
    """(Longshot's list of mods for this build, a check that a game which reads it runs now), for --host longshot;
    the game folder is --host-root, else the one above --out. --mods-json when given. Else, in a Longshot game
    folder (bin\\longshot.exe), the list its game reads, as the window finds it (targets.look_mods_json); '' in a
    Hookshot or ReLink game folder, whose port keeps no list; and None in a folder with no port's game in it: the
    list a launcher-started Longshot reads is then only read (hosttable.default_mods_json), never written. Other
    hosts, or without the port's helpers: (--mods-json, None)."""
    if a.host != "longshot":
        return a.mods_json, None
    try:
        from .. import ports
        from ..targets import Hookshot, list_busy, look_mods_json
    except ImportError:
        return a.mods_json, None
    folder = os.path.abspath(a.host_root or os.path.dirname(os.path.abspath(a.out)))
    port = ports.find(folder)
    copy = Hookshot(folder, port=port)
    if a.mods_json is not None:
        path = a.mods_json
    elif port is None or (port is ports.LONGSHOT and not os.path.isfile(os.path.join(folder, "bin", port.exe))):
        return None, None
    else:
        path = look_mods_json(copy)
    return path, ((lambda: list_busy(copy, path)) if path else None)


def cmd_build(a):
    from . import place, writer
    from .build import build
    opts = _opts(a).resolve()
    for r in opts.reasons:
        print("note: %s" % r)
    mods_json, busy = _longshot_list(a)
    if place.all_off(opts):                     # design 1.5: everything off removes our folder instead
        folder = os.path.join(os.path.abspath(a.out), writer.NAME)
        if a.dry_run:
            print("dry run: everything is off, would remove %s (only when it carries our stamp)" % folder)
            return 0
        what = writer.remove_folder(a.out, host=a.host, host_root=a.host_root, mods_json=mods_json,
                                    companions_off=a.companions_off, log=print)
        print("everything is off: %s" % ("%s %s" % (what, folder) if what else "no Look folder in %s" % a.out))
        return 0
    res = build(a.romfs, opts, report=print)
    rep = writer.write(res, a.out, a.host, host_root=a.host_root, mods_json=mods_json, supersede=a.supersede,
                       dry_run=a.dry_run, log=print, companions_off=a.companions_off, busy=busy)
    print("%s%s: %d files, %d size-table entries raised, table %s"
          % ("dry run, would write " if a.dry_run else "", rep.folder, len(rep.files), len(rep.table_changes),
             rep.table_dec_sha256[:12]))
    if rep.refused:
        print("refused: %s" % ", ".join(rep.refused))
        return 1
    return 0


def cmd_selftest(a):
    from . import selftest
    refs = {}
    for r in a.ref:
        lvl, _, p = r.partition("=")
        if not p:
            raise OptionError("--ref %s: give LEVEL=PATH" % r)
        refs[lvl] = p
    rungs = selftest.run(a.romfs, a.level, refs=refs, strict=a.strict, keep=a.keep)
    failed, unavail = selftest.summary(rungs)
    print("selftest: %d passed, %d failed, %d unavailable" % (len(rungs) - len(failed) - len(unavail), len(failed),
                                                              len(unavail)))
    if unavail and (a.strict or a.level):       # a rung asked for by name, or every rung with --strict, must run
        print("selftest: unavailable rungs count as failed with %s: %s"
              % ("--strict" if a.strict else "--level", ", ".join(unavail)))
        return 1
    return 1 if failed else 0


def _helper_rerun(argv):
    if os.environ.get(HELPER_ENV):
        return None
    try:
        from ..targets import LOOK_PACKAGES, helper_flags, helper_python
        py = helper_python(LOOK_PACKAGES)
        flags = helper_flags(py) if py else []
    except Exception:                       # noqa: BLE001 - no helper known: report the missing package
        return None
    if not py or not os.path.isfile(py) or os.path.normcase(os.path.abspath(py)) == \
            os.path.normcase(os.path.abspath(sys.executable)):
        return None
    # (an installed Python runs with -E alone, which puts the current folder first in sys.path: it is taken out
    # before anything else is imported)
    code = ("import sys;sys.path[:]=[p for p in sys.path if p];import runpy;sys.path.insert(0,sys.argv[1]);"
            "sys.argv=['ootmods.look']+sys.argv[2:];runpy.run_module('ootmods.look',run_name='__main__',alter_sys=True)")
    env = dict(os.environ, **{HELPER_ENV: "1"})
    return subprocess.call([py] + flags + ["-X", "utf8", "-B", "-c", code, ROOT] + list(argv), env=env)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    try:
        a = parser().parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    try:
        return {"plan": cmd_plan, "build": cmd_build, "selftest": cmd_selftest}[a.cmd](a)
    except MissingDependency as e:
        print("error: %s" % e, file=sys.stderr)
        rc = _helper_rerun(argv)
        return 3 if rc is None else rc
    except OptionError as e:
        print("error: %s" % e, file=sys.stderr)
        return 2
    except LookError as e:
        print("error: %s" % e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
