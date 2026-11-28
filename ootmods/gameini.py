"""Longshot's own settings file, longshot_options.ini, as far as the OoT Mods switches go.

With the in-game OoT Mods tab (longshot_tab/) the game's Insert menu keeps the switches in that file, in lines
"ootmods_<key>=<value>" (the keys of options.OPTIONS, each value as the settings block holds it), and gives them to the
running game when it starts. The menu writes the whole file when a setting changes and keeps the lines it does not know,
so these lines stay when a build without the tab runs too. This module reads those lines and changes only them: every
other line, the order and the line ends stay as they are.

Where the file is (Longshot host/options_path.c, the launcher's OptionsFileOf): the file HOS_OPTIONS_FILE names; else
in the user folder the Longshot Launcher gives every build since its v1.0.0-rc.10 (%APPDATA%\\Longshot), once a game
has made it there; else beside the game. Builds that do not know HOS_OPTIONS_FILE yet (v3.0.0-rc.2 and older) always
read the file beside the game, whatever the launcher passes (knows_user_folder()).

One more line, "ootmods_base=<8 hex digits>", ties the lines to the game they were written for: the CRC-32 (zlib) of
the switches as the settings block in image.bin holds them (opt[0:count], count = the block's own COUNT). The game's
tab takes the block's values at start when that CRC is no longer the block's: image.bin was baked again since (by
this app, or anything else that wrote other values into it). A Longshot update that rebuilds image.bin from the kept
module gives the same bytes and the same CRC, so the lines survive it."""
import mmap
import os
import re
import time
import zlib

from . import settings
from .options import INDEX, OPTIONS

PREFIX = 'ootmods_'
NAME = 'longshot_options.ini'
BASE = PREFIX + 'base'
HEX8 = re.compile(r'[0-9A-Fa-f]{8}')


def user_folder():
    """The folder the launcher gives every build for its saves and settings; None where there is none."""
    base = os.environ.get('APPDATA') if os.name == 'nt' else None
    return os.path.join(base, 'Longshot') if base else None


MARK = b'HOS_OPTIONS_FILE'          # in the exe of a game that knows where else its settings file can be
_marks = {}                         # exe -> ((its size, its time), does it have MARK)


def knows_user_folder(game_folder):
    """Does the game of this folder look for its settings file elsewhere than beside itself (HOS_OPTIONS_FILE, the
    launcher's user folder)? Builds before that (v3.0.0-rc.2 and older) always read the file beside the game,
    whatever the launcher passes. Told by MARK in bin\\longshot.exe; True when there is no exe to look at."""
    exe = os.path.join(game_folder, 'bin', 'longshot.exe')
    try:
        st = os.stat(exe)
    except OSError:
        return True
    stamp = (st.st_size, st.st_mtime_ns)
    known = _marks.get(exe)
    if known and known[0] == stamp:
        return known[1]
    try:
        with open(exe, 'rb') as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
            found = m.find(MARK) >= 0
    except (OSError, ValueError):
        return True
    _marks[exe] = (stamp, found)
    return found


def path_for(game_folder):
    """The settings file the game of a Longshot game folder reads."""
    if not knows_user_folder(game_folder):
        return os.path.join(game_folder, NAME)
    given = os.environ.get('HOS_OPTIONS_FILE')
    if given:
        return given
    user = user_folder()
    if user and os.path.isfile(os.path.join(user, NAME)):
        return os.path.join(user, NAME)
    return os.path.join(game_folder, NAME)


def beside(game_folder, path):
    """Is path the settings file beside that game, its own (not one that several games share)?"""
    return os.path.normcase(os.path.abspath(path)) == os.path.normcase(os.path.abspath(os.path.join(game_folder,
                                                                                                    NAME)))


LINE_END = re.compile(r'(\r\n|\n|\r)')


def _lines(path):
    """(the file's lines as [(text, its own line end ('' for a last line without one))], the line end it uses most);
    ([], None) when there is no file."""
    try:
        with open(path, 'rb') as f:
            data = f.read()
    except FileNotFoundError:
        return [], None
    parts = LINE_END.split(data.decode('utf-8', errors='surrogateescape'))
    lines = [(parts[i], parts[i + 1]) for i in range(0, len(parts) - 1, 2)]
    if parts[-1]:
        lines.append((parts[-1], ''))
    ends = [e for _, e in lines if e]
    return lines, (max(('\r\n', '\n', '\r'), key=ends.count) if ends else '\r\n' if os.name == 'nt' else '\n')


def _name(text, first):
    """The setting a line is about (a byte order mark before the first line left out)."""
    if first and text.startswith('\ufeff'):
        text = text[1:]
    return text.partition('=')[0].strip()


def base_of(values, count):
    """The ootmods_base of switches as a block holds them: the CRC-32 of their first `count` bytes (an int)."""
    return zlib.crc32(bytes(list(values)[:count])) & 0xffffffff


def read(path):
    """The switches the file holds: {key: value}, only the keys this mod knows with values they can have; {} when it
    holds none or cannot be read."""
    return read_all(path)[0]


def read_all(path):
    """(the switches the file holds as read() gives them, its ootmods_base as an int or None when it has none or an
    unreadable one). For a key with more than one line the last counts, as in the game's tab (ootmods_tab.h
    ini_line)."""
    out, base = {}, None
    try:
        lines = _lines(path)[0]
    except OSError:
        return out, base
    for n, (line, _) in enumerate(lines):
        name, sep, text = line.partition('=')
        name = _name(name, n == 0)
        if not sep or not name.startswith(PREFIX):
            continue
        if name == BASE:
            if HEX8.fullmatch(text.strip()):
                base = int(text.strip(), 16)
            continue
        i = INDEX.get(name[len(PREFIX):])
        try:
            v = int(text.strip())
        except ValueError:
            continue
        if i is not None and settings.fits(i, v):
            out[OPTIONS[i]['key']] = v
    return out, base


def apply(got, base):
    """base (a value for every switch) with the switches of got (read()) put over it."""
    out = list(base)
    for key, v in got.items():
        out[INDEX[key]] = v
    return out


def as_dict(values):
    """Every switch by its key, as read() gives them."""
    return {o['key']: v for o, v in zip(OPTIONS, settings.clean(values))}


def write(path, values, base=None, tries=5):
    """Put every switch into the file: its ootmods_ lines changed (a second line for one switch dropped), the missing
    ones added at the end, every other line kept. base (an int, base_of()): the ootmods_base line too, changed or
    added the same way; None leaves a base line as it is. The file is made when its folder exists and it does not.
    True when the file holds these lines now (a file that has them already is not written again); False when it
    stayed locked (the game writing it that moment) or its folder is missing."""
    want = as_dict(values)
    try:
        lines, end = _lines(path)
        with open(path, 'rb') as f:
            had = f.read()
    except FileNotFoundError:
        had = None
    except OSError:
        return False
    if end is None and not os.path.isdir(os.path.dirname(path) or '.'):
        return False
    end = end or ('\r\n' if os.name == 'nt' else '\n')
    bom = ''
    if lines and lines[0][0].startswith('\ufeff'):     # (a byte order mark stays the first thing in the file)
        bom, lines = '\ufeff', [(lines[0][0][1:], lines[0][1])] + lines[1:]
    out, done = [], set()           # [(text, line end)]: every line keeps its own end
    for line, own in lines:
        name = _name(line, False)
        key = name[len(PREFIX):] if name.startswith(PREFIX) else None
        if name == BASE and base is not None:
            if BASE not in done:
                out.append(('%s=%08x' % (BASE, base), own))
                done.add(BASE)
        elif key in want:
            if key not in done:
                out.append(('%s%s=%d' % (PREFIX, key, want[key]), own))
                done.add(key)
        else:
            out.append((line, own))     # (another setting, or a switch of a newer mod than this one knows: kept)
    more = ['%s%s=%d' % (PREFIX, o['key'], want[o['key']]) for o in OPTIONS if o['key'] not in done]
    if base is not None and BASE not in done:
        more.append('%s=%08x' % (BASE, base))
    if more:
        final = out[-1][1] if out else end      # (a file without an end after its last line stays so)
        if out and not out[-1][1]:
            out[-1] = (out[-1][0], end)
        out += [(m, end) for m in more]
        out[-1] = (out[-1][0], final)
    data = (bom + ''.join(t + e for t, e in out)).encode('utf-8', errors='surrogateescape')
    if data == had:
        return True                 # it holds them already: the file is left alone
    tmp = path + '.ootmods-part'
    for n in range(tries):
        try:
            with open(tmp, 'wb') as f:
                f.write(data)
            os.replace(tmp, path)
            return True
        except PermissionError:
            time.sleep(0.2 * (n + 1))
        except OSError:
            break
    try:
        os.remove(tmp)
    except OSError:
        pass
    return False
