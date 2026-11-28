"""One quiet, headless test run of a Longshot TEST game folder, for the OoT Mods tab (adapted from local-tests\\run_ls.ps1).

    python -I run_tab.py --game <test game folder> --out <evidence folder> --store <store copy>|0
                         [--script "40:INS,43:TABL"] [--wait-after 10] [--timeout 900] [--block auto|0x84fa3000]
                         [--set NAME=VALUE ...] [--write ADDR:HEX[:SECONDS] ...] [--settle 0] [--ini <ini path>]
                         [--env NAME=VALUE ...]

Starts <game>\\bin\\longshot.exe directly (never the launcher), working directory = the game folder, with
HOS_HEADLESS=1, RX_VK_SHOT_MENU=1 (the Insert menu is ticked and drawn into the shots), RX_VK_SHOTS=<out>\\shots,
RX_VK_MENU_SCRIPT=--script, the control bridge on a named pipe of its own (HOS_CONTROL, HOS_CONTROL_MEM=ro: reads only),
and the quiet variables: HOS_DISCORD=0, HOS_AUDIO_MUTE=1, HOS_WINDOW_NOACTIVATE=1, HOS_INPUT_BACKGROUND=0,
LONGSHOT_NO_UPDATE_CHECK=1. The menu script's seconds count from the first menu tick, about the first present, which
the run takes as the first shot's time. --wait-after seconds after the script's last key the run reads the settings
block (mem_read, guest address --block; auto, the default: the last address the game's log names, waited for up to
60 s; first --set: option_set, as a change in the menu) and asks the game to quit
through the bridge; it waits for the exit and stops
the game (only the process it started) if it does not go within 60 s. Refused when another game process runs.
--write (repeatable, in order, after --set): writes the bytes into guest memory through the bridge (mem_write, as the
OoT Mods app's live push does; the bridge is then HOS_CONTROL_MEM=rw), waits SECONDS (default 4), then keeps a copy of
the ini (ini_after_write_N.ini) with its time and reads the block. --settle: seconds to wait after the last step, then
the ini's time again (a save loop would keep changing it). --write's ADDR may be block+N. --ini: the options file the
game reads (default <game>\\longshot_options.ini), always passed as HOS_OPTIONS_FILE (rc.7 and later), so the game never
takes another ini (mods.json is read beside it: host/mods.c). --store: the shader store folder (LONGSHOT_SHADER_STORE),
needed: a test copy of the player's, or 0; LONGSHOT_NFC_DIR is <game>\\user\\nfc; no --user, so the saves are <game>\\user.
--env: extra variables for the game (OOTMODS_TAB_TEST_READONLY=1). Refused for the player's own folders (the game folder,
%APPDATA%\\Longshot: v3.1.1's ini, mods.json and saves, %LOCALAPPDATA%\\Longshot: the shader store; compared by real path
and by file identity), for an ini or a store inside one, and when the ini has more than one hard link.
Writes <out>\\run.json (block bytes, times), out.txt, err.txt (the game's log: stderr is redirected) and a
copy of the game's longshot_options.ini after the exit."""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time

GAMES = ("longshot", "eden", "lichii", "eglantine", "fritchii", "orchid", "hookshot", "nx2navi", "relink", "triforce",
         "yuzu", "ryujinx")


def player_games():
    """The player's own game folders: every Hookshot, Longshot and ReLink folder OoT Mods knows (its list of copies
    and each launcher's own list; a test copy is in neither), and any named in OOTMODS_PLAYER_GAME (separated by
    os.pathsep)."""
    out = [p for p in os.environ.get("OOTMODS_PLAYER_GAME", "").split(os.pathsep) if p.strip()]
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    from ootmods import targets
    out += [c.path for c in targets.discover(targets.Config()) if isinstance(c, targets.Hookshot)]
    return [os.path.normcase(p) for p in out]


USER_GAMES = player_games()
# (v3.1.1: the launcher starts the game with --user %APPDATA%\Longshot, so the player's ini, mods.json and saves are there
# (host/options_path.c, mods.c), and every game folder shares the shader store in %LOCALAPPDATA%\Longshot\shaders
# (gpu/vk/spirv_pack.h). A test run takes none of them: its ini is --ini, its saves <game>\user (no --user), its store --store.)
PLAYER_FOLDERS = USER_GAMES + [os.path.join(os.environ[v], "Longshot") for v in ("APPDATA", "LOCALAPPDATA")
                               if os.environ.get(v)]


def other_games():
    out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True).stdout
    names = []
    for line in out.splitlines():
        name = line.split(",")[0].strip('"')
        if any(g in name.lower() for g in GAMES):
            names.append(name)
    return names


class Pipe:
    def __init__(self, name, timeout):
        deadline = time.monotonic() + timeout
        while True:
            try:
                self.f = open(name, "r+b", buffering=0)
                break
            except OSError:
                if time.monotonic() > deadline:
                    raise
                time.sleep(0.5)
        self.n, self.rest = 0, b""

    def ask(self, cmd, **kw):
        self.n += 1
        req = dict(kw, cmd=cmd, id=str(self.n))
        self.f.write((json.dumps(req) + "\n").encode())
        while True:
            while b"\n" not in self.rest:
                chunk = self.f.read(65536)
                if not chunk:
                    raise OSError("the bridge closed")
                self.rest += chunk
            line, self.rest = self.rest.split(b"\n", 1)
            rep = json.loads(line)
            if rep.get("id") == str(self.n):
                return rep


def same_folder(a, b):
    """a and b are one folder, by real path or by file identity (a junction, 8.3 name or mapped path too)."""
    if os.path.normcase(os.path.realpath(a)).rstrip("\\") == os.path.normcase(os.path.realpath(b)).rstrip("\\"):
        return True
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def is_user_game(game):
    """The player's own game folder."""
    return any(same_folder(game, g) for g in USER_GAMES)


def in_player_folder(path):
    """path is, or is inside, one of PLAYER_FOLDERS: the game folder, %APPDATA%\\Longshot (ini, mods.json, saves) or
    %LOCALAPPDATA%\\Longshot (the shader store)."""
    folder = os.path.abspath(path)
    while True:
        if any(same_folder(folder, p) for p in PLAYER_FOLDERS):
            return True
        up = os.path.dirname(folder)
        if up == folder:
            return False
        folder = up


# (the engine's lines when it finds the block, ootmods_engine.h found(): "settings block at guest 0x84fa3000 (...",
# and after a look again "settings block found again at guest 0x...")
BLOCK_LINE = re.compile(r"ootmods: settings block (?:found again )?at guest 0x([0-9a-fA-F]+)")


def block_from_log(path):
    """The last settings block address the game's log names, or None."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            found = BLOCK_LINE.findall(f.read())
    except OSError:
        return None
    return int(found[-1], 16) if found else None


def wait_block(path, p, secs):
    """block_from_log, waiting up to secs for the line while the game runs."""
    deadline = time.monotonic() + secs
    while True:
        got = block_from_log(path)
        if got is not None or time.monotonic() > deadline or p.poll() is not None:
            return got
        time.sleep(1)


def write_addr(text, block):
    """--write's ADDR: a number, or block+N."""
    if text.lower().startswith("block"):
        rest = text[5:].strip()
        return block + (int(rest.lstrip("+"), 0) if rest else 0)
    return int(text, 0)


def block_info(b):
    count = int.from_bytes(b[10:12], "little")   # (16 switches in 1.x, 32 in 2.0; opt[] has room for 96)
    return {"magic": b[:8].decode("latin-1"), "layout": int.from_bytes(b[8:10], "little"),
            "count": count, "size": int.from_bytes(b[12:16], "little"),
            "opt": list(b[16:16 + min(count, 96)]), "avail": list(b[112:128]),
            "beat": int.from_bytes(b[128:132], "little"), "stat": int.from_bytes(b[132:136], "little")}


def ini_state(ini):
    if not os.path.isfile(ini):
        return {"mtime_ns": None, "ours": []}
    with open(ini, encoding="utf-8", errors="replace") as f:
        ours = [l.rstrip("\r\n") for l in f if l.startswith("ootmods_")]
    return {"mtime_ns": os.stat(ini).st_mtime_ns, "ours": ours}


def last_key_time(script):
    t = 0.0
    for step in (script or "").split(","):
        if ":" in step:
            t = max(t, float(step.split(":")[0]))
    return t


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--game", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--script", default="")
    ap.add_argument("--wait-after", type=float, default=10)
    ap.add_argument("--timeout", type=float, default=900)
    ap.add_argument("--block", default="auto", help="the settings block's guest address, or auto: the last one the "
                    "game's log names (err.txt, 'ootmods: settings block ... at guest 0x...'), waited for up to 60 s")
    ap.add_argument("--shot-every", default="30")
    ap.add_argument("--set", action="append", default=[], metavar="NAME=VALUE",
                    help="a menu setting changed through the bridge (option_set) before the block is read")
    ap.add_argument("--write", action="append", default=[], metavar="ADDR:HEX[:SECONDS]",
                    help="guest memory written through the bridge (mem_write), then SECONDS waited (default 4); ADDR "
                    "may be block+N (the settings block's address plus N)")
    ap.add_argument("--settle", type=float, default=0, help="seconds waited after the last step before the last reads")
    ap.add_argument("--ini", help="the options file the game reads, always passed as HOS_OPTIONS_FILE (default "
                    "<game>\\longshot_options.ini): the game then never takes the player's own ini")
    ap.add_argument("--env", action="append", default=[], metavar="NAME=VALUE", help="an extra variable for the game")
    ap.add_argument("--store", default=os.environ.get("LONGSHOT_SHADER_STORE"),
                    help="the shader store folder the run uses (LONGSHOT_SHADER_STORE, gpu/vk/spirv_pack.h): a test copy "
                    "of the player's %%LOCALAPPDATA%%\\Longshot\\shaders, or 0 for none; needed, and never the player's own")
    a = ap.parse_args()
    game, out = os.path.abspath(a.game), os.path.abspath(a.out)
    if in_player_folder(game):
        sys.exit("run_tab: refused: that is the player's own game folder, not a test copy")
    ini = os.path.abspath(a.ini) if a.ini else os.path.join(game, "longshot_options.ini")
    if in_player_folder(ini):
        sys.exit("run_tab: refused: %s is in one of the player's own folders" % ini)
    if not a.store:
        sys.exit("run_tab: --store is needed (a test copy of the shader store, or 0): else the game takes the player's")
    store = "0" if a.store == "0" else os.path.abspath(a.store)
    if store != "0" and (in_player_folder(store) or not os.path.isdir(store)):
        sys.exit("run_tab: refused: %s is one of the player's own folders, or no folder" % store)
    for kv in a.env:
        if kv.split("=", 1)[0].upper() in ("HOS_OPTIONS_FILE", "LONGSHOT_SHADER_STORE", "LONGSHOT_NFC_DIR", "HOS_MODS"):
            sys.exit("run_tab: %s is the run's own (--ini, --store)" % kv.split("=", 1)[0])
        if kv.split("=", 1)[0].upper() == "HOS_AUDIO_MUTE":
            sys.exit("run_tab: HOS_AUDIO_MUTE is refused: Windows keeps that exe's volume at 0 afterwards; the run "
                     "already sets HOS_AUDIO=0 (no sound device)")
    try:   # (a bad address stops here, not after the game started)
        if a.block != "auto":
            int(a.block, 0)
        for step in a.write:
            write_addr(step.split(":")[0], 0)
            bytes.fromhex(step.split(":")[1])
    except (ValueError, IndexError) as ex:
        sys.exit("run_tab: bad --block or --write: %s" % ex)
    if os.path.isfile(ini) and os.stat(ini).st_nlink != 1:
        sys.exit("run_tab: refused: %s has %d hard links (the game writes it)" % (ini, os.stat(ini).st_nlink))
    exe = os.path.join(game, "bin", "longshot.exe")
    if not os.path.isfile(exe):
        sys.exit("run_tab: no %s" % exe)
    busy = other_games()
    if busy:
        sys.exit("run_tab: refused, a game process runs: %s" % ", ".join(busy))
    shots = os.path.join(out, "shots")
    os.makedirs(shots, exist_ok=True)
    pipe = r"\\.\pipe\ootmods-tab-test-%d" % os.getpid()
    env = dict(os.environ, HOS_HEADLESS="1", RX_VK_SHOT_MENU="1", RX_VK_SHOTS=shots, RX_VK_SHOT_EVERY=a.shot_every,
               HOS_CONTROL=pipe, HOS_CONTROL_MEM="rw" if a.write else "ro", HOS_DISCORD="0", HOS_AUDIO="0",
               HOS_WINDOW_NOACTIVATE="1", HOS_INPUT_BACKGROUND="0", LONGSHOT_NO_UPDATE_CHECK="1", HOS_CRASH_WATCH="0")
    # (HOS_AUDIO=0: no sound device, so the test is quiet. Never HOS_AUDIO_MUTE=1: the game then sets its own volume
    # to 0 and Windows keeps that for the exe, so the same exe stays silent afterwards)
    # (HOS_CRASH_WATCH=0, as HOS_HEADLESS: no crash window and no report, host/hos_crash_dialog.c; the performance
    # summaries stay off without the launcher's longshot_perf.ini send=1, gpu/vk/perf_report.cpp)
    if a.script:
        env["RX_VK_MENU_SCRIPT"] = a.script
    else:
        env.pop("RX_VK_MENU_SCRIPT", None)
    for k in ("HOS_INPUT_LIVE", "HOS_INPUT_SCRIPT", "LONGSHOT_FSR", "RX_PGO", "HOS_OPTIONS_FILE", "HOS_AUDIO_MUTE",
              "OOTMODS_TAB_TEST_READONLY", "OOTMODS_TAB_TEST_READONLY_SECONDS"):
        env.pop(k, None)
    env["HOS_OPTIONS_FILE"] = ini   # (host/options_path.c: this file, never one found by --user or beside another game)
    env["LONGSHOT_SHADER_STORE"] = store   # (gpu/vk/spirv_pack.h: never the player's %LOCALAPPDATA%\Longshot\shaders)
    env["LONGSHOT_NFC_DIR"] = os.path.join(game, "user", "nfc")   # (host/nn_nfp.c: else %LOCALAPPDATA%\Longshot\nfc)
    env.pop("HOS_MODS", None)   # (host/mods.c: the game folder's mods)
    for kv in a.env:
        name, value = kv.split("=", 1)
        env[name] = value
    run_env = {k: env[k] for k in ["HOS_CONTROL_MEM", "HOS_OPTIONS_FILE", "LONGSHOT_SHADER_STORE", "LONGSHOT_NFC_DIR"] +
               [kv.split("=", 1)[0] for kv in a.env] if k in env}
    run = {"game": game, "script": a.script, "started": time.strftime("%Y-%m-%d %H:%M:%S"), "env": run_env,
           "ini": ini}
    t0 = time.monotonic()
    with open(os.path.join(out, "out.txt"), "wb") as o, open(os.path.join(out, "err.txt"), "wb") as e:
        p = subprocess.Popen([exe], cwd=game, env=env, stdout=o, stderr=e)
    run["pid"] = p.pid
    print("run_tab: started pid %d" % p.pid, flush=True)
    first = None
    try:
        while first is None:   # (the first shot: the presents run, so does the menu tick)
            if p.poll() is not None:
                raise RuntimeError("the game exited early (%s)" % p.returncode)
            if time.monotonic() - t0 > a.timeout:
                raise RuntimeError("no shot within %d s" % a.timeout)
            if any(f.lower().endswith(".png") for f in os.listdir(shots)):
                first = time.monotonic()
            time.sleep(1)
        run["first_shot_s"] = round(first - t0, 1)
        print("run_tab: first shot after %.0f s" % (first - t0), flush=True)
        end = first + last_key_time(a.script) + a.wait_after
        while time.monotonic() < end:
            if p.poll() is not None:
                raise RuntimeError("the game exited early (%s)" % p.returncode)
            time.sleep(1)
        br = Pipe(pipe, 30)
        run["status"] = br.ask("status")
        if a.block == "auto":   # (v3.1.1 may place the block elsewhere than rc.7's 0x84fa3000: the game says where)
            got = wait_block(os.path.join(out, "err.txt"), p, 60)
            if got is None:
                raise RuntimeError("no 'ootmods: settings block ... at guest 0x...' line in err.txt within 60 s "
                                   "(pass --block)")
            block = got
        else:
            block = int(a.block, 0)
        run["block_addr"] = "0x%x" % block
        run["block_from"] = "log" if a.block == "auto" else "--block"
        print("run_tab: settings block at guest 0x%x (%s)" % (block, run["block_from"]), flush=True)
        for kv in a.set:   # (as a player's change in the menu: set_row, and the menu's save)
            name, value = kv.split("=", 1)
            run.setdefault("option_set", []).append(br.ask("option_set", name=name, value=int(value)))
        if a.set:
            time.sleep(2)
        run["ini_before_writes"] = ini_state(ini)
        for n, step in enumerate(a.write, 1):   # (as the OoT Mods app's live push: bytes into the running game)
            parts = step.split(":")
            addr, hexbytes = write_addr(parts[0], block), parts[1]
            wait = float(parts[2]) if len(parts) > 2 else 4.0
            rep = br.ask("mem_write", addr=addr, hex=hexbytes)
            time.sleep(wait)
            got = br.ask("mem_read", addr=block, size=192)
            snap = os.path.join(out, "ini_after_write_%d.ini" % n)
            if os.path.isfile(ini):
                shutil.copy2(ini, snap)
            run.setdefault("writes", []).append({
                "step": step, "reply": {k: rep.get(k) for k in ("ok", "error", "message")},
                "block": block_info(bytes.fromhex(got["data"])) if got.get("data") else got.get("message"),
                "ini": ini_state(ini)})
            print("run_tab: write %d %s: %s" % (n, step, json.dumps(run["writes"][-1]["block"])), flush=True)
        if a.settle:
            time.sleep(a.settle)
            run["ini_after_settle"] = ini_state(ini)
        rep = br.ask("mem_read", addr=block, size=192)
        run["mem_read"] = {k: rep.get(k) for k in ("ok", "addr", "size", "error", "message")}
        data = rep.get("data")
        if data:
            run["block"] = block_info(bytes.fromhex(data))
        try:
            run["option_get"] = br.ask("option_get", name="ootmods_sprint_speed")
        except Exception as ex:   # (the stock DLL has no such option)
            run["option_get"] = str(ex)
        print("run_tab: block %s" % json.dumps(run.get("block") or run["mem_read"]), flush=True)
        br.ask("quit")
        try:
            p.wait(60)
            run["exit"] = p.returncode
        except subprocess.TimeoutExpired:
            run["exit"] = "killed after 60 s"
            p.kill()
            p.wait()
    except Exception as ex:
        run["error"] = str(ex)
        if p.poll() is None:
            p.kill()
            p.wait()
            run["exit"] = "killed (error)"
    run["seconds"] = round(time.monotonic() - t0, 1)
    if os.path.isfile(ini):   # (the game's log goes to err.txt when stderr is redirected)
        shutil.copy2(ini, os.path.join(out, "longshot_options.ini"))
    with open(os.path.join(out, "run.json"), "w") as f:
        json.dump(run, f, indent=1)
    print("run_tab: %s" % json.dumps({k: run.get(k) for k in ("exit", "seconds", "error")}))
    return 1 if "error" in run else 0


if __name__ == "__main__":
    sys.exit(main())
