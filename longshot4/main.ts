// OoT Remake Mods for Longshot 4: the mod's switches as rows on its page in the Insert menu's Mods tab.
//
// The switches live in the settings block at the start of the mod module's data (exefs/subsdk9): "OOTMODS1",
// u16 layout (1), u16 count, u32 size (192), u8 opt[96] at 16, u8 avail[16] at 112, u32 beat at 128. This script
// finds the block in the game's memory, writes the rows' values into it, writes each change as it is made, and
// once a second reads it back for changes made from outside (the OoT Mods window, install.py set).
// rows.ts is written by install.py from ootmods/options.py: never edit it by hand.

import memory from "longshot/memory";
import settings from "longshot/settings";
import time from "longshot/time";
import log from "longshot/log";
import { ROWS, STATUS } from "./rows.ts";
import type { Row } from "./rows.ts";

const MAGIC = "OOTMODS1";
const SIZE = 192;
const OPT = 16;
const AVAIL = 112;
const BEAT = 128;
const RETRY = [3, 6, 12, 24, 48, 60];        // seconds between searches while the block is not found

const S = settings as any;                   // (row ids come from rows.ts, not from the generated types)

let base = -1;                               // the block's guest address, -1 while not found
let count = 0;                               // the switches the module knows (block's count)
let lastBeat = -1;
let still = 0;                               // polls in a row the beat did not move
let polling = false;
const pending = new Map<number, { v: number; polls: number }>();   // our writes not yet seen in the block

function bytes(buf: ArrayBuffer): Uint8Array {
  return new Uint8Array(buf);
}

function isBlock(b: Uint8Array): boolean {
  if (b.length < 16) return false;
  for (let i = 0; i < 8; i++) if (b[i] !== MAGIC.charCodeAt(i)) return false;
  const dv = new DataView(b.buffer, b.byteOffset, b.byteLength);
  return dv.getUint16(8, true) === 1 && dv.getUint32(12, true) === SIZE;
}

function find(): number {
  const regions = memory.regions();
  // The block starts the module's data segment: look at the start of each writable part first.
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

function fromByte(row: Row, v: number): boolean | number {
  return row.type === "toggle" ? v !== 0 : v;
}

function fits(row: Row, v: number): boolean {
  return v >= row.lo && v <= row.hi;
}

function status(n: number, why: string): void {
  try {
    if (S.get(STATUS.id) !== n) S.set(STATUS.id, n);
    S.setLocked(STATUS.id, why);
  } catch (e) {
    log.warn(`status row: ${e}`);
  }
}

function writeOpt(row: Row, v: number): void {
  if (base < 0 || row.index >= count) return;
  memory.write(base + OPT + row.index, new Uint8Array([v]));
  pending.set(row.index, { v, polls: 0 });
}

function lockRows(avail: Uint8Array): void {
  for (const row of ROWS) {
    let why: string | null = null;
    if (row.index >= count) why = "The OoT Mods module built into this game is older and has no such switch.";
    else if (row.feature >= 0 && !avail[row.feature]) why = "This part of the mod could not be fitted to this version of the game.";
    try { S.setLocked(row.id, why); } catch (e) { log.warn(`${row.id}: ${e}`); }
  }
}

function connect(at: number): void {
  const b = bytes(memory.read(at, SIZE));
  base = at;
  count = new DataView(b.buffer).getUint16(10, true);
  lockRows(b.subarray(AVAIL, AVAIL + 16));
  // The rows are what the player chose: the block takes them.
  let wrote = 0;
  for (const row of ROWS) {
    if (row.index >= count) continue;
    const v = toByte(row, S.get(row.id));
    if (fits(row, v) && b[OPT + row.index] !== v) {
      writeOpt(row, v);
      wrote++;
    }
  }
  lastBeat = new DataView(b.buffer).getUint32(BEAT, true);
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
  const beat = new DataView(b.buffer).getUint32(BEAT, true);
  if (beat === lastBeat) {
    if (++still === 5) status(3, "Found, but the module does not run: its hooks are not in the game. Build the game again.");
  } else {
    if (still >= 5) status(1, `Connected: the settings block is at 0x${base.toString(16)} in the game's memory.`);
    still = 0;
  }
  lastBeat = beat;
  for (const row of ROWS) {
    if (row.index >= count) continue;
    const v = b[OPT + row.index];
    const p = pending.get(row.index);
    if (p) {
      if (v === p.v || ++p.polls > 3) pending.delete(row.index);
      continue;                            // (our own write, not yet made)
    }
    if (!fits(row, v)) continue;
    if (toByte(row, S.get(row.id)) !== v) {
      try { S.set(row.id, fromByte(row, v)); } catch (e) { log.warn(`${row.id} = ${v}: ${e}`); }
    }
  }
}

function search(tries: number): void {
  let at = -1;
  try {
    at = find();
  } catch (e) {
    log.warn(`search: ${e}`);
  }
  if (at >= 0) {
    connect(at);
    return;
  }
  const wait = RETRY[Math.min(tries, RETRY.length - 1)];
  status(2, `Not found in the game's memory (looking again in ${wait} s). Accept the mod's code in the Mods tab and build the game again.`);
  time.after(wait, () => search(tries + 1));
}

settings.changed.on((e: { id: string }) => {
  const row = ROWS.find((r) => r.id === e.id);
  if (!row || base < 0) return;
  const v = toByte(row, S.get(row.id));
  if (fits(row, v)) writeOpt(row, v);
});

status(0, "Looking for the mod in the game's memory.");
search(0);
