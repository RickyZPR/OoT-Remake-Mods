# Look stage navi_colour: Navi's colour through navi.apply(). Part of OoT Remake Mods.
"""Stage navi_colour (design section 6.5).

Runs when the resolved navi option is not "game". The preset is opts.navi_preset: the frozen RED_V42 below for
"red" (Dark Link v4.2's tested red, with the look on or off), navi.get_preset(name) for the other colours (black =
the in-game pick "Black (white glow)").

Call sequence (exactly):
  1. ctx.load() every rel in navi.inputs(preset): ELink2 and ActorInfo as the earlier stages left them (SHARED),
     vanilla for the rest (Navi's model, Shader/ExternalBinaryString, the Npc_Navi pack, the wings, plus the
     Effect/static and Effect/Dm_Npc_Navi vsetbs for light presets).
  2. changed = navi.apply(ctx.files, preset, cutscene_body=False): edits the dict in place, returns the changed or
     added rels (always the new Model/Npc_Navi.Npc_NavR.bfres.zs).
  3. ctx.put(rel, ctx.files[rel], "navi_colour") for each, which records the owner and refuses a second owner.
  4. return changed.
Inputs that are only read are never shipped (build() drops rels that are not returned or equal vanilla).
navi.NaviError becomes LookError. navi.py itself is never edited by the look.
"""
from .. import navi
from ..stage import LookError

NAME = "navi_colour"
NEEDS = ("numpy", "PIL", "astc_encoder", "texture2ddecoder")


class _Frozen(dict):
    """a dict that refuses changes (navi.get_preset accepts dict instances only)"""

    def _ro(self, *a, **k):
        raise TypeError("RED_V42 is frozen")

    __setitem__ = __delitem__ = clear = pop = popitem = setdefault = update = __ior__ = _ro

    def __reduce__(self):
        return (dict, (dict(self),))


def _freeze(v):
    if isinstance(v, dict):
        return _Frozen({k: _freeze(x) for k, x in v.items()})
    if isinstance(v, list):
        return tuple(_freeze(x) for x in v)
    return v


# Dark Link v4.2's red Navi, frozen here so a navi.py edit cannot change v4.2 (a copy of navi.TEST_PRESETS["red-v42"];
# the look's tests assert the two are equal): only some channels set, old wing formula hue = 350 + 25 w,
# grey -> 355, S' = max(1.15 S, 0.10), V kept.
RED_V42 = _freeze({
    "label": "Red (Dark Link v4.2)",
    "glow": {"Green": 0.25, "Blue": 0.2},
    "talk": {"Red": 1.0, "Green": 0.25, "Blue": 0.2},
    "attention": {"Green": 0.3, "Blue": 0.15},
    "body": {"color1": (0.85, 0.18, 0.15), "emission": 2.0},
    "wings": {"mode": "hsv", "hue": 362.5, "span": 25.0, "sat_mul": 1.15, "sat_min": 0.10,
              "val_mul": 1.0, "grey_hue": 355.0},
})


def preset(name):
    """option name -> preset dict (None for game): red = RED_V42, the others navi.get_preset(name)"""
    if name in (None, "game"):
        return None
    if name == "red":
        return RED_V42
    try:
        return navi.get_preset(name)
    except navi.NaviError as e:
        raise LookError("%s: navi %s: %s" % (NAME, name, e)) from None


def _preset_of(opts):
    p = getattr(opts, "navi_preset", None)
    if p is None and getattr(opts, "navi", "game") not in ("game", "auto"):
        p = preset(opts.navi)
    if getattr(opts, "navi", None) == "red" and p != RED_V42:
        raise LookError("%s: navi red: the resolved preset is not RED_V42" % NAME)
    return p


def _inputs(p):
    try:
        return list(navi.inputs(p))
    except navi.NaviError as e:
        raise LookError("%s: %s: %s" % (NAME, (p or {}).get("label", "?"), e)) from None


def _all_inputs():
    rels = set(_inputs(RED_V42))
    for name in navi.PRESETS:
        p = navi.PRESETS[name]
        if p is not None:
            rels.update(_inputs(p))
    return tuple(sorted(rels))


INPUTS = _all_inputs()      # every rel any offered preset reads; inputs(opts) gives the chosen preset's list


def inputs(opts):
    return _inputs(_preset_of(opts.resolve()))


def wanted(opts):
    return _preset_of(opts.resolve()) is not None


def apply(ctx, opts):
    p = _preset_of(opts)
    if p is None:
        return []
    label = p.get("label", "?")
    for rel in _inputs(p):
        ctx.load(rel)
    try:
        changed = list(navi.apply(ctx.files, p, cutscene_body=False))
    except navi.NaviError as e:
        raise LookError("%s: %s: %s" % (NAME, label, e)) from None
    for rel in changed:
        ctx.put(rel, ctx.files[rel], NAME)
    ctx.report[NAME] = dict(preset=label, changed=list(changed))
    return changed
