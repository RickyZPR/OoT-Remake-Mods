# Look generator: build options, their checks and how they resolve to stage parameters. Part of OoT Remake Mods.
"""LookOptions (design section 2) and resolve().

The user-facing options are look, aura, glow, navi, items and child. upto, experimental and glowfix are INTERNAL
(selftest ladder and in-game probes); the GUI never sets them. Defaults = Dark Link v4.2 (look on, aura always, glow
off, navi auto) plus the 2.1 parts: items (his other items dark grey) and child (young Link dark) on.

resolve() returns a ResolvedOptions (a LookOptions with navi_preset and reasons), the object every stage receives:
  - navi auto -> red with the look on, game with it off; an explicit choice wins.
  - red = the look's frozen RED_V42 dict (stages/navi_colour.py), with the look on or off; game = None; the other
    colours = navi.get_preset(name) (black = the in-game pick "Black (white glow)").
  - upto != full (ladder v2..v4.1): navi game, aura always, glow off, items off, child off.
  - look off: items off and child off (both are parts of the look), with a reason when they were on.
  - look off + aura not off + not experimental: aura off, with a reason in .reasons.
Two pairs are refused, because the game code (src/look.c) lights the Master Sword only where Link has the property
OotModsAura, which stage aura_prop gives him (aura off / low with the look, or with experimental), and takes that
property as the sign that the sword's glow is red:
  - glow low without the property: the sword would never light outside the game's own Ganon fight;
  - the property with glow off: the game code would light the game's blue glow.
Bad values and refused pairs raise OptionError (a ValueError; the CLI exits with code 2).
"""
from dataclasses import dataclass, field, fields

AURA = ("off", "always", "low")
GLOW = ("off", "always", "low")
NAVI = ("auto", "game", "red", "blue", "purple", "yellow", "green", "black")
LEVELS = ("v2", "v3", "v4", "v4.1", "full")      # selftest ladder order: v2 < v3 < v4 < v4.1 < full
# glow patch sets in apply order; a level applies every set up to and including itself
#   s5 = probe 2's sites only, flare = s5 + Flare_Apeature_01 made red (probe 3),
#   slash = flare + the swing streak (Glow_2Layer) made red (probe 4)
GLOWFIX = ("s5", "flare", "slash")

_TRUE = ("1", "on", "true", "yes")
_FALSE = ("0", "off", "false", "no")


class OptionError(ValueError):
    """a bad option value (CLI exit code 2)"""
    exit_code = 2


def _bool(name, v):
    if isinstance(v, bool):
        return v
    if isinstance(v, int) and v in (0, 1):
        return bool(v)
    s = str(v).strip().lower()
    if s in _TRUE:
        return True
    if s in _FALSE:
        return False
    raise OptionError("%s must be on or off, not %r" % (name, v))


def _choice(name, v, choices):
    s = str(v).strip().lower()
    if s not in choices:
        raise OptionError("%s must be one of %s, not %r" % (name, ", ".join(choices), v))
    return s


@dataclass(frozen=True)
class LookOptions:
    look: bool = True                 # Dark Link look
    aura: str = "always"              # off | always | low
    glow: str = "off"                 # off | always | low
    navi: str = "auto"                # auto | game | red | blue | purple | yellow | green | black
    upto: str = "full"                # INTERNAL (selftest ladder): v2 | v3 | v4 | v4.1 | full
    experimental: bool = False        # INTERNAL: allow aura with look off (untested in game)
    glowfix: str = "slash"            # INTERNAL: s5 | flare = s5 + flare red | slash = flare + the swing streak red
    items: bool = True                # his other items dark grey (masks, bottles, bow, Kokiri Sword ...; needs look)
    child: bool = True                # young Link dark too, and the Kokiri Sword's glow (needs look)

    resolved = False                  # class attribute; True on ResolvedOptions

    def validate(self):
        """self with the values normalised (lower case, real bools); raises OptionError"""
        return LookOptions(look=_bool("look", self.look), aura=_choice("aura", self.aura, AURA),
                           glow=_choice("glow", self.glow, GLOW), navi=_choice("navi", self.navi, NAVI),
                           upto=_choice("upto", self.upto, LEVELS),
                           experimental=_bool("experimental", self.experimental),
                           glowfix=_choice("glowfix", self.glowfix, GLOWFIX),
                           items=_bool("items", self.items), child=_bool("child", self.child))

    def at_least(self, level) -> bool:
        """True when the ladder level upto reaches level (v2 < v3 < v4 < v4.1 < full)"""
        if level not in LEVELS:
            raise ValueError("unknown ladder level %r (choose from %s)" % (level, ", ".join(LEVELS)))
        return LEVELS.index(self.upto) >= LEVELS.index(level)

    @property
    def voice_level(self) -> str:
        """"off" at ladder level v4 (v4's voice: Link's clips, boss bank), else "match" (v4.1 levels)"""
        return "off" if self.upto == "v4" else "match"

    @property
    def glow_sets(self) -> tuple:
        """the glow patch sets glow.py applies, in order (empty when glow is off)"""
        if self.glow == "off":
            return ()
        return GLOWFIX[:GLOWFIX.index(self.glowfix) + 1]

    def as_dict(self) -> dict:
        """the option fields (not navi_preset / reasons), e.g. for the stamp"""
        return {f.name: getattr(self, f.name) for f in fields(LookOptions)}

    def resolve(self):
        """-> ResolvedOptions (section 2); raises OptionError, or MissingDependency when a Navi preset's module
        cannot be imported"""
        o = self.validate()
        reasons = []
        look, aura, glow, navi = o.look, o.aura, o.glow, o.navi
        items, child = o.items, o.child
        if o.upto != "full":
            if not look:
                raise OptionError("upto %s is a ladder level of the look; it needs look on" % o.upto)
            for name, have, want in (("navi", navi, "game"), ("aura", aura, "always"), ("glow", glow, "off")):
                if have != want and not (name == "navi" and have == "auto"):
                    reasons.append("%s %s -> %s: ladder level %s" % (name, have, want, o.upto))
            navi, aura, glow = "game", "always", "off"
            for name, have in (("items", items), ("child", child)):
                if have:
                    reasons.append("%s on -> off: ladder level %s" % (name, o.upto))
            items = child = False
        if not look:
            for name, have in (("items", items), ("child", child)):
                if have:
                    reasons.append("%s on -> off: it is a part of the Dark Link look" % name)
            items = child = False
        if not look and aura != "off" and not o.experimental:
            reasons.append("aura %s -> off: the aura needs the Dark Link look (untested on Link's own model)" % aura)
            aura = "off"
        # the condition of stage aura_prop (stages.explain), after the changes above
        prop = (look or (o.experimental and aura != "off")) and aura in ("off", "low")
        if glow == "low" and not prop:
            raise OptionError("glow low needs the smoke's switch (the look with aura low or off): the game code "
                              "lights the sword only where the look gives Link the property OotModsAura; use glow "
                              "always for a glow that is always on")
        if prop and glow == "off":
            raise OptionError("aura %s needs glow low or always: the game code takes the property OotModsAura as "
                              "the sign that the sword's glow is red, and would light the game's blue glow" % aura)
        if navi == "auto":
            navi = "red" if look else "game"
        return ResolvedOptions(look=look, aura=aura, glow=glow, navi=navi, upto=o.upto,
                               experimental=o.experimental, glowfix=o.glowfix, items=items, child=child,
                               navi_preset=_navi_preset(navi), reasons=tuple(reasons))


@dataclass(frozen=True)
class ResolvedOptions(LookOptions):
    """LookOptions after resolve(): navi is concrete (never auto), navi_preset is the preset dict (None = game),
    reasons lists every value resolve() changed and why."""
    navi_preset: object = field(default=None, compare=False, hash=False)
    reasons: tuple = field(default=(), compare=False, hash=False)

    resolved = True

    def resolve(self):
        return self


def _navi_preset(name):
    if name == "game":
        return None
    from .stage import MissingDependency
    try:
        if name == "red":
            return _red_v42()
        from . import navi
        return navi.get_preset(name)
    except ModuleNotFoundError as e:
        if e.name and not e.name.startswith("ootmods"):
            raise MissingDependency((e.name.split(".")[0],), ("navi_colour",)) from None
        raise


def _red_v42():
    # Imported here, not at the top: navi_colour imports this module's package and navi (numpy).
    from .stages import navi_colour
    red = getattr(navi_colour, "RED_V42", None)
    if red is None:
        # navi_colour.py is still the contract stub (task D not landed): its RED_V42 is a frozen copy of this very
        # test preset, so the result is the same v4.2 red. Remove this fallback once navi_colour holds RED_V42.
        from . import navi
        red = navi.TEST_PRESETS["red-v42"]
    return red


def parse(values=None, **kw):
    """LookOptions from a mapping or argparse.Namespace (plus keywords) of strings or values; None values keep the
    default. Unknown keys in a mapping or keyword raise OptionError; a Namespace's other attributes (romfs, out, ...)
    are ignored. The result is validated (not resolved)."""
    names = {f.name for f in fields(LookOptions)}
    if values is not None and not isinstance(values, dict):
        values = {k: v for k, v in vars(values).items() if k in names}
    given = dict(values or {}, **kw)
    unknown = sorted(k for k, v in given.items() if k not in names and v is not None)
    if unknown:
        raise OptionError("unknown look option%s: %s" % ("s" if len(unknown) > 1 else "", ", ".join(unknown)))
    return LookOptions(**{k: v for k, v in given.items() if k in names and v is not None}).validate()


def validate(opts):
    """opts (LookOptions) validated and normalised; raises OptionError"""
    return opts.validate()
