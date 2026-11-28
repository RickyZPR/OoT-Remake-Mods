# Look generator: install the Look folder into a copy (an emulator's load folder or a port's mods folder). Part of OoT Remake Mods.
"""place.install(copy, source, options, supersede=False, log=print) (design section 1.5).

copy: a targets copy object. targets.Emulator -> host kind eden, mods dir <data>/load/<TID>; targets.Hookshot (any
port) -> host kind longshot, mods dir <game>/mods. With every option off (look off, aura off, glow off, navi game)
our folder is removed instead (only when it carries our stamp; uninstall() does the same). With supersede, an
enabled DarkLink / Nightmare mod is turned off through the copy's own switch() right before the swap. On Longshot a
Nightmare made on top of the look stays on when it fits (writer); with companions_off one that does not fit, or
one left without the look by a removal, is turned off the same way.
"""
import os

from . import writer
from .build import build
from .options import LookOptions
from .stage import LookError


def host_of(copy):
    """(host kind, mods dir, host root) for a targets copy object"""
    kind = getattr(copy, "kind", None)
    if kind == "emulator":
        return "eden", copy.mods_dir, getattr(copy, "data", None) or \
            os.path.dirname(os.path.dirname(os.path.abspath(copy.mods_dir)))
    if kind == "hookshot":
        return "longshot", copy.mods_dir, copy.path
    raise LookError("place: cannot put the Look folder into a %r copy" % (kind,))


def all_off(opts):
    o = opts.resolve()
    return not o.look and o.aura == "off" and o.glow == "off" and o.navi_preset is None


def _switch_off(copy, kind, mods_dir, root):
    """the writer's disable hook: turn a mod off through the copy's own switch() -> its new path"""
    def turn_off(mod):
        copy.switch(mod.plain, False)
        if kind == "longshot":
            return os.path.join(mods_dir, "_" + mod.plain)
        off = getattr(copy, "off_dir", None)
        return os.path.join(off() if callable(off) else os.path.join(root, "load-disabled"), mod.name)
    return turn_off


def uninstall(copy, companions_off=False, *, remove=None, mods_json=None, log=print):
    """take the Look folder out of copy (only a folder with our stamp) -> what happened ("recycled", "removed",
    None when there is none). mods_json: Longshot's list of mods ('' for a port without one)."""
    kind, mods_dir, root = host_of(copy)
    return writer.remove_folder(mods_dir, remove=remove, host=kind, host_root=root, mods_json=mods_json,
                                companions_off=companions_off, disable=_switch_off(copy, kind, mods_dir, root),
                                log=log)


def install(copy, source, options=None, supersede=False, log=print, *, remove=None, mods_json=None,
            companions_off=False, busy=None):
    """build from source (romfs / game folder / .nup / Source) and write the Look folder into copy -> WriteReport,
    or the word for what happened to our folder when everything is off ("recycled", "removed", None). busy() is
    True while a game that reads Longshot's list of mods runs."""
    kind, mods_dir, root = host_of(copy)
    opts = (options or LookOptions()).resolve()
    if all_off(opts):
        return uninstall(copy, companions_off, remove=remove, mods_json=mods_json, log=log)
    result = build(source, opts, report=log)
    return writer.write(result, mods_dir, kind, host_root=root, mods_json=mods_json, supersede=supersede, log=log,
                        disable=_switch_off(copy, kind, mods_dir, root), remove=remove,
                        companions_off=companions_off, busy=busy)
