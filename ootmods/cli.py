"""The installer's command line: python install.py <command>. The Mods window runs its long jobs through it."""
import argparse
import os
import subprocess
import sys
import time

from . import __version__, install, live, nso, options, settings, targets
from . import source as sources
from .nup import NupError

ASK = 3                 # exit code: the command needs a yes from the player first (given with --other-builder)
NEED_GAME = 4           # exit code: the command needs the game's own files (given with --game)
COMMAND = {'Install': 'install', 'Update': 'install', 'Repair': 'install', 'Build': 'build'}


def say(text='', to=None):
    """Print a line. When nobody reads it any more (the pipe was closed: `| more` was left, the Mods window is
    gone) the job goes on without a word: an install or a build that stops half way is worse than a silent
    one."""
    out = to or sys.stdout
    try:
        print(text, file=out, flush=True)
    except OSError:
        try:                    # (what is still to be flushed as Python ends goes nowhere, without a complaint)
            os.dup2(os.open(os.devnull, os.O_WRONLY), out.fileno())
        except (OSError, ValueError, AttributeError):
            pass


def stopped(raw, mark, text, hint=''):
    """Say why a command stopped. raw (for the Mods window): a line that names the kind of stop, then the
    text."""
    if raw:
        say('@@' + mark)
        say(text)
    else:
        say('%s%s%s' % ('Error: ' if mark != 'ask' else '', text, hint), sys.stderr)


def remember(source):
    """Keep where the game's files were read from, for the next time. The settings are read again first: the
    Mods window may have saved switches while this command ran."""
    config = targets.Config()
    config.source = source
    config.save()


class Progress:
    """Takes the lines of a job. The builder's progress lines are shown as a person reads them; raw: as they
    are, for the Mods window."""

    def __init__(self, raw):
        self.raw = raw
        self.tenths = 0

    def __call__(self, line):
        got = targets.progress_of(line) if line.startswith('@@') else None
        if got is None or self.raw:
            say(line)
        elif got[0] == 'stage':
            self.tenths = 0
            say('  ' + got[1])
        elif int(got[1] * 10) > self.tenths:
            self.tenths = int(got[1] * 10)
            say('    %d%%' % (self.tenths * 10))


def note_ini(result):
    """Remember what a Longshot game's settings file got from an install (Hookshot.ini_result). The settings are
    read again first: the Mods window may have saved switches while this command ran."""
    if isinstance(result, tuple):
        config = targets.Config()
        config.record_ini(*result)
        config.save()


def values_now(config, copies, skip=None, spread=True):
    """The switches to work with. When a Longshot game's settings file got switches in the game since (its OoT
    Mods tab), those are taken, and given to every copy (but `skip`, which the command writes itself; spread=False:
    the command gives them to every copy itself)."""
    got = targets.take_ini(config, copies)
    if not got:
        return targets.start_values(config, copies, take=False)
    say('The switches were changed in the game (%s): they are taken from there.' % got[1])
    if not spread:
        return got[0]
    report = {}
    for line in targets.spread_values([c for c in copies if c is not skip], got[0], report=report):
        say(line)
    if targets.record(config, report):
        config.save()
    return got[0]


def pick(config, copies, text):
    """The copy of the game a player names: its number in the list, its name, or its folder."""
    copy = targets.find_copy(copies, text)
    if copy is None and os.path.isdir(text):
        copy = targets.add_copy(config, text)
    if copy is None:
        raise install.InstallError('there is no copy of the game "%s". "install.py status" lists them; a Hookshot, '
                                   'Longshot or ReLink game folder, or an emulator\'s data folder, can be given '
                                   'in its place' % text)
    return copy


def show(n, copy):
    st = targets.status(copy)
    say('%d. %s: %s' % (n, copy.title(), st['text']))
    say('     %s' % copy.path)
    if st['missing']:
        say('     Not in this version of the game: %s' % ', '.join(st['missing']))
    if st['action']:
        say('     %s: install.py %s %d' % (st['action'], COMMAND[st['action']], n))
    for note in targets.port_notes(copy):
        say('     Note: %s' % note)
    files = targets.files_state(copy)
    if files is not None:
        say('     Hookshot targets: %s' % ('half made (make them again: install.py files %d)' % n
                                           if files == 'broken' else targets.FILES_TEXT[files]))
    look = targets.look_state(copy)
    if look is not None:
        say('     Look: %s%s' % (targets.look_text(look), ' (install.py look %d)' % n if look == 'broken' else
                                 ' (made by an older OoT Mods: make it again, with the same Navi colour, to add '
                                 'the dark items and young Dark Link)' if targets.look_outdated(look) else ''))
    bad = copy.conflicts()
    for name, on in copy.mods():
        if on and name in bad:
            say('     Turn off the mod "%s" (install.py mods %d "%s" off): %s' % (name, n, name, bad[name]))


def cmd_status(args, config, copies, log):
    say('OoT Mods %s' % __version__)
    if not copies:
        say('No copy of the game was found. Add one: install.py add <a Hookshot, Longshot or ReLink game folder, or '
            'the data folder of an emulator>')
    for n, copy in enumerate(copies, 1):
        show(n, copy)


def cmd_install(args, config, copies, log):
    copy = pick(config, copies, args.copy)
    values = values_now(config, copies, skip=copy)
    if copy.kind == 'hookshot':
        if args.game:
            raise install.InstallError('a %s game folder is fitted to the game code it keeps itself: leave '
                                       '--game away' % copy.port.name)
        if copy.state()[0] == 'ok' and not args.force:
            have = copy.values()
            if have is not None and list(have) != list(values)[:len(have)]:   # (switches taken from a game)
                report = {}
                for line in targets.spread_values([copy], values, report=report):
                    say(line)
                if targets.record(config, report):
                    config.save()
            say('%s: the mod is installed and the game is built with it. Nothing to do (--force does it again).'
                % copy.title())
            return
        copy.install(values, log, build=not args.no_build, other_builder=args.other_builder)
        note_ini(copy.ini_result)
        if copy.ini_result == 'later':
            say('The game runs: its settings file gets the switches once it has closed.')
        elif copy.ini_result is False:
            say('Note: %s.' % targets.INI_UNSAVED)
    else:
        game = None
        if args.game:
            src = sources.open_source(args.game)
            game = src.game()
            if game is None:
                raise install.InstallError('%s holds none of the game\'s code (its exefs)' % args.game)
        try:
            copy.install(values, game, log, copies)
        except targets.NeedsGame:
            game = targets.remembered_game(config, copy)
            if game is None:
                raise
            log('Fitting the mod to the game files you gave the last time (%s).' % config.source)
            copy.install(values, game, log, copies)
        if args.game:
            remember(src.text)
    say('%s: %s' % (copy.title(), targets.status(copy)['text']))


def cmd_remove(args, config, copies, log):
    copy = pick(config, copies, args.copy)
    if copy.kind == 'hookshot':
        copy.remove(log, build=not args.no_build, other_builder=args.other_builder)
    else:
        copy.remove()
    say('%s: %s' % (copy.title(), targets.status(copy)['text']))
    if targets.files_state(copy) is not None:
        say('The hookshot targets are a mod of their own and still there. To remove them: install.py files %s '
            '--off (in the window: Off under Hookshot targets).' % subprocess.list2cmdline([args.copy]))
    if targets.look_state(copy) is not None:
        say('Dark Link\'s look is a mod of its own and still there. To remove it: install.py look %s --off (in the '
            'window: Remove under Dark Link look).' % subprocess.list2cmdline([args.copy]))


def cmd_build(args, config, copies, log):
    copy = pick(config, copies, args.copy)
    if copy.kind != 'hookshot':
        raise install.InstallError('only a Hookshot, Longshot or ReLink game folder is built; an emulator takes the '
                                   'mod as it is')
    copy.build(log, other_builder=args.other_builder)
    say('%s: %s' % (copy.title(), targets.status(copy)['text']))


def cmd_set(args, config, copies, log):
    values = values_now(config, copies, spread=False)
    for item in args.switch:
        key, sep, text = item.partition('=')
        if not sep or key not in options.INDEX:
            raise install.InstallError('"%s": write a switch as name=value. The switches: %s'
                                       % (item, ', '.join(o['key'] for o in options.OPTIONS)))
        o = options.OPTIONS[options.INDEX[key]]
        try:
            values[options.INDEX[key]] = options.parse_value(o, text)
        except ValueError:
            raise install.InstallError('%s cannot be "%s": it is %s' % (key, text, options.choices(o)))
    games = live.Live(config.programs)
    games.poll()
    done = targets.give_values(config, copies, values, games)
    for line in done:
        say(line)
    if not done:
        say('Saved. No copy of the game has the mod yet: it is installed with these switches.')
    if any(line.endswith(targets.LATER) for line in done):
        say('A Longshot game runs: its files get the switches the next time they are given after it has closed '
            '(install.py set, or the OoT Mods window, which does it by itself when the game closes).')
    if any(line.endswith(targets.UNSAVED) for line in done):
        raise install.InstallError('not every copy took the switches. They are kept, and are given again the '
                                   'next time a switch is set or the window opens')
    for line in options.clashes(values):
        say('Careful: ' + line)
    for line in options.notes(values):
        say('Note: ' + line)


def cmd_get(args, config, copies, log):
    for o, v in zip(options.OPTIONS, targets.start_values(config, copies, take=False)):
        say('%-14s %-6s %s (%s)' % (o['key'], options.show_value(o, v), o['text'], options.choices(o)))


def cmd_files(args, config, copies, log):
    copy = pick(config, copies, args.copy)
    if args.off:
        targets.remove_files(copy)
        say('%s: the hookshot targets are removed.' % copy.title())
        return
    romfs, where = targets.files_source(copy, copies, args.game or '', config.source)
    say('The game\'s files are read from %s' % where)
    targets.build_files(copy, romfs, args.trees, log)
    if args.game:
        remember(where)
    say('%s: %s' % (copy.title(), targets.FILES_TEXT[bool(args.trees)]))


def cmd_look(args, config, copies, log):
    copy = pick(config, copies, args.copy)
    if args.off:
        done = targets.remove_look(copy, args.companions_off, say)
        say('%s: Dark Link\'s look and Navi\'s colour are %s.' % (copy.title(), 'removed' if done else 'not there'))
        return
    targets.check_look_version(copy, args.dark == 'on', args.navi)     # before any files are looked for
    romfs, where = targets.files_source(copy, copies, args.game or '', config.source, 'the look is')
    say('The game\'s files are read from %s' % where)
    targets.build_look(copy, romfs, args.dark == 'on', args.navi, args.supersede, log, args.companions_off)
    if args.game:
        remember(where)
    say('%s: %s' % (copy.title(), targets.look_text(targets.look_state(copy))))


def cmd_mods(args, config, copies, log):
    copy = pick(config, copies, args.copy)
    if args.name:
        if args.to not in ('on', 'off'):
            raise install.InstallError('say what the mod "%s" is to be: on or off' % args.name)
        if args.to == 'on' and args.name in targets.look_companions(copy):
            problem = targets.companion_on_problem(copy, args.name)
            if problem and not args.anyway:
                raise install.InstallError('%s%s --anyway turns "%s" on all the same.'
                                           % (problem[:1].upper(), problem[1:], args.name))
            if problem:
                say('Warning: %s' % problem)
            fixed = targets.look_put_first(copy)
            if fixed:
                say('The look now comes before "%s" in Longshot\'s list of mods (%s).' % (args.name, fixed))
        copy.switch(args.name, args.to == 'on')
    bad = copy.conflicts()
    mods = copy.mods()
    if not mods:
        say('%s has no other mods for the game.' % copy.title())
    for name, on in mods:
        say('%-3s  %s%s' % ('on' if on else 'off', name,
                            '   (turn it off: %s)' % bad[name] if on and name in bad else ''))


def cmd_add(args, config, copies, log):
    copy = targets.add_copy(config, args.folder)
    show(1 + [os.path.normcase(c.path) for c in targets.discover(config)].index(os.path.normcase(copy.path)), copy)


def cmd_forget(args, config, copies, log):
    copy = pick(config, copies, args.copy)
    if not targets.forget_copy(config, copy):
        raise install.InstallError('%s was found by itself, not added: it stays in the list' % copy.title())
    say('%s is out of the list. Nothing in its folder was changed.' % copy.title())


def cmd_live(args, config, copies, log):
    games = live.Live(config.programs)
    if not games.poll(deep=args.deep):
        say('No emulator and no Hookshot, Longshot or ReLink game is running.' if live.WINDOWS
            else 'Running games are only looked into on Windows.')
        return
    time.sleep(1.0)                     # a game that runs the mod shows it by counting on
    found = games.poll()
    for r in found:
        say(r.text())
        if r.found() and r.count:
            say('     ' + ' '.join('%s=%s' % (o['key'], options.show_value(o, v))
                                   for i, (o, v) in enumerate(zip(options.OPTIONS, r.opt)) if settings.fits(i, v)))
    targets.adopt_running(config, found)


def cmd_longshot4(args, config, copies, log):
    from . import longshot4
    profile = os.path.abspath(args.profile) if args.profile else longshot4.default_profile()
    if args.what == 'add':
        values = targets.start_values(config, copies, take=False) if not os.path.isdir(
            os.path.join(profile, 'mods', longshot4.FOLDER)) else None
        longshot4.add(profile, values, version=__version__, game=args.game, log=say)
        say('Done. Start the game from the Launcher: accept OoT Remake Mods\' code warning in the Mods tab (Insert), '
            'and Longshot builds the game again. Its switches are on its page in the Mods tab.')
    elif args.what == 'remove':
        longshot4.remove(profile, log=say)
    else:
        say('Longshot 4 profile %s: %s' % (profile, longshot4.status(profile)[1]))


def tab_copies(copies, picked):
    """The Longshot copies a tab command is about: those named (numbers, names or folders of the list), else
    all of them."""
    longs = targets.longshots(copies)
    if not picked:
        if not longs:
            raise install.InstallError('there is no Longshot game in the list of copies ("install.py status")')
        return longs
    out = []
    for text in picked:
        copy = targets.find_copy(copies, text)
        if copy is None:
            raise install.InstallError('there is no copy of the game "%s" ("install.py status" lists them)' % text)
        if copy not in longs:
            raise install.InstallError('%s is not a Longshot game: the in-game tab is for Longshot only'
                                       % copy.title())
        out.append(copy)
    return out


def cmd_tab(args, config, copies, log):
    words = list(args.words)
    what = words.pop(0) if words and words[0] in ('status', 'add', 'undo', 'root') else 'status'
    if what == 'root':
        if args.clear:
            config.tab_root = ''
            config.save()
        elif words:
            if len(words) > 1:
                raise install.InstallError('give one folder (in quotes when it has spaces)')
            config.tab_root = os.path.abspath(words[0])
            config.save()
        say('The in-game tab is built in: %s' % (config.tab_root or 'retab.py\'s own folder (%LOCALAPPDATA%\\'
                                                                     'OoT-Remake-Mods\\longshot-tab, or '
                                                                     'OOTMODS_TAB_ROOT)'))
        return
    if args.clear:
        raise install.InstallError('--clear goes with "tab root"')
    failed = []
    for copy in tab_copies(copies, words):
        n = copies.index(copy) + 1
        if what == 'status':
            st = targets.tab_status(copy, config.tab_root)
            say('%d. %s: %s' % (n, copy.title(), targets.tab_text(st)[len('In-game tab: '):]))
            say('     %s' % copy.path)
            if st.get('message'):
                say('     %s' % st['message'])
            if st['state'] in targets.TAB_MISSING:
                say('     %s: install.py tab add %d' % (targets.tab_button(st).replace('the in-game tab', 'it'), n))
            continue
        say('%d. %s: %s the in-game tab' % (n, copy.title(), 'adding' if what == 'add' else 'taking out'))
        code, last = targets.run_retab(what, copy, config.tab_root if what == 'add' else '',
                                       log=lambda line: say('     ' + line))
        if code:
            failed.append('%s: %s' % (copy.title(), last or 'retab.py ended with code %d' % code))
        else:
            say('     Done.')
    if failed:
        raise install.InstallError('not done for %s' % '; '.join(failed))


def parser():
    p = argparse.ArgumentParser(
        prog='install.py', description='OoT Remake Mods %s: puts the mod into the copies of the game on this PC '
        '(emulators, and the game folders of the PC ports Hookshot, Longshot and ReLink), and sets its switches. '
        'Without a command: status. A <copy> is its number in the status list, its name, or its folder.' % __version__)
    p.add_argument('--raw', action='store_true', help=argparse.SUPPRESS)
    sub = p.add_subparsers(dest='command', metavar='command')

    def add(name, fn, text):
        s = sub.add_parser(name, help=text, description=text)
        s.set_defaults(fn=fn)
        return s

    add('status', cmd_status, 'list the copies of the game and how the mod stands in each')
    s = add('install', cmd_install, 'put the mod into a copy, or update or repair it there')
    s.add_argument('copy')
    s.add_argument('--game', metavar='PATH', help='for an emulator: the game\'s own files to fit the mod to (your '
                   '.nup dump, a folder with the game\'s exefs, or a Hookshot, Longshot or ReLink game folder). Needed '
                   'only when the game is another version than the mod was made for')
    s.add_argument('--no-build', action='store_true', help='Hookshot, Longshot, ReLink: do not build the game now')
    s.add_argument('--other-builder', action='store_true', help='Hookshot, Longshot, ReLink: build with the '
                   'builder on this PC even when the game was built with another version (the game is updated to it)')
    s.add_argument('--force', action='store_true', help='Hookshot, Longshot, ReLink: install and build even when '
                   'all is in order')
    s = add('remove', cmd_remove, 'take the mod out of a copy')
    s.add_argument('copy')
    s.add_argument('--no-build', action='store_true', help='Hookshot, Longshot, ReLink: do not build the game now')
    s.add_argument('--other-builder', action='store_true', help=argparse.SUPPRESS)
    s = add('build', cmd_build, 'build a Hookshot, Longshot or ReLink game folder again from the code it keeps')
    s.add_argument('copy')
    s.add_argument('--other-builder', action='store_true', help='build with the builder on this PC even when the '
                   'game was built with another version')
    s = add('set', cmd_set, 'set switches, in every copy and in the running game: set sprint=R3 hero=on')
    s.add_argument('switch', nargs='+', metavar='name=value')
    add('get', cmd_get, 'show the switches and what each can be')
    s = add('files', cmd_files, 'make the N64 hookshot targets (a mod of game files) from your own game')
    s.add_argument('copy')
    s.add_argument('--trees', action='store_true', help='trees take the hookshot too')
    s.add_argument('--off', action='store_true', help='remove the hookshot targets')
    s.add_argument('--game', metavar='PATH', help='the game\'s files to make them from: your .nup dump, a folder '
                   'with the game\'s romfs, or a Hookshot, Longshot or ReLink game folder')
    s = add('look', cmd_look, 'make Dark Link\'s look (his model, gear, voice, red eyes; the smoke and the sword\'s '
            'red glow follow the switches aura, sword_glow and low_hearts) and Navi\'s colour from your own game')
    s.add_argument('copy')
    s.add_argument('--dark', choices=('on', 'off'), default='on', help='Dark Link\'s look (on by default); off: '
                   'only Navi\'s colour')
    s.add_argument('--navi', choices=targets.NAVI_CHOICES, default='auto', help='Navi\'s colour. auto: red with '
                   'Dark Link\'s look, else the game\'s. black: a black fairy with white glowing wings')
    s.add_argument('--off', action='store_true', help='remove the look and Navi\'s colour')
    s.add_argument('--supersede', action='store_true', help='turn off a hand-installed Dark Link or Nightmare mod '
                   'that is on (its folder is kept), which the look replaces. In a Longshot folder Nightmare, '
                   'made on top of the look, is not turned off by this: it stays on when the look fits it, and '
                   'when it does not, the look stops unless --companions-off is given')
    s.add_argument('--companions-off', action='store_true', help='turn off a mod made on top of the look '
                   '(Nightmare) when it does not fit the look as chosen, or when the look is removed (its folder '
                   'is kept)')
    s.add_argument('--game', metavar='PATH', help='the game\'s files to make it from: your .nup dump, a folder '
                   'with the game\'s romfs, or a Hookshot, Longshot or ReLink game folder')
    s = add('mods', cmd_mods, 'list a copy\'s other mods, or turn one on or off: mods 1 "Dungeon Blood" off')
    s.add_argument('copy')
    s.add_argument('name', nargs='?')
    s.add_argument('to', nargs='?', metavar='on|off')
    s.add_argument('--anyway', action='store_true', help='turn on a mod made on top of Dark Link\'s look '
                   '(Nightmare, in Longshot) even when the look there does not fit it')
    s = add('add', cmd_add, 'add a copy that was not found by itself: a Hookshot, Longshot or ReLink game folder, or '
            'the data folder of an emulator')
    s.add_argument('folder')
    s = add('forget', cmd_forget, 'take an added copy out of the list (its folder is not touched)')
    s.add_argument('copy')
    if targets.tab_tools():             # (a copy of the mod without longshot_tab/ has no tab command)
        s = add('tab', cmd_tab, 'the OoT Mods tab in Longshot\'s own menu (Insert/F1): tab [status|add|undo] '
                '[copy ...] for the Longshot copies (all when none is named); tab root [<folder>] shows or sets where '
                'it is built')
        s.add_argument('words', nargs='*', metavar='what', help='status (the default), add, undo, or root; then '
                       'copies (or the folder for root)')
        s.add_argument('--clear', action='store_true', help='tab root: back to retab.py\'s own folder')
    s = add('longshot4', cmd_longshot4, 'Longshot 4 (its Launcher\'s profiles): longshot4 [status|add|remove] '
            '[--profile DIR]. add puts the mod in the profile with its switches on its page in the Insert menu\'s Mods '
            'tab; accept its code warning in the Mods tab, and Longshot builds the game again')
    s.add_argument('what', nargs='?', choices=('status', 'add', 'remove'), default='status')
    s.add_argument('--profile', metavar='DIR', help='the profile\'s folder (default: the Launcher\'s Default '
                   'profile, %%LOCALAPPDATA%%\\Longshot\\data\\profiles\\default)')
    s.add_argument('--game', metavar='EXEFS', help='a folder with the game\'s exefs to fit the mod to (default: the '
                   'one Longshot unpacked for the profile, else the version the mod was made for)')
    s = add('live', cmd_live, 'say which running games have the mod')
    s.add_argument('--deep', action='store_true', help='search all the memory of a running emulator (slow)')
    return p


def other_python(args, argv):
    """Run the command under a Python that has what this one lacks (the zstandard package, which reading a dump
    and making the hookshot targets need; for the look also numpy, Pillow, astc-encoder-py and texture2ddecoder): the
    one a Hookshot, Longshot or ReLink builder brings, or another installed Python that has them
    (targets.helper_python). Returns its exit code, or None when this Python does the job."""
    dump = getattr(args, 'game', None)
    needs = targets.LOOK_PACKAGES if args.command == 'look' else ('zstandard',)
    needed = (args.command == 'files' and not args.off) or args.command == 'look' or \
        bool(dump and os.path.isfile(dump))
    if not needed or os.environ.get('OOTMODS_HELPER'):
        return None
    try:
        for name in needs:
            __import__(name)
        return None
    except ImportError:
        pass
    python = targets.helper_python(needs)
    if not python:
        return None             # the job itself says which package to install
    script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'install.py')
    return subprocess.call([python] + targets.helper_flags(python) + [script] + list(argv),
                           env=dict(os.environ, OOTMODS_HELPER='1'))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    args = parser().parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        try:
            if args.raw:
                stream.reconfigure(encoding='utf-8', errors='replace', line_buffering=True)
            else:
                stream.reconfigure(errors='replace')
        except (AttributeError, ValueError):
            pass
    code = other_python(args, argv)
    if code is not None:
        return code
    try:
        config = targets.Config()
        fn = getattr(args, 'fn', cmd_status)
        fn(args, config, targets.discover(config), Progress(args.raw))
    except targets.OtherBuilder as e:
        stopped(args.raw, 'ask', '%s.' % e, ' To do that, give the command again with --other-builder.')
        return ASK
    except targets.NeedsGame as e:
        stopped(args.raw, 'game', '%s.' % e, ' Give them with --game <path>.')
        return NEED_GAME
    except (install.InstallError, nso.NsoError, NupError, OSError) as e:
        stopped(args.raw, 'error', str(e))
        return 1
    except KeyboardInterrupt:
        return 130
    return 0
