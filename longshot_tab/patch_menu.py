"""Adds the OoT Mods tab to a copy of Longshot's gpu/vk/vk_menu.cpp.

    python -I patch_menu.py --src <vk_menu.cpp> --out <patched vk_menu.cpp> [--dry-run] [--allow-mods-tab]
                            [--sources <folder>]

Two layouts of vk_menu.cpp are known (variant()):
  rc  v3.0.0-rc.x, one Row rows[] table: 24 changes; ootmods_tab.h and ootmods_engine.h go beside --out.
  v3  v3.1 and later, rows built by modules (#1633, MENU_MODULE): 15 changes; the tab is a module of its own, and
      menu/ootmods.cpp, menu/ootmods.h and menu/ootmods_engine.h go beside --out (build.py compiles every menu/*.cpp).
Any other layout is refused.

Writes a NEW file (--out, never the --src file) and the added files beside it, each through a temp file and
os.replace (never into a file with more than one hard link). Each change is found by a tolerant pattern that must match
exactly once in the source; if any one misses (or matches twice) nothing is written, and the line of the source
closest to what was looked for is printed, so a new Longshot version is quick to fit. Every line it adds carries the
word OOTMODS-TAB: a source that has all of them already is copied unchanged and the added files are written again
(running it twice is the same as once); one that has only some of them is refused, and so is one that has something
named ootmods without that word, or (v3) a menu/ folder beside --src or --out with another MENU_MODULE(ootmods).

rc only: it refuses a source that already has a Mods tab of Longshot's own (TAB_MODS, or a "Mods" tab title): the two
would both show. --allow-mods-tab adds this tab anyway. (v3.1's Mods tab is Longshot's own mod list, a different
thing: our tab is "OoT Mods", after it.)

--dry-run checks the layout, every anchor, the refusals and that the added files are here; it writes nothing.
--sources: where the added files are read from (default: this folder).

Written for Longshot v3.0.0-rc.2 (checked against rc.7); the v3 changes for v3.1.1's vk_menu.cpp."""
import argparse
import difflib
import glob
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MARK = "OOTMODS-TAB"
WS = r"[ \t]*"


class Edit:
    """One change: `pattern` must match once; `apply(text, match)` gives the new text; `done` (a plain string) is
    in the text once the change is made; `probe` is what the anchor looks like, for the nearest-line hint."""

    def __init__(self, name, pattern, apply, done, probe, flags=re.M):
        self.name, self.rx, self.apply, self.done, self.probe = name, re.compile(pattern, flags), apply, done, probe


def insert_before(text, m, line):
    return text[:m.start()] + line + text[m.start():]


def insert_after(text, m, line):
    return text[:m.end()] + line + text[m.end():]


def replace(text, m, new):
    return text[:m.start()] + new + text[m.end():]


def rows_before_bug_report(text, m):
    """OOTMODS_ROWS before the Bug report row, above the comment lines that belong to it (Restart and Quit stay the
    table's last rows: kQuitRow and kRestartRow count back from its end, kBugReportRow before them)."""
    at = m.start()
    while at > 0:
        prev = text.rfind("\n", 0, at - 1) + 1
        if text[prev:at].lstrip().startswith("//"):
            at = prev
        else:
            break
    return text[:at] + "    OOTMODS_ROWS   // %s: the OoT Mods tab's rows (ootmods_tab.h)\n" % MARK + text[at:]


# save()'s read of the file: an ootmods_ line of ours is written again below (the known block's switches, ootmods_base),
# else kept as it is (ootm::keeps: the block not known, or a switch the block does not have)
KEEP_OURS = ("{i}if (ootm::ours(key.c_str())) {{   // {mark}: ootmods_<key> and ootmods_base (ootmods_tab.h)\n"
             "{i}    if (ootm::keeps(key.c_str())) others += line, others += others.back() == '\\n' ? \"\" : \"\\n\";\n"
             "{i}    continue;\n"
             "{i}}}\n")


EDITS_RC = [
    Edit("enum: TAB_OOTMODS, the strip's last tab",
         r"^(?P<i>" + WS + r")TAB_COUNT" + WS + r"=" + WS + r"(?P<n>\d+)" + WS + r",",
         lambda t, m: replace(t, m, "%sTAB_OOTMODS = %s,   // %s: the OoT Remake Mods' switches, the strip's last tab\n"
                                    "%sTAB_COUNT = %s + 1," % (m["i"], m["n"], MARK, m["i"], m["n"])),
         "TAB_OOTMODS = ", "    TAB_COUNT = 5,"),
    Edit("#include of ootmods_tab.h before rows[]",
         r"^(?:static" + WS + r")?Row" + WS + r"rows" + WS + r"\[" + WS + r"\]" + WS + r"=" + WS + r"\{",
         lambda t, m: insert_before(t, m, '#include "ootmods_tab.h"   // %s\n' % MARK),
         '#include "ootmods_tab.h"', "Row rows[] = {"),
    Edit("the rows, before the Bug report row",
         r"^" + WS + r"\{" + WS + r"TAB_GAMEPLAY" + WS + r"," + WS + r'"Bug report"',
         rows_before_bug_report,
         "OOTMODS_ROWS   // ", '    {TAB_GAMEPLAY, "Bug report", nullptr, 0, 0, 0, nullptr,'),
    Edit("row_shown: the tab's own rule",
         r"^bool" + WS + r"row_shown" + WS + r"\(" + WS + r"int" + WS + r"i" + WS + r"\)" + WS + r"\{[^\n]*\n",
         lambda t, m: insert_after(t, m, "    if (rows[i].tab == TAB_OOTMODS) return ootm::row_shown(rows[i]);   // %s\n"
                                   % MARK),
         "ootm::row_shown(rows[i])", "bool row_shown(int i) {"),
    Edit("ini_key: ootmods_<key>",
         r"^const" + WS + r"char" + WS + r"\*" + WS + r"ini_key" + WS + r"\(" + WS + r"const" + WS + r"Row" + WS + r"&"
         + WS + r"r" + WS + r"\)" + WS + r"\{[^\n]*\n",
         lambda t, m: insert_after(t, m, "    if (const char* k = ootm::ini_key(r)) return k;   // %s: ootmods_<key>\n"
                                   % MARK),
         "ootm::ini_key(r)", "const char* ini_key(const Row& r) {"),
    Edit("save(): the switches as the game has them, first",
         r"^(?P<i>" + WS + r")std::lock_guard" + WS + r"\w+" + WS + r"\(" + WS + r"save_mu" + WS + r"\)" + WS + r";[^\n]*\n",
         lambda t, m: insert_after(t, m, "%sootm::sync();   // %s: before saving, the switches as the game has them\n"
                                   % (m["i"], MARK)),
         "ootm::sync();   // %s: before saving" % MARK, "    std::lock_guard lk(save_mu);"),
    Edit("save(): the tab's lines only once known",
         r"(?P<a>\}" + WS + r"else" + WS + r"if" + WS + r"\(" + WS + r"r\.value" + WS + r"&&)(?P<b>" + WS
         + r"r\.value" + WS + r"!=" + WS + r"&opts\.game_lang)",
         lambda t, m: replace(t, m, m["a"] + " ootm::saves(r) /* %s */ &&" % MARK + m["b"]),
         "ootm::saves(r)", "            } else if (r.value && r.value != &opts.game_lang) {"),
    Edit("set_row: a switch into the game at once",
         r"^(?P<i>" + WS + r")prompts_at_once" + WS + r"\(" + WS + r"r" + WS + r"\)" + WS + r";",
         lambda t, m: insert_before(t, m, "%sootm::row_set(r);   // %s: an OoT Mods switch into the game at once\n"
                                    % (m["i"], MARK)),
         "ootm::row_set(r)", "    prompts_at_once(r);   // (longshot)"),
    Edit("scrolled_to: a slot for the new tab",
         r"(?P<a>\bint" + WS + r"scrolled_to" + WS + r"\[[^\]\n]+\]" + WS + r"=" + WS + r"\{)",
         lambda t, m: replace(t, m, m["a"] + "-1 /* %s */, " % MARK),
         "-1 /* %s */, " % MARK, "int scrolled_to[TAB_MOTION + 2] = {-1, -1, -1, -1, -1, -1};"),
    Edit("tab_titles: \"OoT Mods\"",
         r"const" + WS + r"char" + WS + r"\*" + WS + r"const" + WS + r"tab_titles" + WS + r"\[" + WS + r"TAB_COUNT" + WS
         + r"\]" + WS + r"=" + WS + r"\{(?P<t>[^}]*)\}" + WS + r";",
         lambda t, m: replace(t, m, 'const char* const tab_titles[] = {%s, "OoT Mods"};   // %s\n'
                                    'static_assert(sizeof tab_titles / sizeof tab_titles[0] == TAB_COUNT, '
                                    '"%s: a title for each tab");' % (m["t"].strip(), MARK, MARK)),
         "static_assert(sizeof tab_titles", 'const char* const tab_titles[TAB_COUNT] = {"Graphics", "Audio", '
                                            '"Gameplay", "Controls", "Debug"};'),
    Edit("the status row's value cell",
         r"^(?P<i>" + WS + r")else" + WS + r"if" + WS + r"\(" + WS + r"&r" + WS + r"==" + WS + r"&rows\[kBugReportRow\]"
         + WS + r"\)" + WS + r"choice_cell\(",
         lambda t, m: insert_before(t, m, "%selse if (ootm::is_status(r)) choice_cell(c, va, vb, ootm::status_text(), "
                                          "selected, false, false);   // %s\n" % (m["i"], MARK)),
         "ootm::status_text()", "        else if (&r == &rows[kBugReportRow]) choice_cell(c, va, vb, bug_report_cell(), "
                                "selected, false, false);"),
    Edit("the control bridge's tab names: \"ootmods\"",
         r"(?P<a>static" + WS + r"const" + WS + r"char" + WS + r"\*" + WS + r"const" + WS + r"tabs" + WS + r"\[" + WS
         + r"\]" + WS + r"=" + WS + r"\{[^}\n]*?\"debug\"" + WS + r",)",
         lambda t, m: replace(t, m, m["a"] + ' "ootmods" /* %s */,' % MARK),
         '"ootmods" /* %s */' % MARK, '    static const char* const tabs[] = {"graphics", "audio", "gameplay", '
                                      '"controls", "debug", "motion", "controls"};'),
    Edit("menu_init's ini read: the ini's ootmods_ lines and their values",
         r"^(?P<i>" + WS + r")has_resolution" + WS + r"\|=" + WS + r"!strcmp" + WS + r"\(" + WS + r"line" + WS + r","
         + WS + r'"resolution"' + WS + r"\)" + WS + r";",
         lambda t, m: insert_before(t, m, "%sootm::ini_line(line, eq + 1);   // %s\n" % (m["i"], MARK)),
         "ootm::ini_line(line, eq + 1)", '            has_resolution |= !strcmp(line, "resolution");'),
    Edit("menu_tick: the look for the settings block",
         r"^(?P<i>" + WS + r")game_lang_tick\(\)" + WS + r";[^\n]*\n",
         lambda t, m: insert_after(t, m, "%sootm::tick();   // %s: the look for the mod's settings block\n"
                                   % (m["i"], MARK)),
         "ootm::tick();", "    game_lang_tick();"),
    Edit("the menu opening: the switches as the game has them",
         r"^(?P<i>" + WS + r")if" + WS + r"\(" + WS + r"open_now\.load\(\)" + WS + r"\)" + WS + r"refresh_mics\(\)" + WS
         + r";[^\n]*\n",
         lambda t, m: insert_after(t, m, "%sif (open_now.load()) ootm::sync();   // %s: on opening, the switches as "
                                         "the game has them\n" % (m["i"], MARK)),
         "ootm::sync();   // %s: on opening" % MARK, "        if (open_now.load()) refresh_mics();"),
    Edit("Enter or A on the status row: look again",
         r"^(?P<i>" + WS + r")else" + WS + r"if" + WS + r"\(" + WS + r"press\[7\]" + WS + r"&&" + WS + r"&r" + WS + r"=="
         + WS + r"&rows\[kBugReportRow\]" + WS + r"\)",
         lambda t, m: insert_before(t, m, "%selse if (press[7] && ootm::is_status(r)) ootm::status_press(), press[7] = "
                                          "false, changed = true;   // %s\n" % (m["i"], MARK)),
         "ootm::status_press()", "        else if (press[7] && &r == &rows[kBugReportRow]) bug_report_save(), "
                                 "press[7] = false, changed = true;"),
    Edit("save(), reading the file: the ini's ootmods_ lines kept as they are while the block is not known",
         r"^(?P<i>" + WS + r")bool" + WS + r"mine" + WS + r"=" + WS + r"key" + WS + r"==",
         lambda t, m: insert_before(t, m, KEEP_OURS.format(i=m["i"], mark=MARK)),
         "if (ootm::keeps(key.c_str())) others += line", '            bool mine = key == "microphone_device" ||'),
    Edit("row_fixed: the tab's switches without arrows while the settings block cannot be written",
         r"^bool" + WS + r"row_fixed" + WS + r"\(" + WS + r"const" + WS + r"int" + WS + r"\*" + WS + r"value" + WS + r"\)"
         + WS + r"\{[^\n]*\n",
         lambda t, m: replace(t, m, "bool ootmods_fixed(const int* value);   // %s: ootmods_tab.h, below\n" % MARK
                                    + m.group(0) + "    if (ootmods_fixed(value)) return true;   // %s\n" % MARK),
         "if (ootmods_fixed(value)) return true;", "bool row_fixed(const int* value) {"),
    Edit("save(), writing the file: ootmods_base",
         r"^(?P<i>" + WS + r")fprintf" + WS + r"\(" + WS + r"f" + WS + r"," + WS + r'"options_version=',
         lambda t, m: insert_before(t, m, "%sootm::save_base(f);   // %s: ootmods_base, while the block is known\n"
                                    % (m["i"], MARK)),
         "ootm::save_base(f);", '        fprintf(f, "options_version=6\\n");'),
    Edit("the prompt line: \"Look again\" on the status row",
         r"(?P<a>is_share_row" + WS + r"\(" + WS + r"selr" + WS + r"\)" + WS + r"\?" + WS + r'"Save"' + WS + r":)" + WS
         + r'"Open"',
         lambda t, m: replace(t, m, m["a"] + ' ootm::is_status(selr) /* %s */ ? "Look again" : "Open"' % MARK),
         'ootm::is_status(selr) /* %s */ ? "Look again"' % MARK,
         '&selr == &rows[kBugReportRow] || is_share_row(selr) ? "Save" : "Open"};'),
    Edit("the Tune panel's prompt line: \"Look again\" on the status row",
         r"(?P<a>is_share_row" + WS + r"\(" + WS + r"r" + WS + r"\)" + WS + r"\?" + WS + r'"Save"' + WS + r":)" + WS
         + r'"Open"',
         lambda t, m: replace(t, m, m["a"] + ' ootm::is_status(r) /* %s */ ? "Look again" : "Open"' % MARK),
         'ootm::is_status(r) /* %s */ ? "Look again"' % MARK,
         '&r == &rows[kBugReportRow] || is_share_row(r) ? "Save" : "Open"};'),
    Edit("the rows' names: a switch shown under another one, further in",
         r"(?P<a>name_cell" + WS + r"\(" + WS + r"c" + WS + r"," + WS + r"ImVec2" + WS + r"\(" + WS + r")rx0(?P<b>" + WS
         + r"," + WS + r"y" + WS + r"\)" + WS + r"," + WS + r"ImVec2" + WS + r"\(" + WS + r"split" + WS + r",)",
         lambda t, m: replace(t, m, m["a"] + "rx0 + ootm::indent(r) * s /* %s */" % MARK + m["b"]),
         "rx0 + ootm::indent(r) * s /* %s */" % MARK,
         "        name_cell(c, ImVec2(rx0, y), ImVec2(split, y + rh), r.name, selected, restart_changed(r));"),
    Edit("the menu's banner: \"Longshot v3.0.0-rc.2 + OoT Mods\" (this renderer carries the tab)",
         r"^(?P<a>" + WS + r"std::string" + WS + r"ver" + WS + r"=" + WS + r'std::string\("Longshot "\)' + WS + r"\+" + WS
         + r"version_text\(LONGSHOT_VERSION\))" + WS + r";",
         lambda t, m: replace(t, m, m["a"] + " + ootm::kBanner;   // %s: this renderer carries the OoT Mods tab" % MARK),
         "version_text(LONGSHOT_VERSION) + ootm::kBanner;",
         '        std::string ver = std::string("Longshot ") + version_text(LONGSHOT_VERSION);'),
    Edit("the bug report's version: \" + OoT Mods\" after it (this renderer carries the tab)",
         r"^(?P<i>" + WS + r")in\.version" + WS + r"=" + WS + r"LONGSHOT_VERSION" + WS + r";",
         lambda t, m: replace(t, m, "%sin.version = std::string(LONGSHOT_VERSION) + ootm::kBanner;   // %s: this "
                                    "renderer carries the OoT Mods tab" % (m["i"], MARK)),
         "in.version = std::string(LONGSHOT_VERSION) + ootm::kBanner;", "    in.version = LONGSHOT_VERSION;"),
]
EDITS = EDITS_RC   # (the name older callers used)


def add_item(head, after, item, tag):
    """(pattern, apply, done) of an Edit that adds `item` after the string `after` in the brace list that starts with
    the regex `head` (with re.S: [^}]*? stops at the list's closing brace)."""
    rx = r"(" + head + r"[^}]*?" + re.escape(after) + r")"
    done = "%s /* %s: %s */" % (item, MARK, tag)
    return rx, (lambda t, m: replace(t, m, m.group(1) + " " + done + ",")), done


# save()'s read of the file, v3: as KEEP_OURS, through menu/ootmods.h (the engine lives in the module's own file). Each
# line carries the word, so a diff of the patched file shows every line of ours
KEEP_OURS_V3 = ("{i}if (ootmods_line_ours(key.c_str())) {{   // {mark}: ootmods_<key> and ootmods_base (menu/ootmods.cpp)\n"
                "{i}    if (ootmods_line_kept(key.c_str())) others += line, others += others.back() == '\\n' ? \"\" : \"\\n\";"
                "   // {mark}: kept as it is\n"
                "{i}    continue;   // {mark}: else written again below, from the block\n"
                "{i}}}   // {mark}\n")

_ids = add_item(r"kTabIds\s*\[[^\]]*\]\s*=\s*\{", '"debug",', '"ootmods"', "kTabIds")
_lbl = add_item(r"kTabLabels\s*\[[^\]]*\]\s*=\s*\{", '"Debug",', '"OoT Mods"', "kTabLabels")
_brg = add_item(r"static\s+const\s+char\s*\*\s*const\s+tabs\s*\[\s*\]\s*=\s*\{", '"debug",', '"ootmods"', "bridge")

# v3.1 (#1633): the rows come from modules (menu/ootmods.cpp), so only the tab strip, the tick, save() and the banner
# need vk_menu.cpp; the core does the rest from the rows' Setting (ini key, load, shown, locked, Action text and verb)
EDITS_V3 = [
    Edit("enum: TAB_OOTMODS, the strip's last tab (core then declares it, MENU_MODULE(core))",
         EDITS_RC[0].rx.pattern,   # (rc's pattern; the TAB_COUNT line carries the word too here)
         lambda t, m: replace(t, m, "%sTAB_OOTMODS = %s,   // %s: the OoT Remake Mods' switches, the strip's last tab\n"
                                    "%sTAB_COUNT = %s + 1,   // %s: and one more tab" % (m["i"], m["n"], MARK, m["i"],
                                                                                         m["n"], MARK)),
         "+ 1,   // %s: and one more tab" % MARK, "    TAB_COUNT = 7,"),
    Edit("kTabIds: the tab's id", _ids[0], _ids[1], _ids[2], '"mods",     "debug",  "motion",', re.S),
    Edit("kTabLabels: the tab's label", _lbl[0], _lbl[1], _lbl[2], '"Mods",     "Debug", "Motion",', re.S),
    Edit("tab_titles: the strip's title",
         r'(tab_titles\s*\[\s*TAB_COUNT\s*\]\s*=\s*\{[^}]*"Debug")(\s*\})',
         lambda t, m: replace(t, m, m.group(1) + ', "OoT Mods" /* %s: tab_titles */' % MARK + m.group(2)),
         '"OoT Mods" /* %s: tab_titles */' % MARK, 'const char* const tab_titles[TAB_COUNT] = {'),
    Edit("scrolled_to: one more slot (-1, not 0)",
         r"(int\s+scrolled_to\s*\[\s*TAB_SIM_TURF\s*\+\s*2\s*\]\s*=\s*\{)",
         lambda t, m: replace(t, m, m.group(1) + "-1 /* %s: one more tab */, " % MARK),
         "-1 /* %s: one more tab */" % MARK, "int scrolled_to[TAB_SIM_TURF + 2] = {"),
    Edit("bridge tabs[]: the tab's name", _brg[0], _brg[1], _brg[2], 'static const char* const tabs[] = {', re.S),
    Edit("#include of menu/ootmods.h",
         r'^#include\s+"menu/reshade\.h"[^\n]*\n',
         lambda t, m: insert_after(t, m, '#include "menu/ootmods.h"   // %s\n' % MARK),
         '#include "menu/ootmods.h"', '#include "menu/reshade.h"'),
    Edit("menu_tick: ootmods_tick",
         r"^(?P<i>[ \t]+)game_lang_tick\(\);[^\n]*\n",
         lambda t, m: insert_after(t, m, "%sootmods_tick();   // %s: the look for the mod's settings block, each present\n"
                                   % (m["i"], MARK)),
         "ootmods_tick();", "    game_lang_tick();"),
    Edit("save(): the block's switches first",
         r"^void save\(\) \{\n(?:[ \t]*//[^\n]*\n)*(?P<i>[ \t]*)std::lock_guard\s+lk\(options_save_mu\);[^\n]*\n",
         lambda t, m: insert_after(t, m, "%sootmods_before_save();   // %s: before saving, the switches as the game has "
                                         "them\n" % (m["i"], MARK)),
         "ootmods_before_save();", "    std::lock_guard lk(options_save_mu);"),
    Edit("save() reading: our lines kept or dropped",
         r"^(?P<i>[ \t]*)for \(const Row& r : rows\)\n[ \t]*if \(!mine && r\.value && key == ini_key\(r\)\) mine = true;",
         lambda t, m: insert_before(t, m, KEEP_OURS_V3.format(i=m["i"], mark=MARK)),
         "if (ootmods_line_kept(key.c_str()))", "if (!mine && r.value && key == ini_key(r)) mine = true;"),
    Edit("save() writing: a switch only while the block has it",
         r"(\}[ \t]*else if \(r\.value && r\.value != &opts\.game_lang[^{\n]*?)\)([ \t]*\{)",
         lambda t, m: replace(t, m, m.group(1) + " && ootmods_writes(r.value) /* %s */)" % MARK + m.group(2)),
         "ootmods_writes(r.value) /* %s */" % MARK, "} else if (r.value && r.value != &opts.game_lang"),
    Edit("save(): ootmods_base",
         r'^(?P<i>[ \t]*)fprintf\(f,\s*"options_version=\d+\\n"\);',
         lambda t, m: insert_before(t, m, "%sootmods_save_base(f);   // %s: ootmods_base, while the block is known\n"
                                    % (m["i"], MARK)),
         "ootmods_save_base(f);", '        fprintf(f, "options_version=7\\n");'),
    Edit("banner: + OoT Mods (not the FPS footer's static one)",
         r"^(?P<i>[ \t]*)const std::string ver = version_text\(LONGSHOT_VERSION\);",
         lambda t, m: replace(t, m, "%sconst std::string ver = version_text(LONGSHOT_VERSION) + kOotModsBanner;   // %s"
                                    % (m["i"], MARK)),
         "version_text(LONGSHOT_VERSION) + kOotModsBanner;",
         "        const std::string ver = version_text(LONGSHOT_VERSION);"),
    Edit("bug report: + OoT Mods",
         r"^(?P<i>[ \t]*)in\.version\s*=\s*LONGSHOT_VERSION\s*;",
         lambda t, m: replace(t, m, "%sin.version = std::string(LONGSHOT_VERSION) + kOotModsBanner;   // %s"
                                    % (m["i"], MARK)),
         "in.version = std::string(LONGSHOT_VERSION) + kOotModsBanner;", "    in.version = LONGSHOT_VERSION;"),
    Edit("row names: a child switch indented",
         r"name_cell\(c, ImVec2\(rx0, y\)(?=, ImVec2\(split, y \+ rh\), r\.name, selected, restart_changed\(r\)\);)",
         lambda t, m: replace(t, m, "name_cell(c, ImVec2(rx0 + ootmods_indent(r.value) * s /* %s */, y)" % MARK),
         "ootmods_indent(r.value) * s",
         "name_cell(c, ImVec2(rx0, y), ImVec2(split, y + rh), r.name, selected, restart_changed(r));"),
]
EDITS_BY = {"rc": EDITS_RC, "v3": EDITS_V3}
OUR_MODULE = re.compile(r"\bMENU_MODULE\s*\(\s*ootmods\s*\)")


def variant(text):
    """"v3" (rows built by modules, v3.1 on), "rc" (one Row rows[] table, v3.0.0-rc.x) or None (a layout not known)."""
    if "MENU_MODULE(core)" in text and "kTabIds" in text and '#include "menu/' in text:
        return "v3"
    if EDITS_RC[1].rx.search(text) and "MENU_MODULE(" not in text:
        return "rc"
    return None


def added_files(variant, sources=HERE):
    """{path under gpu/vk, '/': the file it is made from}: what goes beside the patched vk_menu.cpp."""
    if variant == "v3":
        return {"menu/ootmods.cpp": os.path.join(sources, "menu", "ootmods.cpp"),
                "menu/ootmods.h": os.path.join(sources, "menu", "ootmods.h"),
                "menu/ootmods_engine.h": os.path.join(sources, "ootmods_engine.h")}
    if variant == "rc":
        return {"ootmods_tab.h": os.path.join(sources, "ootmods_tab.h"),
                "ootmods_engine.h": os.path.join(sources, "ootmods_engine.h")}
    raise ValueError("unknown vk_menu.cpp layout: %r" % variant)


def other_modules(vk_dir):
    """menu/*.cpp files in vk_dir that declare MENU_MODULE(ootmods) and are not our own menu/ootmods.cpp (the one with
    the OOTMODS-TAB word): two modules of one name would both register. A menu/ootmods.cpp without the word counts too
    (writing ours would replace someone else's file)."""
    bad = []
    for p in sorted(glob.glob(os.path.join(vk_dir, "menu", "*.cpp"))):
        try:
            with open(p, encoding="utf-8", errors="replace") as f:
                body = f.read()
        except OSError:
            continue
        ours_name = os.path.basename(p).lower() == "ootmods.cpp"
        if (OUR_MODULE.search(body) or ours_name) and not (ours_name and MARK in body):
            bad.append(p)
    return bad


def nearest(text, probe):
    lines = text.splitlines()
    best = difflib.get_close_matches(probe.strip(), [l.strip() for l in lines], n=1, cutoff=0)
    if not best:
        return "(no line)"
    i = [l.strip() for l in lines].index(best[0])
    return "line %d: %s" % (i + 1, lines[i].strip()[:160])


def mods_tab(text):
    """Why the source seems to have a Mods tab of its own, or None."""
    if re.search(r"\bTAB_MODS\b", text):
        return "it has TAB_MODS"
    m = re.search(r"tab_titles\s*\[[^\]]*\]\s*=\s*\{([^}]*)\}", text)
    if m and re.search(r'"\s*Mods\s*"', m.group(1)):
        return 'its tab titles have "Mods"'
    return None


# (something of ours by name, in a source without our word: Longshot took the name, or a hand edit; either way not ours)
FOREIGN = re.compile(r'"ootmods"|\bTAB_OOTMODS\b|\bootmods_tick\b')


def patch(text, allow_mods_tab=False):
    """(new text, [problems]); problems empty when it went through. The changes are the layout's (variant())."""
    kind = variant(text)
    if kind is None:
        return None, ['unknown vk_menu.cpp layout: neither v3.1\'s modules (MENU_MODULE(core), kTabIds, #include '
                      '"menu/...") nor rc\'s one Row rows[] table']
    edits = EDITS_BY[kind]
    done = [e for e in edits if e.done in text]
    if MARK in text:
        if len(done) == len(edits):
            return text, []
        return None, ["the source has some of the OOTMODS-TAB changes but not all (%d of %d): start from an unpatched "
                      "vk_menu.cpp" % (len(done), len(edits))]
    m = FOREIGN.search(text)
    if m:
        return None, ["this Longshot already has something named ootmods (%s at line %d) without the %s word: not "
                      "added" % (m.group(0), text.count("\n", 0, m.start()) + 1, MARK)]
    why = mods_tab(text) if kind == "rc" else None   # (v3.1's own Mods tab is its mod list: ours is "OoT Mods")
    if why and not allow_mods_tab:
        return None, ["this Longshot seems to have a Mods tab of its own (%s): not added (--allow-mods-tab adds it "
                      "anyway)" % why]
    problems = []
    for e in edits:                                  # every anchor checked against the untouched source first
        n = len(e.rx.findall(text))
        if n != 1:
            problems.append("%s: the anchor matched %d times, not once; nearest %s" % (e.name, n, nearest(text, e.probe)))
    if problems:
        return None, problems
    for e in edits:
        ms = list(e.rx.finditer(text))
        if len(ms) != 1:
            return None, ["%s: matched %d times after the changes before it" % (e.name, len(ms))]
        text = e.apply(text, ms[0])
        if e.done not in text:
            return None, ["%s: made, but its result is not in the text" % e.name]
    return text, []


FORBIDDEN = [os.path.join(os.environ.get("LOCALAPPDATA", "?"), "LongshotLauncher"),
             os.path.join(os.environ.get("LOCALAPPDATA", "?"), "Programs", "LongshotLauncher")]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--src", required=True, help="the vk_menu.cpp to read (not changed)")
    ap.add_argument("--out", help="the patched vk_menu.cpp to write (the added files go beside it)")
    ap.add_argument("--dry-run", action="store_true", help="check the layout, every anchor and the refusals; write nothing")
    ap.add_argument("--allow-mods-tab", action="store_true", help="rc: add the tab even beside a Mods tab of Longshot's "
                    "own")
    ap.add_argument("--sources", default=HERE, help="where the added files are read from (default: this folder)")
    a = ap.parse_args(argv)
    with open(a.src, encoding="utf-8", newline="") as f:
        src = f.read()
    crlf = "\r\n" in src
    kind = variant(src.replace("\r\n", "\n"))
    text, problems = patch(src.replace("\r\n", "\n"), a.allow_mods_tab)
    src_dir = os.path.dirname(os.path.abspath(a.src))
    out = os.path.abspath(a.out) if a.out else None
    files = added_files(kind, os.path.abspath(a.sources)) if kind else {}
    for rel, path in files.items():   # (checked in a dry run too: a build should not start without them)
        if not os.path.isfile(path):
            problems.append("no %s to add as %s" % (path, rel))
    if kind == "v3":
        if not os.path.isfile(os.path.join(src_dir, "menu_module.h")):
            problems.append("no menu_module.h beside %s: the tab's module needs it (a v3.1 gpu/vk folder)" % a.src)
        for d in [src_dir] + ([os.path.dirname(out)] if out else []):
            for p in other_modules(d):
                problems.append("%s is another MENU_MODULE(ootmods) (or an ootmods.cpp that is not ours): two modules "
                                "of one name would both register" % p)
    if problems:
        for p in dict.fromkeys(problems):   # (src and out may be one folder: each problem once)
            print("patch_menu: " + p)
        print("patch_menu: nothing written")
        return 2
    edits = EDITS_BY[kind]
    added = text.count(MARK) - src.count(MARK)
    print("patch_menu: %s: %s layout, %d changes %s (%d lines with %s); %s %s" % (
        a.src, kind, len(edits), "already in" if added == 0 else "fit", text.count(MARK), MARK,
        "would add" if a.dry_run else "adds", ", ".join(files)))
    if a.dry_run:
        return 0
    if not out:
        print("patch_menu: --out is needed (or --dry-run)")
        return 2
    if os.path.exists(out) and os.path.samefile(out, a.src):
        print("patch_menu: --out is the --src file: it writes a new file, never the source")
        return 2
    targets = {out: None}
    targets.update({os.path.join(os.path.dirname(out), *rel.split("/")): path for rel, path in files.items()})
    for target in targets:
        for bad in FORBIDDEN:
            if os.path.normcase(target).startswith(os.path.normcase(os.path.abspath(bad)) + os.sep):
                print("patch_menu: refusing to write into the launcher's folders (%s)" % bad)
                return 2
        if os.path.exists(target) and os.stat(target).st_nlink > 1:
            print("patch_menu: refusing to write %s: it has %d hard links (it may be another folder's file)" % (
                target, os.stat(target).st_nlink))
            return 2
    data = {}
    for target, path in targets.items():   # (every source read before anything is written)
        if path is not None:
            with open(path, "rb") as f:
                data[target] = f.read()
    for target in targets:
        os.makedirs(os.path.dirname(target), exist_ok=True)
    write_new(out, (text.replace("\n", "\r\n") if crlf else text).encode("utf-8"))
    for target, body in data.items():
        write_new(target, body)
    print("patch_menu: wrote %s and %s" % (out, ", ".join(data)))
    return 0


def write_new(path, data):
    """path's new content, whole or not at all: a temp file beside it, then os.replace."""
    tmp = path + ".ootmods-new"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


if __name__ == "__main__":
    sys.exit(main())
