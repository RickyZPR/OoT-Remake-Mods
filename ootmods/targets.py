"""The copies of the game on a PC: an emulator's mod folder for the game, or the game folder of a PC port
(Hookshot, Longshot or ReLink). Finding them, saying how the mod stands in each, putting it in, repairing
and removing it, building a port's folder again, and turning a copy's other mods on and off."""
import glob
import mmap
import os
import re
import json
import shutil
import subprocess
import sys

from . import gameini, hookshot_files, install, live, nso, options, place, ports, settings
from . import source as sources

TITLE = '0400486024DEC000'
OFF_DIR = 'load-disabled'           # beside an emulator's "load" folder: the mods that are turned off
APP = 'OoT Mods'
LOOK_NAME = 'OoT Mods - Look'       # Dark Link's look and Navi's colour (the folder ootmods.look writes)
LOOK_STAMP = 'ootmods-look.json'
OURS = (install.MOD_NAME, hookshot_files.NAME, LOOK_NAME)
TAIL = 15                           # lines of the builder's output kept for an error message
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)

EMULATOR_TEXT = {
    'absent': ('Not installed', 'Install'),
    'ok': ('Installed', ''),
    'old': ('An older version of the mod is installed', 'Update'),
    'broken': ('Files of the mod are missing', 'Repair'),
    'refit': ('The game was updated after the mod was installed: the mod must be fitted to it', 'Repair'),
}
HOOKSHOT_TEXT = {                   # (for the game folder of any port)
    'nofolder': ('Not a game folder that its builder can build again (it keeps no game code)', ''),
    'absent': ('Not installed', 'Install'),
    'dropped': ('The game was built again from the dump, and the mod went with the old code', 'Repair'),
    'broken': ('Only a part of the mod is there', 'Repair'),
    'old': ('An older version of the mod is installed', 'Update'),
    'unbuilt': ('The mod is in the code; the game has not been built with it yet', 'Build'),
    'ok': ('Installed', ''),
}


class OtherBuilder(install.InstallError):
    """The port's builder on this PC is another version than the one a game folder was built with. Building
    with it also brings the game to that version, and that is for the player to say."""


class NeedsGame(install.InstallError):
    """The job needs the game's own files (the player's dump), and none were given."""


class BuildElsewhere(install.InstallError):
    """A game folder cannot be built again from here, and the port's own program can do it (.how: the way).
    What an install or a remove changes in the code the folder keeps is done all the same; that build takes
    it up, because the builder keeps the folder's code as long as it is given the same game files."""

    def __init__(self, why, how):
        install.InstallError.__init__(self, '%s: %s' % (why, how))
        self.why, self.how = why, how


def end_tree(proc):
    """End a program and the ones it started."""
    try:
        subprocess.call(['taskkill', '/F', '/T', '/PID', str(proc.pid)], stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except OSError:
        pass
    try:
        proc.kill()
    except OSError:
        pass


def config_dir():
    if os.name == 'nt':
        base = os.environ.get('APPDATA') or os.path.expanduser('~')
    else:
        base = os.environ.get('XDG_CONFIG_HOME') or os.path.join(os.path.expanduser('~'), '.config')
    return os.path.join(base, APP)


subdirs, first_line = ports.subdirs, ports.first_line


def same_id(a, b):
    """True when two build ids name the same build of the game (an emulator's log leaves the zeros at the end
    of one away)."""
    a, b = a.upper().rstrip('0'), b.upper().rstrip('0')
    return bool(a) and a == b


def plain_name(name):
    if not name or name in ('.', '..') or any(c in name for c in '/\\:*?"<>|'):
        raise install.InstallError('"%s" is not the name of a mod folder' % name)
    return name


# ---- the builders of the PC ports on this PC ----

usable = ports.usable


def builder_tools():
    """The tools folders of the ports' builders on this PC: of each port, the current and the newest first; then
    those of the portable launchers that built the game folders the player added."""
    return ports.tools(added_folders())


def added_folders():
    """The game folders the player added by hand (config.json "copies", as Config reads them)."""
    data = install.read_json(os.path.join(config_dir(), 'config.json')) or {}
    copies = data.get('copies') if isinstance(data.get('copies'), list) else []
    return [c['path'] for c in copies if isinstance(c, dict) and c.get('kind') == 'hookshot'
            and isinstance(c.get('path'), str) and c['path']]


def helper_python(needs=('zstandard',)):
    """A Python that has the packages this one may lack (needs: their import names): the first that a port's
    builder brings with all of them, else the newest installed Python that imports them all (a player with only an
    emulator may have put the packages into Python 3.14 while the window runs on another Python). None when no
    Python has them. Start it with helper_flags()."""
    for tools in builder_tools():
        python = os.path.join(tools, 'python', 'python.exe')
        try:
            have = {re.split(r'[.-]', n, 1)[0].lower()
                    for n in os.listdir(os.path.join(tools, 'python', 'Lib', 'site-packages'))}
        except OSError:
            continue
        if os.path.isfile(python) and all(n.lower() in have for n in needs):
            return python
    me = os.path.normcase(os.path.abspath(sys.executable or 'python'))
    for python in installed_pythons():
        if os.path.normcase(os.path.abspath(python)) != me and _imports(python, needs):
            return python
    return None


def builder_python(python):
    """True when python is the Python a port's builder brings."""
    folder = os.path.normcase(os.path.abspath(os.path.dirname(python)))
    return any(folder == os.path.normcase(os.path.abspath(os.path.join(t, 'python'))) for t in builder_tools())


def helper_flags(python):
    """How to start a helper Python: a builder's own apart from the player's Python settings (-I); an installed one
    with -E alone, so that it still finds what pip put into the player's own folder (pip install --user)."""
    return ['-I'] if builder_python(python) else ['-E']


def _imports(python, needs):
    """True when that Python, started as a helper is (helper_flags), imports every package in needs."""
    try:
        return subprocess.run([python] + helper_flags(python) + ['-c', 'import ' + ', '.join(needs)],
                              cwd=os.path.dirname(python) or None, stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30,
                              creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)).returncode == 0
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


def installed_pythons():
    """The python.exe of every Python that Windows lists as installed (PEP 514: what the python.org installers and
    the Python install manager write into the registry), the newest version first."""
    try:
        import winreg
    except ImportError:
        return []
    found = {}

    def subkeys(key):
        i = 0
        while True:
            try:
                yield winreg.EnumKey(key, i)
            except OSError:
                return
            i += 1

    def value(key, name):
        try:
            got = winreg.QueryValueEx(key, name)[0]
        except OSError:
            return ''
        return got if isinstance(got, str) else ''

    views = [(winreg.HKEY_CURRENT_USER, 0), (winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_64KEY),
             (winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_32KEY)]
    for hive, view in views:
        try:
            root = winreg.OpenKey(hive, r'Software\Python', 0, winreg.KEY_READ | view)
        except OSError:
            continue
        with root:
            for company in list(subkeys(root)):
                if company.lower() == 'pylauncher':
                    continue
                try:
                    company_key = winreg.OpenKey(root, company)
                except OSError:
                    continue
                with company_key:
                    for tag in list(subkeys(company_key)):
                        try:
                            with winreg.OpenKey(company_key, tag) as tag_key, \
                                    winreg.OpenKey(tag_key, 'InstallPath') as where:
                                exe = value(where, 'ExecutablePath') or (
                                    value(where, '') and os.path.join(value(where, ''), 'python.exe'))
                                version = value(tag_key, 'SysVersion') or tag
                        except OSError:
                            continue
                        number = re.search(r'(\d+)\.(\d+)', version)
                        if exe and os.path.isfile(exe):
                            found.setdefault(os.path.normcase(os.path.abspath(exe)),
                                             ((int(number.group(1)), int(number.group(2))) if number else (0, 0),
                                              exe))
    return [exe for _, exe in sorted(found.values(), key=lambda v: v[0], reverse=True)]


# A port's builder brings a reader for the packed code of a game dump: nso.py uses it when the zbic package
# is not installed.
nso.ZBIC_DLLS[:] = [os.path.join(t, 'third_party', 'zbic', 'zbic.dll') for t in builder_tools()]


def kept_build(folder):
    """The build of the game whose code a port's game folder keeps ('' when it keeps none)."""
    try:
        with open(os.path.join(install.kept_dir(folder), 'main'), 'rb') as f:
            head = f.read(0x60)
    except OSError:
        return ''
    return head[0x40:0x54].hex().upper() if len(head) == 0x60 and head[:4] == b'NSO0' else ''


# ---- what the player set ----

class Config:
    """The player's own settings, in one file apart from the games: the switches, the copies of the game they
    added by hand, where the game's files were read from last, what was last written to (or taken from) the
    settings file of each Longshot game ("game_ini"), and where the in-game tab is built ("tab_root"). Fields it
    does not know are kept as they are when it saves."""

    def __init__(self, path=None):
        self.path = path or os.path.join(config_dir(), 'config.json')
        data = install.read_json(self.path) or {}
        self.data = data
        copies = data.get('copies') if isinstance(data.get('copies'), list) else []
        self.copies = [dict(kind=c['kind'], path=c['path']) for c in copies
                       if isinstance(c, dict) and c.get('kind') in ('emulator', 'hookshot')
                       and isinstance(c.get('path'), str) and c['path']]
        self.options = data.get('options') if isinstance(data.get('options'), dict) else {}
        self.source = data.get('source') if isinstance(data.get('source'), str) else ''
        programs = data.get('programs') if isinstance(data.get('programs'), list) else []
        self.programs = [p for p in programs if isinstance(p, str) and p]
        # normcase(a Longshot game's longshot_options.ini) -> {key: value}: the switches this app last wrote there
        # or took from there (only writes that went through count)
        self.game_ini = self.inis_of(data)
        self.tab_root = self.root_of(data)
        # as read: save() writes only what this instance changed of these two, and keeps what another program
        # (the window, install.py) wrote there meanwhile
        self.had_ini, self.had_root = {k: dict(v) for k, v in self.game_ini.items()}, self.tab_root

    @staticmethod
    def inis_of(data):
        inis = data.get('game_ini') if isinstance(data.get('game_ini'), dict) else {}
        return {k: {key: n for key, n in v.items() if key in options.INDEX and type(n) is int}
                for k, v in inis.items() if isinstance(k, str) and isinstance(v, dict)}

    @staticmethod
    def root_of(data):
        return data.get('tab_root') if isinstance(data.get('tab_root'), str) else ''

    def values(self):
        """The switches as the player set them; None when they never set any."""
        if not self.options:
            return None
        out = settings.defaults()
        for i, o in enumerate(options.OPTIONS):
            v = self.options.get(o['key'])
            if type(v) is int and settings.fits(i, v):
                out[i] = v
        return out

    def set_values(self, values):
        self.options = {o['key']: v for o, v in zip(options.OPTIONS, settings.clean(values))}

    def record_ini(self, path, got):
        """Remember what a game's settings file holds now that this app wrote there or took from there."""
        self.game_ini[ini_key(path)] = dict(got)

    def save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        now = install.read_json(self.path)
        now = now if isinstance(now, dict) else {}
        out = dict(now or self.data)        # (fields of a newer version of the app stay)
        inis = self.inis_of(now)            # what is there now, with what this instance changed put over it
        for k, v in self.game_ini.items():
            if self.had_ini.get(k) != v or k not in inis:
                inis[k] = dict(v)
        root = self.tab_root if self.tab_root != self.had_root else self.root_of(now)
        out.update(format=1, options=self.options, copies=self.copies, source=self.source, programs=self.programs,
                   game_ini=inis)
        if root:
            out['tab_root'] = root
        else:
            out.pop('tab_root', None)
        install.write_json(self.path, out)
        self.data, self.game_ini, self.tab_root = out, inis, root
        self.had_ini, self.had_root = {k: dict(v) for k, v in inis.items()}, root


def ini_key(path):
    """How config.json's "game_ini" names a settings file."""
    return os.path.normcase(os.path.abspath(path))


# ---- an emulator ----

EXEFS_LINE = re.compile(rb'Patching ExeFS for title_id=([0-9A-Fa-f]{16})')
MAIN_LINE = re.compile(rb'build_id=([0-9A-Fa-f]{8,64}), name=main\b|name=main, build_id=([0-9A-Fa-f]{8,64})')


_logs = {}                          # log file -> (its time, its size, the build it names)


def logged_build(path):
    """The build of the game an emulator ran last, as its log says it ('' when it does not say)."""
    try:
        st = os.stat(path)
    except OSError:
        return ''
    had = _logs.get(path)
    if not had or had[:2] != (st.st_mtime_ns, st.st_size):
        _logs[path] = had = (st.st_mtime_ns, st.st_size, read_log(path))
    return had[2]


def read_log(path):
    try:
        with open(path, 'rb') as f:
            with mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as log:
                starts = [(m.start(), m.group(1).decode().upper()) for m in EXEFS_LINE.finditer(log)]
                for i in range(len(starts) - 1, -1, -1):
                    if starts[i][1] != TITLE:
                        continue
                    end = starts[i + 1][0] if i + 1 < len(starts) else len(log)
                    m = MAIN_LINE.search(log, starts[i][0], end)
                    return (m.group(1) or m.group(2)).decode().upper() if m else ''
    except (OSError, ValueError):               # no log, or an empty one
        pass
    return ''


def changed(path):
    """When a file was last written; 0 for one that is gone (an emulator renames its log as it starts)."""
    try:
        return os.path.getmtime(path)
    except OSError:
        return 0.0


class Emulator:
    """The game in an emulator of the yuzu family (Fritchii, Eden ...): its folder of mods for the game."""
    kind = 'emulator'

    def __init__(self, path, by_hand=False):
        self.path = os.path.abspath(path)                   # <the emulator's data>/load/<the game's id>
        self.data = os.path.dirname(os.path.dirname(self.path))
        name = os.path.basename(self.data)
        if name.lower() == 'user':                          # a portable emulator keeps its data beside its exe
            name = os.path.basename(os.path.dirname(self.data))
        self.name = name[:1].upper() + name[1:]
        self.mods_dir = self.path
        self.by_hand = by_hand

    def title(self):
        return self.name

    def module(self):
        return os.path.join(self.path, install.MOD_NAME, 'exefs', place.MODULE_NAME)

    def game_build(self):
        """The build of the game this emulator ran last ('' when its log does not say)."""
        logs = [p for p in glob.glob(os.path.join(glob.escape(self.data), 'log', '*log*.txt')) if os.path.isfile(p)]
        logs.sort(key=changed, reverse=True)
        for path in logs:
            build = logged_build(path)
            if build:
                return build
        return ''

    def state(self):
        """(state, record): the states of install.emulator_state, and 'refit' when the emulator has since run
        another version of the game than the one the mod was fitted to."""
        state, rec = install.emulator_state(self.path)
        if state in ('ok', 'old') and rec and isinstance(rec.get('build_id'), str):
            ran = self.game_build()         # (rec['ran']: what the log said when the mod was installed)
            if ran and not same_id(ran, rec['build_id']) and not same_id(ran, str(rec.get('ran') or '')):
                return 'refit', rec
        return state, rec

    def values(self):
        """The switches the game starts with here; None when the mod is not here."""
        got = settings.read_file(self.module())
        if not got or not got[1]['count']:
            return None
        return settings.clean(got[1]['opt'], got[1]['count'])

    def save(self, values):
        if self.values() is None:
            return False
        try:
            return install.emulator_save(self.path, values)
        except OSError:
            return False

    def save_all(self, values):
        """(saved, what happened to a game's settings file): an emulator has none."""
        return self.save(values), None

    def install(self, values=None, game=None, log=print, copies=()):
        """Put the mod in, or replace the one that is there. `game`: the game's code to fit it to; without it
        the mod is installed for the version it was made for, or fitted to the code that a port's game folder
        among `copies` keeps when the emulator runs another version."""
        ran = self.game_build()
        known = nominal()[1]
        if game is None and ran and not same_id(ran, known):
            game = kept_game(ran, copies)
            if game is None:
                raise NeedsGame(
                    'the game in %s is another version (build %s) than the one this mod was made for (build %s). '
                    'With the game\'s own files, your dump of that version, the mod can be fitted to it'
                    % (self.name, ran[:16], known[:16]))
            log('Fitting the mod to the game code that a Hookshot, Longshot or ReLink game folder keeps (build %s).'
                % ran[:16])
        fit = install.Fit(game)
        if ran and not same_id(ran, fit.build_id):
            log('Note: %s last ran the game as build %s, and these game files are build %s. If the mod does not '
                'show in the game, fit it to the files of the version you play.' % (self.name, ran[:16],
                                                                                   fit.build_id[:16]))
        os.makedirs(self.path, exist_ok=True)
        install.write_emulator(fit, self.path, values, ran)
        report(fit, log)
        if not ran:
            log('Which version of the game %s has could not be checked (it has not run the game yet, or keeps '
                'no log).' % self.name)
        for mod, why in install.conflicts(self.path, fit.sites(), fit.build_id):
            log('Note: turn off the mod "%s": %s.' % (mod, why))
        return fit

    def remove(self):
        install.remove_emulator(self.path)

    def conflicts(self):
        """Other mods here that get in this one's way: {name: why}."""
        rec = install.emulator_state(self.path)[1] or {}
        sites, build = nominal()
        if isinstance(rec.get('sites'), list) and isinstance(rec.get('build_id'), str):
            sites, build = rec['sites'], rec['build_id']
        out = {}
        for mod, why in install.conflicts(self.path, sites, build):
            out.setdefault(mod, why)
        return out

    def off_dir(self):
        return os.path.join(self.data, OFF_DIR, TITLE)

    def mods(self):
        """The other mods of the game here: [(name, is it on)]."""
        out = {n: False for n in subdirs(self.off_dir())}
        out.update((n, True) for n in subdirs(self.path))
        return sorted(((n, on) for n, on in out.items() if n not in OURS), key=lambda m: m[0].lower())

    def switch(self, name, on):
        """Turn another mod on or off: its folder moves between the emulator's mod folder and one beside it."""
        plain_name(name)
        here, away = os.path.join(self.path, name), os.path.join(self.off_dir(), name)
        src, dst = (away, here) if on else (here, away)
        if not os.path.isdir(src):
            if os.path.isdir(dst):
                return
            raise install.InstallError('%s has no mod "%s"' % (self.name, name))
        if os.path.exists(dst):
            raise install.InstallError('the mod "%s" is there twice, on and off: remove one of %s and %s'
                                       % (name, here, away))
        try:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            # A rename and nothing else: it moves the whole folder or leaves it as it is. (shutil.move would
            # answer a refused rename, which is what a file held open by the running game gives, with a copy
            # and a delete that stops half way.)
            os.rename(src, dst)
        except OSError as e:
            raise install.InstallError('the mod "%s" cannot be moved (is the game running?): %s' % (name, e))

    def romfs(self):
        return None

    def running(self):
        return []


# ---- the game folder of a PC port: Hookshot, Longshot or ReLink ----

class Hookshot:
    """The game as a port's builder made it for the PC: a folder with the game, and the code it was built from.
    `port` (ports.py) says whose folder it is, Hookshot's, Longshot's or ReLink's; the folder itself says so when
    it is not given."""
    kind = 'hookshot'                   # (of any port: the player's settings file knows them by this word)

    def __init__(self, path, by_hand=False, port=None):
        self.path = os.path.abspath(path)
        self.name = os.path.basename(self.path) or self.path
        self.port = port or ports.of(self.path)
        self.mods_dir = os.path.join(self.path, 'mods')
        self.by_hand = by_hand
        self.ini_result = None          # what the last install did to the game's settings file (save_ini())

    def title(self):
        return ports.title(self.port, self.path)

    def longshot(self):
        """True for a Longshot game folder: its game keeps the switches in its settings file too (the in-game
        tab), and takes them from there when it starts."""
        return self.port is ports.LONGSHOT

    def ini(self):
        """The settings file (longshot_options.ini) the game of this folder reads; None for Hookshot."""
        return gameini.path_for(self.path) if self.longshot() else None

    def baked(self):
        """The switches as the built game (image.bin) holds them, as the game starts with them: (the block's
        count, opt[:count]). The kept module's when image.bin has no block; None when neither has one."""
        for path in (os.path.join(self.path, 'image.bin'), self.module()):
            got = settings.read_file(path)
            if got and got[1]['count']:
                return got[1]['count'], got[1]['opt'][:got[1]['count']]
        return None

    def save_ini(self, values):
        """Write the switches that were just baked into this Longshot folder's image.bin into its game's settings
        file as well: every switch, and ootmods_base (the CRC of the switches as the block holds them). Returns
        (the file, {key: value}) when the file holds them now; None when there is nothing to write (Hookshot, no
        block in image.bin); 'later' while a game that reads the file runs (it owns the file then: it is written
        once that game has closed); False when the file could not be written."""
        if not self.longshot():
            return None
        got = settings.read_file(os.path.join(self.path, 'image.bin'))
        if not got or not got[1]['count']:
            return None
        path = self.ini()
        if self.ini_busy(path):
            return 'later'
        vals = settings.clean(values)
        if not gameini.write(path, vals, gameini.base_of(vals, got[1]['count'])):
            return False
        return path, gameini.as_dict(vals)

    def ini_busy(self, path=None):
        """Does a running game own this Longshot folder's settings file now? Its own game; for a file that
        several games share (the launcher's user folder, HOS_OPTIONS_FILE) any running Longshot game."""
        path = path or self.ini()
        if gameini.beside(self.path, path):
            return bool(self.running())
        return bool(live.port_running(ports.LONGSHOT))

    def module(self):
        return os.path.join(install.kept_dir(self.path), place.MODULE_NAME)

    def state(self):
        return install.hookshot_state(self.path)

    def values(self):
        got = settings.read_file(self.module())
        if not got or not got[1]['count']:
            return None
        return settings.clean(got[1]['opt'], got[1]['count'])

    def save(self, values):
        """Set the switches the game starts with: in the code it is built from, and in the built game."""
        ok = self.save_all(values)[0]
        return bool(ok) and ok != 'later'

    def save_all(self, values):
        """save(), and for Longshot the game's settings file after image.bin: (saved, save_ini()'s answer, None
        when image.bin was not written). A Longshot folder whose game runs is held: ('later', 'later'), nothing
        written. Its game gets the switches through the live push, and its tab keeps them in the settings file
        with the CRC of image.bin as the game started; a bake now would make the tab's later changes look older
        than image.bin. The kept module, image.bin and the settings file get the switches once it has closed."""
        if self.longshot() and self.values() is not None and self.running():
            return 'later', 'later'
        kept, image = install.hookshot_save(self.path, values)
        return kept or image, (self.save_ini(values) if image else None)

    def running(self):
        return live.hookshot_running(self.path)

    def romfs(self):
        folder = os.path.join(self.path, 'romfs')
        return sources.FolderRomfs(folder) if os.path.isdir(os.path.join(folder, 'Phive')) else None

    def version(self):
        """What the folder says about the builder that made it: {'version': ..., 'builder': ...}."""
        return ports.read_pairs(os.path.join(self.path, self.port.version_file))

    def tools(self):
        """The builder that can build this folder: (its tools folder, its version, True when that is the
        version the folder was built with)."""
        port = self.port.for_game(self.path)        # (a portable launcher's game: that launcher's builders too)
        ver = self.version()
        want = ver.get('version', '')
        tried = []
        if ver.get('builder'):
            tried.append(os.path.join(os.path.dirname(ver['builder']), 'tools'))
        for tools in tried + port.tools_of(want) + port.tools():
            if usable(tools):
                have = first_line(os.path.join(tools, 'version.txt'))
                return tools, have, bool(have) and have == want
        looked = [os.path.dirname(t) for t in tried] + port.roots()
        raise BuildElsewhere('no %s%s was found on this PC to build %s with (looked in %s)'
                             % (port.builder, ' ' + want if want else '', self.path, ', '.join(looked) or 'no folder'),
                             'build the game again with %s itself, from the same game files and into the same '
                             'folder' % port.app)

    def build_plan(self, other_builder=False):
        """What building this folder again runs: (command, the folder to run it in, its environment, the file
        the builder writes its output to). Raises when the folder cannot be built, or should not be."""
        port = self.port.for_game(self.path)        # (a portable launcher's game: its work folder and settings)
        if self.running():
            raise install.InstallError('the game in %s is running: close it first' % self.path)
        if not os.path.isfile(os.path.join(install.kept_dir(self.path), 'main')) \
                or not os.path.isdir(os.path.join(self.path, 'romfs')):
            raise install.InstallError('%s does not keep what a build needs (the game\'s code and files): build '
                                       'the game from your dump with %s first' % (self.path, port.app))
        tools, have, same = self.tools()
        ver = self.version()
        if not same and not other_builder:
            raise OtherBuilder('this game was built with %s %s, and the builder on this PC is %s: '
                               'building the game again also updates it to %s'
                               % (port.builder, ver.get('version') or 'of an unknown version',
                                  have or 'another version', have or 'that version'))
        if os.path.isfile(os.path.join(self.path, port.home_mark)):
            # (a build that is not started by that builder takes the folder's tie to it away)
            raise BuildElsewhere('this game belongs to a portable %s, and a build from here would cut it loose '
                                 'from that builder' % port.builder,
                                 'build the game again in that builder itself, from the same game files and '
                                 'into the same folder')
        env = dict(os.environ)
        for key, value in port.build_env().items():         # what the player set for builds in the port's launcher
            env.setdefault(key, value)
        env.update(port.tools_env(tools))                   # the folders that came with the builder's tools
        env[port.env + 'NO_UPDATE_CHECK'] = '1'
        # The game's own update offer starts the builder named in the folder's version file, and a build writes
        # that line only from these two variables.
        exe, args = ver.get('builder', ''), ver.get('builder_args', '')
        if exe and not os.path.isfile(exe):                 # that builder is gone: the one that builds it now
            exe, args = port.builder_exe(tools), ''
            if not os.path.isfile(exe):
                exe = ''
        for key, value in ((port.env + 'BUILDER_EXE', exe), (port.env + 'BUILDER_ARGS', args)):
            if value:
                env[key] = value
            else:
                env.pop(key, None)
        # A game built with NVIDIA DLSS keeps it only when the build is given NVIDIA's files again. A launcher
        # whose DLSS switch is on builds its next game with DLSS (ReLink's), and so does a build from here.
        dlss = os.path.isfile(os.path.join(self.path, 'ngx', 'nvngx_dlss.dll'))
        if (dlss or port.dlss_wanted()) and not env.get(port.env + 'NGX_SDK'):
            sdk = dlss_sdk(port, tools)
            if sdk:
                env[port.env + 'NGX_SDK'] = sdk
            elif dlss:
                raise BuildElsewhere(
                    'this game was built with NVIDIA DLSS, and a build from here would leave DLSS out',
                    'build the game again in %s itself, from the same game files and into the same folder, with '
                    'DLSS ticked' % port.app)
        # A game built with AMD FSR is built with it again by itself; AMD's files for it are where the
        # builder fetched them to.
        if os.path.isfile(os.path.join(self.path, port.fsr_mark)) and not env.get(port.env + 'FFX_SDK'):
            for folder in port.sdks(tools, 'ffx-sdk'):
                if os.path.isdir(folder):
                    env[port.env + 'FFX_SDK'] = folder
                    break
        os.makedirs(config_dir(), exist_ok=True)
        out = os.path.join(config_dir(), port.key + '-build.log')
        cmd = [os.path.join(tools, 'python', 'python.exe'), '-I', '-u', 'nx2/make_game.py', '--update', self.path,
               '--log', out]
        work = port.work()
        if work:                    # where the port's launcher builds: only what changed is compiled again
            cmd += ['--work', work]
        return cmd, tools, env, out

    def run_build(self, plan, log=print):
        cmd, cwd, env, out = plan
        log('Building the game in %s again with %s. This takes about a quarter of an hour.'
            % (self.path, self.port.builder))
        tail = []
        try:
            proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT,
                                    creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except OSError as e:
            raise install.InstallError('%s could not be started: %s' % (self.port.builder, e))
        with proc:
            asked = False               # (Ctrl+C on the command line. The builder has no console to hear it.)
            while True:
                try:
                    for raw in proc.stdout:
                        line = raw.decode('utf-8', 'replace').rstrip()
                        if line.startswith('@@'):
                            if progress_of(line):
                                log(line)
                        elif line:
                            tail = (tail + [line])[-TAIL:]
                    break
                except KeyboardInterrupt:
                    if asked:
                        end_tree(proc)
                        raise install.InstallError(
                            'the build was stopped before it was done. The game in %s may be half built: build '
                            'it again before you play ("build" here, or in %s)' % (self.path, self.port.app))
                    asked = True
                    log('The build goes on: a build that is stopped can leave the game folder half made. Press '
                        'Ctrl+C once more to stop it all the same.')
        if proc.returncode:
            raise install.InstallError('the build stopped with an error. The builder\'s last lines:\n  %s\n'
                                       'All of its output is in %s' % ('\n  '.join(tail), out))

    def build(self, log=print, other_builder=False):
        """Build the game again from the code the folder keeps."""
        self.run_build(self.build_plan(other_builder), log)

    def install(self, values=None, log=print, build=True, other_builder=False):
        """Put the mod into the code the folder is built from, fitted to that code, and build the game."""
        plan = later = None
        if build:
            try:
                plan = self.build_plan(other_builder)
            except BuildElsewhere as e:     # the mod goes into the code all the same: the next build has it
                later = e
        game = install.hookshot_read(self.path)
        fit = install.Fit(game)
        install.write_hookshot(fit, self.path, values)
        report(fit, log)
        if later:
            raise install.InstallError('%s. The mod is now in the code this game folder is built from: %s, and '
                                       'it will be in the game' % (later.why, later.how))
        if not build:
            if self.state()[0] != 'ok':     # (it is 'ok' when the built game holds this very mod already)
                log('The mod is in the code this game folder is built from. It gets into the game with the next '
                    'build: "build" here, or an update of the game in %s.' % self.port.app)
            return fit
        self.run_build(plan, log)
        state = self.state()[0]
        if state != 'ok':
            raise install.InstallError('the build finished, but the game it made does not hold the mod (%s). '
                                       'The builder\'s output is in %s' % (HOOKSHOT_TEXT[state][0], plan[3]))
        # The build baked the switches into image.bin: the game's settings file gets them too (Longshot).
        baked = self.values()
        self.ini_result = self.save_ini(baked) if baked else None
        return fit

    def remove(self, log=print, build=True, other_builder=False):
        """Take the mod out of the code the folder is built from, and build the game without it."""
        built = settings.read_file(os.path.join(self.path, 'image.bin')) is not None
        plan = later = None
        if build and built:
            try:
                plan = self.build_plan(other_builder)
            except BuildElsewhere as e:     # the mod leaves the code all the same: the next build is without it
                later = e
        install.remove_hookshot(self.path)
        if later:
            raise install.InstallError('%s. The mod is out of the code this game folder is built from, and the '
                                       'built game has it until the next build: %s' % (later.why, later.how))
        if plan:
            self.run_build(plan, log)
        elif built:
            log('The mod is out of the code this game folder is built from. The built game has it until the '
                'folder is built again.')

    def conflicts(self):
        return {}

    def mods(self):
        """The other mods in the game folder: [(name, is it on)]. The game skips a mod whose folder name starts
        with - or _."""
        out = {}
        for n in subdirs(self.mods_dir):
            on = n[:1] not in ('-', '_')
            name = n if on else n[1:]
            if name and name not in OURS:
                out[name] = out.get(name, False) or on
        return sorted(out.items(), key=lambda m: m[0].lower())

    def switch(self, name, on):
        plain_name(name)
        have = subdirs(self.mods_dir)
        offs = [n for n in have if n[:1] in ('-', '_') and n[1:] == name]
        if on:
            if name in have:
                return
            if not offs:
                raise install.InstallError('%s has no mod "%s"' % (self.title(), name))
            src, dst = offs[0], name
        else:
            if name not in have:
                if offs:
                    return
                raise install.InstallError('%s has no mod "%s"' % (self.title(), name))
            if offs:
                raise install.InstallError('the mod "%s" is there twice, on and off: remove one of the two '
                                           'folders in %s' % (name, self.mods_dir))
            src, dst = name, '_' + name
        try:
            os.rename(os.path.join(self.mods_dir, src), os.path.join(self.mods_dir, dst))
        except OSError as e:
            raise install.InstallError('the mod "%s" cannot be renamed (is the game running?): %s' % (name, e))


def dlss_sdk(port, tools):
    """The folder with NVIDIA's DLSS files that a port's builder fetched, or None."""
    for folder in port.sdks(tools):
        for at, _, files in os.walk(folder):
            if 'nvngx_dlss.dll' in files:
                return folder
    return None


def progress_of(line):
    """('stage', its text) or ('progress', 0..1 within the stage) for a progress line of the builder; None for
    any other line."""
    word, _, rest = line.partition(' ')
    if word == '@@stage' and rest:
        return 'stage', rest.partition(' ')[2] or rest
    if word == '@@progress':
        try:
            return 'progress', min(1.0, max(0.0, float(rest)))
        except ValueError:
            return None
    return None


_nominal = None


def nominal():
    """(where the mod branches out of the game's code, the game build) for the version the mod was made for."""
    global _nominal
    if _nominal is None:
        fit = install.Fit()
        _nominal = (fit.sites(), fit.build_id)
    return _nominal


def kept_game(build_id, copies):
    """The game's code of one build, from a port's game folder that keeps it; None when none of them does."""
    for c in copies:
        if c.kind == 'hookshot' and same_id(kept_build(c.path), build_id):
            try:
                return install.hookshot_read(c.path)
            except install.InstallError:
                continue
    return None


def report(fit, log):
    if fit.known:
        log('Game build %s: the version this mod was made for.' % fit.build_id[:16])
    else:
        log('Game build %s: another version than the mod was made for. It was fitted to it.' % fit.build_id[:16])
    missing = fit.missing()
    if missing:
        log('Not found in this version of the game, and left out: %s.'
            % ', '.join(options.feature_text(f) for f in missing))


# ---- the copies on this PC ----

def data_roots():
    """The folders emulators keep their data folders in."""
    if os.name == 'nt':
        return [p for p in (os.environ.get('APPDATA'),) if p]
    return [os.environ.get('XDG_DATA_HOME') or os.path.join(os.path.expanduser('~'), '.local', 'share')]


def classify(folder, by_hand=True):
    """The copy of the game a folder is. Raises install.InstallError when it is none."""
    p = os.path.abspath(folder)
    base = os.path.basename(p).lower()
    if base == 'bin' and any(os.path.isfile(os.path.join(p, port.exe)) for port in ports.PORTS):
        p = os.path.dirname(p)                  # (the folder of the game's exe, inside the game folder)
        base = os.path.basename(p).lower()
    port = ports.find(p)
    if port:
        return Hookshot(p, by_hand, port)
    if base == TITLE.lower() and os.path.basename(os.path.dirname(p)).lower() == 'load':
        return Emulator(p, by_hand)
    if base == 'load':
        return Emulator(os.path.join(p, TITLE), by_hand)
    for data in (p, os.path.join(p, 'user')):
        if os.path.isdir(os.path.join(data, 'load')):
            return Emulator(os.path.join(data, 'load', TITLE), by_hand)
    raise install.InstallError('%s is not a Hookshot, Longshot or ReLink game folder, and not an emulator\'s data '
                               'folder (the one with "load" and "nand" in it; the emulator opens it from its File '
                               'menu)'
                               % p)


def discover(config):
    """Every copy of the game: the emulators found on this PC, the copies the player added, then the game
    folders that a port's launcher made (they come last, so that the copies before them keep their numbers;
    for the same reason the oldest port's come first, and a port supported later lists its folders after them)."""
    out, seen = [], set()

    def add(copy):
        key = os.path.normcase(copy.path)
        if key not in seen:
            seen.add(key)
            out.append(copy)

    for root in data_roots():
        for load in sorted(glob.glob(os.path.join(glob.escape(root), '*', 'load'))):
            emu = Emulator(os.path.join(load, TITLE))
            if os.path.isdir(emu.path) or os.path.isdir(emu.off_dir()) or emu.game_build():
                add(emu)                # it has mods for this game, or has run it
    for c in config.copies:
        add(Hookshot(c['path'], True) if c['kind'] == 'hookshot' else Emulator(c['path'], True))
    for port in reversed(ports.PORTS):          # (PORTS is newest first)
        for folder in port.builds():
            if ports.find(folder) is port:      # (a folder of its list that holds no game is no copy)
                add(Hookshot(folder, False, port))
    return out


def find_copy(copies, text):
    """The copy a player names: by its number in the list, its name or its folder. None when it is none."""
    if text.isdigit() and 1 <= int(text) <= len(copies):
        return copies[int(text) - 1]
    named = [c for c in copies if text.lower() in (c.name.lower(), c.title().lower())]
    if len(named) == 1:
        return named[0]
    key = os.path.normcase(os.path.abspath(text))
    for c in copies:
        if key in (os.path.normcase(c.path), os.path.normcase(getattr(c, 'data', c.path))):
            return c
    return None


def add_copy(config, folder):
    """Add a folder to the player's copies (when it is not found by itself): the copy."""
    copy = classify(folder)
    for c in discover(config):
        if os.path.normcase(c.path) == os.path.normcase(copy.path):
            return c
    config.copies.append(dict(kind=copy.kind, path=copy.path))
    config.save()
    return copy


def forget_copy(config, copy):
    """Take a copy the player added out of the list. False when it is not one of those: a copy that was found
    by itself stays in the list (a line the settings may still hold for it goes all the same)."""
    keep = [c for c in config.copies if os.path.normcase(c['path']) != os.path.normcase(copy.path)]
    if len(keep) == len(config.copies):
        return False
    config.copies = keep
    config.save()
    return bool(copy.by_hand)


def adopt_running(config, games):
    """Add the copies of the game that run now and are not in the list yet (games: what live.Live.poll gave):
    the game folder of a port's game, and the data folder a portable emulator keeps beside its exe. True when
    one was added."""
    known = {os.path.normcase(c.path) for c in discover(config)}
    new = []
    for r in games:
        if r.kind == 'hookshot' and r.folder and os.path.isfile(os.path.join(install.kept_dir(r.folder), 'main')):
            new.append(dict(kind='hookshot', path=os.path.abspath(r.folder)))
        elif r.kind == 'emulator' and r.path and r.found():
            load = os.path.join(os.path.dirname(os.path.abspath(r.path)), 'user', 'load')
            if os.path.isdir(load):
                new.append(dict(kind='emulator', path=os.path.join(load, TITLE)))
    new = [c for c in new if os.path.normcase(c['path']) not in known]
    if new:
        config.copies += new
        config.save()
    return bool(new)


def status(copy):
    """How the mod stands in a copy: dict(state, rec, text, action, missing). `action` names what brings it in
    order ('' when nothing is needed), `missing` the parts that could not be fitted to this copy's game."""
    state, rec = copy.state()
    text, action = (EMULATOR_TEXT if copy.kind == 'emulator' else HOOKSHOT_TEXT)[state]
    features = rec.get('features') if rec and isinstance(rec.get('features'), dict) else {}
    missing = [options.feature_text(f) for f, ok in features.items() if not ok]
    return dict(state=state, rec=rec, text=text, action=action, missing=missing)


# ReLink's own Item wheel and Cycle items (its in-game Insert menu, Gameplay tab; both off by default) read L and R
# before the game does: with Cycle items on, L is kept from the game while it may still be a tap (a quarter of a
# second), and a tap changes the item on ZR instead; the Item wheel takes ZL and both sticks while it is open.
WHEEL_NOTE = ("ReLink's %s is on: it takes L and R before the game sees them, so Z-targeting with L starts late or "
              "not at all. Turn it off in ReLink's in-game menu (Insert, Gameplay).")


def key_values(path):
    """A file of name=value lines as {name: value} (the last line of a name counts); {} when it is not there."""
    out = {}
    try:
        with open(path, encoding='utf-8-sig', errors='replace') as f:
            for line in f:
                name, sep, value = line.strip().partition('=')
                if sep and name.strip():
                    out[name.strip()] = value.strip()
    except OSError:
        pass
    return out


def relink_wheel(folder):
    """Which of ReLink's own L and R features are on in a ReLink game folder: ['Item wheel', 'Cycle items'] or a
    part of it. A line in relink_env.txt (HOS_ITEM_WHEEL, HOS_CYCLE_ITEMS; the game puts them into its
    environment) decides over the menu's row in relink_options.ini (item_wheel, cycle_items)."""
    rows = key_values(os.path.join(folder, 'relink_options.ini'))
    env = key_values(os.path.join(folder, 'relink_env.txt'))
    return [label for label, row, name in (('Item wheel', 'item_wheel', 'HOS_ITEM_WHEEL'),
                                           ('Cycle items', 'cycle_items', 'HOS_CYCLE_ITEMS'))
            if env.get(name, rows.get(row, '0')) not in ('', '0')]


def port_notes(copy):
    """What the player should know about a port's own features that get in the mod's way: [text]."""
    if copy.kind != 'hookshot' or copy.port is not ports.RELINK:
        return []
    on = relink_wheel(copy.path)
    return [WHEEL_NOTE % ' and '.join(on)] if on else []


def installed(copy):
    return copy.values() is not None


# ---- the switches ----

def plain_values(config, copies):
    """The player's switches, else those of a copy that has the mod, else the starting ones."""
    values = config.values()
    if values:
        return values
    for c in copies:
        values = c.values()
        if values:
            return values
    return settings.defaults()


def longshots(copies):
    return [c for c in copies if c.kind == 'hookshot' and c.longshot()]


def ini_news(config, copies):
    """The Longshot settings files whose switches were changed in the game (its OoT Mods tab) since this app last
    wrote them or took them: [(when the file was written, its path, {key: value})], the newest first. A file
    counts when its ootmods_ lines differ from what config.json's "game_ini" remembers of it (or it has lines
    and no record), and its ootmods_base is absent (an older file) or the CRC of the switches the copy's block
    holds now. A base that is not that was written for an image.bin that has been baked again since: the bake
    is newer, and the file is not taken. A file that a running game owns is left for after that game has closed
    (a running Longshot copy is held, so its image.bin still has the CRC the tab writes then)."""
    out, seen = [], set()
    for c in longshots(copies):
        path = c.ini()
        key = ini_key(path)
        if key in seen:
            continue
        got, base = gameini.read_all(path)
        if not got or config.game_ini.get(key) == got:
            continue
        if c.ini_busy(path):
            continue                # (a running game owns it: its changes come through the live look, and the
            #                          file is read once the game has closed)
        if base is not None:
            baked = c.baked()
            if baked is None or gameini.base_of(baked[1], baked[0]) != base:
                continue            # (another copy that reads the same file may still match)
        seen.add(key)
        out.append((changed(path), path, got))
    out.sort(key=lambda n: n[0], reverse=True)
    return out


def take_ini(config, copies):
    """Take the switches a Longshot game's settings file got in the game (ini_news; of several, the newest
    file's): they become the player's switches and are remembered as what that file holds. Returns (the
    switches, the file), or None when no file was changed. The caller gives them to every copy."""
    news = ini_news(config, copies)
    if not news:
        return None
    values = gameini.apply(news[0][2], plain_values(config, copies))
    config.set_values(values)
    for _, path, got in news:           # (the older ones too: they lost, and are not taken again next time)
        config.record_ini(path, got)
    config.save()
    return values, news[0][1]


def start_values(config, copies, take=True):
    """The switches to show and to install with: those a Longshot game's settings file got in the game since
    (take_ini; take=False: shown, and nothing written), else the player's, else those of a copy that has the
    mod, else the starting ones."""
    if take:
        got = take_ini(config, copies)
        if got:
            return got[0]
    else:
        news = ini_news(config, copies)
        if news:
            return gameini.apply(news[0][2], plain_values(config, copies))
    return plain_values(config, copies)


def live_take(before, pushed, now, current):
    """Did a running Longshot game's block change in a way this app did not cause (its OoT Mods tab, or the
    tab's push at start)? before: the switches as last seen in that game (on the first look: as its image.bin
    holds them, which the game started with; None when unknown, and the first look then only sets it); pushed:
    what this app last wrote into that game (None: nothing yet); now: the block's switches now (opt[:count]);
    current: the app's switches. Returns the switches to take, or None."""
    if not now or before is None:
        return None
    now = list(now)
    if now == list(before)[:len(now)]:
        return None                     # no change
    if pushed is not None and now == list(pushed)[:len(now)]:
        return None                     # the app's own write
    if now == list(current)[:len(now)]:
        return None                     # nothing new for the app
    return now


def live_merge(before, take, current):
    """The app's switches with only those that live_take() says the game changed (take differs from before there)
    put over them: a switch the app changed and has not written into the game yet stays."""
    before = list(before)
    out = list(current)
    for i, v in enumerate(take):
        if i >= len(before) or v != before[i]:
            out[i] = v
    return settings.clean(out)


UNSAVED = 'the switches could not be saved (is a file of the mod in use, or write-protected?)'
INI_UNSAVED = 'the game\'s settings file (longshot_options.ini) could not be written'
LATER = 'the game runs: its files get the switches once it has closed'


def spread_values(copies, values, running=None, skip=(), report=None):
    """Set the switches in every copy that has the mod (but those whose folder, as os.path.normcase gives it,
    is in `skip`), and (running: a live.Live that was polled) in the games that run now. Returns what was
    done: [text]. report (a dict) is given: 'ini' {ini_key: {key: value}} the Longshot settings files that hold
    the switches now; 'later' [folder] the Longshot copies whose game runs (their file waits for it to close);
    'pushed' {pid: switches} what was written into each running game."""
    values = settings.clean(values)
    done = []
    inis, later, pushed = {}, [], {}
    for c in copies:
        if os.path.normcase(c.path) in skip:
            continue
        ok, ini = c.save_all(values)
        if ok == 'later':
            done.append('%s: %s' % (c.title(), LATER))
        elif ok:
            done.append('%s: saved' % c.title())
        elif c.values() is not None:        # the mod is there, and its file did not take them
            done.append('%s: %s' % (c.title(), UNSAVED))
        if isinstance(ini, tuple):
            inis[ini_key(ini[0])] = ini[1]
        elif ini == 'later':
            later.append(c.path)
        elif ini is False:
            done.append('%s: %s' % (c.title(), INI_UNSAVED))
    if running is not None:
        for r, ok in running.push(values):
            if ok:
                pushed[r.pid] = list(values[:r.count])
            done.append('%s: %s' % (r.label(), 'changed in the running game' if ok
                                    else 'the running game could not be changed'))
    if report is not None:
        report.update(ini=inis, later=later, pushed=pushed)
    return done


def record(config, report):
    """Remember the settings files a spread_values() report says were written. True when there was one."""
    for key, got in (report.get('ini') or {}).items():
        config.game_ini[key] = dict(got)
    return bool(report.get('ini'))


def give_values(config, copies, values, running=None):
    """Set the switches everywhere: in the player's settings, in every copy that has the mod, and (running: a
    live.Live that was polled) in the games that run now. Returns what was done: [text]."""
    values = settings.clean(values)
    config.set_values(values)
    config.save()
    report = {}
    done = spread_values(copies, values, running, report=report)
    if record(config, report):
        config.save()
    return done


# ---- the OoT Mods tab in Longshot's own menu (longshot_tab/retab.py does the work) ----

RETAB = 'OOTMODS_RETAB'             # names another retab.py (tests use a stand-in)
TAB_CODES = {0: 'tab', 1: 'stock', 2: 'old', 3: 'none'}
TAB_TEXT = {'tab': 'on', 'stock': 'missing (Longshot was updated?)', 'new': 'not in yet',
            'old': 'built for another version of Longshot (Longshot was updated?)',
            'none': 'no Longshot game in this folder'}
TAB_MISSING = ('stock', 'old')      # the states "Add the in-game tab again" mends


def retab_script():
    return os.environ.get(RETAB) or os.path.join(REPO, 'longshot_tab', 'retab.py')


def tab_tools():
    """True when the in-game tab's tools (retab_script()) are there. In a copy of the mod without longshot_tab/, the
    window and install.py say nothing about the tab."""
    return os.path.isfile(retab_script())


def plain_python():
    """This Python, as the program that has a console (the window runs under pythonw.exe)."""
    exe = sys.executable or 'python'
    folder, name = os.path.split(exe)
    plain = os.path.join(folder, 'python.exe')
    return plain if name.lower() == 'pythonw.exe' and os.path.isfile(plain) else exe


def retab_cmd(what, copy, root=''):
    """The command line of retab.py for one Longshot copy: what = status, add or undo. root: the folder the tab
    is built in (config.json "tab_root"; '' for retab's own default)."""
    cmd = [plain_python(), '-I', retab_script(), what, '--game', copy.path]
    if what == 'status':
        cmd.append('--json')
    if what in ('status', 'add') and root:
        cmd += ['--root', root]
    return cmd


def had_tab(copy):
    """Did this Longshot folder have the in-game tab once? retab keeps Longshot's own renderer beside it then."""
    return os.path.isfile(os.path.join(copy.path, 'bin', 'longshot_vk.dll.stock'))


def tab_status(copy, root='', timeout=120):
    """How the in-game tab stands in a Longshot copy: dict(state, tag, dll_sha256, message, had). state is one of
    TAB_TEXT's but 'new', or 'unknown' when retab.py cannot say; had: the folder had the tab once (had_tab()).
    root: config.json "tab_root" ('' for retab's own default), where retab looks for the build it put in."""
    script = retab_script()
    if not os.path.isfile(script):
        return dict(state='unknown', tag=None, dll_sha256=None,
                    message='the tab\'s tools are not there (%s)' % script)
    try:
        proc = subprocess.run(retab_cmd('status', copy, root), cwd=REPO, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout,
                              creationflags=NO_WINDOW)
    except (OSError, subprocess.SubprocessError) as e:
        return dict(state='unknown', tag=None, dll_sha256=None, message='retab.py could not be run: %s' % e)
    lines = [l.strip() for l in proc.stdout.decode('utf-8', 'replace').splitlines() if l.strip()]
    got = {}
    for line in reversed(lines):
        try:
            got = json.loads(line)
        except ValueError:
            continue
        break
    got = got if isinstance(got, dict) else {}
    state = got.get('state') if got.get('state') in TAB_TEXT else TAB_CODES.get(proc.returncode, 'unknown')
    message = got.get('message') if isinstance(got.get('message'), str) else (lines[-1] if lines else '')
    if state == 'unknown' and not message:
        message = 'retab.py ended with code %s' % proc.returncode
    return dict(state=state, tag=got.get('tag'), dll_sha256=got.get('dll_sha256'), message=message,
                had=had_tab(copy))


def tab_text(st):
    """The line the window shows for a tab_status()."""
    if st is None:
        return 'In-game tab: checking ...'
    if st['state'] == 'stock' and not st.get('had', True):
        return 'In-game tab: ' + TAB_TEXT['new']
    if st['state'] in TAB_TEXT:
        return 'In-game tab: ' + TAB_TEXT[st['state']]
    return 'In-game tab: cannot be checked (%s)' % (st.get('message') or 'no answer')


def tab_button(st):
    """The words of the button that adds the tab for a tab_status()."""
    new = st and st['state'] == 'stock' and not st.get('had', True)
    return 'Add the in-game tab' if new else 'Add the in-game tab again'


def run_retab(what, copy, root='', log=print):
    """Run retab.py add or undo for one Longshot copy, passing its lines to log. Returns (its exit code, its
    last line). Refuses while the copy's game runs."""
    if copy.running():
        return 1, 'the game in %s is running: close it first' % copy.path
    script = retab_script()
    if not os.path.isfile(script):
        return 1, 'the tab\'s tools are not there (%s)' % script
    last = ''
    try:
        proc = subprocess.Popen(retab_cmd(what, copy, root), cwd=REPO, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=NO_WINDOW)
    except OSError as e:
        return 1, 'retab.py could not be started: %s' % e
    with proc:
        for raw in proc.stdout:
            line = raw.decode('utf-8', 'replace').rstrip()
            if line:
                last = line
                log(line)
    return proc.returncode, last


def remembered_game(config, copy):
    """The game's code from the dump or folder the player gave the last time, when that is the version of the
    game this emulator runs; None when it is not."""
    ran = copy.game_build()
    if not (ran and config.source and os.path.exists(config.source)):
        return None
    try:
        game = sources.open_source(config.source).game()
    except (install.InstallError, nso.NsoError, OSError):
        return None
    return game if game is not None and same_id(game.build_id, ran) else None


# ---- the hookshot targets (a mod of game files, made from the player's own game) ----

FILES_TEXT = {None: 'Off', False: 'N64 hookshot targets', True: 'N64 hookshot targets, and trees'}


def files_state(copy):
    """None (off), False (the N64 targets), True (the targets and trees), or 'broken' (half made)."""
    stamp = hookshot_files.state(copy.mods_dir)
    if stamp is None:
        return None
    return 'broken' if stamp.get('broken') else stamp.get('trees') is True


def files_source(copy, copies, given='', remembered='', what='the hookshot targets are'):
    """The game's files to make the hookshot targets (or the look) from: (the files, where they are). In this
    order: the dump or folder that is given, the copy's own files, those of a port's game folder among the copies
    (one with the version of the game the copy runs, if there is one), the dump or folder given the last time."""
    def opened(path):
        src = sources.open_source(path)
        if src.romfs is None:
            raise install.InstallError('%s does not hold the game\'s files (its romfs)' % path)
        return src.romfs, src.text

    if given:
        return opened(given)
    if copy.romfs():
        return copy.romfs(), copy.path
    ran = copy.game_build() if copy.kind == 'emulator' else ''
    others = [c for c in copies if c.kind == 'hookshot' and c.romfs()]
    others.sort(key=lambda c: not same_id(kept_build(c.path), ran))
    if others:
        return others[0].romfs(), others[0].path
    if remembered and os.path.exists(remembered):
        return opened(remembered)
    raise NeedsGame('%s made from the game\'s own files: your dump of the game (.nup), a folder with its romfs, '
                    'or a Hookshot, Longshot or ReLink game folder' % what)


def build_files(copy, romfs, trees, log=print):
    """Make the hookshot targets in a copy, and turn off the earlier mods that the new folder replaces."""
    if copy.running():
        raise install.InstallError('the game in %s is running: close it first' % copy.path)
    try:
        os.makedirs(copy.mods_dir, exist_ok=True)
        stamp = hookshot_files.build(romfs, copy.mods_dir, trees, log)
    except hookshot_files.FilesError as e:
        raise install.InstallError(str(e))
    for name, on in copy.mods():
        if on and name in hookshot_files.SUPERSEDED:
            copy.switch(name, False)
            log('Turned off the mod "%s": the new folder does what it did.' % name)
    return stamp


def remove_files(copy):
    if copy.running():
        raise install.InstallError('the game in %s is running: close it first' % copy.path)
    folder = os.path.join(copy.mods_dir, hookshot_files.NAME)
    if os.path.isdir(folder):
        stamp = os.path.join(folder, hookshot_files.STAMP)
        if os.path.exists(stamp):
            os.remove(stamp)            # first: a folder that cannot be removed whole then counts as half made
        shutil.rmtree(folder)


# ---- Dark Link's look and Navi's colour (a mod of game files, made from the player's own game) ----

LOOK_PACKAGES = ('zstandard', 'numpy', 'PIL', 'astc_encoder', 'texture2ddecoder')   # what making it needs
# their pip names and tested versions (astc_encoder comes from astc-encoder-py)
REQUIREMENTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'requirements.txt')
LOOK_SUPERSEDED = ('DarkLink', 'Nightmare')    # hand-installed Dark Link mods the look replaces (turned off) ...
LOOK_COMPANIONS = ('Nightmare',)    # ... but a Longshot folder keeps Nightmare, made on top of the look, on beside it
LOOK_BASES = ('DarkLink',)          # Nightmare also works on top of this one instead of the look
NAVI_CHOICES = ('auto', 'game', 'red', 'blue', 'purple', 'yellow', 'green', 'black')
NAVI_TEXT = {'auto': 'as the look has it', 'game': "the game's colour", 'red': 'red', 'blue': 'blue',
             'purple': 'purple', 'yellow': 'yellow', 'green': 'green', 'black': 'black (white glow)'}


def look_state(copy):
    """None (not there), 'broken' (half made), or what it was made with: {'look': bool, 'navi': name, ...}."""
    folder = os.path.join(copy.mods_dir, LOOK_NAME)
    if not os.path.lexists(folder):
        return None
    try:
        with open(os.path.join(folder, LOOK_STAMP), encoding='utf-8') as f:
            stamp = json.load(f)
    except (OSError, ValueError):
        return 'broken'
    made = stamp.get('options') if isinstance(stamp, dict) and stamp.get('kind') == 'ootmods-look' else None
    return dict(made) if isinstance(made, dict) else 'broken'


def look_text(state):
    if state is None:
        return 'Off'
    if state == 'broken':
        return 'half made (make it again, or remove it)'
    navi = NAVI_TEXT.get(state.get('navi'), str(state.get('navi')))
    if state.get('look'):
        return "Dark Link's look, Navi %s" % navi
    return 'Navi %s (no Dark Link look)' % navi


def look_companions(copy):
    """The mods made on top of the look that stay on beside it in this copy: Nightmare in a Longshot folder, whose
    list of mods loads it after the look; none elsewhere (the look turns them off there)."""
    return LOOK_COMPANIONS if copy.kind == 'hookshot' and copy.longshot() else ()


def look_superseded(copy):
    """The hand-installed mods the look does what they do in this copy, so that it turns them off."""
    keep = look_companions(copy)
    return tuple(n for n in LOOK_SUPERSEDED if n not in keep)


def look_fits_companions(dark, navi):
    """Does a look made with these choices fit Nightmare? Nightmare is made on top of Dark Link's look with Navi in
    a colour (every colour has the model row Nightmare keeps; auto is red with the look)."""
    return bool(dark) and (navi or 'auto') != 'game'


def look_mods_json(copy):
    """Longshot's list of mods for a copy: beside the settings file its game reads, as the game keeps it; '' for a
    port that keeps none (Hookshot, ReLink); None for an emulator. While that settings file is still the game
    folder's own (the launcher's user folder has none yet, gameini.path_for), a list that is already in the user
    folder is the one: the game the launcher starts reads it whether the settings file is there or not (Longshot's
    mods.c state_file); with none there, it copies the game folder's list over on its next start (carry_state)."""
    if copy.kind != 'hookshot':
        return None
    if not copy.longshot():
        return ''
    ini = copy.ini()
    if gameini.beside(copy.path, ini) and not os.environ.get('HOS_OPTIONS_FILE') and \
            gameini.knows_user_folder(copy.path):
        user = gameini.user_folder()
        if user and os.path.isfile(os.path.join(user, 'mods.json')):
            return os.path.join(user, 'mods.json')
    return os.path.join(os.path.dirname(ini), 'mods.json')


def list_busy(copy, path):
    """Does a running game read the Longshot list of mods at path now? The list beside the copy's game: that game; a
    list that several games share (the launcher's user folder, beside HOS_OPTIONS_FILE): any running Longshot game."""
    return copy.ini_busy(os.path.join(os.path.dirname(os.path.abspath(path)), gameini.NAME))


def _look_busy(copy):
    """For the look generator: does a game that reads this copy's list of mods run now? (Longshot only)"""
    if copy.kind == 'hookshot' and copy.longshot():
        path = look_mods_json(copy)
        return lambda: list_busy(copy, path)
    return None


def list_off(copy):
    """The mod folders Longshot's own list of mods turns off in this copy ("enabled": false, set from the game's Mods
    menu), as the game reads the list on its next start; empty for other copies, and when the list cannot be read."""
    path = look_mods_json(copy)
    if not path:
        return set()
    try:
        from .look import hosttable
    except ImportError:
        return set()
    cur = hosttable.read_list(path, hosttable.carry_of(path, copy.path))
    if cur.error:
        return set()
    return {f for f, (_, on) in hosttable.list_order(cur.entries).items() if not on}


def mods_on(copy):
    """The other mods the game loads in this copy: copy.mods() that are on, less those its list of mods turns off."""
    off = list_off(copy)
    return [n for n, on in copy.mods() if on and n not in off]


def _base_on(copy):
    """Is a Dark Link mod that the companions work on as well (LOOK_BASES) on in copy?"""
    try:
        return any(n in LOOK_BASES for n in mods_on(copy))
    except (OSError, install.InstallError):
        return False


def companion_on_problem(copy, name):
    """What goes wrong when the mod name, made on top of the look, is turned on in copy now; None when it fits (the
    look there fits it and is on, or a Dark Link mod it works on as well is on)."""
    if name not in look_companions(copy):
        return None
    state = look_state(copy)
    if isinstance(state, dict) and look_fits_companions(state.get('look'), state.get('navi')):
        if LOOK_NAME not in list_off(copy) or _base_on(copy):
            return None
        return ('"%s" is made on top of Dark Link\'s look, and the look ("%s") is turned off in Longshot\'s own Mods '
                'menu: without it parts of the game miss the files they need. Turn the look on there first.'
                % (name, LOOK_NAME))
    if state is None:
        if _base_on(copy):
            return None
        return ('"%s" is made on top of Dark Link\'s look, which is not in %s: without it parts of the game miss '
                'the files they need. Make the look first (Dark Link\'s look on, Navi in a colour).'
                % (name, copy.title()))
    if state == 'broken':
        return ('the look in %s is half made: make it again first (Dark Link\'s look on, Navi in a colour), then '
                'turn "%s" on.' % (copy.title(), name))
    made = "without Dark Link's look" if not state.get('look') else "with Navi in the game's colour"
    return ('"%s" is made on top of Dark Link\'s look with Navi in a colour, and the look in %s is made %s: "%s" '
            'would undo part of it, and parts of the game would miss the files they need. Make the look again '
            'with Dark Link\'s look on and Navi in a colour first.' % (name, copy.title(), made, name))


def look_put_first(copy):
    """Make the look's folder load before the mods made on top of it in a Longshot folder: its entry goes right
    before theirs in Longshot's list of mods (the game loads the mods its list names in the list's order, and the
    later one wins a file). Returns the list's path when it was changed, else None. Refused while a Longshot game
    runs: the game owns the list then."""
    comps = look_companions(copy)
    if not comps or look_state(copy) is None:
        return None
    names = sorted({n for n, on in copy.mods()} & set(comps))
    if not names:
        return None
    try:
        from .look import hosttable
        from .look.stage import LookError
    except ImportError as e:
        raise install.InstallError('putting the look before %s needs the look generator (%s)'
                                   % (', '.join('"%s"' % n for n in names), e))
    path = look_mods_json(copy)
    plan = hosttable.plan_order(path, hosttable.carry_of(path, copy.path), LOOK_NAME, names)
    if plan.error:
        raise install.InstallError('%s, so %s would load before the look and undo part of it'
                                   % (plan.error, ', '.join('"%s"' % n for n in plan.late)))
    if plan.new is None:
        return None
    if list_busy(copy, path):
        raise install.InstallError('Longshot is running: close it first (the look has to come before %s in its '
                                   'list of mods, %s)' % (', '.join('"%s"' % n for n in plan.late), path))
    try:
        hosttable.apply_list(plan)
    except LookError as e:
        raise install.InstallError(str(e))
    return path


def look_options(dark, navi):
    """The look's options for the window's two choices. With the look, the smoke and the sword's red glow are made
    so that the mod's switches (the Dark Link page) turn them on and off while the game runs. The look also darkens
    his other items and young Link (2.1); without it there is neither."""
    from .look.options import LookOptions
    if dark:
        return LookOptions(look=True, aura='low', glow='low', navi=navi or 'auto', items=True, child=True)
    return LookOptions(look=False, aura='off', glow='off', navi=navi or 'auto', items=False, child=False)


def look_outdated(state):
    """True when a look made with the look on lacks a part this version makes (a 2.0 look has no dark items and no
    young Dark Link): applying once more brings it up to date."""
    return isinstance(state, dict) and bool(state.get('look')) and not (state.get('items') and state.get('child'))


# The look is made from this version's files only (look/fingerprints.py). It is also the version the module is made
# for (nominal()), whose build check_look_version compares with: should the two ever part, the look needs its own.
LOOK_VERSION = '1.1.1'


def check_look_version(copy, dark, navi):
    """Stop before the look is made for an emulator that last ran another version of the game. The look's files
    are made from version 1.1.1 alone, and they would come out of a port's game folder (always 1.1.1) all the same,
    though they do not fit another version. Nothing to check when nothing is left to make (no look, Navi in the
    game's colour), or when the emulator's log does not say which version it ran."""
    if copy.kind != 'emulator' or (not dark and (navi or 'auto') in ('auto', 'game')):
        return
    ran, known = copy.game_build(), nominal()[1]
    if ran and not same_id(ran, known):
        raise install.InstallError(
            '%s last ran another version of the game (build %s) than the one Dark Link\'s look and Navi\'s colour '
            'are made for (version %s, build %s). If you play version %s there, start the game in %s once, close it '
            'and try again.' % (copy.title(), ran[:16], LOOK_VERSION, known[:16], LOOK_VERSION, copy.title()))


LOOK_STEPS = {'dl_model': "Dark Link's model", 'armor': 'his tunics and boots', 'weapons': 'his swords and shields',
              'gear_tex': 'the colours of his gear', 'ocarina': 'his ocarina', 'items': 'his items',
              'dl_child': "young Link's look", 'aura': 'the red smoke',
              'spin': 'the red spin attack', 'voice': 'his voice', 'navi_colour': "Navi's colour",
              'aura_prop': 'the switch for the smoke and the glow', 'glow': "the sword's red glow"}


def _look_log(log):
    """The look generator's 'stage <name>' lines as the builder's step lines (the command line and the window show
    them as a step); every other line as it is."""
    def say(text):
        word, _, name = str(text).partition(' ')
        if word == 'stage' and name and ' ' not in name:
            log('@@stage 0 Making %s' % LOOK_STEPS.get(name, name))
        else:
            log(text)
    return say


def build_look(copy, romfs, dark, navi, supersede=False, log=print, companions_off=False):
    """Make Dark Link's look and Navi's colour in a copy from the game's files (romfs), or take the folder away
    when nothing is left to make (no look, Navi in the game's colour). supersede: turn off a hand-installed Dark
    Link or Nightmare mod that is on (its folder is kept); in a Longshot folder Nightmare, made on top of the look,
    stays on when the look fits it (look_fits_companions), else companions_off turns it off. Returns the writer's
    report, or what happened to the folder when it was taken away."""
    if copy.running():
        raise install.InstallError('the game in %s is running: close it first' % copy.path)
    check_look_version(copy, dark, navi)
    try:
        from .look import place
        from .look.stage import LookError
    except ImportError as e:
        try:
            from .look.stage import PIP_NAMES, install_hint
            names, hint = ', '.join(PIP_NAMES.get(n, n) for n in LOOK_PACKAGES), install_hint()
        except ImportError:
            exe = plain_python()            # the Python this job runs on
            names = ', '.join(LOOK_PACKAGES)
            hint = 'Install them with: %s -m pip install -r "%s"' % ('"%s"' % exe if ' ' in exe else exe,
                                                                      REQUIREMENTS)
        raise install.InstallError('making the look needs the Python packages %s (%s). %s' % (names, e, hint))
    try:
        opts = look_options(dark, navi)
        os.makedirs(copy.mods_dir, exist_ok=True)
        return place.install(copy, romfs, opts, supersede=supersede, log=_look_log(log),
                             mods_json=look_mods_json(copy), companions_off=companions_off, busy=_look_busy(copy))
    except (LookError, ValueError) as e:     # a missing package's message carries the pip command (look.stage)
        raise install.InstallError(str(e))


def remove_look(copy, companions_off=False, log=None):
    """Take the look's folder away (to the Recycle Bin): only a folder the look generator made. In a Longshot folder
    with Nightmare on (made on top of the look) and no Dark Link mod on under it, companions_off turns Nightmare off
    first (its folder is kept); without it the removal is refused."""
    if copy.running():
        raise install.InstallError('the game in %s is running: close it first' % copy.path)
    try:
        from .look import place
        from .look.stage import LookError
    except ImportError as e:
        raise install.InstallError('removing the look needs the Python package zstandard (%s)' % e)
    try:
        return place.uninstall(copy, companions_off, mods_json=look_mods_json(copy), log=log)
    except (LookError, OSError) as e:
        raise install.InstallError(str(e))
