"""The PC ports of the game that are built from a player's own dump: Hookshot, Longshot, which followed it, and
ReLink, which followed Longshot. Each makes a game folder that keeps the game's code and can be built again from
it, and the mod goes into that code in the same way. They differ in names (the folder of kept code, the exe, the
version file, the builder's settings) and in where their builder is on a PC: that is what a Port says."""
import copy
import json
import os


def subdirs(folder):
    try:
        return sorted(n for n in os.listdir(folder) if os.path.isdir(os.path.join(folder, n)))
    except OSError:
        return []


def first_line(path):
    try:
        with open(path, encoding='utf-8', errors='replace') as f:
            return f.readline().strip()
    except OSError:
        return ''


def read_dict(path):
    """A JSON file that holds an object; {} when it is not there or holds something else."""
    try:
        with open(path, encoding='utf-8-sig') as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def read_pairs(path):
    """A file of name=value lines (a game folder's version file) as {name: value}; {} when it is not there."""
    out = {}
    try:
        with open(path, encoding='utf-8', errors='replace') as f:
            for line in f:
                key, sep, value = line.strip().partition('=')
                if sep:
                    out[key.strip()] = value.strip()
    except OSError:
        pass
    return out


def usable(tools):
    """True for a builder's tools folder that a build can be run from."""
    return (os.path.isfile(os.path.join(tools, 'nx2', 'make_game.py'))
            and os.path.isfile(os.path.join(tools, 'python', 'python.exe')))


class Port:
    def __init__(self, key, name, app, launcher=False, exe=None, folder=None):
        self.key = key                              # in the names of its files: 'hookshot'
        self.name = name                            # as a player knows it: 'Hookshot'
        self.builder = name + ' Builder'            # what builds the game
        self.app = app                              # the program a player builds the game in by hand
        self.folder = folder or name + 'Builder'    # a builder's own folder
        self.kept = '.%s_exefs' % key               # in a game folder: the game's code, kept to build from
        self.exe = exe or key + '.exe'              # the game: in the game folder, and in its bin
        self.version_file = key + '_version.txt'    # in a game folder: the builder that made it
        self.env = key.upper() + '_'                # how the names of the builder's settings start
        self.fsr_mark = '.%s_fsr' % key             # in a game folder: built with AMD FSR
        self.home_mark = '.%s_builder_home' % key   # in a game folder: it belongs to a portable builder
        self.has_launcher = launcher
        self.data = name + 'Launcher-data'          # beside a portable launcher: all it keeps
        self.portable_home = None                   # (for_game) that folder of the launcher that built a game

    def home(self):
        """Where a builder that was installed by itself keeps its versions (None off Windows)."""
        base = os.environ.get('LOCALAPPDATA') if os.name == 'nt' else None
        return os.path.join(base, self.folder) if base else None

    def launcher(self):
        """The folder in which the port's launcher keeps its builders, its settings and its list of game folders
        (the first of launchers()); None for a port without a launcher, and off Windows."""
        found = self.launchers()
        return found[0] if found else None

    def launchers(self):
        """The folders in which the port's launcher may keep its builders, the one that applies first: for a game
        that a portable launcher built (for_game), that launcher's data folder; then the folder named by
        <PORT>_LAUNCHER_HOME, else the installed launcher's own folder in %LOCALAPPDATA%."""
        if not self.has_launcher:
            return []
        out = [self.portable_home] if self.portable_home else []
        given = os.environ.get(self.env + 'LAUNCHER_HOME')
        base = os.environ.get('LOCALAPPDATA') if os.name == 'nt' else None
        if given:
            out.append(given)
        elif base:
            out.append(os.path.join(base, self.name + 'Launcher'))
        return out

    def for_game(self, folder):
        """This port as it is for one game folder: for a game that a portable launcher built, a copy of it whose
        launcher is that launcher's data folder, so that the game is built with the builder, in the work folder
        and with the settings that launcher keeps there; else this port itself."""
        home = self.portable_of(folder)
        if not home:
            return self
        bound = copy.copy(self)
        bound.portable_home = home
        return bound

    def portable_of(self, folder):
        """The data folder of the portable launcher that built a game folder, or None. A launcher with a file named
        portable beside it keeps all it has (its builders, its work folder, its settings, its list of games) in a
        <Name>Launcher-data folder beside it, where nothing else shows it. The game folder's version file names
        the launcher that built it (builder=). When that program is gone (moved), the data folder is looked for in
        the game folder and the folders above it, for games built beside the launcher or in its data folder."""
        if not self.has_launcher or not folder:
            return None
        exe = read_pairs(os.path.join(folder, self.version_file)).get('builder', '')
        if exe and os.path.isfile(exe):
            places = [os.path.join(os.path.dirname(exe), self.data)]
        else:
            places, up = [], os.path.abspath(folder)
            for _ in range(5):
                places.append(up if os.path.basename(up).lower() == self.data.lower()
                              else os.path.join(up, self.data))
                parent = os.path.dirname(up)
                if parent == up:
                    break
                up = parent
        for place in places:
            if any(os.path.exists(os.path.join(place, n)) for n in ('toolchains', 'builds.json', 'settings.json')):
                return place
        return None

    def roots(self):
        """The folders that hold this port's builders on this PC: one folder per version in each."""
        out = [os.path.join(launcher, 'toolchains') for launcher in self.launchers()]
        home = self.home()
        if home:
            out.append(os.path.join(home, 'versions'))
        return out

    def tools_of(self, version):
        """Where the tools of one version of the builder are, if this PC has that version."""
        return [os.path.join(root, version, self.folder, 'tools') for root in self.roots()] if version else []

    def tools(self):
        """The tools folders of this port's builders on this PC, the current and the newest first."""
        found = []
        for root in self.roots():
            current = first_line(os.path.join(root, 'current.txt'))
            names = sorted(subdirs(root), reverse=True)
            names.sort(key=lambda n: n != current)
            found += [os.path.join(root, n, self.folder, 'tools') for n in names]
        return [t for t in found if usable(t)]

    def builder_exe(self, tools):
        """The builder's program that belongs to a tools folder."""
        return os.path.join(os.path.dirname(tools), self.folder + '.exe')

    def sdks(self, tools, name='ngx-sdk'):
        """Where the files can be that a builder fetched for a game built with NVIDIA DLSS ('ngx-sdk'), or
        with AMD FSR ('ffx-sdk')."""
        out = [os.path.join(os.path.dirname(tools), name), os.path.join(tools, name)]
        out += [os.path.join(launcher, name) for launcher in self.launchers()]
        home = self.home()
        if home:
            out += [os.path.join(home, name), os.path.join(home, 'versions', name)]
        return out

    def tools_env(self, tools):
        """What a builder's own program tells its tools about the folders that came with them, and a build
        from here has to tell them too. Left to themselves the tools look where they were made (a folder on
        their maker's PC), find nothing there, and build the game without its second renderer (WebGPU, which
        the game falls back to when Vulkan does not start)."""
        out = {}
        for key, name in (('EMSDK', 'emsdk'), ('RX_CPM', 'cpm'), ('WGPU_NATIVE', 'wgpu-native')):
            folder = os.path.join(tools, name)
            if os.path.isdir(folder):
                out[key] = folder
        return out

    def settings(self):
        """What the player set in the port's launcher ({} for a port without one)."""
        launcher = self.launcher()
        return read_dict(os.path.join(launcher, 'settings.json')) if launcher else {}

    def work(self):
        """The folder the port's launcher builds in, or None. A build from here that uses it too compiles
        only what changed, and so does the launcher's own next build."""
        launcher = self.launcher()
        if not launcher or not os.path.isdir(launcher):
            return None
        given = self.settings().get('work')
        return given if isinstance(given, str) and given else os.path.join(launcher, 'work')

    def build_env(self):
        """The builder's settings that a build from here takes over from the port's launcher: the player's
        limits for a build (how many compilers at once, how much memory), and no shaders prepared after it
        when they turned that off."""
        got, out = self.settings(), {}
        jobs, mem = got.get('buildWorkers'), got.get('memoryGb')
        if type(jobs) is int and jobs > 0:
            out[self.env + 'JOBS'] = str(jobs)
        if type(mem) in (int, float) and mem > 0:
            out[self.env + 'MEM_LIMIT_GB'] = '%g' % mem
        if got.get('prepareShaders') is False:
            out[self.env + 'NO_PREPARE'] = '1'
        return out

    def builds(self):
        """The game folders the port's launcher made on this PC, as its own list names them."""
        launcher = self.launcher()
        if not launcher:
            return []
        builds = read_dict(os.path.join(launcher, 'builds.json')).get('builds')
        return [b['folder'] for b in (builds if isinstance(builds, list) else [])
                if isinstance(b, dict) and isinstance(b.get('folder'), str) and b['folder']]

    def dlss_wanted(self):
        """True when the player turned NVIDIA DLSS on in the port's launcher for the builds it makes from now
        on, so that a build from here makes the game with DLSS even before the launcher made one."""
        return False


class ReLinkPort(Port):
    """ReLink's launcher is the builder's own program (ReLink.exe beside each version's tools). It keeps the
    player's choices in the builder's home, %LOCALAPPDATA%\\ReLink: launcher.ini (name=value lines: the game
    folder, NVIDIA DLSS on or off, ...), install.json (its Install page; 'Out' is the folder it built the game
    into) and work.txt (the folder it builds in). Its game is bin\\relink-game.exe; the ReLink.exe beside bin
    only opens the launcher."""

    def __init__(self):
        super().__init__('relink', 'ReLink', 'the ReLink launcher', exe='relink-game.exe', folder='ReLink')

    def choices(self):
        """launcher.ini as {name: value}; {} when it is not there."""
        home, out = self.home(), {}
        try:
            with open(os.path.join(home, 'launcher.ini'), encoding='utf-8-sig', errors='replace') as f:
                for line in f:
                    name, sep, value = line.strip().partition('=')
                    if sep and name.strip() and not name.startswith(('#', ';')):
                        out[name.strip()] = value.strip()
        except (OSError, TypeError):
            pass
        return out

    def work(self):
        home = self.home()
        return (first_line(os.path.join(home, 'work.txt')) if home else '') or None

    def builds(self):
        home = self.home()
        if not home:
            return []
        out, seen = [], set()
        for folder in (self.choices().get('game_folder'), read_dict(os.path.join(home, 'install.json')).get('Out')):
            if isinstance(folder, str) and folder and os.path.normcase(os.path.abspath(folder)) not in seen:
                seen.add(os.path.normcase(os.path.abspath(folder)))
                out.append(folder)
        return out

    def dlss_wanted(self):
        """The launcher's NVIDIA DLSS switch ('The game is built again with the DLSS SDK'): it fetches the SDK
        into its home's ngx-sdk when the player turns it on, and its next build uses it."""
        return self.choices().get('nvidia_dlss') == '1'


HOOKSHOT = Port('hookshot', 'Hookshot', 'Hookshot Builder')
LONGSHOT = Port('longshot', 'Longshot', 'the Longshot Launcher', launcher=True)
RELINK = ReLinkPort()
PORTS = (RELINK, LONGSHOT, HOOKSHOT)        # (a folder that holds the files of several is the newest port's)
EXES = {os.path.splitext(p.exe)[0]: p for p in PORTS}   # by the name of the game's exe, without its ending


def find(folder):
    """The port a game folder belongs to: the one whose kept code it has, else the one whose game is in it.
    None for a folder that is no port's game folder."""
    for port in PORTS:
        if os.path.isfile(os.path.join(folder, port.kept, 'main')):
            return port
    for port in PORTS:
        if os.path.isfile(os.path.join(folder, port.exe)) or os.path.isfile(os.path.join(folder, 'bin', port.exe)):
            return port
    return None


def of(folder):
    """The port of a game folder. A folder that shows none (it is gone, or empty) counts as Hookshot's."""
    return find(folder) or HOOKSHOT


def title(port, folder):
    """A game folder as a player knows it: 'Hookshot: Game', and just 'Longshot' for a folder of that name."""
    name = os.path.basename(folder) if folder else ''
    return port.name if not name or name.lower() == port.name.lower() else '%s: %s' % (port.name, name)


def tools(folders=()):
    """The tools folders of every builder on this PC; then those of the portable launchers that built any of these
    game folders (nothing else shows them)."""
    found = [t for port in PORTS for t in port.tools()]
    for folder in folders:
        port = find(folder)
        bound = port.for_game(folder) if port else None
        if bound is not None and bound is not port:
            found += [t for t in bound.tools() if t not in found]
    return found
