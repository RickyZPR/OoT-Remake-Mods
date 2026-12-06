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

from . import install, place, settings
from .options import OPTIONS, labels

MOD_ID = 'local/oot-remake-mods'
MOD_NAME = 'OoT Remake Mods'
FOLDER = 'local~oot-remake-mods'        # (the name Longshot gives a mod of its id under the profile's mods/)
RECORD = 'ootmods.json'
SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'longshot4', 'main.ts')
PERMISSIONS = ['exefs', 'memory.read', 'memory.write']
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


def rows_ts(features):
    """src/rows.ts: what the script needs of each switch."""
    out = ['// Written by OoT Remake Mods\' install.py from ootmods/options.py: never edit it by hand.',
           'export interface Row { id: string; index: number; feature: number; type: string; lo: number; hi: number }',
           'export const ROWS: readonly Row[] = [']
    for i in order():
        o = OPTIONS[i]
        lo, hi = value_range(o)
        typ = {'switch': 'toggle', 'number': 'slider'}.get(o['kind'], 'choice')
        feat = features.index(o['feature']) if o['feature'] in features else -1
        out.append('  { id: %s, index: %d, feature: %d, type: "%s", lo: %d, hi: %d },'
                   % (json.dumps(o['key']), i, feat, typ, lo, hi))
    out.append('];')
    out.append('export const STATUS = { id: %s } as const;' % json.dumps(STATUS_ID))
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


def game_exefs(profile):
    """The exefs folder the builder unpacked the profile's game into, when it is there (to fit the mod to)."""
    work = os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Longshot', 'cache', 'longshot-builder', 'work')
    name = os.path.basename(os.path.normpath(profile))
    try:
        found = [os.path.join(work, d, 'exefs') for d in os.listdir(work) if d.startswith(name + '-')]
    except OSError:
        return None
    found = [d for d in found if os.path.isfile(os.path.join(d, 'main'))]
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


def add(profile, values=None, version='0.0.0', game=None, log=print):
    """Put the mod into a Longshot 4 profile (or update it there) with these switches. The game is built again at
    the next start, after the player accepts the mod's code warning."""
    if not is_profile(profile):
        raise install.InstallError('%s is not a Longshot 4 profile (no profile.json)' % profile)
    exe = builder_exe(profile)
    game = game or game_exefs(profile)
    fit = install.Fit(install.read_exefs(game) if game else None, skip=TAKEN)
    if values is None:
        values = current_values(profile)
    values = settings.clean(values)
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
    sets = ['%s=%s' % (o['key'], json.dumps(to_setting(o, values[i])))
            for i, o in enumerate(OPTIONS) if values[i] != o['start']]
    if sets:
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
