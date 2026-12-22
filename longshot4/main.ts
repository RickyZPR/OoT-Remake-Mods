// OoT Remake Mods for Longshot 4: the mod's switches as rows on its page in the Insert menu's Mods tab.
//
// The switches live in the settings block at the start of the mod module's data (exefs/subsdk9): "OOTMODS1",
// u16 layout (1), u16 count, u32 size (192), u8 opt[96] at 16, u8 avail[16] at 112, u32 beat at 128. A script
// reaches only main's memory (memory.regions() lists main's code and data), and the module is loaded after main,
// so the module keeps a copy of the block in the rest of main's last page, right past main's zeroed data, and
// passes on what changes in it at each read of a controller (src/core.c). This script finds that copy, writes the
// rows' values into it and each change as it is made, and once a second writes again any switch the copy does not
// have as its row says: the rows are what the player chose, and nothing else sets the switches of a Longshot 4
// game (a write the game did not take yet is not lost).
// The page lays the rows out under headings, as the OoT Mods window's pages (rows.ts PAGES), each row drawn as
// Longshot's own rows are (Line).
// rows.ts is written by install.py from ootmods/options.py: never edit it by hand.

import memory from "longshot/memory";
import settings from "longshot/settings";
import time from "longshot/time";
import log from "longshot/log";
import { h, mount, settingSpec, useSetting, useSyncExternalStore } from "longshot/ui";
import { Checkbox, Choice, Field, Page, PageBody, Section, SettingRow, Slider } from "longshot/ui/kit";
import { PAGES, ROWS, STATUS } from "./rows.ts";
import type { Row } from "./rows.ts";

const MAGIC = "OOTMODS1";
const SIZE = 192;
const OPT = 16;
const AVAIL = 112;
const BEAT = 128;
const MOD0 = 0x30444f4d;                     // "MOD0", where a module says where its zeroed data ends
const NO_ROOM = -2;                          // copyAfter: main leaves no room for the copy (the module makes none)
const RETRY = [2, 3, 5, 10];                 // seconds between searches while the block is not found
const HELP_BYTES = 1024;                     // a help's room in bytes of UTF-8 (the UI faults on more)

const S = settings as any;                   // (row ids come from rows.ts, not from the generated types)

let base = -1;                               // the block's guest address, -1 while not found
let count = 0;                               // the switches the module knows (block's count)
let still = 0;                               // polls in a row the block had no beat yet
let polling = false;
let noRoom = false;                          // the last search found main with no room for the copy
let refused = false;                         // a write was refused: said once, until one is taken again
let failed = false;                          // a poll or a change failed: said once, until one goes through

function bytes(buf: ArrayBuffer): Uint8Array {
  return new Uint8Array(buf);
}

function isBlock(b: Uint8Array): boolean {
  if (b.length < 16) return false;
  for (let i = 0; i < 8; i++) if (b[i] !== MAGIC.charCodeAt(i)) return false;
  const dv = new DataView(b.buffer, b.byteOffset, b.byteLength);
  return dv.getUint16(8, true) === 1 && dv.getUint32(12, true) === SIZE;
}

// The module's copy of the block, past the zeroed data of the module whose code starts at `code` (main's):
// its MOD0's offset is at code + 4, and the end of that data at MOD0 + 12. -1 when it is not there, NO_ROOM when
// the rest of that data's last page is too short for it (src/core.c makes no copy then).
function copyAfter(code: number): number {
  try {
    const head = new DataView(memory.read(code, 8));
    const mod0 = code + head.getUint32(4, true);
    const m = new DataView(memory.read(mod0, 16));
    if (m.getUint32(0, true) !== MOD0) return -1;
    const end = mod0 + m.getInt32(12, true);
    const at = Math.ceil(end / 64) * 64;
    if (at + SIZE > Math.ceil(end / 4096) * 4096) return NO_ROOM;
    if (isBlock(bytes(memory.read(at, 16)))) return at;
  } catch (_) { /* not a module's start */ }
  return -1;
}

function find(): number {
  const regions = memory.regions();
  noRoom = false;
  // Longshot 4: the copy past main's zeroed data (a code part starts at main).
  for (const r of regions) {
    if (r.kind !== "code") continue;
    const at = copyAfter(r.start);
    if (at >= 0) return at;
    if (at === NO_ROOM) noRoom = true;
  }
  // A host that lets a script reach the module itself: the block starts the module's data segment, so look at
  // the start of each writable part first.
  for (const r of regions) {
    if (!r.writable || r.kind !== "data" || r.size < SIZE) continue;
    try {
      if (isBlock(bytes(memory.read(r.start, 16)))) return r.start;
    } catch (_) { /* unmapped since */ }
  }
  // Then search the small data parts whole (a module's data is a few KiB to a few MiB).
  for (const r of regions) {
    if (!r.writable || r.kind !== "data" || r.size > (4 << 20)) continue;
    for (let at = r.start; at < r.start + r.size; at += 65536 - 16) {
      const n = Math.min(65536, r.start + r.size - at);
      let b: Uint8Array;
      try { b = bytes(memory.read(at, n)); } catch (_) { break; }
      for (let i = 0; i + 16 <= b.length; i += 8) {
        if (b[i] === 0x4f && b[i + 1] === 0x4f && isBlock(b.subarray(i, i + 16))) return at + i;
      }
    }
  }
  return -1;
}

function toByte(row: Row, value: unknown): number {
  if (row.type === "toggle") return value ? 1 : 0;
  return Math.round(Number(value));
}

function fits(row: Row, v: number): boolean {
  return v >= row.lo && v <= row.hi;
}

// The rows' locks as this script sets them. Longshot's own rows show a lock (settings.setLocked), but the kit's
// SettingRow does not and no call reads one back: the page's rows (Line) read them here, drawn again as they change.
const locks = new Map<string, string>();
const lockWatchers = new Set<() => void>();

function watchLocks(notify: () => void): () => void {
  lockWatchers.add(notify);
  return () => { lockWatchers.delete(notify); };
}

// A row locked, `why` what the player reads under its help, or unlocked (null).
function lock(id: string, why: string | null): void {
  try {
    S.setLocked(id, why);
  } catch (e) {
    log.warn(`${id}: ${e}`);
  }
  if ((locks.get(id) ?? null) === why) return;
  if (why === null) locks.delete(id);
  else locks.set(id, why);
  for (const notify of [...lockWatchers]) {
    try { notify(); } catch (_) { /* the page reads it at its next render */ }
  }
}

function status(n: number, why: string): void {
  try {
    if (S.get(STATUS.id) !== n) S.set(STATUS.id, n);
  } catch (e) {
    log.warn(`status row: ${e}`);
  }
  lock(STATUS.id, why);
}

// A write of the game's memory, false when Longshot refuses it (a mod has 64 writes a frame, and every mod's
// writes wait in one queue): the next poll writes again what the block does not have.
function put(at: number, data: Uint8Array): boolean {
  try {
    memory.write(at, data);
    refused = false;
    return true;
  } catch (e) {
    if (!refused) log.warn(`a write of the switches waits for the next second: ${e}`);
    refused = true;
    return false;
  }
}

function writeOpt(row: Row, v: number): void {
  if (base < 0 || row.index >= count) return;
  put(base + OPT + row.index, new Uint8Array([v]));
}

// The rows' values into the block `b`, as read at `base`: one write for each run of switches the block has
// otherwise (most often none), never one for a switch it has as its row says. The switches written.
function writeRows(b: Uint8Array): number {
  const want = b.slice(OPT, OPT + count);
  for (const row of ROWS) {
    if (row.index >= count) continue;
    const v = toByte(row, S.get(row.id));
    if (fits(row, v)) want[row.index] = v;
  }
  let wrote = 0;
  for (let i = 0; i < count; ) {
    if (want[i] === b[OPT + i]) { i++; continue; }
    let j = i + 1;
    while (j < count && want[j] !== b[OPT + j]) j++;
    if (!put(base + OPT + i, want.slice(i, j))) break;
    wrote += j - i;
    i = j;
  }
  return wrote;
}

// A poll or a change that failed is said once, until one goes through: a timer's callback or a listener that
// throws is not run again, and three faults in a minute stop the mod.
function trouble(what: string, e: unknown): void {
  if (!failed) log.warn(`${what}: ${e}`);
  failed = true;
}

function lockRows(avail: Uint8Array): void {
  for (const row of ROWS) {
    let why: string | null = null;
    if (row.index >= count) why = "The OoT Mods module built into this game is older and has no such switch.";
    else if (row.feature >= 0 && !avail[row.feature]) why = "This part of the mod could not be fitted to this version of the game.";
    lock(row.id, why);
  }
}

function connect(at: number): void {
  const b = bytes(memory.read(at, SIZE));
  base = at;
  count = Math.min(new DataView(b.buffer).getUint16(10, true), AVAIL - OPT);
  lockRows(b.subarray(AVAIL, AVAIL + 16));
  // The rows are what the player chose: the block takes them.
  const wrote = writeRows(b);
  still = 0;
  log.info(`found the settings block at 0x${at.toString(16)} (${count} switches; ${wrote} written)`);
  status(1, `Connected: the settings block is at 0x${at.toString(16)} in the game's memory.`);
  if (!polling) {
    polling = true;
    time.every(1, poll);
  }
}

function poll(): void {
  if (base < 0) return;
  try {
    let b: Uint8Array;
    try {
      b = bytes(memory.read(base, SIZE));
    } catch (e) {
      log.warn(`settings block lost: ${e}`);
      base = -1;
      status(0, "The settings block went away: looking again.");
      search(0);
      return;
    }
    if (!isBlock(b)) {
      base = -1;
      status(0, "The settings block changed: looking again.");
      search(0);
      return;
    }
    // The beat goes up at each read of a controller once the module's hooks run. It stands still while the game
    // is paused, so only a beat that never went up says the hooks are missing.
    const beat = new DataView(b.buffer).getUint32(BEAT, true);
    if (beat === 0) {
      if (++still === 5) status(3, "Found, but the module does not run: its hooks are not in the game. Build the game again.");
    } else if (still >= 5) {
      still = 0;
      status(1, `Connected: the settings block is at 0x${base.toString(16)} in the game's memory.`);
    }
    // The rows are the truth: a switch the block has otherwise is written again.
    writeRows(b);
    failed = false;
  } catch (e) {
    trouble("poll", e);
  }
}

function search(tries: number): void {
  try {
    const at = find();
    if (at >= 0) {
      connect(at);
      return;
    }
  } catch (e) {
    base = -1;
    log.warn(`search: ${e}`);
  }
  const wait = RETRY[Math.min(tries, RETRY.length - 1)];
  if (noRoom) status(2, "This version of the game leaves no room for the copy of the mod's switches that this page reaches, so the page cannot change them.");
  else status(2, `Not found in the game's memory (looking again in ${wait} s). Accept the mod's code in the Mods tab and build the game again.`);
  time.after(wait, () => search(tries + 1));
}

settings.changed.on((e: { id: string }) => {
  try {
    const row = ROWS.find((r) => r.id === e.id);
    if (!row || base < 0) return;
    const v = toByte(row, S.get(row.id));
    if (fits(row, v)) writeOpt(row, v);
    failed = false;
  } catch (err) {
    trouble(`the switch ${e.id}`, err);
  }
});

function utf8Length(s: string): number {
  let n = 0;
  for (const ch of s) {
    const c = ch.codePointAt(0)!;
    n += c < 0x80 ? 1 : c < 0x800 ? 2 : c < 0x10000 ? 3 : 4;
  }
  return n;
}

// A row's help as Longshot's own rows show a locked one: its help, then why it is locked after a blank line (the
// reason alone when both would not fit).
function helpWith(help: string, why: string): string {
  if (why === "") return help;
  const both = help === "" ? why : `${help}\n\n${why}`;
  return utf8Length(both) <= HELP_BYTES ? both : why;
}

function isOn(v: unknown): boolean {
  return v === true || (typeof v === "number" && v !== 0);
}

// A slider's value on one of its steps from its min, in its range: Longshot's settings take no other.
function onStep(v: number, lo: number, hi: number, step: number): number {
  const top = lo + Math.floor((hi - lo) / step) * step;
  return Math.min(top, Math.max(lo, lo + Math.round((v - lo) / step) * step));
}

// A row of the page with headings, drawn as Longshot's own rows are: the kit's SettingRow shows no lock, no slider's
// value and every row, so a locked row could be changed there. Shown while its `parent` (its shownIf) is on.
function Line(p: { id: string; parent: string }) {
  const [value, set] = useSetting(p.id as any) as [unknown, (v: unknown) => void];
  const [up] = useSetting((p.parent || p.id) as any) as [unknown, unknown];
  const why = useSyncExternalStore(watchLocks, () => locks.get(p.id) ?? "");
  const spec = settingSpec(p.id);
  if (spec === null || (p.parent !== "" && !isOn(up))) return null;
  const locked = why !== "";
  const choose = (v: unknown) => {
    try {
      set(v);
    } catch (_) { /* not one of its values: the row shows the value it keeps */ }
  };
  const common = {
    label: spec.label, focusKey: p.id, help: helpWith(spec.help ?? "", why) || undefined, disabled: locked,
    onReset: locked ? undefined : () => choose(null),
  };
  switch (spec.type) {
    case "toggle":
      return h(Checkbox, { ...common, value: value === true, onChange: (v: boolean) => choose(v) });
    case "choice":
      return h(Field, { label: spec.label },
        h(Choice, { ...common, options: spec.options ?? [], value: typeof value === "number" ? value : 0,
          onChange: (i: number) => choose(i) }));
    case "slider": {
      const lo = spec.min ?? 0, hi = spec.max ?? 1, step = Math.max(spec.step ?? 1, 1);
      return h(Field, { label: spec.label },
        h(Slider, { ...common, min: lo, max: hi, step, unit: spec.unit ?? "",
          value: typeof value === "number" ? value : lo, onChange: (v: number) => choose(onStep(v, lo, hi, step)) }));
    }
    default:
      return h(SettingRow, { id: p.id as any });
  }
}

const PARENT = new Map(ROWS.map((r) => [r.id, r.parent]));

function SwitchesPage() {
  return h(Page, null,
    h(PageBody, { page: "oot-remake-mods" },
      h(Line, { id: STATUS.id, parent: "" }),
      ...PAGES.map((p) =>
        h(Section, { key: p.key, id: p.key, title: p.title, shut: p.key === "buttons" },
          ...p.rows.map((id) => h(Line, { key: id, id, parent: PARENT.get(id) ?? "" }))))));
}

try {
  mount(h(SwitchesPage, null), { surface: "settings" });
} catch (e) {
  log.warn(`the page with headings: ${e} (the rows show as a plain list)`);
}

status(0, "Looking for the mod in the game's memory.");
search(0);
