# Changelog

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
