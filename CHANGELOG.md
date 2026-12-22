# Changelog

## Unreleased

New:

- **Longshot 4** (the Launcher's version 2 and later, the Rust rewrite): `python install.py longshot4 add` puts
  the mod into a Launcher profile as the mod **OoT Remake Mods**: the module and its patch for the game's code
  (built in by Longshot once you accept the mod's warning in the Mods tab), and a page in the Insert menu's
  **Mods** tab with every switch and a **Status** row, in place of the old OoT Mods tab. The page has the window's
  headings (Combat & Shield, Movement & Items, Buttons, Dark Link), each one folds, and its rows work as
  Longshot's own: a switch this game can't take is greyed out, with why under its help; a slider shows its value;
  a switch's options show only while it is on. A switch changed there reaches the game at once, and the page keeps
  the game's switches as it shows them. (A page of Longshot 4 can reach only
  the game's main memory, not the mod's module: so the module keeps a copy of its switches at the end of the
  game's main memory, and takes a switch the page changed there at the next read of the controller.)
  **Hero mode** and **Rage** are left out there: Longshot hooks the game's damage at the same place and refuses
  a patch that changes it (and with it every other hook of the mod).
  Run again, `longshot4 add` updates the mod and keeps the switches as they are on its page. The first time, it
  sets every switch to yours, also those Longshot kept from a mod removed before. **Sprint speed** goes in on a
  step of 5, the only values Longshot's slider takes (142 goes in as 140).

## 2.1.1

Fixed:

- **Games built by a portable Longshot Launcher** (one with a file named `portable` beside it) could not be
  installed into: the installer said that no Longshot Builder was found on the PC, and the game was not built
  again with the mod. Such a launcher keeps its builders in the `LongshotLauncher-data` folder beside it, where
  the installer did not look. It looks there now, and builds the game with that launcher's own settings and work
  folder. The window does not find such a launcher's games by itself: add them with **Add a copy...**. The
  in-game tab cannot be added to such a game yet: change the switches in the window.
- In the same case, Dark Link's look did not find that builder's Python either, which has every package the
  look needs, and asked for Python 3.12 to 3.14 with the packages (on Python 3.15: that they have no ready-made
  versions for it yet). It finds that Python now, once the game is in the list.
- When no builder is found, the message says where it looked.

## 2.1.0

New:

- **Dark Link's look darkens Link's other gear and items**, as it did his swords, shields and boots: the Kokiri
  Sword and its sheath, the Deku Shield, the slingshot, the boomerang, the bow, the arrows and the quiver, the
  hookshot and the longshot, the hammer, the masks, the Fairy Ocarina, the bottles (smoky glass, still
  see-through), bombchus, the Lens of Truth, Deku sticks and nuts, the magic bean, the fishing rod and its lures,
  the bracelet, the scales, the trade items, Ruto's letter and the Stone of Agony. A shop shelf that shows the
  very same model shows it dark as well. A few keep their colours because other characters or the scenery share
  them: the bomb itself and a full bottle of milk, in Link's hands too; the Deku Shield everywhere but on Link
  (in shops, in chests and elsewhere); the Keaton, Skull, Spooky and Bunny masks on the people who wear them and
  in the mask shop (Link's own are dark).
- **Young Link becomes young Dark Link**: dark grey, with grey hair and red eyes. His **Kokiri Sword glows red**
  by the same rules as the Master Sword (the glow switch, also only at low hearts).
- **The window is laid out anew**, in the colours of the game: a side bar with six pages (Combat & Shield,
  Movement & Items, Buttons, Dark Link, Navi, Game copies), the copy the pages work on in the band at the top,
  and Ctrl+1 to Ctrl+6 to switch pages (Ctrl+L opens and closes the log). Navi's colour has a page of its own with
  swatches; it is made together with Dark Link's look, with one **Apply** for both.

Changed:

- A look made by version 2.0 says so on the Dark Link and Navi pages and in `install.py status`. **Apply** makes
  it again with the Navi colour it had, adding the items and young Dark Link (on the command line:
  `install.py look <copy> --dark on --navi <colour>`). The game module is the same as in 2.0.2, so copies that
  have 2.0.2 stay **Installed** and Longshot's in-game tab needs nothing there. A copy still on 2.0.0 or 2.0.1
  says **Update**, as it did with 2.0.2.
- In a Longshot folder, a `Nightmare` made on top of a 2.0 look no longer fits the look: the look now also
  changes the Deku Shield's and the Kokiri Sword's rows in a file that `Nightmare` carries too. Making the look
  stops and says so, and the window offers to turn `Nightmare` off. Keep it off until it has been made again on
  top of the 2.1 look: turning it on again later (in **Other mods**, or `install.py mods`) does not check which
  look it was made on. A `Nightmare` made on top of the 2.1 look stays on beside it.

## 2.0.2

Fixed:

- With **Manual shield** on, an L pressed in the short freeze when a hit lands, or while Link is knocked back,
  reached the game as its own L when it was still held once play went on, and the game opened its item quick
  menu. Such a stop is play now: L Z-targets, the shield's button raises the shield, and the button layout and
  quick swap work at once, as at any other time. The game's frames stand still in such a stop, so once one has
  gone by while quick swap's button (or the sprint's) is down, the clock decides: let go within 0.1 seconds of
  pressing it, it swaps; let go later, nothing; held on, it is a hold as at any other time (it remembers the
  item, or sprints). A freeze too short for the mod to tell from play (in an emulator, a hit's freeze is) leaves
  the button as in 2.0.1.
- A stop counts as a menu at once only when a button that opens one (Plus, Minus, or the game's L or R) has just
  reached the game in play; any other stop only after 1.5 seconds or 3000 controller reads. Such a button pressed
  in a hit's freeze or while Link is knocked back does not turn that stop into a menu: the game opens its menu
  within the same stop, and that menu counts as play for its first 1.5 seconds. (A freeze too short for the mod
  to tell from play is taken for play: such a button pressed in it, or just after it, makes the knock-back that
  follows a menu, as every stop was in 2.0.1.) Menus work as before: L and R turn the pages of the pause menu
  and the map, and R held keeps the item selector open.
- The game module is new: each copy of the game says **Update** in the window. In a Longshot copy with the
  in-game tab, press **Add the in-game tab again** after it.

## 2.0.1

Changed:

- In a Longshot game folder, a hand-installed `Nightmare` mod made on top of Dark Link's look now stays on
  beside the look, when the look has Dark Link's look on and Navi in a colour. The look goes before it in
  Longshot's list of mods (`mods.json`), which needs Longshot closed. A look made another way would leave
  `Nightmare` without files it needs: the window then offers to turn it off (`install.py look --companions-off`).
- Turning `Nightmare` on in the list of other mods puts the look before it in Longshot's list of mods. When
  the look does not fit it, the window asks first, and `install.py mods` stops and says why (`--anyway` turns
  it on all the same).
- Removing the look in a Longshot folder turns such a `Nightmare` off as well, unless `DarkLink` is on. The
  window asks first (`install.py look --off --companions-off`); without the switch the removal stops and says why.
- `DarkLink`, and `Nightmare` outside Longshot, are turned off as before.
- A mod turned off in Longshot's own Mods menu counts as off: the window's questions and the check for
  `Nightmare` follow it, and turning `Nightmare` on says so when the look itself is turned off there.
- When the look finds out only while it is being made that `Nightmare` does not fit it, the window asks
  whether to turn `Nightmare` off and go on.
- The list of mods OoT Mods changes for Longshot is the one Longshot reads: the launcher's own
  (`%APPDATA%\Longshot\mods.json`) as soon as there is one, also before Longshot has saved its settings there.
- `python -m ootmods.look build --host longshot` changes Longshot's list of mods only in a Longshot game
  folder: the list the window finds there (so `HOS_OPTIONS_FILE` too), and not while Longshot runs. A Hookshot
  or ReLink game folder keeps no list, and in any other folder Longshot's list is only read. `--mods-json`
  names another list.

## 2.0.0

Version 1.1.0 was never released on its own; its changes are part of this version.

New:

- **Dark Link's look** for adult Link: the game's Dark Link model, his gear in dark colours, his voice and his
  red eyes. It is made from your own game files, in a mod folder of its own (`OoT Mods - Look`), with the
  window's new **Dark Link look** box or `install.py look`, and it has its own **Remove**. It is made for
  version 1.1.1 of the game: in an emulator that last ran another version, making it stops and says so.
- **Dark Link switches**: red smoke around him, and the Master Sword's glow from the fight with Ganon in red.
  Both can come only while Link's hearts are low, and then his hits take more from enemies (125 to 200 %).
  When hearts count as low: as the N64 beeps, or at 1, 2 or 3 hearts.
- **Navi's colour**: red, blue, purple, yellow, green, or black with a white glow, with or without Dark Link's
  look.
- **Button layout**: each button does the job you pick for it, or nothing. The other mods follow the layout.
  The ocarina and the menus keep the controller as it is.
- The window's switches are on three pages: **Mods**, **Dark Link** and **Buttons**.
- **Longshot** and **ReLink** game folders, beside Hookshot game folders and emulators. The game folders in the
  Longshot Launcher's list, and ReLink's, are found by themselves.
- A Hookshot, Longshot or ReLink game built with NVIDIA DLSS is built with DLSS again.
- **In-game tab for Longshot**: the switches in a tab of their own, **OoT Mods**, in Longshot's own menu
  (Insert or F1). The window's **Add the in-game tab** (or `install.py tab add`) builds Longshot's renderer
  again with the tab; after a Longshot update, one click puts it back. Changes in the tab show in the window,
  and the other way round.

Changed since 1.0.0:

- **Stand firm and aim the shield** takes the place of *Crouch behind the shield*: with the shield up and no
  target, Link stays where he is and the left stick tilts the shield, as the N64's crouch did. The switch keeps
  its place in the settings, so a crouch that was off stays off.
- **Pull back to raise the shield** (on at the start) picks which way the stick tilts the shield up and down.
- Z-targeting lasts only while **L** is held. (In 1.0.0, L turned it on and off and R3 turned it off.)
- The window and `install.py status` say when ReLink's own *Item wheel* or *Cycle items* is on, as they take L
  before the game does.
