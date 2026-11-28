# Look generator: compress like the game and write the ONE Look folder (table, MANIFEST, SIZES, stamp). Part of OoT Remake Mods.
"""writer.write(result, dest_mods_dir, host) -> WriteReport (design section 1.3, stamp features section 2.5).

prepare() does everything that needs no disk: entries (entries.py), the host's table (hosttable.py), compression in a
thread pool with the frame checks (every frame decompressed again and compared). write() then stages the folder in
<dest>/.ootmods-staging/<name>/, swaps it in (an old folder of ours is renamed aside and recycled; a folder of that
name without our stamp is refused) and removes the empty staging folder (Eden would list it as a mod). When staging,
turning a superseded mod off or the swap fails, the superseded mods are renamed back on, the unpublished staging
folder is removed and the old folder (if any) stays in place. Every rel must stay inside the folder (stage.check_rel).

Hooks for the GUI and tests: disable(mod) turns a superseded DarkLink/Nightmare off (default: hosttable.disable,
the GUI passes the copy's switch); remove(path) gets rid of the old folder (default: the Recycle Bin, rmtree when
not on Windows). dry_run writes nothing and refuses nothing (refusals are in the report).
"""
import hashlib
import json
import os
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from . import entries as _entries
from . import hosttable
from .lib import zs
from .lib.restbl import Restbl
from .stage import BASE_NEEDS, LookError, check_rel, require

NAME = "OoT Mods - Look"
STAMP = "ootmods-look.json"
STAMP_KIND = "ootmods-look"
SUPERSEDED = list(hosttable.SUPERSEDED)
STAGING = ".ootmods-staging"
TABLE_REL = _entries.TABLE_REL
FORMAT = 1
LIBS = ("zstandard", "numpy", "Pillow", "astc_encoder", "texture2ddecoder")
LIB_DISTS = {"astc_encoder": "astc-encoder-py"}       # the pip distribution behind a module name


def _sha(b):
    return hashlib.sha256(b).hexdigest()


@dataclass
class Prepared:
    host: str
    name: str
    entries: list                       # [entries.Entry]
    table: object                       # Restbl we ship
    table_info: dict                    # hosttable.table_for info
    table_raw: bytes                    # compressed table (None when not compressed)
    files: dict                         # {rel: compressed or raw bytes} (empty when not compressed)
    vanilla_info: dict                  # {rel: (dec size, dec sha) or None for a new path}
    refuse: list = field(default_factory=list)      # [HostMod]
    disable: list = field(default_factory=list)     # [HostMod]
    warnings: list = field(default_factory=list)
    mods: list = field(default_factory=list)        # hosttable.scan


@dataclass
class WriteReport:
    folder: str                         # the final folder (not written on a dry run)
    host: str
    dry_run: bool
    files: list                         # shipped rels
    entries: list                       # [entries.Entry]
    table_changes: list                 # [(key, old, new)] raised over the host's base
    table_dec_sha256: str
    warnings: list
    refused: list                       # names that block the write (dry run only; a real write raises)
    disabled: list                      # [(name, new path)]
    replaced: str = None                # what happened to the old folder ("recycled", "removed", None)
    stamp: dict = None
    seconds: float = 0.0


# ------------------------------------------------------------------ prepare (no disk writes)
def vanilla_table(ctx):
    return Restbl.parse(ctx.vanilla(TABLE_REL))


def _compress_one(rel, dec, raw_ref, dicts):
    """(rel, bytes on disk): compress like the game and check the frame; raw (bwav) files are kept as they are"""
    if not rel.endswith(".zs"):
        return rel, dec
    if raw_ref is not None:
        out = zs.compress_like(dec, raw_ref, dicts)
        if not zs.frame_ok(out, raw_ref):
            raise LookError("writer: %s: the compressed frame breaks the game's frame rules" % rel)
    else:
        did = zs.dict_id_for_new(rel)
        out = zs.compress(dec, did, dicts)
        h = zs.parse_header(out)
        if h.dict_id != did or h.content_size != len(dec) or h.checksum:
            raise LookError("writer: %s: the new frame has dict %d / size %d, expected dict %d / size %d"
                            % (rel, h.dict_id, h.content_size, did, len(dec)))
    if zs.decompress(out, dicts) != dec:
        raise LookError("writer: %s: the compressed file does not decompress back to the built bytes" % rel)
    return rel, out


def prepare(result, host, dest_mods_dir=None, *, others=None, host_root=None, mods_json=None, name=NAME,
            supersede=False, compress=True, threads=None):
    """entries, table, compressed files and the winner check for result on a host kind. others: [(name, Restbl or
    path)] foreign tables to merge (eden); None = scan dest_mods_dir for the enabled folders' tables."""
    if host not in hosttable.KINDS:
        raise LookError("writer: unknown host kind %r (choose from %s)" % (host, ", ".join(hosttable.KINDS)))
    require(BASE_NEEDS, ("writer",))
    for rel in result.files:
        check_rel(rel, "writer")
    ctx = result.vanilla
    vt = vanilla_table(ctx)
    van = {}

    def vanilla_of(rel):
        if rel not in van:
            van[rel] = ctx.vanilla(rel) if ctx.exists(rel) else None
        return van[rel]

    ents = _entries.compute(result.files, vanilla_of, vt, lambda: ctx.names(""), result.extra_entries)
    vinfo = {}
    for rel in result.files:
        v = vanilla_of(rel)
        vinfo[rel] = None if v is None else (len(v), _sha(v))

    mods, refuse, disable, warns = [], [], [], []
    if dest_mods_dir and host != "vanilla":
        if host_root is None:
            host_root = (os.path.dirname(os.path.abspath(dest_mods_dir)) if host == "longshot"
                         else os.path.dirname(os.path.dirname(os.path.abspath(dest_mods_dir))))
        mods = hosttable.scan(host, dest_mods_dir, host_root=host_root, mods_json=mods_json, stamp_name=STAMP)
        refuse, warns, disable = hosttable.check_winner(host, mods, name, result.files, supersede)
    if others is None:
        gone = {m.name for m in disable}
        others = [(m.name, m.table) for m in mods
                  if host == "eden" and m.enabled and m.table and m.name != name and m.name not in gone]
    table, info = hosttable.table_for(host, vt, ents, others, host_root if host == "longshot" else None)
    files, traw = {}, None
    if compress:
        traw = table.compress()
        if Restbl.load(traw) != table:
            raise LookError("writer: the compressed size table does not read back the same")
        dicts = ctx.dicts
        jobs = [(rel, result.files[rel], ctx.raw(rel) if (rel.endswith(".zs") and vinfo[rel]) else None)
                for rel in sorted(result.files)]
        with ThreadPoolExecutor(max_workers=threads or min(8, os.cpu_count() or 2)) as pool:
            for rel, out in pool.map(lambda j: _compress_one(j[0], j[1], j[2], dicts), jobs):
                files[rel] = out
    return Prepared(host, name, ents, table, info, traw, files, vinfo, refuse, disable, warns, mods)


# ------------------------------------------------------------------ stamp and lists
def lib_versions():
    from importlib import metadata
    out = {}
    for p in LIBS:
        out[p] = None
        for dist in (p, LIB_DISTS.get(p)):     # pip distribution names differ from module names for some
            if not dist:
                continue
            try:
                out[p] = metadata.version(dist)
                break
            except metadata.PackageNotFoundError:
                continue
    try:
        import zstandard
        out["libzstd"] = ".".join(str(x) for x in zstandard.ZSTD_VERSION)
    except (ImportError, AttributeError):
        out["libzstd"] = None
    return out


def fingerprint_set_id():
    try:
        from . import fingerprints
    except ImportError:
        return None
    return getattr(fingerprints, "SET_ID", None)


def make_stamp(result, prep):
    from .. import __version__
    from .build import features
    o = result.options
    t = prep.table
    tdec = t.dump()
    return {
        "format": FORMAT,
        "kind": STAMP_KIND,
        "ootmods": __version__,
        "options": o.as_dict(),
        "reasons": list(getattr(o, "reasons", ())),
        "stages": list(result.stages),
        "features": features(o, result.stages),
        "files": {rel: {"dec_sha256": _sha(result.files[rel]),
                        "sha256": _sha(prep.files[rel]) if rel in prep.files else None}
                  for rel in sorted(result.files)},
        "table": {"sha256": _sha(prep.table_raw) if prep.table_raw else None, "dec_sha256": _sha(tdec),
                  "base": prep.table_info.get("kind"), "base_dec_sha256": prep.table_info.get("base_dec_sha256"),
                  "merged": prep.table_info.get("merged", [])},
        "extra_entries": {k: v[0] for k, v in sorted(result.extra_entries.items())},
        "libs": lib_versions(),
        "fingerprints": fingerprint_set_id(),
        "timings": result.report.get("_build", {}),
    }


def manifest_tsv(result, prep):
    rows = ["rel\tstages\tvanilla_size\tvanilla_dec_sha256\tsize\tdec_sha256\tsha256"]
    for rel in sorted(result.files):
        d = result.files[rel]
        v = prep.vanilla_info.get(rel)
        rows.append("\t".join([rel, ",".join(result.stages_of(rel)), str(v[0]) if v else "new", v[1] if v else "new",
                               str(len(d)), _sha(d), _sha(prep.files[rel]) if rel in prep.files else ""]))
    return "\n".join(rows) + "\n"


def sizes_tsv(prep):
    rows = ["key\tentry\trule\tsource"]
    for e in prep.entries:
        if e.entry is not None:
            rows.append("\t".join([e.key, str(e.entry), e.rule, e.source]))
    return "\n".join(rows) + "\n"


# ------------------------------------------------------------------ removing an old folder
def recycle(path):
    """move a folder to the Recycle Bin (SHFileOperationW, as ootmodlib winutil.recycle); rmtree when not on
    Windows. Raises OSError when the folder is still there."""
    a = os.path.abspath(path)
    if os.name != "nt":
        shutil.rmtree(a)
        return "removed"
    import ctypes
    from ctypes import wintypes as W

    class _SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [("hwnd", W.HWND), ("wFunc", W.UINT), ("pFrom", W.LPCWSTR), ("pTo", W.LPCWSTR),
                    ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", W.BOOL),
                    ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", W.LPCWSTR)]

    op = _SHFILEOPSTRUCTW()
    op.wFunc = 3                                               # FO_DELETE
    op.pFrom = a + "\0"
    # FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI | FOF_WANTNUKEWARNING
    op.fFlags = 0x40 | 0x10 | 0x4 | 0x400 | 0x4000
    rc = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    if rc != 0 or op.fAnyOperationsAborted or os.path.lexists(a):
        raise OSError("could not move %s to the Recycle Bin (code %d)" % (a, rc))
    return "recycled"


# ------------------------------------------------------------------ write
def _write_file(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def _inside(base, rel):
    """the path of rel below base; LookError when rel is not a plain romfs path or the path leaves base"""
    check_rel(rel, "writer")
    root = os.path.abspath(base)
    path = os.path.abspath(os.path.join(root, *rel.split("/")))
    if os.path.commonpath([root, path]) != root or path == root:
        raise LookError("writer: %r: the path leaves the folder it is written into" % rel)
    return path


def _roll_back(stage_dir, staging, turned_off):
    """after a failed write: turn the superseded mods back on (each was moved by a rename, so it is renamed back),
    remove our unpublished staging folder (never published, so no Recycle Bin) and the staging parent when empty.
    -> [problem text] for what could not be undone"""
    problems = []
    for m, new in reversed(turned_off):
        try:
            if new and os.path.lexists(new) and not os.path.lexists(m.path):
                os.rename(new, m.path)
            elif not os.path.lexists(m.path):
                problems.append("'%s' stays off (not found at %s)" % (m.name, new))
        except OSError as e:
            problems.append("'%s' stays off at %s: %s" % (m.name, new, e))
    if stage_dir and os.path.lexists(stage_dir):
        try:
            shutil.rmtree(stage_dir)
        except OSError as e:
            problems.append("the unfinished folder %s stays: %s" % (stage_dir, e))
    try:
        os.rmdir(staging)
    except OSError:
        pass
    return problems


def write(result, dest_mods_dir, host, *, others=None, host_root=None, mods_json=None, name=NAME, supersede=False,
          dry_run=False, log=print, disable=None, remove=None, threads=None):
    """write result as ONE folder dest_mods_dir/name for a host kind (longshot | eden | vanilla) -> WriteReport.
    disable(HostMod) turns a superseded mod off (default hosttable.disable) and returns its new path;
    remove(path) gets rid of the old folder (default recycle) and returns a word for the report."""
    t0 = time.perf_counter()
    say = log if callable(log) else (lambda text: None)
    dest = os.path.abspath(dest_mods_dir)
    final = os.path.join(dest, name)
    if os.path.exists(dest) and not os.path.isdir(dest):
        raise LookError("writer: the mods folder %s is a file, not a folder" % dest)
    prep = prepare(result, host, dest, others=others, host_root=host_root, mods_json=mods_json, name=name,
                   supersede=supersede, compress=not dry_run, threads=threads)
    refused = [m.name for m in prep.refuse]
    warns = list(prep.warnings)
    if os.path.lexists(final) and not hosttable.is_ours(final, STAMP):
        msg = "'%s' is there but was not written by the look generator (no %s): left alone" % (final, STAMP)
        if not dry_run:
            raise LookError("writer: " + msg)
        refused.append(name)
        warns.append(msg)
    if prep.refuse:
        msg = ("the hand-installed mod%s %s %s enabled next to the Look folder: %s files and size table would mix "
               "with the Look's (on Eden the game can crash). Turn %s off first, or let the Look folder replace "
               "%s (supersede)" % ("s" if len(refused) > 1 else "", ", ".join("'%s'" % n for n in refused),
                                   "are" if len(refused) > 1 else "is", "their" if len(refused) > 1 else "its",
                                   "them" if len(refused) > 1 else "it", "them" if len(refused) > 1 else "it"))
        if not dry_run:
            raise LookError("writer: " + msg)
        warns.append(msg)
    stamp = None if dry_run else make_stamp(result, prep)
    rep = WriteReport(final, host, dry_run, sorted(result.files), prep.entries, prep.table_info.get("raised", []),
                      _sha(prep.table.dump()), warns, refused if dry_run else [], [])
    for w in warns:
        say("warning: " + w)
    if dry_run:
        rep.seconds = round(time.perf_counter() - t0, 3)
        return rep

    staging = os.path.join(dest, STAGING)
    stage_dir = os.path.join(staging, name)
    aside = os.path.join(staging, name + ".old")
    rm = remove or recycle
    try:
        for left in (stage_dir, aside):
            if os.path.lexists(left):
                say("removing a leftover %s" % left)
                rm(left)
    except OSError as e:
        raise LookError("writer: cannot remove the leftover staging folder in %s: %s" % (staging, e)) from None

    off = disable or (lambda m: hosttable.disable(host, dest, m, host_root))
    turned_off = []                     # [(HostMod, new path)] to turn back on when the write fails
    made_stage = False
    had_old = os.path.lexists(final)
    try:
        try:
            os.makedirs(stage_dir)
            made_stage = True
            romfs = os.path.join(stage_dir, "romfs")
            for rel in sorted(prep.files):
                _write_file(_inside(romfs, rel), prep.files[rel])
            _write_file(_inside(romfs, TABLE_REL), prep.table_raw)
            _write_file(os.path.join(stage_dir, "MANIFEST.tsv"), manifest_tsv(result, prep).encode("utf-8"))
            _write_file(os.path.join(stage_dir, "SIZES.tsv"), sizes_tsv(prep).encode("utf-8"))
            _write_file(os.path.join(stage_dir, STAMP),
                        (json.dumps(stamp, indent=1, sort_keys=True) + "\n").encode("utf-8"))
        except OSError as e:
            raise LookError("writer: cannot write the staging folder %s: %s" % (stage_dir, e)) from None

        for m in prep.disable:
            say("turning off '%s' (the Look folder replaces it)" % m.name)
            try:
                new = off(m)
            except LookError:
                raise
            except Exception as e:                       # OSError, or install.InstallError from a copy's switch()
                if not isinstance(e, OSError) and type(e).__name__ != "InstallError":
                    raise
                raise LookError("writer: cannot turn off '%s': %s" % (m.name, e)) from None
            turned_off.append((m, new))
            rep.disabled.append((m.name, new))
        try:
            if had_old:
                os.rename(final, aside)
            os.rename(stage_dir, final)
        except OSError as e:
            msg = "writer: cannot put the new folder in place (is the game running?): %s" % e
            if had_old and not os.path.lexists(final) and os.path.lexists(aside):
                try:
                    os.rename(aside, final)
                except OSError as e2:
                    msg += "; the old folder stays at %s (%s)" % (aside, e2)
            raise LookError(msg) from None
    except BaseException as e:
        problems = _roll_back(stage_dir if made_stage else None, staging, turned_off)
        for p in problems:
            say("warning: " + p)
        if problems and isinstance(e, LookError):
            raise LookError("%s; and: %s" % (e, "; ".join(problems))) from None
        raise
    if had_old:
        try:
            rep.replaced = rm(aside) or "removed"
        except OSError as e:
            rep.warnings.append("the old folder was kept at %s: %s" % (aside, e))
            say("warning: " + rep.warnings[-1])
    try:
        os.rmdir(staging)
    except OSError:
        if os.path.isdir(staging):
            rep.warnings.append("%s is not empty and stays (Eden lists it as a mod)" % staging)
    rep.stamp = stamp
    rep.seconds = round(time.perf_counter() - t0, 3)
    say("wrote %s: %d files + size table" % (final, len(prep.files)))
    return rep


def read_stamp(folder):
    """the stamp of an installed Look folder, or None"""
    p = os.path.join(folder, STAMP)
    try:
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return None
    return d if isinstance(d, dict) and d.get("kind") == STAMP_KIND else None


def remove_folder(dest_mods_dir, name=NAME, remove=None):
    """take our folder away (everything off): only a folder with our stamp; -> what happened or None"""
    p = os.path.join(dest_mods_dir, name)
    if not os.path.lexists(p):
        return None
    if read_stamp(p) is None:
        raise LookError("writer: '%s' was not written by the look generator: left alone" % p)
    return (remove or recycle)(p) or "removed"
