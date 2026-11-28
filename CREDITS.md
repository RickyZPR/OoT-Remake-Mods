# Credits

- **Manual Shield** by REXCRAFT88: https://github.com/REXCRAFT88/OOT-Mods-by-rexcraft88, GPL-3.0. The manual
  shield and its controls (the shield on ZL, Z-targeting on L, R3 to cancel) in `src/shield.c` and
  `src/pad.c` are ported from its tag `manual-shield-v0.1.1` (commit 2c571f8); here Z-targeting lasts only
  while L is held, so R3 has nothing to cancel. Its crouch behind the shield
  was ported too in version 1.0.0; 1.1.0 has Link stand firm and aim the shield instead, which is new here.
  `ootmods/nup.py` reads a `.nup` game dump the way that project's `nup_reader.py` does.
- **Dungeon Blood** by REXCRAFT88. It is **not** part of this repository and is not offered for download here:
  its author withdrew it. The window only turns it on and off in a copy of the game that already has it.
- **Quick swap** grew out of [OoT Quick Item for Lichii](https://github.com/RickyZPR/OoT-Lichii-Quick-Item) by
  RickyZPR, itself built on Manual Shield.
- The module, the other mods (sprint, auto-jump, Hero Mode, the N64 hookshot targets), the installer and the
  window: RickyZPR, developed with Claude Code (Anthropic).
- The XLink2 effect-file reader in `ootmods/look/lib` follows the format notes of
  [dt-12345/xlink2](https://github.com/dt-12345/xlink2) (GPL-3.0) and nintendo-formats.com.
- Optional Python packages the installer can use: zstandard (BSD-3-Clause), lz4 and zbic to read game files,
  and for Dark Link's look and Navi's colour numpy (BSD-3-Clause), Pillow (MIT-CMU), texture2ddecoder (MIT)
  and astc-encoder-py (MIT). Their licenses come with the packages; none of them is part of this repository.
  When a Hookshot or Longshot builder is on the PC, the installer uses the Python, the packages and the ZBIC
  reader that the builder brings.

This repository contains no Nintendo code or data, and no built game. The installer changes the user's own
copy of the game, and makes the hookshot targets, Dark Link's look and Navi's colour from the user's own game
files.
*The Legend of Zelda: Ocarina of Time* is © Nintendo. This project is not affiliated with Nintendo, with any
emulator, or with Hookshot, Longshot or ReLink.
