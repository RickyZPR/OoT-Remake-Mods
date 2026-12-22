// The settings block, the game's table, the module's memory, and the entry for each frame of play.
#include "mods.h"

struct settings g_set __attribute__((section(".data.settings"))) = {
    .magic = "OOTMODS1", .version = 1, .count = O_COUNT, .size = sizeof(struct settings), .opt = { OPTIONS_START },
};

struct table g_tab __attribute__((section(".data.table"))) = {
    .magic = "OOTMTAB1", .main_delta = NOMINAL_DELTA, .data = { NOMINAL_DATA },
};

struct state g_st __attribute__((section(".data.state"))) = { .sprint_now = 1.0f, .pad_style = 0xff, .aura_at = -1,
                                                               .shine = -2 };

#define AT(field, place) _Static_assert(__builtin_offsetof(struct state, field) == place, #field)
AT(player, ST_PLAYER);
AT(iface, ST_IFACE);
AT(list, ST_LIST);
AT(ctrl, ST_CTRL);
AT(allowed, ST_ALLOWED);
AT(ocarina, ST_OCARINA);
AT(inside, ST_INSIDE);
AT(hero, ST_HERO);
AT(aiming, ST_AIMING);
AT(aim_lr_h, ST_AIM_LR_H);
AT(aim_ud_h, ST_AIM_UD_H);
AT(aim_lr, ST_AIM_LR);
AT(aim_ud, ST_AIM_UD);
_Static_assert(sizeof(struct settings) == 192, "the settings block keeps its layout");
_Static_assert(__builtin_offsetof(struct settings, opt) == 16, "opt");
_Static_assert(__builtin_offsetof(struct settings, avail) == 112, "avail");
_Static_assert(__builtin_offsetof(struct settings, beat) == 128, "beat");
_Static_assert(O_COUNT <= 96 && F_COUNT <= 16, "no room in the settings block");
_Static_assert(sizeof(struct npad) == 0x28, "npad");
_Static_assert(sizeof(g_st.mbox_last) == sizeof(g_set.opt), "mbox_last");

// The compiler may ask for these.
void *memset(void *to, int value, unsigned long size)
{
    u8 *d = to;
    while (size--)
        *d++ = (u8)value;
    return to;
}

void *memcpy(void *to, const void *from, unsigned long size)
{
    u8 *d = to;
    const u8 *s = from;
    while (size--)
        *d++ = *s++;
    return to;
}

// Longshot 4 lets the script of the mod's page reach main's memory only, and this module is loaded after main: the
// page cannot reach g_set. So a copy of the block is kept where it can, in the rest of main's last page, past the
// end of main's zeroed data (main's MOD0 says where that is; nothing uses the rest of the page, and the page looks
// for the copy there). Each read of a controller hands g_set a switch the page changed in the copy, and the copy
// the rest: a switch the Mods window changed in g_set, the counters and the beat.
// The game reads controllers on more than one thread, and the page reads and writes on the main thread: the copy is
// whole before its magic and its pointer show (a fence before them, a load that waits for the pointer). A page write
// that lands while a read hands the copy the same switch the Mods window changed since the last read is lost; the
// page writes again within a second any switch the copy does not have as its row says.
static struct settings *mailbox_place(void)
{
    u8 *base = MAIN, *mod0 = base + *(u32 *)(base + 4);
    u64 end, at;

    if (*(u32 *)mod0 != 0x30444f4d)                     // "MOD0"
        return 0;
    end = (u64)(mod0 + *(s32 *)(mod0 + 12));            // the end of main's zeroed data
    at = (end + 0x3f) & ~0x3fULL;
    if (at + sizeof(struct settings) > ((end + 0xfff) & ~0xfffULL))
        return 0;                                       // the next page may not be there
    return (struct settings *)at;
}

void mods_mailbox(void)
{
    struct state *s = &g_st;
    struct settings *m = __atomic_load_n(&s->mbox, __ATOMIC_ACQUIRE);
    u32 i;

    if (!m) {
        if (s->mbox_off || !(m = mailbox_place())) {
            s->mbox_off = 1;
            return;
        }
        memcpy(s->mbox_last, g_set.opt, sizeof g_set.opt);
        memcpy((u8 *)m + 8, (u8 *)&g_set + 8, sizeof g_set - 8);
        __atomic_thread_fence(__ATOMIC_RELEASE);        // the magic and the pointer last: no reader takes a half-made copy
        memcpy(m->magic, g_set.magic, sizeof g_set.magic);
        __atomic_store_n(&s->mbox, m, __ATOMIC_RELAXED);
        return;
    }
    for (i = 0; i < sizeof g_set.opt; i++) {
        u8 v = m->opt[i];
        if (v != s->mbox_last[i])
            g_set.opt[i] = v;                           // the page changed it
        else if (v != g_set.opt[i])
            m->opt[i] = v = g_set.opt[i];               // the Mods window did
        s->mbox_last[i] = v;
    }
    memcpy(m->avail, g_set.avail, sizeof g_set.avail);
    m->beat = g_set.beat;
    memcpy(m->stat, g_set.stat, sizeof g_set.stat);
}

// From the routine that steps a scheduler, before it runs. Only the one that runs Link's actions counts: it
// is stepped once a frame while Link is in play, and not in menus or while the game is paused.
void mods_frame(void **scheduler)
{
    struct state *s = &g_st;
    u8 *hero;

    if (!scheduler || *scheduler != GDATA(D_sched_vtable))
        return;
    hero = g_resolve_player(scheduler);
    if (!hero)
        return;
    s->frame++;
    g_set.stat[S_frames]++;
    shield_frame(s, hero);
    swap_frame(s);
    look_frame(s, hero);
}
