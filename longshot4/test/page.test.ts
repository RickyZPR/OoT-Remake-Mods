// The Mods tab's page in Longshot's own UI runtime, headless over a fake game whose memory holds the module's copy
// of the settings block where the player's game has it.
import type { FakeGame, Tests, UiTreeNode } from "longshot/testing";
import { BASE, blockBytes, connected, drawn, ID, mapGame, opt } from "./world.ts";

const FIT = "This part of the mod could not be fitted to this version of the game.";
const OLDER = "The OoT Mods module built into this game is older and has no such switch.";
const NOFIT = { 7: 0, 13: 0 };   // the player's game: no Hero Mode, no low-hearts boost

function row(game: FakeGame, id: string): UiTreeNode | null {
  const ns = game.ui.findAll({ focusKey: id });
  if (ns.length > 1) throw new Error(`${id}: ${ns.length} controls`);
  return ns[0] ?? null;
}
function must(game: FakeGame, id: string): UiTreeNode {
  const n = row(game, id);
  if (n === null) throw new Error(`${id}: not on the page`);
  return n;
}
const isOff = (n: UiTreeNode) => n.props?.disabled === true;
const helpOf = (n: UiTreeNode) => String(n.props?.help ?? "");

async function open(game: FakeGame, o: Parameters<typeof mapGame>[1] = {}): Promise<void> {
  mapGame(game, o);
  await connected(game);
  game.ui.host(ID, "settings");
  await drawn(game);
}

export default {
  "the page has the window's headings, Status says Connected and is locked": { fake: true, run: async (game, assert) => {
    await open(game, { avail: NOFIT });
    const text = game.ui.text();
    let at = -1;
    for (const h of ["Status", "Combat & Shield", "Movement & Items", "Buttons", "Dark Link"]) {
      const i = text.indexOf(h, at + 1);
      assert.ok(i > at, `heading ${h} in order: ${text}`);
      at = i;
    }
    const st = must(game, "status");
    assert.equal(st.kind, "Choice");
    assert.equal(st.value, 1);
    assert.ok(isOff(st), "Status is locked");
    assert.ok(helpOf(st).endsWith("\n\nConnected: the settings block is at 0x84eba500 in the game's memory."), helpOf(st));
    assert.deepEqual(game.faults, []);
  } },

  "a switch this game can't take is greyed out, with why under its help": { fake: true, run: async (game, assert) => {
    await open(game, { avail: NOFIT });
    for (const id of ["hero", "low_hearts"]) {
      const n = must(game, id);
      assert.ok(isOff(n), `${id} disabled`);
      assert.ok(helpOf(n).endsWith("\n\n" + FIT), `${id} help: ${helpOf(n)}`);
      assert.ok(!helpOf(n).startsWith(FIT), `${id} keeps its own help first`);
    }
    assert.ok(helpOf(must(game, "hero")).startsWith("Link takes double damage"));
    for (const id of ["shield", "aura", "sword_glow", "autojump", "sprint", "sprint_speed"]) {
      const n = must(game, id);
      assert.ok(!isOff(n), `${id} enabled`);
      assert.ok(!helpOf(n).includes(FIT), `${id} has no reason`);
    }
    // its options stay hidden while it is off
    assert.equal(row(game, "rage"), null);
    assert.equal(row(game, "low_point"), null);
    // the pad's Down walks past it, as past Longshot's own locked rows: the help card follows the focus
    const walked: string[] = [];
    for (let i = 0; i < 8; i++) {
      game.ui.nav("down");
      await game.frames(2);
      walked.push(String(game.ui.help().label));
    }
    assert.ok(walked.includes("Pull back to raise the shield") && walked.includes("Sprint button"), walked.join(", "));
    assert.ok(!walked.includes("Hero Mode"), walked.join(", "));
  } },

  "a locked row can't be changed there": { fake: true, run: async (game, assert) => {
    await open(game, { avail: NOFIT });
    const hero = must(game, "hero");
    const tries: [string, () => void][] = [
      ["click", () => game.ui.click(must(game, "hero"))],
      ["press", () => game.ui.press(must(game, "hero"))],
      ["activate", () => game.ui.activate(must(game, "hero"))],
      ["reset", () => game.ui.reset(must(game, "hero"))],
    ];
    for (const [what, act] of tries) {
      try { act(); } catch (_) { /* refused outright: as good */ }
      await game.frames(3);
      assert.equal(game.setting("hero"), false, `hero after ${what}`);
      assert.equal(opt(game, "hero"), 0, `hero's byte after ${what}`);
    }
    const { reached } = game.ui.reachable({ surface: "settings" });
    const keys = reached.map((n) => n.props?.focusKey);
    assert.ok(!keys.includes("hero"), "the focus skips Hero Mode");
    assert.ok(!keys.includes("status"), "the focus skips Status");
    assert.ok(keys.includes("aura"), "the focus reaches an open row");
    assert.ok(hero.id > 0);
  } },

  "a change made there reaches the game at once, and a reset puts back the default": { fake: true, run: async (game, assert) => {
    await open(game);
    game.ui.click(must(game, "shield"));
    await game.frames(3);
    assert.equal(game.setting("shield"), false);
    assert.equal(opt(game, "shield"), 0);
    assert.equal(row(game, "shield_button"), null, "its options go with it");
    game.ui.click(must(game, "shield"));
    await game.frames(3);
    assert.equal(game.setting("shield"), true);
    assert.equal(opt(game, "shield"), 1);
    assert.ok(row(game, "shield_button") !== null);

    for (const [given, kept] of [[137, 135], [200, 200], [110, 110], [168, 170], [142.5, 145]]) {
      game.ui.change(must(game, "sprint_speed"), given);
      await game.frames(3);
      assert.equal(game.setting("sprint_speed"), kept, `slider given ${given}`);
      assert.equal(opt(game, "sprint_speed"), kept, `its byte, given ${given}`);
      assert.equal(must(game, "sprint_speed").value, kept);
    }
    game.ui.reset(must(game, "sprint_speed"));
    await game.frames(3);
    assert.equal(game.setting("sprint_speed"), 140);
    assert.equal(opt(game, "sprint_speed"), 140);

    game.ui.change(must(game, "sprint"), 0);
    await game.frames(3);
    assert.equal(game.setting("sprint"), 0);
    assert.equal(opt(game, "sprint"), 0);
    assert.equal(row(game, "sprint_speed"), null, "no sprint, no speed");
    game.ui.reset(must(game, "sprint"));
    await game.frames(3);
    assert.equal(game.setting("sprint"), 1);
    assert.equal(opt(game, "sprint"), 1);
    assert.ok(row(game, "sprint_speed") !== null);
    assert.deepEqual(game.faults, []);
  } },

  "a slider pushed past its ends keeps to them": { fake: true, run: async (game, assert) => {
    await open(game);
    for (const [given, kept] of [[500, 200], [-3, 110], [0, 110]]) {
      let refused = false;
      try { game.ui.change(must(game, "sprint_speed"), given); } catch (_) { refused = true; }
      await game.frames(3);
      const v = game.setting("sprint_speed") as number;
      assert.ok(refused || v === kept, `given ${given}: ${v}`);
      assert.ok(v >= 110 && v <= 200 && (v - 110) % 5 === 0, `on a step: ${v}`);
      assert.equal(opt(game, "sprint_speed"), v);
    }
    assert.deepEqual(game.faults, []);
  } },

  "a switch's options show only while it is on, and Buttons folds": { fake: true, run: async (game, assert) => {
    await open(game);
    assert.ok(row(game, "shield_button") !== null);
    game.setSetting("shield", false);
    await drawn(game);
    assert.equal(row(game, "shield_button"), null);
    game.setSetting("shield", true);
    await drawn(game);
    assert.ok(row(game, "shield_button") !== null);

    game.setSetting("low_hearts", true);
    await drawn(game);
    const rage = must(game, "rage");
    assert.equal(rage.kind, "Slider");
    assert.equal(rage.value, 150);
    assert.ok(!isOff(rage));
    assert.ok(row(game, "low_point") !== null);

    assert.equal(row(game, "remap"), null, "Buttons starts folded");
    game.ui.click("Buttons");
    await drawn(game);
    assert.ok(row(game, "remap") !== null, "Buttons unfolds");
    assert.equal(row(game, "remap_a"), null);
    game.setSetting("remap", true);
    await drawn(game);
    for (const id of ["remap_a", "remap_b", "remap_down"]) assert.ok(row(game, id) !== null, id);
    assert.equal(must(game, "remap_a").value, 0);
    assert.equal(must(game, "remap_down").value, 15);
  } },

  "a lock is drawn as it changes, the page left open": { fake: true, run: async (game, assert) => {
    await open(game);
    assert.ok(!isOff(must(game, "hero")));
    // the module's copy goes (a garbled magic): the page says so ...
    game.memory.poke(BASE, Array.from(blockBytes({ magic: "XXXXXXXX" }).subarray(0, 8)));
    await game.waitFor(() => game.setting("status") === 2, 300);
    await drawn(game);
    assert.equal(must(game, "status").value, 2);
    assert.match(helpOf(must(game, "status")), /Not found in the game's memory \(looking again in \d s\)/);
    // ... and comes back from a game that can't take Hero Mode: its row locks while the page is open
    game.memory.poke(BASE, Array.from(blockBytes({ avail: { 7: 0 } })));
    await game.waitFor(() => game.setting("status") === 1, 600);
    await drawn(game);
    const hero = must(game, "hero");
    assert.ok(isOff(hero), "Hero Mode locked");
    assert.ok(helpOf(hero).endsWith("\n\n" + FIT), helpOf(hero));
    assert.ok(!isOff(must(game, "low_hearts")), "low hearts still open");
    // and unlocks when the game takes it again
    game.memory.poke(BASE, Array.from(blockBytes({ magic: "XXXXXXXX" }).subarray(0, 8)));
    await game.waitFor(() => game.setting("status") === 2, 300);
    game.memory.poke(BASE, Array.from(blockBytes()));
    await game.waitFor(() => game.setting("status") === 1, 600);
    await drawn(game);
    assert.ok(!isOff(must(game, "hero")), "Hero Mode open again");
    assert.ok(!helpOf(must(game, "hero")).includes(FIT));
    assert.deepEqual(game.faults, []);
  } },

  "an older module: the switches it lacks are locked and never written": { fake: true, run: async (game, assert) => {
    await open(game, { count: 10 });
    for (const id of ["aura", "sword_glow", "low_hearts"]) {
      const n = must(game, id);
      assert.ok(isOff(n), `${id} locked`);
      assert.ok(helpOf(n).endsWith("\n\n" + OLDER), `${id}: ${helpOf(n)}`);
    }
    assert.ok(!isOff(must(game, "hero")), "hero is in its 10");
    const before = game.memory.peek(BASE + 16 + 10, 1)[0];
    assert.throws(() => game.setSetting("aura", false), /locked/);
    await game.frames(3);
    assert.equal(game.memory.peek(BASE + 16 + 10, 1)[0], before, "no write past its count");
    game.ui.click(must(game, "hero"));
    await game.frames(3);
    assert.equal(opt(game, "hero"), 1);
  } },

  "the rows are what the player chose: the copy takes them as it is found": { fake: true, run: async (game, assert) => {
    mapGame(game, { opt: { 0: 0, 6: 175, 12: 1 } });
    await connected(game);
    await game.frames(3);
    assert.equal(opt(game, "shield"), 1);
    assert.equal(opt(game, "sprint_speed"), 140);
    assert.equal(opt(game, "low_hearts"), 0);
    assert.ok(game.logs.some((l) => /found the settings block at 0x84eba500 \(32 switches; 3 written\)/.test(l.text)),
      JSON.stringify(game.logs.map((l) => l.text)));
  } },
} satisfies Tests;
