// OOTMODS-TAB: what vk_menu.cpp asks of the OoT Mods tab (gpu/vk/menu/ootmods.cpp; OoT-Remake-Mods/longshot_tab)
#pragma once
#include <cstdio>

namespace mkwvk {
constexpr const char* kOotModsBanner = " + OoT Mods";   // (after the version: the banner and a bug report)
void ootmods_tick();                          // (menu_tick, menu_mu held: ini read once, the look, redraws)
void ootmods_before_save();                   // (save(), options_save_mu held: the block's switches into the rows)
bool ootmods_line_ours(const char* key);      // (save()'s read: ootmods_<switch> or ootmods_base)
bool ootmods_line_kept(const char* key);      // (... and kept as it is: block unknown, or a switch it lacks)
bool ootmods_writes(const int* value);        // (write_lines: false for a switch save() must not write now)
void ootmods_save_base(FILE* f);              // (ootmods_base=<8 hex>, while the block is known)
float ootmods_indent(const int* value);       // (a child switch's name drawn this much further in, times scale)
} // namespace mkwvk
