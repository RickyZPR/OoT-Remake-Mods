// The fake game's memory as the real game has it: main's code with its MOD0, and the last page of main's data,
// where the module keeps its copy of the settings block (at 0x84eba500, as in the player's game).
import type { FakeGame } from "longshot/testing";

export const ID = "local/oot-remake-mods";
export const MAIN = 0x80020000;
const MOD0_AT = MAIN + 0x100;
const BSS_END = 0x84eba4c8;
const PAGE = 0x84eba000;
export const BASE = 0x84eba500;

// id -> [index in the block, the module's default]
export const ROW: Record<string, [number, number]> = {
  shield: [0, 1], shield_button: [1, 0], crouch: [2, 1], swap: [3, 1], swap_button: [4, 0], sprint: [5, 1],
  sprint_speed: [6, 140], autojump: [7, 1], hero: [8, 0], aim_pull: [9, 1], aura: [10, 1], sword_glow: [11, 1],
  low_hearts: [12, 0], rage: [13, 150], low_point: [14, 0], remap: [15, 0],
};

export function blockBytes(o: { avail?: Record<number, number>; opt?: Record<number, number>; count?: number;
  beat?: number; magic?: string } = {}): Uint8Array {
  const b = new Uint8Array(192);
  const magic = o.magic ?? "OOTMODS1";
  for (let i = 0; i < 8; i++) b[i] = magic.charCodeAt(i);
  const dv = new DataView(b.buffer);
  dv.setUint16(8, 1, true);
  dv.setUint16(10, o.count ?? 32, true);
  dv.setUint32(12, 192, true);
  for (const [, [i, v]] of Object.entries(ROW)) b[16 + i] = v;
  for (let i = 16; i < 32; i++) b[16 + i] = i - 16;
  for (const [i, v] of Object.entries(o.opt ?? {})) b[16 + Number(i)] = v;
  for (let f = 0; f < 16; f++) b[112 + f] = o.avail && f in o.avail ? o.avail[f] : 1;
  dv.setUint32(128, o.beat ?? 1, true);
  return b;
}

export function mapGame(game: FakeGame, o: Parameters<typeof blockBytes>[0] = {}): void {
  const code = new Uint8Array(0x1000);
  const c = new DataView(code.buffer);
  c.setUint32(4, MOD0_AT - MAIN, true);
  c.setUint32(0x100, 0x30444f4d, true);
  c.setUint32(0x100 + 12, (BSS_END - MOD0_AT) >>> 0, true);
  game.memory.map(MAIN, code, { kind: "code" });
  const page = new Uint8Array(0x1000);
  page.set(blockBytes(o), BASE - PAGE);
  game.memory.map(PAGE, page, { kind: "data" });
}

export function opt(game: FakeGame, id: string): number {
  return game.memory.peek(BASE + 16 + ROW[id][0], 1)[0];
}

// The page drawn whole: no component left to render.
export async function drawn(game: FakeGame): Promise<void> {
  for (let i = 0; i < 240; i++) {
    await game.frames(1);
    if (!game.ui.pending) break;
  }
  await game.frames(1);
}

export async function connected(game: FakeGame): Promise<void> {
  await game.waitFor(() => game.setting("status") === 1, 900);
}
