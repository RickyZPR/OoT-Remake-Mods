"""The mod for Longshot 4 (the Rust rewrite, its Launcher's profiles): one mod in a profile's mods/ that brings the
module (exefs/subsdk9 and the patch for main, as for an emulator) and a script whose rows on the mod's page in the
Insert menu's Mods tab set the switches in the running game (longshot4/main.ts).

Longshot builds the module into the game once the player accepts the mod's code warning (the Mods tab, the
Launcher, or `Longshot.exe mod allow`), then the game is built again."""
import json
import os
import shutil
import subprocess
import tempfile

from . import install, place, settings, winlayout
from .options import OPTIONS, labels

MOD_ID = 'local/oot-remake-mods'
MOD_NAME = 'OoT Remake Mods'
FOLDER = 'local~oot-remake-mods'        # (the name Longshot gives a mod of its id under the profile's mods/)
RECORD = 'ootmods.json'
SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'longshot4', 'main.ts')
PERMISSIONS = ['exefs', 'memory.read', 'memory.write', 'ui.settings']
# Hooks at places Longshot hooks itself. It refuses a patch that changes one, the whole .ips with it (so none of the
# module would run). life_a is its rules.lifeHit; life_b goes with it (Hero mode).
TAKEN = ('life_a', 'life_b')

STATUS_ID = 'status'
STATUS_OPTIONS = ['Looking', 'Connected', 'Not found', 'Not running']
STATUS_HELP = ('Whether this page reaches the mod in the running game. The line below says more. Not found: '
               'accept the mod\'s code warning in the Mods tab and let Longshot build the game again.')


def longshot_root():
    return os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Longshot', 'data')


def default_profile():
    return os.path.join(longshot_root(), 'profiles', 'default')


def builder_exe(profile):
    """The Longshot.exe of the version the profile is built with."""
    prof = install.read_json(os.path.join(profile, 'profile.json')) or {}
    version = prof.get('version')
    if version:
        exe = os.path.join(longshot_root(), 'versions', version, 'Longshot.exe')
        if os.path.isfile(exe):
            return exe
    raise install.InstallError('no Longshot 4 builder found for the profile %s (is it a Longshot 4 profile?)' % profile)


def is_profile(path):
    prof = install.read_json(os.path.join(path, 'profile.json'))
    return bool(prof and prof.get('v') == 1 and 'mods' in prof)


def parents():
    """{block index: block index of the switch it is shown under}: a part's first switch is its main one."""
    first, out = {}, {}
    for i, o in enumerate(OPTIONS):
        first.setdefault(o['feature'], i)
        if first[o['feature']] != i:
            out[i] = first[o['feature']]
    return out


def order():
    """The rows in the OoT Mods window's order: each part's first switch, then that part's other switches."""
    up, out = parents(), []
    for i in range(len(OPTIONS)):
        if i not in up:
            out.append(i)
            out += [j for j in range(i + 1, len(OPTIONS)) if up.get(j) == i]
    return out


def value_range(o):
    if o['kind'] == 'switch':
        return 0, 1
    if o['kind'] in ('button', 'choice'):
        return 0, len(labels(o)) - 1
    return o['least'], o['most']


def to_setting(o, v):
    """A switch's value as its row keeps it."""
    return bool(v) if o['kind'] == 'switch' else int(v)


def toml_value(v):
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, str):
        return json.dumps(v, ensure_ascii=False)       # (a JSON string is a TOML basic string)
    if isinstance(v, list):
        return '[' + ', '.join(toml_value(x) for x in v) + ']'
    raise TypeError(v)


def rows():
    """The [[settings]] rows: one a switch, in the window's order, then the status row."""
    up, out = parents(), []
    for i in order():
        o = OPTIONS[i]
        r = dict(id=o['key'], type=None, label=o['text'], help=o['help'])
        if o['kind'] == 'switch':
            r['type'], r['default'] = 'toggle', bool(o['start'])
        elif o['kind'] in ('button', 'choice'):
            r['type'], r['options'], r['default'] = 'choice', labels(o), o['start']
        else:
            r['type'] = 'slider'
            r.update(min=o['least'], max=o['most'], step=o.get('step', 1), default=o['start'])
            if o.get('unit'):
                r['unit'] = o['unit']
        if i in up:
            r['shownIf'] = OPTIONS[up[i]]['key']
        out.append(r)
    out.append(dict(id=STATUS_ID, type='choice', label='Status', help=STATUS_HELP, options=STATUS_OPTIONS,
                    default=0, store='run'))
    return out


def manifest(version):
    lines = ['#:schema https://longshot.magicbean.dev/schemas/mod.schema.json',
             '# Written by OoT Remake Mods\' install.py (longshot4 add): changes are lost when it is written again.',
             'id = %s' % toml_value(MOD_ID), 'name = %s' % toml_value(MOD_NAME), 'version = %s' % toml_value(version),
             'description = %s' % toml_value('Manual shield, quick swap, sprint, auto-jump, Hero Mode, Dark Link\'s '
                                             'glow and a button layout. Its switches are on this page.'),
             'author = "RickyZPR"', 'license = "MIT"', 'api = "0.1"', 'runtime = "js"', 'entry = "src/main.ts"',
             'permissions = %s' % toml_value(PERMISSIONS), '', '[game]', 'builds = ["*"]']
    for r in rows():
        lines += ['', '[[settings]]'] + ['%s = %s' % (k, toml_value(v)) for k, v in r.items()]
    return '\n'.join(lines) + '\n'


def pages():
    """[(page key, title, [row ids])]: the window's pages that have switches, each switch in its section's order."""
    where = winlayout.placement(OPTIONS)
    out = []
    for key, title, _ in winlayout.PAGES:
        ids = [OPTIONS[i]['key'] for sec, _t in winlayout.sections(key, OPTIONS)
               for i in winlayout.order(OPTIONS) if where[i] == (key, sec)]
        if ids:
            out.append((key, title, ids))
    return out


def rows_ts(features):
    """src/rows.ts: what the script needs of each switch."""
    up = parents()
    out = ['// Written by OoT Remake Mods\' install.py from ootmods/options.py: never edit it by hand.',
           '// parent: the row this one shows under only while it is on (its shownIf in mod.toml), "" for none.',
           'export interface Row { id: string; index: number; feature: number; type: string; lo: number; hi: number;',
           '  parent: string }',
           'export const ROWS: readonly Row[] = [']
    for i in order():
        o = OPTIONS[i]
        lo, hi = value_range(o)
        typ = {'switch': 'toggle', 'number': 'slider'}.get(o['kind'], 'choice')
        feat = features.index(o['feature']) if o['feature'] in features else -1
        parent = OPTIONS[up[i]]['key'] if i in up else ''
        out.append('  { id: %s, index: %d, feature: %d, type: "%s", lo: %d, hi: %d, parent: %s },'
                   % (json.dumps(o['key']), i, feat, typ, lo, hi, json.dumps(parent)))
    out.append('];')
    out.append('export const STATUS = { id: %s } as const;' % json.dumps(STATUS_ID))
    out.append("// The page's headings, as the OoT Mods window's pages: each with its rows, in the window's order.")
    out.append('export const PAGES: { key: string; title: string; rows: string[] }[] = [')
    for key, title, rows in pages():
        out.append('  { key: %s, title: %s, rows: %s },' % (json.dumps(key), json.dumps(title), json.dumps(rows)))
    out.append('];')
    return '\n'.join(out) + '\n'


def write_mod(fit, folder, values, version):
    """Write the whole mod into `folder` (made or emptied of what an earlier write left)."""
    exefs = os.path.join(folder, 'exefs')
    src = os.path.join(folder, 'src')
    os.makedirs(exefs, exist_ok=True)
    os.makedirs(src, exist_ok=True)
    for old in os.listdir(exefs):
        if old.lower().endswith('.ips'):
            os.remove(os.path.join(exefs, old))
    install.write_file(os.path.join(exefs, place.MODULE_NAME), settings.module_with(fit.module, values))
    install.write_file(os.path.join(exefs, fit.build_id + '.ips'), place.ips32(fit.patches))
    install.write_file(os.path.join(folder, 'mod.toml'), manifest(version).encode('utf-8'))
    install.write_file(os.path.join(src, 'rows.ts'), rows_ts(fit.man['features']).encode('utf-8'))
    with open(SCRIPT, 'rb') as f:
        install.write_file(os.path.join(src, 'main.ts'), f.read())
    install.write_json(os.path.join(folder, RECORD),
                       dict(format=1, module_sha256=fit.man['module_sha256'], build_id=fit.build_id,
                            fitted=fit.game is not None, features=fit.features, sites=fit.sites()))
    return folder


def plain_path(path):
    """A path as compared with another: without the long-path prefix Longshot writes, in one case."""
    if path.startswith('\\\\?\\UNC\\'):
        path = '\\\\' + path[8:]
    elif path.startswith('\\\\?\\'):
        path = path[4:]
    return os.path.normcase(os.path.normpath(path))


def builder_work():
    """The folder of the builder's work folders: in the Launcher's Cache folder, which the player can move (the
    Launcher hands it to every build as LONGSHOT_CACHE), else in the default one."""
    local = os.environ.get('LOCALAPPDATA', '')
    cache = (install.read_json(os.path.join(local, 'LongshotLauncher', 'launcher-settings.json')) or {}).get('work')
    if not isinstance(cache, str) or not cache:
        cache = os.path.join(local, 'Longshot', 'cache')
    return os.path.join(cache, 'longshot-builder', 'work')


def game_exefs(profile):
    """The game's code modules, to fit the mod to, when they are there. A dump folder has them in its exefs/. For a
    .nup it is the exefs the builder unpacked it into, in the newest work folder that a finished build made from it:
    a work folder names the game folder it builds (game_folder.txt), and the game folder's longshot_build.json names
    its .nup. (Neither folder is named for the profile: a game folder is named for the mods whose code it builds in,
    'default' only while there are none.)"""
    game = (install.read_json(os.path.join(profile, 'profile.json')) or {}).get('game')
    if not isinstance(game, str) or not game:
        return None
    game = os.path.join(os.path.abspath(profile), game)        # (a relative game is the profile folder's)
    if os.path.isfile(os.path.join(game, 'exefs', 'main')):
        return os.path.join(game, 'exefs')
    work = builder_work()
    try:
        names = os.listdir(work)
    except OSError:
        return None
    found = []
    for name in names:
        try:
            with open(os.path.join(work, name, 'game_folder.txt'), encoding='utf-8') as f:
                folder = f.read().strip()
        except (OSError, ValueError):
            continue
        record = os.path.join(folder, 'longshot_build.json')
        built = install.read_json(record) if os.path.isabs(folder) else None
        dump = (built or {}).get('game')
        dump = dump.get('nup') if isinstance(dump, dict) else None
        exefs = os.path.join(work, name, 'exefs')
        if not (isinstance(dump, str) and plain_path(dump) == plain_path(game)
                and os.path.isfile(os.path.join(exefs, 'main'))):
            continue
        # A build makes exefs/ again from the game it is given and then checks it; only a finished one writes the
        # record. An exefs/ newer than the record is from a build that stopped, maybe of another copy of the game.
        try:
            if os.path.getmtime(exefs) > os.path.getmtime(record):
                continue
        except OSError:
            continue
        found.append(exefs)
    return max(found, key=os.path.getmtime) if found else None


def run(exe, profile, *args, check=True):
    p = subprocess.run([exe, '--profile', profile, '--output', 'text', 'mod'] + list(args),
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    text = (p.stdout + p.stderr).strip()
    if check and p.returncode:
        raise install.InstallError('Longshot.exe mod %s: %s' % (' '.join(args), text or 'code %d' % p.returncode))
    return p.returncode, text


def current_values(profile):
    """The switches as the profile's mod has them now (its module's block), else the starting ones."""
    return settings.carried(os.path.join(profile, 'mods', FOLDER, 'exefs', place.MODULE_NAME))


def row_values(exe, profile):
    """The switches as the rows of the profile's mod have them (Longshot keeps a row's value apart from the mod's
    files, and the page writes the rows into the game), None when they cannot be read."""
    p = subprocess.run([exe, '--profile', profile, '--output', 'json', 'mod', 'settings', MOD_ID],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    try:
        got = {s['id']: s['value'] for s in json.loads(p.stdout)['result']['settings']}
    except (ValueError, KeyError, TypeError):
        return None
    if p.returncode:
        return None
    out = current_values(profile)
    for i, o in enumerate(OPTIONS):
        v = got.get(o['key'])
        try:
            if isinstance(v, bool):
                out[i] = int(v)
            elif isinstance(v, (int, float)):
                out[i] = int(round(v))
        except (ValueError, OverflowError):
            pass
    return out


def on_step(values):
    """The switches with each slider's value on a step of its row: Longshot refuses a value between two steps."""
    out = list(values)
    for i, o in enumerate(OPTIONS):
        step = o.get('step', 1)
        if o['kind'] in ('switch', 'button', 'choice') or step <= 1:
            continue
        n = (int(out[i]) - o['least'] + step // 2) // step
        out[i] = min(o['least'] + n * step, o['least'] + (o['most'] - o['least']) // step * step)
    return out


def add(profile, values=None, version='0.0.0', game=None, log=print):
    """Put the mod into a Longshot 4 profile (or update it there). The switches given become its rows' values.
    Without them, an installed mod's rows stay as the player left them, and its module starts with them. The game
    is built again at the next start, after the player accepts the mod's code warning."""
    if not is_profile(profile):
        raise install.InstallError('%s is not a Longshot 4 profile (no profile.json)' % profile)
    exe = builder_exe(profile)
    game = game or game_exefs(profile)
    code = install.read_exefs(game) if game else None
    fit = install.Fit(None, skip=TAKEN)             # (the version the mod was made for: the one Longshot 4 builds)
    if code is not None and code.build_id != fit.build_id:
        log('The game in %s is another version (build %s) than the one Longshot 4 builds (build %s): the mod is '
            'made for that one.' % (game, code.build_id[:16], fit.build_id[:16]))
    elif code is not None:
        fit = install.Fit(code, skip=TAKEN)
    keep = values is None
    if keep:
        values = row_values(exe, profile) or current_values(profile)
    values = on_step(settings.clean(values))
    if fit.missing():
        log('Not fitted to this game: %s' % ', '.join(fit.missing()))
    with tempfile.TemporaryDirectory(prefix='ootmods-ls4-') as tmp:
        folder = write_mod(fit, os.path.join(tmp, 'oot-remake-mods'), values, version)
        # (check is a package's: it refuses any exefs/ file, which a folder mod with the permission exefs may have)
        bare = os.path.join(tmp, 'check', 'oot-remake-mods')
        shutil.copytree(folder, bare, ignore=shutil.ignore_patterns('exefs'))
        code, text = run(exe, profile, 'check', bare, check=False)
        if code:
            raise install.InstallError('the mod did not pass Longshot\'s check:\n%s' % text)
        installed = os.path.isdir(os.path.join(profile, 'mods', FOLDER))
        args = ['add', folder] + (['--replace'] if installed else [])
        log(run(exe, profile, *args)[1])
    if not keep:
        # Every row: Longshot keeps a row's value after the mod is removed, so a row left alone may hold an old one.
        sets = ['%s=%s' % (o['key'], json.dumps(to_setting(o, values[i]))) for i, o in enumerate(OPTIONS)]
        run(exe, profile, 'settings', MOD_ID, *sum((['--set', s] for s in sets), []))
    return fit


def remove(profile, log=print):
    exe = builder_exe(profile)
    if not os.path.isdir(os.path.join(profile, 'mods', FOLDER)):
        log('The mod is not in this profile.')
        return
    log(run(exe, profile, 'remove', MOD_ID)[1])


def status(profile):
    """(state, text): 'absent', 'off', 'waits' (its code waits for acceptance or a build), 'ok'."""
    if not os.path.isdir(os.path.join(profile, 'mods', FOLDER)):
        return 'absent', 'not installed'
    prof = install.read_json(os.path.join(profile, 'profile.json')) or {}
    entry = next((m for m in prof.get('mods', []) if m.get('id') == MOD_ID), None)
    if not entry or not entry.get('on'):
        return 'off', 'installed, switched off'
    try:
        code, text = run(builder_exe(profile), profile, 'build-state', check=False)
    except (install.InstallError, OSError) as e:
        return 'ok', 'installed (%s)' % e
    lines = [ln for ln in text.splitlines() if MOD_ID in ln or 'oot-remake-mods' in ln]
    return 'ok', 'installed' + ('\n' + '\n'.join(lines) if lines else '')
