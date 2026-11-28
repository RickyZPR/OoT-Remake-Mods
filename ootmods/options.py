"""The mod's switches: where each one lives in the settings block, what it starts as, and how the Mods window
shows it. The module is built from this list too (tools/build_module.py), so the two cannot disagree.

Never reorder or remove an entry: a switch keeps its place for good, so settings carry over to a newer mod."""

# The bit each button has in the controller's state.
BUTTONS = {"A": 0, "B": 1, "X": 2, "Y": 3, "L3": 4, "R3": 5, "L": 6, "R": 7, "ZL": 8, "ZR": 9,
           "Plus": 10, "Minus": 11, "Left": 12, "Up": 13, "Right": 14, "Down": 15}

BUTTON_TEXT = {"L3": "L3 (click the left stick)", "R3": "R3 (click the right stick)", "Up": "D-pad up",
               "Down": "D-pad down", "Left": "D-pad left", "Right": "D-pad right", "Minus": "Minus (-)"}

# The same, where there is little room (the button layout's lists).
BUTTON_SHORT = {"Up": "D-pad up", "Down": "D-pad down", "Left": "D-pad left", "Right": "D-pad right",
                "Minus": "Minus (-)"}

# The jobs a button can be given in the button layout: each button's own, in the order of BUTTONS, or none.
# A button switch without `buttons` has these.
REMAP_TO = ["A", "B", "X", "Y", "L3", "R3", "L", "R", "ZL", "ZR", "Plus", "Minus", "Left", "Up", "Right", "Down",
            "Off"]

# kind "switch": 0 or 1.
# kind "button": the place of the chosen button in `buttons` ("Off" = no button).
# kind "number": a value from `least` to `most`.
# kind "choice": the place of the chosen one in `labels`.
# feature: the part of the module that must have been installed for the switch to do anything. The first switch
# of a part is its main one: the part's other switches are shown under it, and only while it is not 0.
OPTIONS = [
    dict(key="shield", start=1, kind="switch", feature="shield", text="Manual shield",
         help="The shield comes up only while you hold the shield button. Hold L to Z-target: it stops when you "
              "let go."),
    dict(key="shield_button", start=0, kind="button", feature="shield", text="Shield button",
         buttons=["ZL", "ZR", "L", "R", "R3", "L3"],
         help="The button you hold to raise the shield. It changes places with ZL."),
    dict(key="crouch", start=1, kind="switch", feature="aim", text="Stand firm and aim the shield",
         help="With the shield up and no target, Link stays where he is and the left stick tilts the shield, "
              "as in the N64's crouch. Let go of the shield button to walk again."),
    dict(key="swap", start=1, kind="switch", feature="swap", text="Quick swap",
         help="Hold the button to remember the item in your hands; tap it to swap to that item and back. "
              "Open the item selector (R) once after starting the game."),
    dict(key="swap_button", start=0, kind="button", feature="swap", text="Quick swap button",
         buttons=["L3", "R3", "Up", "Right", "Minus"],
         help="The game does not get this button in play. It may also be the sprint button."),
    dict(key="sprint", start=1, kind="button", feature="sprint", text="Sprint button",
         buttons=["Off", "L3", "R3", "B", "ZR"],
         help="Hold it while running to run faster. Link does not roll."),
    dict(key="sprint_speed", start=140, kind="number", feature="sprint", text="Sprint speed", least=110, most=200,
         step=5, unit="%", help="How fast the sprint is, against the normal run."),
    dict(key="autojump", start=1, kind="switch", feature="autojump", text="Auto-jump",
         help="Link jumps by himself when he runs off a ledge, as on the N64."),
    dict(key="hero", start=0, kind="switch", feature="hero", text="Hero Mode",
         help="Link takes double damage, enemies take half and attack twice as often, and once Link has a sword "
              "and a shield, grass gives no hearts or rupees."),
    dict(key="aim_pull", start=1, kind="switch", feature="aim", text="Pull back to raise the shield",
         help="Which way the stick tilts the shield up and down while Link stands firm. On, as on the N64: pull "
              "the stick back to raise the shield and push it forward to lower it. Off: push forward to raise it."),
    dict(key="aura", start=1, kind="switch", feature="look", page="darklink", text="Dark Link: red smoke",
         help="The red smoke around Dark Link. Turn it off for Dark Link without it: his red eyes stay. Needs the "
              "Dark Link look (the Dark Link look box, or install.py look)."),
    dict(key="sword_glow", start=1, kind="switch", feature="glow", page="darklink",
         text="Dark Link: red Master Sword glow",
         help="The Master Sword shines with the glow it has in the fight with Ganon, in red (in that fight too). "
              "Needs the Dark Link look (the Dark Link look box, or install.py look)."),
    dict(key="low_hearts", start=0, kind="switch", feature="rage", page="darklink",
         text="Only at low hearts, with a damage boost",
         help="The red smoke and the glow come only while Link's hearts are low, and while they are low his hits "
              "take more from enemies. The damage boost works without the Dark Link look too."),
    dict(key="rage", start=150, kind="number", feature="rage", page="darklink", text="Damage boost",
         least=125, most=200, step=25,
         unit="%", help="What Link's hits take from enemies while his hearts are low, against the normal. With "
                        "Hero Mode on, enemies still take half of that."),
    dict(key="low_point", start=0, kind="choice", feature="rage", page="darklink", text="Low hearts at",
         labels=["The N64's beeping", "1 heart", "2 hearts", "3 hearts"],
         help="When Link's hearts count as low. The N64's beeping: 1 heart with up to 5 hearts, 1 1/2 with up to "
              "10, 2 with up to 15, 2 3/4 with more."),
    dict(key="remap", start=0, kind="switch", feature="remap", page="buttons", text="Button layout",
         help="Each button does the job you pick for it, for the game and for the other mods: a mod whose button "
              "is R3 listens to every button that does R3's job. The ocarina and the menus keep the controller as "
              "it is, and a press that closes a menu does nothing in play until you let go."),
    # The layout's rows: one for each button, in the order of BUTTONS (the module counts on it).
    dict(key="remap_a", start=0, kind="button", feature="remap", page="buttons", compact=True, text="A",
         help="The job the A button does."),
    dict(key="remap_b", start=1, kind="button", feature="remap", page="buttons", compact=True, text="B",
         help="The job the B button does."),
    dict(key="remap_x", start=2, kind="button", feature="remap", page="buttons", compact=True, text="X",
         help="The job the X button does."),
    dict(key="remap_y", start=3, kind="button", feature="remap", page="buttons", compact=True, text="Y",
         help="The job the Y button does."),
    dict(key="remap_l3", start=4, kind="button", feature="remap", page="buttons", compact=True, text="L3",
         help="The job clicking the left stick does."),
    dict(key="remap_r3", start=5, kind="button", feature="remap", page="buttons", compact=True, text="R3",
         help="The job clicking the right stick does."),
    dict(key="remap_l", start=6, kind="button", feature="remap", page="buttons", compact=True, text="L",
         help="The job the L button does."),
    dict(key="remap_r", start=7, kind="button", feature="remap", page="buttons", compact=True, text="R",
         help="The job the R button does."),
    dict(key="remap_zl", start=8, kind="button", feature="remap", page="buttons", compact=True, text="ZL",
         help="The job the ZL button does."),
    dict(key="remap_zr", start=9, kind="button", feature="remap", page="buttons", compact=True, text="ZR",
         help="The job the ZR button does."),
    dict(key="remap_plus", start=10, kind="button", feature="remap", page="buttons", compact=True, text="Plus (+)",
         help="The job the Plus button does."),
    dict(key="remap_minus", start=11, kind="button", feature="remap", page="buttons", compact=True,
         text="Minus (-)", help="The job the Minus button does."),
    dict(key="remap_left", start=12, kind="button", feature="remap", page="buttons", compact=True,
         text="D-pad left", help="The job D-pad left does."),
    dict(key="remap_up", start=13, kind="button", feature="remap", page="buttons", compact=True, text="D-pad up",
         help="The job D-pad up does."),
    dict(key="remap_right", start=14, kind="button", feature="remap", page="buttons", compact=True,
         text="D-pad right", help="The job D-pad right does."),
    dict(key="remap_down", start=15, kind="button", feature="remap", page="buttons", compact=True,
         text="D-pad down", help="The job D-pad down does."),
]

for _o in OPTIONS:
    if _o["kind"] == "button":
        _o.setdefault("buttons", REMAP_TO)
del _o

INDEX = {o["key"]: i for i, o in enumerate(OPTIONS)}

# The layout's rows, in the order of BUTTONS.
REMAP_ROWS = ["remap_" + b.lower() for b in BUTTONS]
assert [INDEX[k] for k in REMAP_ROWS] == list(range(INDEX["remap_a"], INDEX["remap_a"] + 16))


def button_mask(name):
    return 0 if name == "Off" else 1 << BUTTONS[name]


def button_text(name):
    return BUTTON_TEXT.get(name, name)


# The parts of the module, as the installer names them when one cannot be fitted to a version of the game.
FEATURE_TEXT = {"core": "the mod's base", "shield": "Manual shield", "ocarina": "playing the ocarina with a moved button",
                "crouch": "Crouch behind the shield", "swap": "Quick swap", "sprint": "Sprint", "autojump": "Auto-jump",
                "hero": "Hero Mode", "hero_drop": "Hero Mode: no hearts or rupees from grass",
                "hero_interval": "Hero Mode: enemies attack twice as often",
                "aim": "Stand firm and aim the shield", "look": "Dark Link: red smoke",
                "glow": "Dark Link: red Master Sword glow", "rage": "Low hearts: damage boost",
                "remap": "Button layout"}


def feature_text(name):
    return FEATURE_TEXT.get(name, name)


def chosen(values, key):
    """The button a button switch is set to."""
    return OPTIONS[INDEX[key]]["buttons"][values[INDEX[key]]]


def clashes(values):
    """What does not go together in a set of switches: [text]. The game still runs with them; one of the two
    buttons just does not do its second job."""
    out = []
    shield, swap, sprint = chosen(values, "shield_button"), chosen(values, "swap_button"), chosen(values, "sprint")
    if values[INDEX["shield"]]:
        if values[INDEX["swap"]] and shield == swap:
            out.append("The shield and quick swap are both on %s: choose another button for one of them."
                       % button_text(shield))
        if shield == sprint:
            out.append("The shield and the sprint are both on %s: choose another button for one of them."
                       % button_text(shield))
    jobs = given(values)
    for job, what in (("Plus", "opens the pause menu"), ("A", "talks, opens and climbs")):
        if job not in jobs:
            out.append("In the button layout no button does %s's job, which %s: give it to a button."
                       % (job, what))
    return out


def given(values):
    """The jobs some button does: all of them, unless the button layout is on."""
    if not values[INDEX["remap"]]:
        return set(BUTTONS)
    return {REMAP_TO[values[INDEX[k]]] for k in REMAP_ROWS} - {"Off"}


def notes(values):
    """Things worth knowing about a set of switches: [text]."""
    out = []
    swap, sprint = chosen(values, "swap_button"), chosen(values, "sprint")
    if values[INDEX["swap"]] and swap == sprint:
        out.append("Quick swap and sprint share %s: a tap swaps, a hold while standing remembers the item, a hold "
                   "while running sprints." % button_text(swap))
    if values[INDEX["low_hearts"]] and not values[INDEX["aura"]] and not values[INDEX["sword_glow"]]:
        out.append("The red smoke and the glow are off: low hearts bring only the damage boost.")
    jobs = given(values)
    lost = [BUTTON_SHORT.get(b, b) for b in BUTTONS if b not in jobs and b not in ("Plus", "A")]
    if lost:
        out.append("No button does the job of %s." % ", ".join(lost))
    return out


def labels(o):
    """What a button or choice switch shows for each of its values."""
    if o["kind"] != "button":
        return list(o["labels"])
    return [BUTTON_SHORT.get(b, b) if o.get("compact") else button_text(b) for b in o["buttons"]]


def show_value(o, v):
    if o["kind"] == "switch":
        return "on" if v else "off"
    if o["kind"] == "button":
        return o["buttons"][v]
    if o["kind"] == "choice":
        return o["labels"][v]
    return "%d%s" % (v, o.get("unit", ""))


def parse_value(o, text):
    """The value a player typed for a switch ("on", "R3", "150%"). Raises ValueError when it is not one."""
    t = text.strip().lower()
    if o["kind"] == "switch":
        if t in ("1", "on", "yes", "true"):
            return 1
        if t in ("0", "off", "no", "false"):
            return 0
    elif o["kind"] in ("button", "choice"):
        names = o["buttons"] if o["kind"] == "button" else o["labels"]
        for i, name in enumerate(names):
            if t == name.lower():
                return i
        if o["kind"] == "choice" and t.isdigit() and int(t) < len(names):
            return int(t)
    else:
        t = t.rstrip("%")
        if t.isdigit() and o["least"] <= int(t) <= o["most"]:
            return int(t)
    raise ValueError(text)


def choices(o):
    """What a switch can be set to, as a player types it."""
    if o["kind"] == "switch":
        return "on or off"
    if o["kind"] == "button":
        return ", ".join(o["buttons"])
    if o["kind"] == "choice":
        return ", ".join('"%s"' % n for n in o["labels"])
    return "%d to %d" % (o["least"], o["most"])
