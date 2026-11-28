# OoT Mods tab for Longshot's Insert menu

An "OoT Mods" tab in Longshot's Insert/F1 menu (Dear ImGui, built into `bin\longshot_vk.dll`).
Its rows are the OoT Remake Mods switches. The tab reads and writes them in the module's settings block (`OOTMODS1`,
192 bytes) in the game's memory, and keeps them as `ootmods_*` lines in `longshot_options.ini`. Only the renderer DLL
changes. The exe, `image.bin` and the mod's own files stay as they are. The version text in the menu and in bug
reports ends with `+ OoT Mods`, and the status row's help says this renderer carries the tab.

Two menu layouts are known, and `patch_menu.py` picks one by the source it finds:

- **v3** (Longshot v3.1 and later, tested on v3.1.1 and v3.2.0): the menu is built by modules (`MENU_MODULE`, Longshot #1633).
  The tab is a module of its own, `gpu/vk/menu/ootmods.cpp`, the last tab (after Debug). Its status row comes first.
- **rc** (v3.0.0-rc.2 to rc.7): one `Row rows[]` table in `gpu/vk/vk_menu.cpp`. `ootmods_tab.h` is the glue there.

Both use the same engine, `ootmods_engine.h`: it finds the block, decides who wins at start, and keeps the ini and the
block in step.

## Quick use: retab.py

```
python -I retab.py status --game <game folder> [--root <folder>] [--json]
python -I retab.py add    --game <game folder> [--root <folder>]
python -I retab.py undo   --game <game folder>
```

- `status` only reads. Exit code: 0 = the tab is in, 1 = the stock DLL is in, 2 = an older build of the tab is in
  (from older sources of the tab, or for another Longshot version than the game's), 3 = not a game folder.
  `--json` prints one line: `{"state", "tag", "dll_sha256", "message"}`. If `status` itself fails on an error it
  did not expect, it prints state `unknown` and exits 5, never a code that means a state.
- `add` puts the tab in. It builds first when no build exists for the game's stock DLL and the tab's current
  sources (`build_stamp.json` records one hash of `ootmods_engine.h`, `ootmods_tab.h`, `menu/ootmods.cpp`,
  `menu/ootmods.h`, `patch_menu.py` and `gen_rows.py` as `tab_source`). Progress goes to stdout.
  Exit code 0 means the tab is in at the end, also when it was in already. Any other exit code means it failed, and
  the last line says why. It refuses while a program from the game folder runs, and while `LongshotLauncher.exe` or
  `longshot.exe` runs from any folder (the launcher writes the folders a build copies; a running game holds the DLL).
- `undo` puts the stock DLL back (`bin\longshot_vk.dll.stock`).
- Builds go to `--root`. The default is `%OOTMODS_TAB_ROOT%`, else `%LOCALAPPDATA%\OoT-Remake-Mods\longshot-tab`.
  Each version has its own folder `<root>\<tag>\` (`tools`, `work`, `ngx-sdk`, `out`, and `reference-tools`: a
  copy of the launcher's `gpu\vk\vk_api.h`, so a rebuild still has its check once the launcher removed that
  toolchain). Every copy goes through a `.partial` folder first, so a copy that stopped half way is made again.
- The tag (for example `v3.1.1`) comes from the launcher's `builds.json` entry for the folder, else from the
  game's `longshot_version.txt`. `--tag` sets it by hand.
- Every Longshot update writes its own stock DLL over the tab's. `status` then says 1 (stock). Run `add` again.
  It keeps the new stock DLL as `.stock`, and builds again when the update changed the stock DLL.

## Files

| File | What it does |
|---|---|
| `ootmods_engine.h` | The engine, shared by both layouts: finds the block, decides who wins at start, keeps the ini and the block in step, row visibility, the status row's text. No `#include` of its own; each glue includes it after defining `OOTMODS_SAVE()`. |
| `menu/ootmods.cpp`, `menu/ootmods.h` | v3: the tab as a menu module (`MENU_MODULE(ootmods)`, `menu::PageBuilder`), and what `vk_menu.cpp` asks of it (banner, tick, the save hooks). Copied into `gpu/vk/menu/`; build.py compiles every `menu/*.cpp`. |
| `ootmods_tab.h` | rc: the glue for the `rows[]` table, included by the patched `vk_menu.cpp`. |
| `gen_rows.py` | Writes the generated part of `ootmods_engine.h` (`OOTMODS_ROWS` for rc, `kRows` for v3) from `ootmods/options.py` and `game/table.py` (parsed, not imported). `--check` tests that the header is current. |
| `patch_menu.py` | Patches a `vk_menu.cpp`: rc 24 changes, v3 15 changes; each anchor must match once. Writes through a temp file. Refuses a source that is partly patched, an rc source that already has a Mods tab, and (v3) a `menu/` folder with another `MENU_MODULE(ootmods)`. `--dry-run` tests whether a new Longshot version still fits. |
| `build_tab.py` | Builds the tab's DLL from a private copy of the launcher's builder tools. Writes `build_stamp.json` and checks the new DLL against the stock one. |
| `install_tab.py` | `check` / `install` / `undo` for one game folder. `retab.py` uses it. |
| `retab.py` | The easy way in (see above). |
| `tests\make_test_copy.py` | Makes a test copy of a game folder. romfs files are hard-linked, everything else is copied. |
| `tests\run_tab.py` | One quiet, headless run of a test copy: menu script, screenshots, `--set` for menu settings, `--write` for outside changes to the block, reads the block through the control bridge, quits. It refuses the player's own folder. |

## The settings in longshot_options.ini

```
ootmods_<key>=<decimal>    shield, shield_button, crouch, swap, swap_button, sprint, sprint_speed, autojump, hero, aim_pull,
                           aura, sword_glow, low_hearts, rage, low_point, remap, and the 16 buttons of the layout:
                           remap_a, remap_b, remap_x, remap_y, remap_l3, remap_r3, remap_l, remap_r, remap_zl,
                           remap_zr, remap_plus, remap_minus, remap_left, remap_up, remap_right, remap_down
ootmods_base=<8 hex>       zlib CRC-32 of the block's opt[0:count] as image.bin holds it
```

Where the ini is: from v3.1.1, a game the launcher starts reads `%APPDATA%\Longshot\longshot_options.ini` (the
launcher's `--user` folder, with `mods.json` and the saves). rc.x read `<game>\longshot_options.ini`.
`HOS_OPTIONS_FILE` names another one (the tests use it).

Spaces around a key are allowed when reading (`ootmods_sprint_speed =150`). The next save writes the key without
them and drops the padded line, so there is never a second line for a key. An `ootmods_` line that is not one of the
switches (from a newer mod, say) is kept as it is.

At start, once the block is found:

1. No `ootmods_<key>` line: the tab takes the block's values.
2. `ootmods_base` is there and differs from the block's CRC now: `image.bin` was baked again since, so the tab takes
   the block's values.
   A base that is not exactly 8 hex digits counts as one that differs.
3. Otherwise it writes the ini's values into the block. It writes only the keys the ini has, only switches the image
   has (index below the block's count), and only values in range. The others stay as the block has them.

The CRC as the block was found at start (before anyone wrote, also before a live push while the start waits for a
writable block) is this session's base. Every save while the block is known writes every key the block has and
`ootmods_base=<session base>`, one line per key. A key the block does not have (index at or above its count: an older
`image.bin`) keeps its line as it is. A switch whose byte in the block is outside the range this tab knows (a newer
mod's value) has its line left out, so the next start leaves that byte alone. While the block is not known, the
`ootmods_` lines are kept exactly as they are. While the game runs, the block is the truth: the tab looks at it every second, and a change made by someone
else (the OoT Mods window) is taken and saved.

## How the tab behaves

- **Finding the block.** The tab scans the image's range (`0x80000000` plus the size of `image.bin`) for the block,
  through readable pages only. After a failed pass it waits 3, 6, 12, 24, 48 s, then 60 s between passes.
- **Where it is.** v3: the last tab, after Debug (Q from Graphics goes round to it). The status row is the tab's
  first row. rc: the last tab too, with the status row last.
- **Status row.** "OoT Remake Mods": Looking / Found (waiting to write) / Connected / Found / Found (read-only) /
  Not found / Looking again.
  Enter or A on it looks again at once (the key hint says "Look again").
- **Changing a row.** The byte is written at once, and the change is saved in the ini like any menu setting. A row
  shows only when the image has its switch and its parent switch is on: Damage boost and Low hearts at only while
  "Only at low hearts" is on, the 16 button rows only while Button layout is on. Child rows are indented. v3: Sprint
  speed stops at 110% and 200%, and Damage boost at 125% and 200% in steps of 25, as the OoT Mods window's sliders
  do (a number set between the steps, as `install.py set sprint_speed=142` can, shows as itself and moves on from
  there by the step); the other rows with a choice (the button rows, Low hearts at, the layout's buttons) go round. A press at an end
  saves the same value again, as the menu does for its own rows that stop. (rc: every row goes round.)
- **Read-only block.** The tab checks every second whether the block can be written. While the ini's values wait to
  go in (status "Found (waiting to write)"), only the status row shows, and the values go in once the block can be
  written. Once the block's own values were taken at start, its rows show without arrows (rc: `row_fixed`, v3: the
  row is `locked`) and the control bridge's `option_set` refuses them (status "Found (read-only)").
- The control bridge's `option_get` and `option_set` work for these keys (tab `ootmods`).

## Build

`retab.py add` runs the build. By hand:

```
python -I build_tab.py --tools <root>\<tag>\tools --work <root>\<tag>\work --out <root>\<tag>\out ^
  --stock-dll <game>\bin\longshot_vk.dll --ngx-sdk <root>\<tag>\ngx-sdk --parity ^
  --reference-tools %LOCALAPPDATA%\LongshotLauncher\toolchains\<tag>\LongshotBuilder\tools ^
  [--copy-tools-from <the same tools folder>] [--seed-work %LOCALAPPDATA%\LongshotLauncher\work]
```

It runs the builder's own DLL-only build in `--tools`, with the launcher's settings for a release build:

```
RX_VK_ONLY=1 RX_RELEASE=1 A64_HOT_CHUNK=1 OOT_WORK=<work> LONGSHOT_MINGW=<tools>\llvm-mingw RX_CPM=<tools>\cpm
LONGSHOT_NGX_SDK=<ngx-sdk> (when the game has DLSS)   <tools>\python\python.exe -I nx2\build.py --standalone --jobs N
```

- `--parity` first builds the unpatched source. It must give the stock DLL byte for byte, except the link time
  stamps. That proves the build matches the launcher's.
- The checks against the stock DLL: same imports and exports, same `vk_api.h`, and the stock DLL's version text
  comes from this exact source. The tab's strings must be in the new DLL only.
- `build_stamp.json` records the tag, `MKWVK_API_VERSION`, the stock and new sha256, the command and the checks.
- The launcher's folders are only read. The DLL must come from the same toolchain tag as the exe, because the exe
  checks `MKWVK_API_VERSION`. If that does not match, the game falls back to WebGPU.
- With the launcher's object cache, a build takes well under a minute. A cold one takes a few minutes.

## Test

```
python -I tests\run_tab.py --game <test copy> --out <folder> --store <store copy>|0 --script "20:INS,23:TABL"
    [--block auto|0x84fa3000] [--set NAME=VALUE] [--write ADDR:HEX[:SECONDS]] [--settle SECONDS] [--ini <path>]
    [--env NAME=VALUE]
```

- `--store` is needed: the shader store the run uses (`LONGSHOT_SHADER_STORE`), a store of the test's own or `0`.
  A new store fills on the first run (v3.1.1: about 4 minutes before the first frame). `LONGSHOT_NFC_DIR` is
  `<game>\user\nfc`, and there is no `--user`, so the saves are `<game>\user`.
- `--block auto` (the default) reads the block's address from the game's log.
- `--write` writes bytes into guest memory through the control bridge, as the OoT Mods window's live push does
  (the bridge is then read-write), and keeps a copy of the ini after each write. `ADDR` may be `block+N`.
  `--settle` waits and reads the ini's time again (a save loop would keep changing it).
- `--env OOTMODS_TAB_TEST_READONLY=1` makes the tab treat the block as read-only (tests only). With
  `--env OOTMODS_TAB_TEST_READONLY_SECONDS=N` as well, only for N seconds from the block found, then it can be written
  (the test of a start that waited).
- `--ini` names the options file (passed as `HOS_OPTIONS_FILE`).

Run it only on a test copy. It refuses the player's own folders: every Hookshot, Longshot and ReLink game folder OoT
Mods knows (its list of copies and each launcher's own list) plus any named in `OOTMODS_PLAYER_GAME`,
`%APPDATA%\Longshot` (v3.1.1's ini, `mods.json` and saves) and `%LOCALAPPDATA%\Longshot` (the shader store), by real
path and by file identity. It also refuses an ini or a store inside one of them, and an ini with more than one hard
link.
