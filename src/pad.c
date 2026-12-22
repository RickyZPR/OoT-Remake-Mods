// Each read of a controller, after the system has filled in the states. p[0] is the newest.
//
// Nothing here acts on the game: buttons are taken from it or handed to it, and what the frame should do is
// left in the state for mods_frame. Times are counted in frames of play, never in reads: the game reads the
// controller more than once a frame, and goes on reading it while it is paused. The one exception is how long
// the frames have stood still, which is taken from the system's counter: a hit stop is not a menu.
#include "mods.h"

#define HOLD_FRAMES 20      // quick swap's button held this long remembers the item
#define TAP_FRAMES  15      // on the sprint button, a press on the run still swaps if it was shorter than this
#define STOPPED     8       // more reads than this with no new frame: paused or in a menu (see below)
#define ASK_FRAMES  8       // a menu stops the frames within this many of its button (1 to 4 on Longshot)
#define STOP_READS  3000    // this many reads with no new frame: in a menu, whatever the counter says

// The frames stand still in a menu, but also in a hit stop and while Link is knocked back (up to 0.9 s on
// Longshot), and there the controls must stay as in play: an L pressed while Link is hit and still held when
// play goes on would reach the game as L, and open its item menu. So a stop is taken for a menu at once (after
// STOPPED reads) only if a button that opens one reached the game in play just before it (Plus, Minus, the game's
// R for the item selector, its L for the item menu); any other stop only after STOP_MS. Counted at 31.25 MHz (the counter
// of Longshot and of the emulators; Longshot's CNTFRQ says 19.2, so it is not asked); a 19.2 MHz counter would
// make it 1.6 times longer. A gap between two reads counts as GAP_MS at most: the game was held up (a shader
// built, say), and that is not time in the stop.
#define STOP_MS     1500
#define GAP_MS      50
#define TAP_MS      100     // quick swap's button held across a stop that is play: let go later than this, no tap
#define PLAY_MS     50      // a frame of play is shorter than this (Longshot about 6 ms, an emulator 33)
#define TICKS_MS    31250u
#define STOP_TICKS  (TICKS_MS * STOP_MS)
#define GAP_TICKS   (TICKS_MS * GAP_MS)
#define TAP_TICKS   (TICKS_MS * TAP_MS)
#define PLAY_TICKS  (TICKS_MS * PLAY_MS)
#define MENU_BUTTONS (B_PLUS | B_MINUS | B_L | B_R)

_Static_assert((u64)TICKS_MS * STOP_MS + GAP_TICKS < 0xffffffffu, "the stop's time fits in still");

static const u16 shield_buttons[] = { BUTTONS_shield_button };
static const u16 swap_buttons[] = { BUTTONS_swap_button };
static const u16 sprint_buttons[] = { BUTTONS_sprint };
static const u16 remap_to[] = { BUTTONS_remap_a };     // (every row of the button layout has this list)

_Static_assert(O_remap_down == O_remap_a + 15, "the button layout's rows are in the order of the buttons");

#define PICK(list, at) ((at) < COUNT(list) ? (list)[at] : (list)[0])

// The system's counter, as the game's own clock reads it. The host test brings its own TICKS().
#ifndef TICKS
static u64 ticks(void)
{
    u64 t;

    __asm__ volatile("mrs %0, cntpct_el0" : "=r"(t));
    return t;
}
#define TICKS() ticks()
#endif

// The button layout: each of the 16 buttons is handed on as the job set for it (or as nothing). What comes after
// (the game, and the mods below) sees a controller with its buttons moved.
static u64 layout(u64 b, u32 on)
{
    u64 out;

    if (!on)
        return b;
    out = b & ~(u64)0xffff;
    for (u32 i = 0; i < 16; i++)
        if (b >> i & 1) {
            u32 at = g_set.opt[O_remap_a + i];

            out |= at < COUNT(remap_to) ? remap_to[at] : 1u << i;
        }
    return out;
}

static void strip(struct npad *p, u32 count, u64 bits)
{
    for (u32 i = 0; i < count; i++)
        p[i].buttons &= ~bits;
}

static u32 centred(s32 v)
{
    return v > -8000 && v < 8000;
}

// The shield's button and ZL change places: the mod listens to ZL, and the game gets the other's job on ZL.
static u64 exchange(u64 b, u32 with)
{
    u64 zl = b & B_ZL, other = b & with;

    if (with == B_ZL)
        return b;
    b &= ~(u64)(B_ZL | with);
    if (zl)
        b |= with;
    if (other)
        b |= B_ZL;
    return b;
}

// Sprint and quick swap on one button. The game is not shown it. Let go before HOLD_FRAMES: a swap. Held that
// long standing still: the item is remembered. Held with the stick pushed: a sprint, which remembers nothing,
// and letting go of it swaps only if it was a tap. A stop that is still play is not counted in frames, so once
// one has gone by while the button is down, letting go is a tap only within TAP_MS of going down, on the
// counter (the time before the stop counts too, every gap cut short); held on, it remembers as in play.
static void shared_button(struct state *s, struct npad *p, u32 count, u32 bit)
{
    u32 now = (u32)p[0].buttons, down = (now & bit) != 0;

    strip(p, count, bit);
    if (down && !s->btn_down) {
        s->btn_since = s->frame;
        s->btn_still = s->still;
        s->btn_done = 0;
        s->btn_moved = 0;
        s->btn_stop = 0;
    }
    if (s->stale > STOPPED)
        s->btn_stop = 1;
    if (now & B_R)                          // the item selector is open: this press is not ours
        s->btn_done = 1;
    if (down) {
        s64 x = p[0].lx, y = p[0].ly;

        if (x * x + y * y > 9000LL * 9000LL)
            s->btn_moved = 1;
        if (!s->btn_done && !s->btn_moved && s->frame - s->btn_since >= HOLD_FRAMES) {
            s->btn_done = 1;
            s->event = 2;
        }
    } else if (s->btn_down && !s->btn_done && (!s->btn_moved || s->frame - s->btn_since < TAP_FRAMES) &&
               !(s->btn_stop && s->still - s->btn_still > TAP_TICKS)) {
        if (s->event != 2)                  // a remember the game has not had yet stays; the tap is dropped
            s->event = 1;
    }
    s->btn_down = (u8)down;
}

// Quick swap on a button of its own (after favorite_raw of OoT Quick Item, the project this one grew from).
// Across a stop, letting go is a tap only within TAP_MS, as for the shared button above. While the item selector
// is open the button is followed but does nothing, so letting go of the selector with it still down starts nothing.
static void swap_button(struct state *s, struct npad *p, u32 count, u32 bit)
{
    u32 now = (u32)p[0].buttons, held;

    if (!bit) {                             // off: nothing pending, nothing held
        s->event = 0;
        s->fav_last = s->fav_fired = 0;
        return;
    }
    held = (now & bit) != 0;
    if (held && !s->fav_last) {
        s->fav_press = s->frame;
        s->fav_still = s->still;
        s->fav_fired = 0;
        s->fav_stop = 0;
    }
    if (s->stale > STOPPED)
        s->fav_stop = 1;
    if (now & B_R)                          // the item selector is open: this press is not ours
        s->fav_fired = 1;
    if (held && !s->fav_fired && s->frame - s->fav_press >= HOLD_FRAMES) {
        s->event = 2;
        s->fav_fired = 1;
    }
    if (!held && s->fav_last && !s->fav_fired && !(s->fav_stop && s->still - s->fav_still > TAP_TICKS)) {
        if (s->event != 2)                  // a remember the game has not had yet stays; the tap is dropped
            s->event = 1;
    }
    s->fav_last = (u8)held;
    strip(p, count, bit);
}

// Manual shield (REXCRAFT88's hero_controls_raw): ZL is the shield, and L Z-targets for as long as it is held.
// An L still down from a menu or the ocarina starts nothing until it is pressed again. In play the game gets ZL
// while either is wanted, and never L.
static void shield_controls(struct state *s, struct npad *p, u32 count, u32 on)
{
    u32 now = (u32)p[0].buttons, guard, l;

    if (!on) {
        s->l_prev = s->targeting = s->guard = 0;
        return;
    }
    guard = (now & B_ZL) != 0;
    l = (now & B_L) != 0;
    strip(p, count, B_L | B_ZL);
    s->targeting = (u8)(l && (s->targeting || !s->l_prev));
    s->l_prev = (u8)l;
    s->guard = (u8)guard;
    if (s->targeting || guard)
        for (u32 i = 0; i < count; i++)
            p[i].buttons |= B_ZL;
}

// Standing firm behind the shield (shield.c says when, a frame behind): the left stick tilts the shield, and
// the game is shown none of it, so Link stays where he is. Letting go of the button gives it back at once.
static void stand_firm(struct state *s, struct npad *p, u32 count, u32 on)
{
    s->stick_x = p[0].lx;
    s->stick_y = p[0].ly;
    if (!on || !s->planted || !s->guard || s->targeting)
        return;
    for (u32 i = 0; i < count; i++)
        p[i].lx = p[i].ly = 0;
}

// Every button is the game's for now. What is held is taken as dealt with, so that nothing fires afterwards;
// the shield's button alone keeps its meaning, so that a shield held up stays up, and Z-targeting goes on only
// while L stays down.
static void hands_off(struct state *s, u64 seen, u32 shield)
{
    s->l_prev = (seen & B_L) != 0;
    s->targeting = s->targeting && s->l_prev;
    s->guard = shield && (seen & B_ZL) != 0;
    s->btn_down = s->btn_done = 1;
    s->fav_last = s->fav_fired = 1;
    s->sprint_held = 0;
}

// What the game was handed: a button that opens a menu, newly down in any of the states (the game may look at
// each), means the stop that follows is that menu. One held on from before is not asked again, and in a menu or
// the ocarina (can_ask 0) nothing asks. Pressed within as many reads as the last frame of play had, it asks at
// once. Later than that the frames may already stand still: it asks once play goes on, and only if its frame
// turns out to be one of play (see mods_pad).
static void note_menu_buttons(struct state *s, const struct npad *p, u32 count, u32 can_ask)
{
    u32 sent = 0;

    for (u32 i = 0; i < count; i++)
        sent |= (u32)p[i].buttons;
    sent &= MENU_BUTTONS;
    if (can_ask && (sent & ~(u32)s->sent)) {
        if (s->stale <= s->last_stale) {
            s->asked = 1;
            s->asked_at = s->frame;
        } else {
            s->asked_late = 1;
        }
    }
    s->sent = (u16)sent;
}

void mods_pad(struct npad *p, u32 count, u32 id, u32 style)
{
    struct state *s = &g_st;
    struct settings *o = &g_set;
    u32 now, shield, sprint, swap, with, remap;
    u64 t, gap;

    o->beat++;
    mods_mailbox();                         // first: the switches the page changed count from this read on
    s->hero = HAVE(F_hero) && o->opt[O_hero];
    if (!p || count == 0 || count > 64 || (id != 0 && id != 0x20) || style > 4)
        return;
    o->stat[S_pads]++;
    o->stat[S_dual + style]++;
    now = (u32)p[0].buttons;

    // The game reads player 1's controller and the console's own, each in more than one style, and only one
    // of those has anything. The one in use is the last that had a button down or a stick pushed; the reads of
    // the others are left as they came.
    if (id != s->pad_id || style != s->pad_style) {
        if (!(now & 0xffff) && centred(p[0].lx) && centred(p[0].ly) && centred(p[0].rx) && centred(p[0].ry))
            return;
        s->pad_id = id;
        s->pad_style = (u8)style;
    }
    t = TICKS();
    gap = t - s->read_at;                   // a counter that went back gives a huge gap: cut short below
    s->read_at = t;
    if (s->frame != s->seen) {
        // Play goes on. The ask ends with a stop (its menu, or a hit stop that came first and was taken for it),
        // or when ASK_FRAMES went by and no menu came. A button that asked late asks now, if its frame was one
        // of play (no stop, and shorter than PLAY_MS): in play a menu stops the frames 1 to 4 frames after its
        // button. In a hit stop or a knock-back the game opens it inside that same stop (tried in the game), so
        // nothing is asked after one: that stop goes on counting as play until STOP_MS, and a knock-back that
        // comes right after a hit stop is play. Only a frame of play says how many reads ask at once; after any
        // other (a hit stop on the emulators is too few reads to be a stop) only the frame's first read does.
        // A hit stop too short to tell from a frame of play (STOPPED reads or fewer, under PLAY_MS) is taken for
        // one: a button that opens a menu, pressed in it or in as many reads after it, asks, and the knock-back
        // that follows is taken for its menu.
        // The sprint and quick swap buttons' time held goes on across the frame: still starts again from 0, so
        // what it had is taken off where they went down.
        u32 stop = s->stale > STOPPED, last = s->still + (u32)(gap < GAP_TICKS ? gap : GAP_TICKS);
        u32 play = !stop && last < PLAY_TICKS;

        if (stop || s->frame - s->asked_at > ASK_FRAMES)
            s->asked = 0;
        if (s->asked_late && play) {
            s->asked = 1;
            s->asked_at = s->frame;
        }
        s->last_stale = play ? (u8)s->stale : 0;
        s->asked_late = 0;
        s->btn_still -= last;
        s->fav_still -= last;
        s->seen = s->frame;
        s->stale = 0;
        s->still = 0;
    } else {
        if (s->stale < STOP_READS)
            s->stale++;
        if (s->still <= STOP_TICKS)
            s->still += (u32)(gap < GAP_TICKS ? gap : GAP_TICKS);
    }

    shield = HAVE(F_shield) && o->opt[O_shield];
    sprint = HAVE(F_sprint) ? PICK(sprint_buttons, o->opt[O_sprint]) : 0;
    swap = HAVE(F_swap) && o->opt[O_swap] ? PICK(swap_buttons, o->opt[O_swap_button]) : 0;
    with = shield ? PICK(shield_buttons, o->opt[O_shield_button]) : B_ZL;
    if (with == swap)
        with = B_ZL;
    remap = HAVE(F_remap) && o->opt[O_remap];

    // While the ocarina is played every button is a note: nothing is touched. With the button layout on, a
    // button still down from play goes on doing its job there until it is let go, so that it plays no note.
    if (s->ocarina) {
        if (!s->ocarina_seen) {
            s->ocarina_seen = 1;
            o->stat[S_ocarina]++;
        }
        if (remap) {
            for (u32 i = 0; i < count; i++) {
                u64 b = p[i].buttons, old = b & s->held;

                p[i].buttons = (b & ~(u64)s->held) | layout(old, 1);
            }
            s->held &= now;
            s->fresh = now & ~s->held & 0xffff;
        } else {
            s->held = 0;
        }
        hands_off(s, exchange(layout(now, remap), with), 0);
        s->targeting = 0;
        note_menu_buttons(s, p, count, 0);
        return;
    }
    s->ocarina_seen = 0;

    // While the game is paused, in a menu or showing a scene, a button pressed there is the game's, as it is
    // (L and R turn the pages of the pause menu). One that was down before goes on being what it was in play
    // until it is let go: R, held, keeps the item selector open. A hit stop, or Link knocked back, is still
    // play: an L pressed there Z-targets, and does not open the game's item menu when play goes on.
    if (s->stale > STOPPED && (s->asked || s->still > STOP_TICKS || s->stale >= STOP_READS)) {
        u64 taken = (shield ? B_L | B_ZL : 0) | swap;

        s->aiming = 0;                      // no frame of play comes: the animation's numbers are the game's

        for (u32 i = 0; i < count; i++) {
            u64 b = p[i].buttons, old = b & s->held;

            p[i].buttons = (b & ~(u64)s->held) | (exchange(layout(old, remap), with) & ~taken);
        }
        s->held &= now;
        if (remap)                          // pressed here: in play it does nothing until it is let go
            s->fresh = now & ~s->held & 0xffff;
        hands_off(s, exchange(layout(now, remap), with), shield);
        note_menu_buttons(s, p, count, 0);
        return;
    }
    s->held = now;

    // The button layout comes first: the mods below see the buttons moved. A button pressed in a menu or the
    // ocarina (it may have closed it) does nothing until it is let go, so that it does not start another job.
    if (remap) {
        s->fresh &= now;
        for (u32 i = 0; i < count; i++)
            p[i].buttons = layout(p[i].buttons & ~(u64)s->fresh, 1);
        now = (u32)p[0].buttons;
    } else {
        s->fresh = 0;
    }

    if (with != B_ZL) {
        for (u32 i = 0; i < count; i++)
            p[i].buttons = exchange(p[i].buttons, with);
        now = (u32)p[0].buttons;
    }
    s->sprint_held = (now & sprint) != 0;
    if (sprint && sprint == swap) {
        shared_button(s, p, count, sprint);
        s->fav_last = s->fav_fired = 1;
    } else {
        s->btn_down = s->btn_done = 1;
    }
    shield_controls(s, p, count, shield);
    stand_firm(s, p, count, shield && HAVE(F_aim) && o->opt[O_crouch]);
    if (!(sprint && sprint == swap))
        swap_button(s, p, count, swap);
    note_menu_buttons(s, p, count, 1);
}
