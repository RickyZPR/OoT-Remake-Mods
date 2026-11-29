"""Where the Mods window shows each switch: its pages, their sections, and the window's own words for a few switches.

Plain data and small functions, without tkinter, so that a test can check the layout on any Python. The switches
themselves (their places in the settings block, their texts for the in-game tab) stay in options.py: the window
takes its titles and help from there, unless WINDOW_TEXT or WINDOW_HELP below has the window's own words."""

# The pages, in the order of the sidebar (Ctrl+1 ... Ctrl+6): (key, title, the line under the title).
PAGES = [
    ('combat', 'Combat & Shield', 'How Link guards and fights. Every switch here changes at once in a running game.'),
    ('move', 'Movement & Items', 'Running, quick swap, and what the hookshot can grab.'),
    ('buttons', 'Buttons', 'Give each button another job, for the game and for the other mods.'),
    ('darklink', 'Dark Link', 'His look is made into game files for the copy above; the smoke, glow and damage '
                              'boost change at once.'),
    ('navi', 'Navi', "Her colour is made into game files together with Dark Link's look: one Apply for both."),
    ('copies', 'Game copies', 'Pick a copy and install the mod in it. The switches are then the same in every copy.'),
]
PAGE_KEYS = [p[0] for p in PAGES]
PAGE_TITLE = {p[0]: p[1] for p in PAGES}
PAGE_SUB = {p[0]: p[2] for p in PAGES}
# The sidebar's groups: the label above the first page of each.
GROUPS = {'combat': 'SETTINGS', 'copies': 'YOUR GAME'}
# The pages whose switches are the same in every copy (they show the warnings about the switches at the top).
SETTINGS_PAGES = ['combat', 'move', 'buttons', 'darklink', 'navi']

# Each page's sections, top to bottom: (key, title). A title of None: a card without a heading.
SECTIONS = {
    'combat': [('shield', 'Shield'), ('challenge', 'Challenge')],
    'move': [('running', 'Running'), ('items', 'Items'), ('hookshot', 'Hookshot targets')],
    'buttons': [('layout', None), ('rows', 'Each button does')],
    'darklink': [('look', 'Look'), ('effects', 'Effects'), ('lowhearts', 'Low hearts & damage boost')],
    'navi': [('colour', 'Colour')],
    'copies': [('copies', 'Your copies of the game'), ('others', 'Other mods')],
}
# The sections the window fills itself (no switch of options.py goes there).
BUILT = {'move': ['hookshot'], 'darklink': ['look'], 'navi': ['colour'], 'copies': ['copies', 'others']}
# Where a switch that CATEGORY does not know goes: by its page in options.py, in a section "More" at the end.
MORE = ('more', 'More')
PAGE_FALLBACK = {'mods': 'combat', 'darklink': 'darklink', 'buttons': 'buttons'}

# option key -> (page, section). A switch that belongs to another (options.py: the same feature, later in the
# list) is always shown right under it; give it the same page.
CATEGORY = {
    'shield': ('combat', 'shield'),
    'shield_button': ('combat', 'shield'),
    'crouch': ('combat', 'shield'),
    'aim_pull': ('combat', 'shield'),
    'hero': ('combat', 'challenge'),
    'sprint': ('move', 'running'),
    'sprint_speed': ('move', 'running'),
    'autojump': ('move', 'running'),
    'swap': ('move', 'items'),
    'swap_button': ('move', 'items'),
    'remap': ('buttons', 'layout'),
    'aura': ('darklink', 'effects'),
    'sword_glow': ('darklink', 'effects'),
    'low_hearts': ('darklink', 'lowhearts'),
    'rage': ('darklink', 'lowhearts'),
    'low_point': ('darklink', 'lowhearts'),
}
for _b in ('a', 'b', 'x', 'y', 'l3', 'r3', 'l', 'r', 'zl', 'zr', 'plus', 'minus', 'left', 'up', 'right', 'down'):
    CATEGORY['remap_' + _b] = ('buttons', 'rows')
del _b

# The window's own titles and help for a few switches (options.py's texts also make the in-game tab, so they are
# not changed for the window).
WINDOW_TEXT = {
    'aura': 'Red smoke',
    'sword_glow': 'Red Master Sword glow',
}
WINDOW_HELP = {
    'aura': 'The red smoke around Dark Link. Turn it off for Dark Link without it: his red eyes stay.',
    'sword_glow': 'The Master Sword shines with the glow it has in the fight with Ganon, in red (in that fight '
                  "too). Young Link's Kokiri Sword shines the same way.",
}
# Short words for the right of a section's heading.
SECTION_NOTE = {
    ('darklink', 'lowhearts'): 'the damage boost works without the look too',
    ('move', 'items'): 'quick swap may share its button with the sprint',
}

# The hookshot targets' choices, as their chips say them.
FILES_SHORT = {'off': 'Off', 'n64': 'As on the N64', 'trees': 'N64 + trees'}

# Navi's colours on her page: key -> (the card's words, the ball's colour; two for "as the look has it").
NAVI_SWATCH = {
    'auto': ('As the look has it', ('#E0352B', '#BFE3FF')),
    'game': ("The game's colour", '#BFE3FF'),
    'red': ('Red', '#E0352B'),
    'blue': ('Blue', '#4F8FE8'),
    'purple': ('Purple', '#9A5BD8'),
    'yellow': ('Yellow', '#F2CF3A'),
    'green': ('Green', '#4FBF5A'),
    'black': ('Black (white glow)', '#15151A'),
}

CHIPS_MOST = 7          # a button or choice switch with more choices than this gets a list instead of chips
STEPS_CHIPS = 6         # a number with at most this many values gets chips; more get a stepper
BUTTON_CHIP = {'Up': 'D-pad up', 'Down': 'D-pad down', 'Left': 'D-pad left', 'Right': 'D-pad right',
               'Minus': 'Minus (-)', 'Plus': 'Plus (+)'}


def parents(opts):
    """For each switch, the index of the switch it belongs to (the first switch of its feature), or None."""
    first = {}
    for i, o in enumerate(opts):
        first.setdefault(o['feature'], i)
    return [None if first[o['feature']] == i else first[o['feature']] for i, o in enumerate(opts)]


def order(opts):
    """The switches in the order the window shows them: each main switch, then the switches that belong to it
    (a new switch is always added at the end of options.py, wherever it is shown)."""
    up = parents(opts)
    n = len(opts)
    return [j for i in range(n) if up[i] is None for j in [i] + [k for k in range(n) if up[k] == i]]


def placement(opts):
    """(page, section) for each switch. CATEGORY first; a switch it does not know goes with the switch it belongs
    to, or by its options.py page into the section "More"."""
    up = parents(opts)
    out = [None] * len(opts)
    for i in order(opts):           # (a main switch is placed before the switches that belong to it)
        o = opts[i]
        if o['key'] in CATEGORY:
            out[i] = CATEGORY[o['key']]
        elif up[i] is not None:
            out[i] = out[up[i]]
        else:
            out[i] = (PAGE_FALLBACK.get(o.get('page', 'mods'), 'combat'), MORE[0])
    return out


def sections(page, opts):
    """A page's sections, top to bottom: [(key, title)], with "More" at the end when a switch goes there."""
    out = list(SECTIONS.get(page, []))
    if any(p == (page, MORE[0]) for p in placement(opts)):
        out.append(MORE)
    return out


def control(o):
    """How the window shows a switch: 'pill' (on/off), 'chips', 'stepper' (a number with many values) or 'list'."""
    if o['kind'] == 'switch':
        return 'pill'
    if o['kind'] == 'number':
        steps = (o['most'] - o['least']) // o.get('step', 1) + 1
        return 'chips' if steps <= STEPS_CHIPS else 'stepper'
    if o.get('compact'):
        return 'list'
    return 'chips' if len(choice_values(o)) <= CHIPS_MOST else 'list'


def choice_values(o):
    """What a button or choice switch stores for each of its choices: the button's name, or the label."""
    return list(o['buttons']) if o['kind'] == 'button' else list(o.get('labels', []))


def number_values(o):
    return list(range(o['least'], o['most'] + 1, o.get('step', 1)))


def chip_labels(o):
    """The words on a switch's chips."""
    if o['kind'] == 'button':
        return [BUTTON_CHIP.get(b, b) for b in o['buttons']]
    if o['kind'] == 'number':
        return ['%d%s' % (v, (' ' + o['unit']) if o.get('unit') else '') for v in number_values(o)]
    return list(o['labels'])


def title(o):
    return WINDOW_TEXT.get(o['key'], o['text'])


def help_text(o):
    return WINDOW_HELP.get(o['key'], o.get('help', ''))


def clash_pages(texts):
    """The pages a warning of options.clashes() is about (for the red marks in the sidebar)."""
    out = set()
    for t in texts:
        if t.startswith('The shield and'):
            out.update(('combat', 'move'))
        elif t.startswith('In the button layout'):
            out.add('buttons')
        else:
            out.update(SETTINGS_PAGES)
    return out


def note_pages(text):
    """The pages a note of options.notes() (or the window's own) is about."""
    if text.startswith('Quick swap and sprint'):
        return {'move'}
    if text.startswith('The red smoke and the glow'):
        return {'darklink'}
    if text.startswith('No button does'):
        return {'buttons'}
    return set(SETTINGS_PAGES)
