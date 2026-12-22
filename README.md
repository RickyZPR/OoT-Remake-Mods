# OoT Remake Mods

One mod with a settings window for the Switch 2 remake of *The Legend of Zelda: Ocarina of Time*
(title `0400486024DEC000`). It works in Switch emulators (Lichii / Fritchii, Eden and others that load mods
the same way) and in the game folders of the PC recompiles **Hookshot**, **Longshot** and **ReLink**.

Version 2 adds **Dark Link**: his look, red smoke around him and a red glow on the Master Sword, and if you like,
a damage boost while his hearts are low. It also adds **Navi in other colours** and a **button layout** of your own.
Version 2.1 makes all of Link's items dark with the look, turns young Link into young Dark Link, and lays the
window out anew.

> **No game files are included.** The installer changes your own copy of the game on your PC, and builds the
> hookshot targets, Dark Link's look and Navi's colour from your own game files.

![The OoT Mods window](docs/window.png)

## What it adds

| Switch | Starts as | What it does |
|---|---|---|
| **Manual shield** | on, **ZL** | The shield comes up only while you hold the shield button. Hold **L** to Z-target: it stops when you let go. |
| **Stand firm and aim the shield** | on | With the shield up and no target, Link stays where he is and the left stick tilts the shield left, right, up and down, as the N64's crouch did. Let go of the shield button to walk again. While you hold **L** to Z-target he walks with the shield up, as before. |
| **Pull back to raise the shield** | on | Which way the stick tilts the shield up and down. On, as on the N64: pull back to raise it, push forward to lower it. Off: push forward to raise it. |
| **Quick swap** | on, **L3** | Hold the button for a moment to remember the item in your hands. Tap it to swap to that item, tap again to swap back. |
| **Sprint** | on, **L3**, 140 % | Hold the button while running to run faster. Link does not roll. |
| **Auto-jump** | on | Link jumps by himself when he runs off a ledge, as on the N64. |
| **Hero Mode** | off | Link takes double damage, enemies take half and attack twice as often, and once Link has a sword and a shield, grass gives no hearts or rupees. |
| **Dark Link: red smoke** | on | Red smoke around Dark Link. Turn it off for Dark Link without it: his red eyes stay. Needs Dark Link's look. |
| **Dark Link: red Master Sword glow** | on | The Master Sword shines with the glow it has in the fight with Ganon, in red (in that fight too). Young Link's Kokiri Sword shines the same way. Needs Dark Link's look. |
| **Only at low hearts, with a damage boost** | off | The red smoke and the glow come only while Link's hearts are low, and while they are low his hits take more from enemies (125 to 200 %, 150 % at the start; what is left of a point counts toward the next hit on that enemy). The damage boost works without Dark Link's look too. |
| **Low hearts at** | the N64's beeping | When Link's hearts count as low: as the N64 beeps (1 heart with up to 5 hearts, 1½ with up to 10, 2 with up to 15, 2¾ with more), or at 1, 2 or 3 hearts. |
| **Button layout** | off | Each button does the job you pick for it, or nothing. The other mods follow the layout: a mod whose button is R3 listens to every button that does R3's job. |

Every switch can be changed in the window while the game runs, and the change shows at once. You can choose the
button for the shield (ZL, ZR, L, R, R3, L3), for quick swap (L3, R3, D-pad up, D-pad right, Minus) and for the
sprint (L3, R3, B, ZR), and the sprint's speed (110 to 200 %).

Made from your own game, in your copy of it:

| Choice | Starts as | What it does |
|---|---|---|
| **N64 hookshot targets** | off | The hookshot latches on to what it did on the N64: the wood of bridges, beams, scaffolds, awnings, large crates and Kakariko's roofs, and every torch stand. Trees are an optional extra. |
| **Dark Link's look** | off | Adult Link becomes Dark Link: his model, his voice and his red eyes. Young Link becomes young Dark Link: dark grey, with grey hair and red eyes. Link's gear and items turn dark grey too, all but a few that other characters share. The red smoke and the red sword glow above need it. |
| **Navi's colour** | the game's (red with Dark Link's look) | Red, blue, purple, yellow, green, or black with a white glow. It works with or without Dark Link's look. |

These are mods of game files. They take from a few seconds to a few minutes to make (Dark Link's look took
three to four minutes on the PC it was tested on; give a slower PC longer), and the game uses them the next time
it starts.

Good to know:

- Quick swap and the sprint may share a button (they do at the start, on L3): a tap swaps, a hold while standing
  still remembers the item, a hold while running sprints.
- After starting the game, open the item selector (R) once. Quick swap learns your items from it.
- The item you remembered is forgotten when the game closes.
- The shield's button changes places with ZL. With the shield on ZR, for example, ZL does what ZR did.
- The shield is up only while its button is held. In an emulator, the button must not be set to *toggle* in the
  emulator's own controller settings, or the shield stays up after you let go.
- The game has no kneeling pose for adult Link, so he aims the shield standing. Young Link still ducks under
  the Hylian Shield, as the game has him do. The tilt is the pose of the shield arm: what the game counts as
  blocked is its own business, as before.
- While you play the ocarina, and in menus and scenes, every button is the game's own. The short freeze when a
  hit lands, and the time Link is knocked back, are play: L Z-targets there as always. A scene, a menu that no
  button opened, or one opened during that freeze or knock-back, counts as play for its first 1.5 seconds.
- The hookshot targets are a mod of game files, made from your own game. They are separate from the switches:
  taking the mod out leaves them, and they have their own Off choice. Dark Link's look and Navi's colour are the
  same: they have their own **Remove**.
- The Dark Link switches (smoke, glow, low hearts) change at once while the game runs. Dark Link's look and Navi's
  colour are made again when you change them, and the game shows the change the next time it starts.
- Dark Link's look covers young Link too. The game has no dark model for him, so his own model is made dark grey,
  with grey hair and red eyes.
- Link's items turn dark wherever Link holds, uses or wears them, and on a shop shelf that shows the very same
  model. A few keep their colours because other characters or the scenery share them: the bomb itself and a full
  bottle of milk, in Link's hands too; the Deku Shield everywhere but on Link (in shops, in chests and
  elsewhere); the Keaton, Skull, Spooky and Bunny masks on the people who wear them and in the mask shop (Link's
  own are dark). The bottles stay see-through, only smoky; what is inside them keeps its colours. The pause menu's
  turning pictures of the bottle and the bomb keep their colours too. The small pictures in the pause menu's
  slots are the game's flat menu art and keep their colours; the turning picture of the chosen item shows it dark.
- Black Navi has a black body, glowing white wings and a faint white light. The game cannot draw a true outline
  around her.
- With the button layout on, the ocarina and the menus keep the controller as it is. A press that closes a menu
  does nothing in play until you let go. The window warns you when no button does the job of Plus (the pause menu)
  or of A.
- If a copy has a hand-installed Dark Link mod on in a folder named `DarkLink` or `Nightmare`, the window offers
  to turn it off before it makes the look, as both would change the same files. Nothing is deleted. In a Longshot
  game folder, a `Nightmare` made on top of the look stays on beside it, as long as the look has Dark Link's look
  on and Navi in a colour: the look goes before it in Longshot's list of mods, so that both work (Longshot has to
  be closed for that). Removing the look turns such a `Nightmare` off as well, unless `DarkLink` is on. A
  `Nightmare` made on top of a version 2.0 look does not fit the 2.1 look: making the look stops and says so,
  and the window offers to turn it off. Keep it off until it has been made again on top of the 2.1 look:
  turning it on again (in **Other mods**, or `install.py mods`) does not check which look it was made on.
  Another mod that changes Link's look, in a folder with any other name, you turn off yourself.

## What you need

- Windows 10 or 11.
- **Python 3.8 or newer** from [python.org](https://www.python.org/downloads/). The standard installer brings
  everything the window uses.
- The game, in an emulator or as a Hookshot, Longshot or ReLink game folder.
- For a Hookshot, Longshot or ReLink game folder: the builder that made it (**Hookshot Builder**; for Longshot
  the builder that the **Longshot Launcher** installed; for ReLink the tools of the **ReLink** launcher). It is
  found by itself, also in the `LongshotLauncher-data` folder of a portable Longshot Launcher. The mod is
  compiled into the game, so the game is built again (5 to 15 minutes).
- Only in some cases, your dump of the game (a `.nup` file; the command line also takes a folder with its `exefs`
  and `romfs`):
  - in an emulator, when your game is a version other than 1.1.1, so that the mod can be fitted to it;
  - for the hookshot targets, when no Hookshot, Longshot or ReLink game folder is on the PC to take the game's files
    from.

  Reading a dump needs two Python packages. If a Hookshot, Longshot or ReLink builder is on the PC, its own copies are
  used and there is nothing to install. Otherwise install them into Python 3.9 to 3.14, in a Command Prompt as the
  next point shows, for example: `py -3.14 -m pip install "zstandard>=0.23" "zbic>=1.0.1"`.
- For **Dark Link's look and Navi's colour**:
  - the game's own files: a Hookshot, Longshot or ReLink game folder on the PC (found by itself), or your dump
    of the game (the window asks for it when it finds no game folder);
  - five Python packages (zstandard, numpy, Pillow, texture2ddecoder and astc-encoder-py). A Longshot or
    Hookshot builder on the PC brings them all, and its Python is used: nothing to install. Otherwise, for
    example with only an emulator, install **Python 3.14** from python.org (3.12 and 3.13 work too; older Pythons
    and 3.15 do not, as the packages have no ready-made versions for them yet). With the Python install manager,
    that is `py install 3.14`. Then open a Command Prompt in the mod's folder (in File Explorer, click the folder's
    address bar, type `cmd` and press Enter) and run `py -3.14 -m pip install -r requirements.txt`. The window
    finds that Python by itself, even when it runs on another one. If it still says a package is missing, its
    message says what to type.

## Install

1. [Download the latest release](../../releases/latest) and unzip it anywhere. Keep the folder: the window
   lives in it.
2. Close the game.
3. Open **`OoT Mods.cmd`** (or `OoT Mods.pyw`).
4. The window's **Game copies** page lists every copy of the game it finds. Pick one and press **Install**.
5. Set the switches as you like. They are saved in every copy that has the mod.

If a copy is missing from the list, press **Add a copy...** and choose the Hookshot, Longshot or ReLink game
folder, or the emulator's data folder (the one that holds `load`). The game folders in the Longshot Launcher's
own list are found by themselves. Those of a portable Longshot Launcher (one with a `LongshotLauncher-data`
folder beside it) are not: add them with **Add a copy...**.

### Longshot, step by step

1. Install Longshot with the **Longshot Launcher** and build your game there once, as usual.
2. Close the game, then open **`OoT Mods.cmd`**. Your Longshot game is in the list by itself. (With a portable
   Longshot Launcher, press **Add a copy...** and choose the game folder.)
3. Pick it and press **Install**. The game is built again with the mod (5 to 15 minutes).
4. For Dark Link: on the **Dark Link** page, tick **Dark Link's look**, choose Navi's colour on the **Navi**
   page and press **Apply** (on either page: one Apply makes both). It is made from the Longshot folder's own
   files: nothing else is needed.
5. Set the switches on the other pages, then start the game as you always do.
6. If you like, press **Add the in-game tab**. The switches then also sit in Longshot's own menu (Insert or F1),
   in a tab of their own, **OoT Mods**, after Debug. This builds Longshot's renderer (`bin\longshot_vk.dll`)
   again with the tab, from the tools the Longshot Launcher keeps for your game's version (about a minute, a few
   on the first build). Dark Link's look, Navi's colour and the hookshot targets stay in the window.

### Longshot 4, step by step

Longshot 4 (the Launcher's version 2 and later) builds games another way: a game is a **profile** of the
Launcher, with its mods in the profile's own folder. The window does not know these yet: use the command line.

1. Build and start your game once in the **Longshot Launcher**, then close it.
2. In this folder, run `python install.py longshot4 add`. The mod goes into the Launcher's Default profile, as
   the mod **OoT Remake Mods**, with your switches. (Another profile: `--profile <its folder>`.) Run it again to
   update the mod: its switches stay as you set them on its page.
3. Start the game from the Launcher. Press **Insert**, open the **Mods** tab and then **OoT Remake Mods**, and
   accept its warning: the mod changes the game's code, so Longshot asks first. Longshot then builds the game
   again with it.
4. The switches are on that page, the mod's own page in the **Mods** tab (Longshot 4 lets no mod add a tab of its
   own), under the window's headings: **Combat & Shield**, **Movement & Items**, **Buttons** (folded at first)
   and **Dark Link**. A switch's options show while the switch is on. The **Status** row at the top says
   **Connected** when the page reaches the mod in the game; a change there reaches the game at once. On Longshot 4
   set the switches on this page: within a second it puts back any switch changed from elsewhere.
5. Longshot 4 has a **Sprint** of its own (off unless you turn it on), on the left stick's click like this mod's
   sprint: turn on one of the two, or give this mod's sprint another button.
6. **Hero mode** and **Rage** are not there with Longshot 4: Longshot changes the game's damage at the same place
   itself, and refuses a mod that changes it too. Their rows stay locked: greyed out, with why under their help.

### Lichii (or another emulator), step by step

1. Start the game in Lichii once, then close it. The window then finds Lichii's data folder by itself. (A
   portable Lichii keeps its data next to the program: use **Add a copy...** and choose the folder that holds
   `load`.)
2. Open **`OoT Mods.cmd`**, pick the Lichii copy and press **Install**. That takes a few seconds: an emulator
   needs no build.
3. For Dark Link's look and Navi's colour, first install the Python packages (see *What you need*). Then tick
   **Dark Link's look** on the **Dark Link** page, choose Navi's colour on the **Navi** page and press
   **Apply**. With no Hookshot, Longshot or ReLink game folder on the PC, the window asks for your dump of the
   game.
4. Set the switches on the other pages and start the game in Lichii.

If another mod in a copy replaces the game's code file `main` (for example *Manual Shield + Favorite*), it
cannot work beside this one. The window says so and offers to turn it off; nothing is deleted.

## Updates: what stays and what needs a click

| What changed | What happens |
|---|---|
| A new version of the **emulator** | Nothing to do. The mod sits in the emulator's mod folder, which an update leaves alone. |
| A new version of **Hookshot Builder**, or of **Longshot** or **ReLink** through its launcher, builds the game again | Nothing to do. The mod is in the code the game folder keeps, so every build has it. Should the copy say **Repair** after an update, one click puts the mod back. |
| A new version of **Longshot**, when the in-game tab was in | The update puts Longshot's own renderer back, so the tab is gone; the mod and your switches stay. The window says **In-game tab: missing**: press **Add the in-game tab again**. |
| A new version of **this mod** | Open the new window. Copies with an older version say **Update**. Your switches carry over. In a Longshot copy with the in-game tab, the window then says **In-game tab: missing**: press **Add the in-game tab again**. A Dark Link look made by an older version that lacks something newer says so on the **Dark Link** page: **Apply** makes it again, with the Navi colour it had. |
| A new version of **the game**, or a Hookshot, Longshot or ReLink game folder made again from the dump | Open the window. The copy says **Repair** or **Install**: one click fits the mod to the game again. An emulator asks for your dump of the new version. Dark Link's look and Navi's colour are made for version 1.1.1 of the game only: with another version, making them stops and says so. Remove them then (**Remove** on the **Dark Link** page) until a version of this mod knows the new game. |

The mod is not tied to one version of the game. It finds each place it needs by the shape of the code around
it. If a part cannot be found in a new version, that part is left out and named, and the others still work.

## The window

![The Combat & Shield page](docs/window.png)

The pages are in the bar on the left; Ctrl+1 to Ctrl+6 switch between them. The band at the top names the copy of
the game the pages work on, with a menu to pick another.

- **Combat & Shield**: the shield's switches and Hero Mode.
- **Movement & Items**: the sprint, auto-jump and quick swap, and the **hookshot targets**: Off, as on the N64,
  or as on the N64 with trees too. **Apply** builds the files (some seconds; about 180 MB).
- **Buttons**: the button layout.
- **Dark Link**: his **look** (**Apply** makes it from your game; **Remove** puts the folder in the Recycle Bin),
  the red smoke and the red sword glow, and the low hearts and the damage boost.
- **Navi**: her colour, picked from swatches. It is made together with Dark Link's look: one **Apply** for both.
- **Game copies**: how the mod stands in each copy (Installed, Not installed, Update, Repair) with one button
  that does what is needed, plus **Remove**, and **Add a copy...** for a copy the window did not find. For a
  Longshot copy it says whether the OoT Mods tab is in Longshot's own menu, with a button that puts it in when
  it is not; a change made in the tab shows in the window too, and the other way round. **Other mods** turns a
  copy's other mods on and off. This is how *Dungeon Blood* (by REXCRAFT88) is switched if you have it. It is
  not part of this project.

The switches change at any time: a running game gets them at once, and every copy with the mod saves them.
**Starting values**, under the pages, puts every switch back as the mod comes. At the bottom, **Running now**
says which running games have the mod; for an emulator it does not recognize, press **Search the running
emulator**. **Log** (Ctrl+L opens and closes it) shows what the window did.

![The Buttons page, with A and B swapped](docs/window-buttons.png)

![The Navi page](docs/window-navi.png)

## Command line

Everything the window does, without the window:

```
python install.py                 the copies of the game, and how the mod stands in each
python install.py install 2       put the mod into copy 2, or update or repair it there
python install.py install 2 --game "D:\dumps\OoT.nup"      ...fitting it to that dump
python install.py remove 2        take it out again
python install.py set sprint=R3 sprint_speed=150 hero=on   set switches, also in the running game
python install.py get             show the switches and what each can be
python install.py files 2         make the N64 hookshot targets (--trees: trees too; --off: turn them off)
python install.py look 2          make Dark Link's look in copy 2 (--navi black: Navi's colour; --off: remove it)
python install.py look 2 --dark off --navi blue            only Navi's colour, without Dark Link's look
python install.py look 2 --off --companions-off            in Longshot with Nightmare on: remove it, Nightmare off too
python install.py set aura=off low_hearts=on rage=200      the Dark Link switches
python install.py set remap=on remap_y=Plus remap_plus=Off Y opens the pause menu, Plus does nothing
python install.py mods 2 "Dungeon Blood" off               turn another mod of a copy off
python install.py mods 2 Nightmare on                      in Longshot: Nightmare on again, the look goes before it
python install.py live            say which running games have the mod
python install.py tab             the in-game tab in each Longshot copy (tab add 2: put it in; tab undo 2: take it out)
python install.py longshot4 add    Longshot 4: the mod into the Launcher's Default profile (status, remove; --profile DIR)
python install.py -h              every command
```

## Limits

- **Hookshot gets no tab for this in its own menu** (its Insert menu). That menu is part of the port's program,
  which every Hookshot Builder update replaces. Longshot's tab is put back with one click after each update (see
  *Updates*). The tab was made for Longshot's menu as it is up to v3.2.0, the newest version it was tried with:
  should a later Longshot change that menu too much, adding the tab stops and says why, and the window still
  does the same job. The window works for
  emulators and the ports alike, also while the game runs.
- **ReLink has no tab for this in its menu either**: the window and `install.py` set the switches, also while
  its game runs. ReLink's own **Item wheel** and **Cycle items** (its in-game Insert menu, Gameplay; both off
  by default) read L and R before the game does: with Cycle items on, a short press of L changes the item on
  ZR and a held L reaches the game a quarter of a second late; the Item wheel takes ZL and the sticks while it
  is open. Z-targeting with L then starts late or not at all, so leave them off to target with L. The window
  and `install.py status` say so when one is on.
- Versions 1.0 and 1.1 were tested with game version 1.1.1 on Windows 11. In a Hookshot game (Hookshot Builder
  2.1.0) every switch was played. In a Longshot game (v3.0.0-rc.2) the mod loads with all of its branches in
  place, reads the controller every frame and takes changes while the game runs, and the hookshot targets' files
  are loaded; the game was started to its title screen there, not played. In ReLink games (v0.7.9.1: a test copy
  and the player's own folder) the mod loads with all of its branches in place and reads the controller every
  frame; they were started to their title screens, not played. In an emulator the mod loads with all of its
  branches in place and takes changes while the game runs (version 1.0.0 in Fritchii 5.8.4, version 1.1.0 in an
  Eden fork); there it was not played through. Other versions of the game are fitted by pattern, and that has not
  been tried on a truly different version yet.
- Aiming the shield was tried with the Hylian Shield (adult Link) and the Deku Shield (young Link), without an
  enemy in front of them. The Mirror Shield was not tried.
- Other mods that patch the game's code (`.ips`, `.pchtxt`) are checked only roughly. If one changes the same
  instruction as this mod, one of the two wins.
- A Hookshot, Longshot or ReLink game built with NVIDIA DLSS is built with DLSS again, from the files its
  builder fetched for that. A ReLink game is also built with DLSS when the ReLink launcher's NVIDIA DLSS switch
  is on and the launcher has fetched its files. If they are gone from the PC, the installer builds nothing and
  says so: build the game again in the port's own program then, with DLSS ticked. Nothing is downloaded from
  here. A game built with AMD FSR is given the files its builder fetched for FSR; that was not tried. A game
  folder that belongs to a portable Hookshot Builder is not built from here: the installer says to build it in
  that builder. A portable Longshot Launcher's games are built from here, with the builder, the settings and the
  work folder in its `LongshotLauncher-data`; that was tried only on folders laid out like one, not with the
  launcher itself. The in-game tab cannot be added to them yet: change the switches in the window.
- The hookshot targets change the baked collision of about 60 map squares. Another file mod that ships the same
  squares cannot be combined with them. *Hookshot Crates* is turned off when they are built, because they
  include it.
- Hero Mode's faster enemy attacks were built as described, but the timing was not measured in play.
- Dark Link's look and Navi's colour change the files of Link's model, his gear, his voice, Navi and some effects.
  Another file mod that changes the same files cannot be combined with them.
- Version 2 was tested with game version 1.1.1 in a Longshot game (v3.2.0, a test copy): the smoke's switch, the
  red sword glow (also only at low hearts), where low hearts start (the N64's rule and 1 to 3 hearts), the button
  layouts and all six colours of Navi were seen working in the game. The extra damage at low hearts was checked by
  a test of its code on the PC (81 checks), not in a real hit. Dark Link's look was also made by the installer
  (`install.py look`, the code the window uses) from that game folder's own files and loaded in the game: his
  model, the smoke, the glow (with every low-hearts choice) and a red Navi showed as expected, and the save files
  were left unchanged. In Lichii (build 386, a test copy), the mod and Dark Link's look, put in by the installer,
  loaded with all of the mod's branches in place, and his model, the smoke, the glow and a red Navi showed in the
  game; the switches were not changed there. The in-game tab was built for that Longshot and tested there in 37
  runs of the game: switches changed in the tab reached the game and Longshot's settings file, changes from the
  window reached the tab, values that don't fit were left out, and the save files were left unchanged. Those runs
  had no window, and Longshot scrolls its lists only in a window, so their pictures show the tab's first rows; the
  rows further down were checked by what the game wrote.
- Version 2.1 was tested with game version 1.1.1 in a Longshot game (v3.1.1, a test copy). Dark Link's look was
  made by the installer (`install.py look`) from that game folder's own files and loaded in the game. Young Link
  showed as young Dark Link with red eyes; the dark Deku Shield and the Kokiri Sword showed in the pause menu and
  were equipped without trouble; the pause menu's turning pictures of the Fairy Slingshot, the Boomerang,
  Bombchus, Magic Beans, Deku Nuts and Deku Sticks were dark, and those of the bottle and the bomb kept their
  colours. Adult Dark Link was seen in a fight. Masks being worn, items in Link's hand and shop shelves were not
  looked at in the game: which files turn dark, and that a texture or model another character shares keeps its
  colours for them, was checked on the PC by tests of the made files. The Kokiri Sword's red glow was not seen in
  the game (that test copy has an older module). A `Nightmare` made on a version 2.0 look stopped the making of
  the 2.1 look, which said so and changed nothing, and one made on the 2.1 look stayed on beside it. Version 2.1
  was not tried in Lichii or another emulator. The new window was tested on the PC with stand-in copies of the
  game, not beside a running game.
- Game dumps were read with the readers Hookshot Builder brings. Reading one with the `zbic` package from
  `requirements.txt` instead follows that package's documented use, but was not run.

## How it works

The game's own code stays as it is except for about twenty single instructions, each replaced by a branch.
The mod's code is a module of its own (`subsdk9`) that the game loads beside its own. In an emulator both are
an ordinary mod folder (`load/0400486024DEC000/OoT Mods/exefs`: the module and one `.ips` patch). In a Hookshot,
Longshot or ReLink game folder they go into the code the folder keeps (`.hookshot_exefs`, `.longshot_exefs`,
`.relink_exefs`), and the recompiler turns the module into PC code together with the game.

The switches live in a small block of the module's data. The window writes that block in the installed file,
and in the memory of a running game.

Dark Link's look and Navi's colour are made by `ootmods/look` from your game's own files: adult Link gets the
game's Dark Link model, young Link's own model is made dark grey with grey hair and red eyes, the textures of
his gear and items are made dark (a texture that another character or the scenery shares gets a dark copy that
only Link's models use), his voice is the voice of the Dark Link you fight, and Navi's model and light are
coloured. The red smoke and the red sword glow are added to the game's own effects, and
the module turns them on and off through two properties of the game's effect system while the game runs. The
files go into a mod folder of their own, `OoT Mods - Look`, with a size table that has room for them.

### Building the module yourself

Players do not need this: the built module is in `module/`. The sources are in `src/`.

```
python tools/build_module.py
```

It needs `clang` and `ld.lld` (LLVM 17 or newer): from the folder named in `OOTMODS_LLVM`, from a Hookshot,
Longshot or ReLink builder on the PC, or from `PATH`. `tools/lift_check.py` asks the port's recompiler whether it can
translate every instruction of the module, which saves a failed build.

### Checking the mod for Longshot 4

```
python tools/longshot4_check.py
```

It runs Longshot's own `mod check` on the mod, and `mod test` with the tests of its page in `longshot4/test/`: the
page runs in Longshot's UI runtime over a fake game's memory, so it needs no build and no game. It takes the
Longshot.exe of the Launcher's Default profile (or of the profile folder given) and runs it on a throwaway copy of
that profile, so no profile is changed.

## Credits and license

- **Manual Shield** is the work of **REXCRAFT88**:
  https://github.com/REXCRAFT88/OOT-Mods-by-rexcraft88. This project ports it into the module. (Its crouch
  was part of version 1.0.0; since 1.1.0 Link stands firm and aims the shield instead.)
- **Dungeon Blood** is REXCRAFT88's too. It is not included here.
- Everything else: RickyZPR, developed with Claude Code (Anthropic).

See [CREDITS.md](CREDITS.md). Licensed under the [GNU General Public License v3.0](LICENSE).

*The Legend of Zelda: Ocarina of Time* is © Nintendo. This project is not affiliated with Nintendo, with any
emulator, or with Hookshot, Longshot or ReLink.
