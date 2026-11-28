// Dark Link's look, switched while the game runs: the red smoke around Link and the red glow of the Master Sword,
// on, off, or only while his hearts are low, when his hits also take more from enemies (hero.c).
//
// The look's data (OoT Mods' Dark Link) plays the smoke while Link's XLink property OotModsAura is 1, and
// colours the Master Sword's own glow red. The glow is the game's MasterSwordShine, which the Ganon fight
// turns on: the module turns it on only where it is off, and turns off only what it turned on.
#include "mods.h"

static const char aura_name[] = "OotModsAura";
static const char shine_name[] = "MasterSwordShine";

char g_look_names[4096];        // the names in Link's list of properties, one a line (for tests)

static u8 *at(u8 *p, u32 offset)
{
    u8 *v;

    if (!valid(p))
        return 0;
    v = *(u8 **)(p + offset);
    return valid(v) ? v : 0;
}

// A name of the list (its characters, the size of its buffer) is this one.
static u32 same(const u8 *chars, s32 size, const char *name)
{
    for (s32 i = 0; i < size && i < 256; i++) {
        if (chars[i] != (u8)name[i])
            return 0;
        if (!name[i])
            return 1;
    }
    return 0;
}

// Where a property is in an XLink component's list, as the game's setter looks it up: the list at 0x60 has its
// count at 0x18 and a table of names at 0x20, each name a string with its characters at 8 and its buffer's size
// at 0x10. -1: not there.
static s32 prop_index(u8 *comp, const char *name)
{
    u8 *list = at(comp, 0x60), **table;
    s32 count;

    if (!list)
        return -1;
    count = *(s32 *)(list + 0x18);
    table = *(u8 ***)(list + 0x20);
    if (count <= 0 || count > 512 || !valid(table))
        return -1;
    for (s32 i = 0; i < count; i++) {
        u8 *entry = table[i];
        const u8 *chars;
        s32 size;

        if (!valid(entry))
            continue;
        chars = *(const u8 **)(entry + 8);
        size = *(s32 *)(entry + 0x10);
        if (valid(chars) && size > 0 && same(chars, size, name))
            return i;
    }
    return -1;
}

// A property's value, from the effects' half of the component (0x70; the sounds' at 0x78 has the same).
static s32 prop_value(u8 *comp, s32 index)
{
    u8 *half = at(comp, 0x70);
    s32 *values;

    if (!half)
        half = at(comp, 0x78);
    if (!half || index < 0 || index >= 128)
        return -1;
    values = *(s32 **)(half + 0x98);
    return valid(values) ? values[index] : -1;
}

static void set_prop(u8 *comp, const char *name, s32 value)
{
    const char *n = name;

    g_link_set_prop(&comp, &n, value);
}

// For tests: the names in Link's list, once each time the list changes.
static void keep_names(struct state *s, u8 *comp)
{
    u8 *list = at(comp, 0x60), **table;
    u32 used = 0;
    s32 count;

    if (!list || list == s->names_of)
        return;
    s->names_of = list;
    count = *(s32 *)(list + 0x18);
    table = *(u8 ***)(list + 0x20);
    s->names = count > 0 ? (u32)count : 0;
    if (count <= 0 || count > 512 || !valid(table))
        return;
    for (s32 i = 0; i < count; i++) {
        u8 *entry = table[i];
        const u8 *chars = valid(entry) ? *(const u8 **)(entry + 8) : 0;
        s32 size = valid(entry) ? *(s32 *)(entry + 0x10) : 0;

        for (s32 k = 0; valid(chars) && k < size && k < 128 && chars[k] && used + 2 < sizeof(g_look_names); k++)
            g_look_names[used++] = (char)chars[k];
        if (used + 2 < sizeof(g_look_names))
            g_look_names[used++] = '\n';
    }
    g_look_names[used] = 0;
}

// Link's life and the most it can be, in quarter hearts, from his life component. 0: not found.
static u32 life_of(u8 *table, u32 *most)
{
    u8 *comp = at(table, 0x2b8), *resource, *now, *top;
    const u8 *name;

    *most = 0;
    if (!comp || *(u8 **)comp != (u8 *)GDATA(D_life_vtable))
        return 0;
    resource = at(comp, 16);
    if (!resource)
        return 0;
    name = resource + 88;
    if (name[0] != 'P' || name[1] != 'l' || name[2] != 'a' || name[3] != 'y' || name[4] != 'e' || name[5] != 'r' ||
        name[6])
        return 0;
    now = at(comp, 0x1c10);
    top = at(comp, 0x1c18);
    if (!now || !top)
        return 0;
    *most = *(u32 *)(top + 8);
    return *(u32 *)(now + 8);
}

// Life at or under this is low. 0: as the N64 game's beeping (Health_IsCritical): one heart up to 5 hearts,
// one and a half up to 10, two up to 15, then two and three quarters. 1 to 3: that many hearts.
static u32 low_point(u32 most, u32 choice)
{
    if (choice >= 1 && choice <= 3)
        return 4 * choice;
    return most <= 20 ? 4 : most <= 40 ? 6 : most <= 60 ? 8 : 11;
}

// The glow of the sword Link carries: the handle at 0x20 of his equipment component (0x200 of his table) names
// it, as for the game's own routine that makes it glow.
static void sword(struct state *s, u8 *table, u32 want)
{
    u8 *equipment, *comp;
    struct ref r;

    if (!want && !s->sword_own) {           // nothing to put on, nothing to take back
        s->shine = -2;
        return;
    }
    equipment = at(table, 0x200);
    if (!equipment || !g_handle_valid(equipment + 0x20)) {
        s->sword_own = 0;
        s->shine = -1;
        return;
    }
    r = g_handle_resolve(equipment + 0x20);
    comp = at(at(r.actor, 0x270), 0x68);
    if (comp) {
        s32 index = prop_index(comp, shine_name);
        s32 value = index >= 0 ? prop_value(comp, index) : -1;

        if (comp != s->sword_comp) {        // another sword, or the same made again: its glow is the game's
            s->sword_comp = comp;
            s->sword_own = 0;
        }
        s->shine = value;
        if (index < 0) {
            s->sword_own = 0;
        } else if (want && value == 0) {
            set_prop(comp, shine_name, 1);
            s->sword_own = 1;
        } else if (!want && s->sword_own) {
            if (value == 1)
                set_prop(comp, shine_name, 0);
            s->sword_own = 0;
        }
    } else {
        s->shine = -1;
    }
    g_handle_release(&r);
}

void look_frame(struct state *s, u8 *hero)
{
    struct settings *o = &g_set;
    u8 *table = at(at(hero, 0x18), 0x270), *comp;
    u32 low = 0, lows, aura;

    s->look_frames++;
    if (!table)
        return;

    // Link's hearts. The life component is found with Hero Mode's places.
    lows = HAVE(F_rage) && o->opt[O_low_hearts];
    if (HAVE(F_rage)) {
        u32 most, now = life_of(table, &most);

        s->life_cur = now;
        s->life_max = most;
        low = now > 0 && now <= low_point(most, o->opt[O_low_point]);
    }
    s->low = (u8)low;
    s->rage = lows && low ? o->opt[O_rage] : 0;

    if (!HAVE(F_look))
        return;
    comp = at(table, 0x68);
    s->link_comp = comp;
    if (!comp)
        return;
    keep_names(s, comp);
    // The smoke can be switched only where the look's data gives Link the property OotModsAura. A look built with
    // the smoke always on has no such property, nor has a game without the look: nothing to switch then.
    s->aura_at = prop_index(comp, aura_name);
    if (s->aura_at >= 0) {
        aura = o->opt[O_aura] && (!lows || low);
        set_prop(comp, aura_name, (s32)aura);
        s->aura_now = (u8)aura;
    } else {
        s->aura_now = 0;
    }
    // The sword's glow needs the property too: it is the sign that the look's data, which makes the glow red, is
    // the one in the game. Without it the glow would be the game's blue one (on Dark Link v4.2, or with no look),
    // so the module leaves the sword alone, and lets go of a glow it had put on.
    if (HAVE(F_glow))
        sword(s, table, s->aura_at >= 0 && o->opt[O_sword_glow] && (!lows || low));
}
