"""The OoT Mods tab in a Longshot game's renderer: say whether it is in, put it in (building it when needed), take it out.

    python -I retab.py status --game <game folder> [--root <folder>] [--tag <tag>] [--json]
    python -I retab.py add    --game <game folder> [--root <folder>] [--tag <tag>] [--jobs N] [--vk-pgo auto|off|<file>]
    python -I retab.py undo   --game <game folder>

status: exit 0 tab, 1 stock, 2 old (an earlier build of the tab, or one for another Longshot version), 3 none (not a
    game folder). Only reads. --json prints one line: {"state", "tag", "dll_sha256", "message"}. Should status itself
    fail (an error it did not expect), it says so with state "unknown" and exit 5, never a code that means a state.
add: progress lines on stdout. Exit 0 when the tab's DLL is in at the end, also when it already was (then nothing is
    done); else nonzero, and the last line says why. Refused while a program from the game folder runs, or
    LongshotLauncher.exe or longshot.exe from anywhere. It builds when <root>\\<tag>\\out holds no build for the game's
    stock DLL and these sources of the tab. First patch_menu.py --dry-run on the launcher's menu (nothing copied when it
    does not fit). Then from fresh copies (only read from the launcher) of the launcher's builder tools
    (toolchains\\<tag>\\LongshotBuilder\\tools), its work folder (the object store) and its NGX SDK, in
    <root>\\<tag>\\tools, work and ngx-sdk: the tools and work folder are copied again for every build (the last ones
    wait as tools.old and work.old until the next build passed), since a second build in one work folder is not the
    first byte for byte. The build first proves it matches the launcher's (the unpatched source built here is the
    stock DLL byte for byte); when it does not, add prints the parity build's object store line.
undo: puts the stock DLL back (bin\\longshot_vk.dll.stock). Refused while the game runs.

--root: default %OOTMODS_TAB_ROOT%, else %LOCALAPPDATA%\\OoT-Remake-Mods\\longshot-tab. --tag: default the launcher's
builds.json entry for the folder, else the game's longshot_version.txt.
Nothing else in the game folder is touched: not image.bin, not longshot_options.ini."""
import argparse
import ctypes
import json
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import install_tab  # noqa: E402
import patch_menu  # noqa: E402
from build_tab import copy_tree, write_new  # noqa: E402

LOCAL = os.environ.get("LOCALAPPDATA", "")
LAUNCHER = os.path.join(LOCAL, "LongshotLauncher")
# (add copies the launcher's work folder and builder tools, which the launcher writes while it runs; a running game
# holds its renderer DLL open. So add waits until neither runs, from any folder)
BUSY = ("LongshotLauncher.exe", "longshot.exe")


def say(text):
    print("retab: %s" % text, flush=True)


def default_root():
    return os.environ.get("OOTMODS_TAB_ROOT") or os.path.join(LOCAL, "OoT-Remake-Mods", "longshot-tab")


def same_folder(a, b):
    return os.path.normcase(os.path.abspath(a)).rstrip("\\/") == os.path.normcase(os.path.abspath(b)).rstrip("\\/")


def launcher_builds():
    """The launcher's builds.json entries (dicts); [] when it is missing, unreadable or of a shape not known here."""
    try:
        with open(os.path.join(LAUNCHER, "builds.json"), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return []
    builds = data.get("builds") if isinstance(data, dict) else None
    return [b for b in builds if isinstance(b, dict)] if isinstance(builds, list) else []


def game_tag(game):
    """(tag, builds.json entry or None): the launcher's entry for the folder, else longshot_version.txt."""
    for b in launcher_builds():
        folder, version = b.get("folder"), b.get("version")
        if isinstance(folder, str) and isinstance(version, str) and version and same_folder(folder, game):
            return version, b
    try:
        with open(os.path.join(game, "longshot_version.txt"), encoding="utf-8") as f:
            for line in f:
                if line.startswith("version="):
                    return line.split("=", 1)[1].strip(), None
    except OSError:
        pass
    return None, None


def stamp_of(root, tag):
    return install_tab.load_stamp(os.path.join(root, tag, "out", "build_stamp.json")) if tag else None


def status(game, root, tag):
    tag = tag or game_tag(game)[0]
    st, sha, msg = install_tab.state(game, stamp_of(root, tag))
    return st, tag, sha, msg


def stock_dll(game, st):
    dll, stock, _ = install_tab.paths(game)
    return dll if st == "stock" else stock


def running_named(names):
    """Programs running under any of these exe names, wherever they are: [(pid, name)]. A snapshot of the process list
    (names only: no process is opened, so another user's or an elevated one counts too)."""
    if os.name != "nt":
        return []
    from ctypes import wintypes

    class Entry(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                    ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260)]

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k32.CreateToolhelp32Snapshot.argtypes = (wintypes.DWORD, wintypes.DWORD)
    k32.Process32FirstW.argtypes = k32.Process32NextW.argtypes = (wintypes.HANDLE, ctypes.POINTER(Entry))
    k32.CloseHandle.argtypes = (wintypes.HANDLE,)
    snap = k32.CreateToolhelp32Snapshot(0x2, 0)   # (TH32CS_SNAPPROCESS)
    if not snap or snap == wintypes.HANDLE(-1).value:
        raise OSError("cannot list the running programs (error %d)" % ctypes.get_last_error())
    want = {n.lower() for n in names}
    found = []
    try:
        e = Entry()
        e.dwSize = ctypes.sizeof(Entry)
        ok = k32.Process32FirstW(snap, ctypes.byref(e))
        while ok:
            if e.szExeFile.lower() in want:
                found.append((e.th32ProcessID, e.szExeFile))
            ok = k32.Process32NextW(snap, ctypes.byref(e))
    finally:
        k32.CloseHandle(snap)
    return found


def set_aside(folder):
    """folder moved to folder.old (an older .old removed first): each build starts from a fresh copy, and the last one
    stays until the next build passed. Returns the .old path, or None when there was no folder."""
    if not os.path.isdir(folder):
        return None
    old = folder.rstrip("\\/") + ".old"
    if os.path.isdir(old):
        say("removing %s (the copy before the last build)" % old)
        shutil.rmtree(old)
    os.replace(folder, old)
    return old


SPARE = 3 << 30   # (room for the build itself beside the copies: its objects, the DLL, the logs)


def folder_size(folder):
    """Bytes in the files under folder (unreadable ones count 0)."""
    total = 0
    for d, _, files in os.walk(folder):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(d, f))
            except OSError:
                pass
    return total


def parity_lines(out):
    """The parity build's lines that say why it differs: the object store's count (a cold store or another profile
    compiles the renderer again here, with this folder's paths in it) and the compile's total."""
    lines = []
    try:
        with open(os.path.join(out, "build_reference.log"), encoding="utf-8", errors="replace") as f:
            for line in f:
                if re.match(r"object store .*: \d+ objects from it", line) or re.match(r"compiled in \d+s", line) or \
                        line.startswith("the Vulkan back end: built with the profile"):
                    lines.append(line.rstrip())
    except OSError:
        pass
    return lines


def build(game, root, tag, entry, stock, jobs, vk_pgo="auto"):
    """Builds the tab's DLL for tag against the stock DLL at stock; True when <root>\\<tag>\\out holds it."""
    base = os.path.join(root, tag)
    tools, work, ngx, out = (os.path.join(base, n) for n in ("tools", "work", "ngx-sdk", "out"))
    launcher_tools = os.path.join(LAUNCHER, "toolchains", tag, "LongshotBuilder", "tools")
    launcher_work = os.path.join(LAUNCHER, "work")
    kept_ref = os.path.join(base, "reference-tools")   # (the launcher's vk_api.h kept: the check once it is gone)
    kept_api = os.path.join(kept_ref, "gpu", "vk", "vk_api.h")
    if not os.path.isdir(tools) and not os.path.isdir(launcher_tools):
        say("cannot build: no builder tools for %s (the launcher keeps them in toolchains\\%s)" % (tag, tag))
        return False
    # (the patch is tried on the menu before anything is copied: a Longshot whose menu it does not fit costs seconds)
    menu_src = os.path.join(launcher_tools, "gpu", "vk", "vk_menu.cpp")
    if not os.path.isfile(menu_src):
        menu_src = os.path.join(tools, "gpu", "vk", "vk_menu.cpp.ootmods-orig")
    if not os.path.isfile(menu_src):
        say("cannot build: no gpu\\vk\\vk_menu.cpp in the launcher's tools or an unpatched one in %s" % tools)
        return False
    if patch_menu.main(["--src", menu_src, "--dry-run"]) != 0:
        say("cannot build: the tab's patch does not fit %s's menu (the lines above say where)" % tag)
        return False
    launcher_api = os.path.join(launcher_tools, "gpu", "vk", "vk_api.h")
    if os.path.isfile(launcher_api):
        reference = launcher_tools
        os.makedirs(os.path.dirname(kept_api), exist_ok=True)
        with open(launcher_api, "rb") as f:
            write_new(kept_api, f.read())
    elif os.path.isfile(kept_api):
        reference = kept_ref
    else:
        say("cannot build: the launcher's toolchains\\%s is gone and no copy of its gpu\\vk\\vk_api.h was kept in %s"
            % (tag, kept_ref))
        return False
    with open(stock, "rb") as f:
        dlss = b"NVSDK_NGX" in f.read()
    if entry is not None:
        dlss = bool(entry.get("dlss", dlss))
    # (FSR: the entry's, else the folder's mark, which make_game.py's --update follows too (FSR_MARK))
    fsr_mark = os.path.isfile(os.path.join(game, ".longshot_fsr"))
    fsr = bool(entry["fsr"]) if entry is not None and "fsr" in entry else fsr_mark
    fsr_from = ("the launcher's builds.json" if entry is not None and "fsr" in entry else
                "the game folder's .longshot_fsr mark" if fsr_mark else "no builds.json entry, no .longshot_fsr mark")
    if dlss and not os.path.isdir(ngx):
        src = os.path.join(LAUNCHER, "ngx-sdk")
        if not os.path.isdir(src):
            say("cannot build: the game has DLSS, and there is no NGX SDK in the launcher's folder to copy")
            return False
        os.makedirs(base, exist_ok=True)
        say("copying the launcher's NGX SDK to %s" % ngx)
        copy_tree(src, ngx)   # (through ngx-sdk.partial: a copy that stopped is made again)
    os.makedirs(base, exist_ok=True)
    # (-B: build_tab imports install_tab and patch_menu, and their __pycache__ does not belong in the repo)
    cmd = [sys.executable, "-I", "-B", os.path.join(HERE, "build_tab.py"), "--tools", tools, "--work", work, "--out", out,
           "--stock-dll", stock, "--parity", "--reference-tools", reference, "--jobs", str(jobs), "--vk-pgo", vk_pgo]
    # (a fresh copy of the tools and of the launcher's work folder for every build: a second build in one work folder
    # is not the first byte for byte (the depfiles' keys), so parity fails; the launcher's folders are only read)
    old = []
    if os.path.isdir(launcher_tools):
        old.append(set_aside(tools))
        cmd += ["--copy-tools-from", launcher_tools]
    else:
        say("the launcher's toolchains\\%s is gone: reusing %s (build_tab puts its vk_menu.cpp back first)" % (tag, tools))
    old.append(set_aside(work))
    if os.path.isdir(launcher_work):
        cmd += ["--seed-work", launcher_work]
    else:
        say("no work folder of the launcher's to copy: the renderer is compiled here and parity will fail")
    # (the copies are several GB (the launcher's work folder alone 5 GB or more): refused here with the reason, not by a
    # copy that runs out of space half way)
    need = (folder_size(launcher_tools) if "--copy-tools-from" in cmd else 0) + \
        (folder_size(launcher_work) if "--seed-work" in cmd else 0) + SPARE
    free = shutil.disk_usage(base).free
    if free < need:
        say("cannot build: %s has %.1f GB free and the copies and the build need about %.1f GB: free some space first "
            "(the last build's copies, tools.old and work.old there, can go)" % (base, free / 1e9, need / 1e9))
        return False
    if dlss:
        cmd += ["--ngx-sdk", ngx]
    if fsr:
        cmd += ["--fsr"]
    say("building the tab's DLL for %s (DLSS %s, FSR %s) in %s" % (tag, "on" if dlss else "off", "on" if fsr else "off",
                                                                     base))
    t0 = time.time()
    rc = subprocess.run(cmd).returncode
    if rc != 0:
        say("the build or one of its checks failed (exit %d): see %s" % (rc, os.path.join(out, "build_stamp.json")))

        def this_run(name):   # (a file this build wrote, not one left by an earlier build)
            p = os.path.join(out, name)
            return os.path.isfile(p) and os.path.getmtime(p) >= t0 - 1

        stamp = install_tab.load_stamp(os.path.join(out, "build_stamp.json")) if this_run("build_stamp.json") else None
        parity = (stamp or {}).get("parity") or {}
        if this_run("build_reference.log") and parity.get("same") is not True:
            for line in parity_lines(out):
                say("parity build: %s" % line)
            # (the profile this build used, from its stamp; without one, what was asked)
            used = ((stamp or {}).get("vk_pgo") or {}).get("path") if stamp else vk_pgo != "off"
            say("the unpatched build is not the stock DLL. It was built with FSR %s (%s) and %s" % (
                "on" if fsr else "off", fsr_from, "the renderer's profile" if used else "no renderer profile"))
            if used:
                say("try again with --vk-pgo off (the launcher may have built without the renderer's profile)")
        return False
    for folder in old:   # (this build passed: the copies before it are not needed)
        if folder:
            shutil.rmtree(folder, ignore_errors=True)
    return True


def add(game, root, tag_arg, jobs, vk_pgo="auto"):
    tag, entry = game_tag(game)
    tag = tag_arg or tag
    if not tag:
        say("refused: cannot tell which Longshot version is in %s (pass --tag)" % game)
        return 1
    st, sha, msg = install_tab.state(game, stamp_of(root, tag))
    say("%s: %s (%s)" % (game, st, msg))
    if st == "tab":
        say("the tab is in already: nothing to do")
        return 0
    if st == "none":
        say("refused: %s" % msg)
        return 3
    run = install_tab.running_from(game)
    if run:
        say("refused: the game runs (%s): quit it first" % ", ".join("%s, pid %d" % (p, pid) for pid, p in run))
        return 4
    busy = running_named(BUSY)
    if busy:
        say("refused: %s runs: close it first" % ", ".join("%s (pid %d)" % (n, pid) for pid, n in busy))
        return 4
    stock = stock_dll(game, st)
    if not os.path.isfile(stock):
        say("refused: the DLL in is not the stock one and bin\\longshot_vk.dll.stock is gone: reinstall the game with "
            "the launcher")
        return 1
    stock_sha = install_tab.sha256(stock)
    stamp = stamp_of(root, tag)
    out_dll = os.path.join(root, tag, "out", "longshot_vk.dll")
    usable = (stamp and stamp.get("stock_sha256") == stock_sha and stamp.get("checks_ok") is not False
              and stamp.get("tab_source") == install_tab.tab_source()
              and os.path.isfile(out_dll) and install_tab.sha256(out_dll) == stamp.get("dll_sha256"))
    if usable:
        say("a build for this stock DLL and these sources of the tab is there already (%s)" % out_dll)
    else:
        if stamp:
            say("the build there is for another stock DLL, from older sources of the tab, or incomplete: building "
                "again")
        if not build(game, root, tag, entry, stock, jobs, vk_pgo):
            return 1
        stamp = stamp_of(root, tag)
    try:
        install_tab.install(game, out_dll, stamp, tag, log=say)
    except install_tab.Refused as e:
        say("refused: %s" % e)
        return 1
    st, sha, msg = install_tab.state(game, stamp)
    if st != "tab":
        say("the tab's DLL did not end up in (%s): %s" % (st, msg))
        return 1
    say("done: the tab is in (%s, sha256 %s)" % (tag, sha))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("action", choices=["status", "add", "undo"])
    ap.add_argument("--game", required=True, help="the game folder (with bin\\longshot.exe)")
    ap.add_argument("--root", default=None, help="where the builds go (default %%OOTMODS_TAB_ROOT%%, else "
                    "%%LOCALAPPDATA%%\\OoT-Remake-Mods\\longshot-tab)")
    ap.add_argument("--tag", help="the game's Longshot version (default: from builds.json or longshot_version.txt)")
    ap.add_argument("--json", action="store_true", help="status: one JSON line")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 4)
    ap.add_argument("--vk-pgo", default="auto", metavar="{auto,off,PATH}",
                    help="add: the renderer's play profile for the build (build_tab.py --vk-pgo; default auto)")
    a = ap.parse_args()
    game, root = os.path.abspath(a.game), os.path.abspath(a.root or default_root())
    if a.action == "status":
        try:
            st, tag, sha, msg = status(game, root, a.tag)
        except Exception as e:   # (never an exit code that means a state)
            msg = "the tab's state could not be read: %s: %s" % (type(e).__name__, e)
            print(json.dumps({"state": "unknown", "tag": a.tag, "dll_sha256": None, "message": msg}) if a.json
                  else "retab: unknown: %s" % msg)
            return 5
        if a.json:
            print(json.dumps({"state": st, "tag": tag, "dll_sha256": sha, "message": msg}))
        else:
            say("%s (%s): %s" % (st, tag, msg))
        return install_tab.STATES[st]
    if a.action == "add":
        try:
            return add(game, root, a.tag, a.jobs, a.vk_pgo)
        except Exception as e:   # (the last line says why, whatever went wrong)
            say("failed: %s" % e)
            return 1
    try:
        install_tab.undo(game, log=say)
    except install_tab.Refused as e:
        say("refused: %s" % e)
        return 1
    st = install_tab.state(game)[0]
    say("done: the %s DLL is in" % st)
    return 0 if st == "stock" else 1


if __name__ == "__main__":
    sys.exit(main())
