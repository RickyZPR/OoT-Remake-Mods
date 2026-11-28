"""Puts the renderer DLL with the OoT Mods tab into a Longshot game folder, takes it out again, or says which is in.

    python -I install_tab.py check   --game <game folder> [--stamp <build_stamp.json>]
    python -I install_tab.py install --game <game folder> --dll <longshot_vk.dll built by build_tab.py>
    python -I install_tab.py undo    --game <game folder>

retab.py uses it (and is the easier way in). Which DLL is in is decided by sha256:
    tab    bin\\longshot_vk.dll is the DLL the build stamp names (build_stamp.json beside the built DLL), and the
           game's longshot_version.txt (when there) names the stamp's tag
    stock  it is bin\\longshot_vk.dll.stock, or the stock DLL the stamp was built against, or a DLL without the tab
           (a Longshot update writes its own DLL over the tab's)
    old    it has the tab but is not the stamp's DLL (an earlier build of the tab, or one for another stock DLL)
    none   no bin\\longshot_vk.dll or bin\\longshot.exe
install: the stamp beside --dll must name that DLL, the game's tag and a stock DLL; the folder's stock DLL (the one in,
    when it is stock, else .stock) must be that stock DLL. A stock DLL in place that is not .stock (after a Longshot
    update) becomes the new .stock. Then the DLL goes in (temp file + os.replace). Refused while a program from that
    folder runs, and for a file with more than one hard link.
undo: puts bin\\longshot_vk.dll.stock back as bin\\longshot_vk.dll. Refused while the game runs.
check: exit 0 tab, 1 stock, 2 old, 3 none.
Nothing else in the folder is touched: not image.bin, not longshot_options.ini."""
import argparse
import ctypes
import hashlib
import json
import os
import shutil
import sys

MARKERS = [b"ootmods_sprint_speed"]   # (in every DLL with the tab, the first build's too; in no stock one)
STATES = {"tab": 0, "stock": 1, "old": 2, "none": 3}


class Refused(Exception):
    pass


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


HERE = os.path.dirname(os.path.abspath(__file__))
# (what the tab's build takes from this folder: rc.7's menu ootmods_tab.h + ootmods_engine.h, v3.1.1's module menu
# menu/ootmods.cpp + menu/ootmods.h + ootmods_engine.h; gen_rows.py decides the generated rows in them)
TAB_SOURCES = ("ootmods_engine.h", "ootmods_tab.h", "menu/ootmods.cpp", "menu/ootmods.h", "patch_menu.py",
               "gen_rows.py")


def tab_source(folder=HERE):
    """One sha256 over the tab's own sources in folder (TAB_SOURCES): a build stamp that names another one was built
    from older sources, so its DLL counts as old and add builds again. Names with '/' on every system; a file that is
    missing counts as missing (check still answers; build_tab stops on a missing one through patch_menu)."""
    h = hashlib.sha256()
    for name in TAB_SOURCES:
        name = name.replace("\\", "/")
        try:
            with open(os.path.join(folder, *name.split("/")), "rb") as f:
                data = f.read().replace(b"\r\n", b"\n")
        except FileNotFoundError:
            data = None
        h.update(name.encode() + (b"\0" + data + b"\0" if data is not None else b"\0(missing)\0"))
    return h.hexdigest()


def has_tab(path):
    with open(path, "rb") as f:
        d = f.read()
    return any(m in d for m in MARKERS)


def running_from(folder):
    """Programs whose exe is inside folder: [(pid, path)]."""
    if os.name != "nt":
        return []
    k32, psapi = ctypes.windll.kernel32, ctypes.windll.psapi
    arr = (ctypes.c_ulong * 8192)()
    got = ctypes.c_ulong()
    if not psapi.EnumProcesses(ctypes.byref(arr), ctypes.sizeof(arr), ctypes.byref(got)):
        return []
    root = os.path.normcase(os.path.abspath(folder)).rstrip("\\/") + os.sep
    out = []
    for pid in arr[:got.value // 4]:
        h = k32.OpenProcess(0x1000, False, pid)   # (query limited information)
        if not h:
            continue
        try:
            buf = ctypes.create_unicode_buffer(1024)
            n = ctypes.c_ulong(1024)
            if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
                if os.path.normcase(buf.value).startswith(root):
                    out.append((pid, buf.value))
        finally:
            k32.CloseHandle(h)
    return out


def paths(game):
    b = os.path.join(game, "bin")
    return os.path.join(b, "longshot_vk.dll"), os.path.join(b, "longshot_vk.dll.stock"), os.path.join(b, "longshot.exe")


def load_stamp(path):
    if not path or not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            s = json.load(f)
    except (OSError, ValueError):
        return None
    # (a stamp without these, as the first build's, is no stamp: its DLL counts as an old one)
    return s if all(s.get(k) for k in ("tag", "dll_sha256", "stock_sha256")) else None


def game_version(game):
    """The version the launcher's builder wrote into the game folder (longshot_version.txt "version="), or None."""
    try:
        with open(os.path.join(game, "longshot_version.txt"), encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.startswith("version="):
                    return line.split("=", 1)[1].strip() or None
    except OSError:
        pass
    return None


def state(game, stamp=None):
    """(state, dll sha256 or None, message)."""
    dll, stock, exe = paths(game)
    if not os.path.isfile(dll) or not os.path.isfile(exe):
        return "none", None, "%s has no bin\\longshot_vk.dll or bin\\longshot.exe" % game
    sha = sha256(dll)
    stock_sha = sha256(stock) if os.path.isfile(stock) else None
    kept = "; .stock %s" % ("kept" if stock_sha else "absent")
    if stamp and sha == stamp.get("dll_sha256"):
        game_ver = game_version(game)
        if game_ver and game_ver != stamp.get("tag"):   # (the game was updated, its DLL was not: a mismatch for the exe)
            return "old", sha, "the OoT Mods tab's DLL for %s is in, but the game is %s now%s" % (
                stamp.get("tag"), game_ver, kept)
        if stamp.get("tab_source") != tab_source():
            return "old", sha, "an earlier build of the OoT Mods tab is in (the tab's sources changed since it was " \
                               "built)%s" % kept
        return "tab", sha, "the OoT Mods tab's DLL for %s is in%s" % (stamp.get("tag"), kept)
    if sha == stock_sha or (stamp and sha == stamp.get("stock_sha256")) or not has_tab(dll):
        return "stock", sha, "the stock DLL is in%s" % kept
    return "old", sha, "a DLL with the tab is in, but not this build's (an earlier build, or one for another " \
                       "stock DLL)%s" % kept


def refuse_running(game):
    run = running_from(game)
    if run:
        raise Refused("refused, running from this folder: %s" % ", ".join("%s (%d)" % (p, pid) for pid, p in run))


def write_new(path, src):
    """path becomes a copy of src, whole or not at all (temp file + os.replace); never a file with more links."""
    for p in (path, path + ".ootmods-new"):
        if os.path.exists(p) and os.stat(p).st_nlink > 1:
            raise Refused("refused: %s has %d hard links" % (p, os.stat(p).st_nlink))
    tmp = path + ".ootmods-new"
    shutil.copyfile(src, tmp)
    os.replace(tmp, path)


def install(game, new, stamp, tag=None, log=print):
    """The tab's DLL in: returns the state after (raises Refused)."""
    dll, stock, exe = paths(game)
    if not os.path.isfile(dll) or not os.path.isfile(exe):
        raise Refused("%s is not a Longshot game folder (no bin\\longshot_vk.dll, bin\\longshot.exe)" % game)
    refuse_running(game)
    if not stamp or not stamp.get("dll_sha256") or not stamp.get("stock_sha256"):
        raise Refused("no usable build_stamp.json for %s" % new)
    if sha256(new) != stamp["dll_sha256"]:
        raise Refused("%s is not the DLL its build_stamp.json names" % new)
    if tag and stamp.get("tag") != tag:
        raise Refused("the DLL was built for %s, the game is %s" % (stamp.get("tag"), tag))
    if stamp.get("checks_ok") is False:
        raise Refused("the build's checks against the stock DLL failed (build_stamp.json)")
    if stamp.get("tab_source") != tab_source():
        raise Refused("the DLL was built from older sources of the tab (%s): build again" % ", ".join(TAB_SOURCES))
    now, sha, _ = state(game, stamp)
    if now == "tab":
        log("install_tab: the tab's DLL is in already")
        return now
    if now == "stock":
        if sha != stamp["stock_sha256"]:
            raise Refused("the game's stock DLL (%s) is not the one this DLL was built against (%s): build again" % (
                sha[:16], stamp["stock_sha256"][:16]))
        if not os.path.isfile(stock) or sha256(stock) != sha:
            if os.path.isfile(stock):
                log("install_tab: the stock DLL changed since .stock was kept (a Longshot update): keeping the new one")
            write_new(stock, dll)
            log("install_tab: kept the stock DLL as %s" % stock)
    else:   # (old: an earlier tab DLL in; the way back is .stock)
        if not os.path.isfile(stock):
            raise Refused("a tab DLL is in but bin\\longshot_vk.dll.stock is gone: no way back kept")
        if sha256(stock) != stamp["stock_sha256"]:
            raise Refused("bin\\longshot_vk.dll.stock is not the stock DLL this DLL was built against: build again")
    write_new(dll, new)
    log("install_tab: installed %s as %s (sha256 %s)" % (new, dll, stamp["dll_sha256"]))
    return state(game, stamp)[0]


def undo(game, log=print):
    dll, stock, _ = paths(game)
    if os.path.isfile(dll) and not has_tab(dll):   # (also after a Longshot update: its DLL stays, not an older .stock)
        log("install_tab: the stock DLL is in already: nothing to undo")
        return "stock"
    if not os.path.isfile(stock):
        raise Refused("no bin\\longshot_vk.dll.stock in %s: nothing to undo" % game)
    refuse_running(game)
    if has_tab(stock):
        raise Refused("bin\\longshot_vk.dll.stock has the tab in it: not a stock DLL")
    if os.path.exists(dll) and os.stat(dll).st_nlink > 1:
        raise Refused("refused: %s has %d hard links" % (dll, os.stat(dll).st_nlink))
    os.replace(stock, dll)
    log("install_tab: put the stock DLL back (%s)" % dll)
    return "stock"


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("action", choices=["check", "install", "undo"])
    ap.add_argument("--game", required=True, help="the game folder (with bin\\longshot.exe)")
    ap.add_argument("--dll", help="install: the DLL build_tab.py made (its build_stamp.json beside it)")
    ap.add_argument("--stamp", help="check: the build_stamp.json of the tab's build")
    a = ap.parse_args()
    game = os.path.abspath(a.game)
    try:
        if a.action == "check":
            st, sha, msg = state(game, load_stamp(a.stamp))
            print("check: %s: %s (sha256 %s)" % (st, msg, sha))
            return STATES[st]
        if a.action == "install":
            if not a.dll:
                raise Refused("install needs --dll")
            new = os.path.abspath(a.dll)
            st = install(game, new, load_stamp(os.path.join(os.path.dirname(new), "build_stamp.json")))
            return STATES[st]
        undo(game)
        return 0
    except Refused as e:
        print("install_tab: %s" % e)
        return 4


if __name__ == "__main__":
    sys.exit(main())
