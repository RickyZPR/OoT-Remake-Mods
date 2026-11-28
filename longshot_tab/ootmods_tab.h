// OOTMODS-TAB: the OoT Remake Mods' switches as a tab of Longshot's Insert / F1 menu, the rc.x glue (longshot_tab/README.md).
//
// For Longshot rc.7 and the rc.x line, whose menu is one big rows[] table. gpu/vk/vk_menu.cpp includes this file inside
// its anonymous namespace, after MenuTab, Row and tx_onoff and just before rows[] (patch_menu.py puts the #include there
// and the other hooks in, and ootmods_engine.h beside it). The engine (the look for the block, the start's choice, the
// ini contract) is ootmods_engine.h, shared with v3.1.1's menu module (menu/ootmods.cpp); here only what speaks Row.

void save();              // (vk_menu.cpp's own, further down: menu_mu is held where tick() calls it, as for set_row)
#define OOTMODS_SAVE() save()
#include "ootmods_engine.h"

namespace ootm {

inline int index_of(const Row& r) { return index_of(r.value); }
inline bool is_status(const Row& r) { return r.tab == TAB_OOTMODS && !r.value; }
/// row_shown for the tab's rows
inline bool row_shown(const Row& r) { return row_shown(index_of(r)); }
/// How far a row's name is drawn in (times the menu's scale): a switch shown under another one
inline float indent(const Row& r) { return indent(r.tab == TAB_OOTMODS ? index_of(r) : -1); }
/// ini_key for the tab's rows (nullptr: not one of them)
inline const char* ini_key(const Row& r) {
    if (r.tab != TAB_OOTMODS) return nullptr;
    const int i = index_of(r);
    return i >= 0 ? kOpt[i].key : "ootmods_status";
}
/// save() writes the tab's rows only while the block is known, and only the switches the block has; the ini's other
/// ootmods_ lines are kept as they are (keeps())
inline bool saves(const Row& r) {
    if (r.tab != TAB_OOTMODS) return true;
    const int i = index_of(r);
    return i < 0 ? known() : saves(i);   // (i < 0, the status row: it has no value, so it is never written anyway)
}
/// set_row changed row r (after its value is set): an OoT Mods switch goes into the block at once
inline void row_set(const Row& r) { row_set(index_of(r)); }
/// row_fixed for the tab's rows: a switch is shown without its arrows while the block cannot be written
inline bool fixed(const int* value) { return index_of(value) >= 0 && fixed_now(); }

}   // namespace ootm

/// (vk_menu.cpp's row_fixed asks this: declared above it by patch_menu.py)
bool ootmods_fixed(const int* value) { return ootm::fixed(value); }
