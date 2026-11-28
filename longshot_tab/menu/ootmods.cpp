// OOTMODS-TAB: the OoT Remake Mods' switches as the Insert menu's "OoT Mods" tab, a module (#1633; OoT-Remake-Mods/
// longshot_tab/README.md). Rows from ootmods_engine.h's generated tables; the block's look, the start's choice and the
// ini contract are the engine's (unchanged from the rc.7 tab). The parts that ask the host are fenced (MENU_LAYOUT_ONLY).
#include "menu_module.h"

#include "menu/ootmods.h"

#ifndef MENU_LAYOUT_ONLY
#include "vk_internal.h"   // (host, logf; windows.h through vk_loader.h, NOMINMAX)
#include "vk_paths.h"      // (options_path: ini_path() is it, vk_menu.cpp:975)

#include <mutex>
#endif

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <utility>

namespace mkwvk {
#ifndef MENU_LAYOUT_ONLY
extern std::recursive_mutex menu_mu;   // (vk_menu.cpp, namespace mkwvk: the menu's, held by menu_tick and the bridge)
#endif

namespace {
#define OOTMODS_SAVE() menu_save_options()   // (menu_module.h: sim_turf flush + save(), vk_menu.cpp:4032-4035)
#include "menu/ootmods_engine.h"

const char* locked_why() {
    return ootm::fixed_now() ? "The game's OoT Mods settings cannot be written now (read-only)." : nullptr;
}
} // namespace

MENU_MODULE(ootmods) {
    menu::PageBuilder b = menu::tab("ootmods");   // (the core made the tab: TAB_OOTMODS, kTabIds "ootmods")
    for (int n = 0; n < ootm::kOpts; n++) {
        const ootm::RowDef& d = ootm::kRows[n];   // (generated, in the OoT Mods window's order)
        const int i = d.opt;
        menu::Setting s;
        s.key = ootm::kOpt[i].key;   // ("ootmods_<key>": the ini line and the bridge name, as on rc.7)
        s.label = d.label;
        s.help = d.help;
        s.kind = d.onoff ? menu::Kind::Toggle : menu::Kind::Choice;
        s.value = &ootm::v[i];
        s.lo = ootm::kOpt[i].lo, s.hi = ootm::kOpt[i].hi, s.step = d.step;   // (Sprint speed 110..200 by 5)
        // (a number stops at its ends, as Longshot's own percent rows and the window's number field: RIGHT at 200% must
        // not jump to 110%; the button choices go round, as the menu's other button rows)
        s.stops_at_ends = d.number;
        s.preset_exempt = true;   // (set_row leaves the Quality preset alone)
        s.shown = [i] { return ootm::row_shown(i); };
        s.locked = [] { return locked_why(); };
        // (a Toggle without text shows the menu's own On / Off, as every other module's switch)
        if (!d.onoff) s.text = [fn = d.text](int x) { return std::string(fn(x)); };
        s.on_change = MENU_HOOK([i](int) { ootm::row_set(i); });   // (into the block at once; set_row saves after)
        b.row(std::move(s));
    }
    b.row({.key = "ootmods_status",   // (no value: never written, never read, not on the bridge)
           .label = "OoT Remake Mods",
           .help = ootm::kStatusHelp,
           .kind = menu::Kind::Action,
           .preset_exempt = true,
           .text = [](int) { return std::string(ootm::status_text()); },
           .on_activate = MENU_HOOK([] {
               ootm::status_press();
               menu_redraw();
           }),
           .verb = "Look again"},
          // (first, not last as on rc.7: the selection is a place in the shown rows, so with the status row last the
          // switches appearing above it would move a repeated Enter onto Manual shield, and Enter flips a switch)
          menu::first());
}

#ifndef MENU_LAYOUT_ONLY
namespace {
/// The ini's ootmods_ lines, once, for the start's choice (rc.7 fed them from menu_init's loop; menu_init itself loads
/// the values into v[] through the rows' keys). Read as save() and menu_init read it: a line too long for the buffer is
/// skipped whole.
void read_ini_once() {
    const std::string path = options_path();
    FILE* f = path.empty() ? nullptr : fopen(path.c_str(), "r");
    if (!f) return;
    char line[4096];
    while (fgets(line, sizeof line, f)) {
        if (!strchr(line, '\n') && !feof(f)) {
            int c;
            while ((c = fgetc(f)) != '\n' && c != EOF) {}
            continue;
        }
        char* eq = strchr(line, '=');   // (any line: ini_line matches keys with the space around them, as the app does)
        if (!eq) continue;
        *eq = 0;
        ootm::ini_line(line, eq + 1);
    }
    fclose(f);
}

struct Shown {   // (what the tab draws from the engine: a change asks for a redraw)
    const char* status = nullptr;
    int v[ootm::kOpts] = {};
    int count = -1;
    bool known = false, read_only = false;
    unsigned char avail[16] = {};
    bool operator==(const Shown& o) const {
        return status == o.status && !memcmp(v, o.v, sizeof v) && count == o.count && known == o.known &&
               read_only == o.read_only && !memcmp(avail, o.avail, sizeof avail);
    }
};

// (the engine as the save under way sees it: set at save()'s start and read by its other hooks, all under
// options_save_mu, so the file's read and its write agree even if the block is found or lost meanwhile)
ootm::SaveView saving;
} // namespace

void ootmods_tick() {
    static bool ini_read = false, on_tab = false;
    static Shown last;
    if (!ini_read) ini_read = true, read_ini_once();
    const bool now_on = menu_on_tab("ootmods");   // (open, on the tab itself)
    if (now_on && !on_tab) ootm::sync();          // (on opening the tab: the switches as the game has them)
    on_tab = now_on;
    ootm::tick();
    Shown s;
    s.status = ootm::status_text();
    memcpy(s.v, ootm::v, sizeof s.v);
    s.count = ootm::st.count, s.known = ootm::known(), s.read_only = ootm::st.read_only;
    memcpy(s.avail, ootm::st.avail, sizeof s.avail);
    if (!(s == last)) last = s, menu_redraw();    // (the menu draws again only on a change)
}

void ootmods_before_save() {
    // (try, never wait: save() holds options_save_mu, and a thread waiting here for menu_mu while the present's thread
    // holds menu_mu and waits for options_save_mu would hang both. menu_mu is recursive, so a caller that holds it always
    // gets it. Only a save from a thread without it (menu_auto_for_gpu at the device's start), while another thread is in
    // the menu, does not: that save sees the block as not known and keeps every ootmods_ line as it is.)
    std::unique_lock<std::recursive_mutex> lk(menu_mu, std::try_to_lock);
    if (!lk.owns_lock()) {
        saving = {};
        return;
    }
    ootm::sync();   // (the switches as the game has them: a live push not yet ticked is saved, not overwritten)
    saving = ootm::save_view();
}
bool ootmods_line_ours(const char* key) { return ootm::ours(key); }
bool ootmods_line_kept(const char* key) { return ootm::view_keeps(saving, key); }
bool ootmods_writes(const int* value) {
    const int i = ootm::index_of(value);
    return i < 0 || ootm::view_writes(saving, i);
}
void ootmods_save_base(FILE* f) { ootm::view_save_base(saving, f); }
float ootmods_indent(const int* value) { return ootm::indent(ootm::index_of(value)); }
#endif
} // namespace mkwvk
