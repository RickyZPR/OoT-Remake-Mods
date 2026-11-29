# Look generator: the stage order and which stages run for given options. Part of OoT Remake Mods.
"""ORDER (design section 3.1), plan(opts) (section 2.1) and lazy stage import.

Stage modules are imported only when asked for. A module that is missing, or still the contract stub
(STUB = True), is "not available": load() raises StageUnavailable and availability() reports why, so plan and
selftest can run before every stage has landed. A stage module that imports a missing pip package at its top
raises MissingDependency naming that package and the stage.
"""
import importlib

from ..stage import LookError, MissingDependency

ORDER = (
    "dl_model",      # 1  look                          Player_Adult model = the boss model
    "armor",         # 2  look                          6 armor packs, ActorInfo rows
    "weapons",       # 3  look and upto >= v3           sword/shields/sheath packs, ActorInfo rows
    "gear_tex",      # 4  look and upto >= v3           6 recoloured textures
    "ocarina",       # 5  look and upto >= v4           dark ocarina + holder
    "items",         # 6  look and items                his other items dark grey (textures, a few models)
    "dl_child",      # 7  look and child                young Link dark (Player_Child textures and models)
    "aura",          # 8  look (or experimental)        ELink2 aura, EffectFileInfo, Effect/Player_Adult vsetb
    "spin",          # 9  look and upto >= v4           ELink2 red spin charge
    "voice",         # 10 look and upto >= v4           boss voice (off at v4, match from v4.1)
    "navi_colour",   # 11 resolved navi != game         Navi colour through navi.apply
    "aura_prop",     # 12 aura in (off, low), aura on   ELink2 S3 + RSDB S4
    "glow",          # 13 glow != off                   Weapon_Sword_Master vsetb (+ AINB for always;
                     #                                  + the Kokiri Sword's pack and row with child on)
)


class StageUnavailable(LookError):
    """a stage module is missing or still the contract stub"""


def _aura_on(o):
    """the aura stages run with the look, or with experimental when the aura is not off"""
    return o.look or (o.experimental and o.aura != "off")


def explain(opts) -> list:
    """[(stage, runs, why)] for every stage in ORDER; opts is resolved first if it is not"""
    o = opts.resolve()
    rows = {
        "dl_model": (o.look, "look"),
        "armor": (o.look, "look"),
        "weapons": (o.look and o.at_least("v3"), "look and upto >= v3"),
        "gear_tex": (o.look and o.at_least("v3"), "look and upto >= v3"),
        "ocarina": (o.look and o.at_least("v4"), "look and upto >= v4"),
        "items": (o.look and o.items, "look and items"),
        "dl_child": (o.look and o.child, "look and child"),
        "aura": (_aura_on(o), "look (or experimental with aura on)"),
        "spin": (o.look and o.at_least("v4"), "look and upto >= v4"),
        "voice": (o.look and o.at_least("v4"), "look and upto >= v4 (voice %s)" % o.voice_level),
        "navi_colour": (o.navi_preset is not None, "navi %s" % o.navi),
        "aura_prop": (_aura_on(o) and o.aura in ("off", "low"), "aura %s (off/low carry the property)" % o.aura),
        "glow": (o.glow != "off", "glow %s%s" % (o.glow, " (+ Kokiri Sword)" if o.child else "")),
    }
    return [(name, bool(rows[name][0]), rows[name][1]) for name in ORDER]


def plan(opts) -> list:
    """the stage names that run for these options, in ORDER"""
    return [name for name, runs, _ in explain(opts) if runs]


def load(name):
    """import stages.<name> and check it follows the contract; raises StageUnavailable or MissingDependency"""
    if name not in ORDER:
        raise StageUnavailable("%s: not a look stage (ORDER: %s)" % (name, ", ".join(ORDER)))
    full = "%s.%s" % (__name__, name)
    try:
        mod = importlib.import_module(full)
    except ModuleNotFoundError as e:
        if e.name == full:
            raise StageUnavailable("%s: stage not available (module missing)" % name) from None
        if e.name and not e.name.startswith("ootmods"):
            raise MissingDependency((e.name.split(".")[0],), (name,)) from None
        raise StageUnavailable("%s: stage not available (needs %s, which is missing)" % (name, e.name)) from None
    if getattr(mod, "STUB", False):
        raise StageUnavailable("%s: stage not available (not implemented yet)" % name)
    for attr in ("NAME", "INPUTS", "NEEDS", "apply"):
        if not hasattr(mod, attr):
            raise StageUnavailable("%s: stage not available (module has no %s)" % (name, attr))
    if mod.NAME != name:
        raise StageUnavailable("%s: stage not available (its NAME is %r)" % (name, mod.NAME))
    return mod


def availability(names=ORDER) -> dict:
    """{stage: None when available, else the reason}"""
    out = {}
    for name in names:
        try:
            load(name)
            out[name] = None
        except LookError as e:
            out[name] = str(e)
    return out


def inputs(mod, opts) -> list:
    """the vanilla rels a loaded stage may read for these options (inputs(opts) when defined, else INPUTS)"""
    f = getattr(mod, "inputs", None)
    return list(f(opts.resolve())) if callable(f) else list(mod.INPUTS)
