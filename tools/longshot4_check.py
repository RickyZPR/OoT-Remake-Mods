"""Longshot's own checks of the mod for Longshot 4: `mod check`, and `mod test` with the page's tests in
longshot4/test/ (the page in Longshot's UI runtime, without the game, over a fake game's memory). It takes a
second, with no build and no game.

    python tools/longshot4_check.py [a Longshot 4 profile folder]

The mod is written as the installer writes it, into a folder of its own. Longshot.exe is the profile's (without a
folder: the Launcher's Default profile's), and it runs on a throwaway copy of that profile with no mods in it, so
no profile is changed.
"""
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from ootmods import __version__, install, longshot4, settings  # noqa: E402

TESTS = os.path.join(ROOT, 'longshot4', 'test')


def main():
    for stream in (sys.stdout, sys.stderr):     # (Longshot's text in any code page, piped or not, as the CLI does)
        try:
            stream.reconfigure(errors='replace')
        except (AttributeError, ValueError):
            pass
    profile = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else longshot4.default_profile()
    if not longshot4.is_profile(profile):
        sys.exit('%s is not a Longshot 4 profile (no profile.json)' % profile)
    try:
        exe = longshot4.builder_exe(profile)
    except install.InstallError as e:
        sys.exit(str(e))
    print('Longshot: %s' % exe)
    failed = False
    with tempfile.TemporaryDirectory(prefix='ootmods-ls4-check-') as tmp:
        # (the copy has no mods: none of the profile's mods or their grants go with it)
        prof = install.read_json(os.path.join(profile, 'profile.json'))
        prof.update(name='OoT Mods Test', mods=[])
        prof.pop('last_played', None)
        copy = os.path.join(tmp, 'profile')
        os.makedirs(copy)
        install.write_json(os.path.join(copy, 'profile.json'), prof)
        # (fitted to the game the module was made for: the tests bring their own game memory)
        mod = longshot4.write_mod(install.Fit(None, skip=longshot4.TAKEN), os.path.join(tmp, 'oot-remake-mods'),
                                  settings.defaults(), __version__)
        shutil.copytree(TESTS, os.path.join(mod, 'test'))
        # (check is a package's: it refuses any exefs/ file, so it checks a copy without them, as the installer does)
        bare = os.path.join(tmp, 'check', 'oot-remake-mods')
        shutil.copytree(mod, bare, ignore=shutil.ignore_patterns('exefs'))
        for args in (['check', bare], ['test', mod]):
            code, text = longshot4.run(exe, copy, *args, check=False)
            print('--- mod %s: %s\n%s' % (args[0], 'passed' if code == 0 else 'FAILED (exit %d)' % code, text))
            failed = failed or code != 0
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
