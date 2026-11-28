// Manual shield, each frame of play: REXCRAFT88's Manual Shield (hero_guard_frame), ported.
//
// The game raises Link's shield whenever he Z-targets. Here it goes up only while the shield's button is held:
// the trampolines in hooks.S keep the game from raising it, and this raises and lowers it.
//
// Aiming the shield, as the N64's crouch did: with the shield up and no target Link stands firm (pad.c shows
// the game no left stick) and the stick tilts the shield, through the two numbers of his animation that the
// game itself tilts it with.
#include "mods.h"

#define PI      3.14159265f
#define EASE    0.3f        // how much of the way to where the stick points the tilt goes in a frame
#define DEAD    6000        // a stick's axis nearer its middle than this, of 32767, is in the middle

// The hero's actions the shield is aimed in (the numbers the game gives them). In his first slot:
#define GUARD_STAND 0x41    // standing as he does with something targeted, or with the shield's button down
#define GUARD_WALK  0x42    // walking so
#define GUARD_DUCK  0x0c    // young Link under the Hylian Shield
// and in his second, where the first two say nothing of a shield:
#define SHIELD_HELD 0x39    // the shield is up
#define SHIELD_MOVE 0x3a    // it is coming up or going down

static u8 *at(u8 *p, u32 offset)
{
    return *(u8 **)(p + offset);
}

// The sine of an angle in radians.
static f32 sine(f32 a)
{
    f32 q;

    if (!(a > -64.0f && a < 64.0f))     // not an angle
        return 0;
    while (a > PI)
        a -= 2 * PI;
    while (a < -PI)
        a += 2 * PI;
    if (a > PI / 2)
        a = PI - a;
    else if (a < -PI / 2)
        a = -PI - a;
    q = a * a;
    return a * (1 + q * (-1.0f / 6 + q * (1.0f / 120 - q * (1.0f / 5040))));
}

// A stick's axis as -1 to 1.
static f32 axis(s32 v)
{
    s32 a = v < 0 ? -v : v;

    if (a <= DEAD)
        return 0;
    if (a > 32767)
        a = 32767;
    a -= DEAD;
    return (f32)(v < 0 ? -a : a) / (f32)(32767 - DEAD);
}

static f32 within(f32 v)
{
    if (!(v > -1.0f))                   // or not a number
        return -1.0f;
    return v > 1.0f ? 1.0f : v;
}

static f32 ease(f32 now, f32 to)
{
    f32 d = to - now;

    if (d > -0.01f && d < 0.01f)
        return to;
    return now + d * EASE;
}

// A number the game keeps about the controller: the hero's state object points at each of them.
static u32 input(u8 *hero, u32 offset, f32 *out)
{
    f32 *p = *(f32 **)(hero + offset);

    if (!valid(p))
        return 0;
    *out = *p;
    return 1;
}

// The stick as Link's own right and forward, whichever way the camera looks: the N64 turned it the same way.
// The game keeps the direction the stick points at in the world (an angle; with the stick let go, where the
// camera looks) and the stick's own angle. The last column of the actor's rotation is where Link faces.
static void turn(u8 *hero, u8 *actor, f32 x, f32 y, f32 *right, f32 *forward)
{
    f32 world, own, fx, fz, cx, cz, c, n, size;

    *right = x;
    *forward = y;
    if (!input(hero, 0x90, &world) || !input(hero, 0x80, &own))
        return;
    fx = *(f32 *)(actor + 0x330);
    fz = *(f32 *)(actor + 0x348);
    size = fx * fx + fz * fz;
    if (!(size > 0.5f && size < 1.5f))  // he is not upright, or this is not his rotation
        return;
    cx = sine(world - own);             // where the camera looks
    cz = sine(world - own + PI / 2);
    c = fz * cz + fx * cx;              // the cosine of Link's facing less the camera's, and the sine
    n = fx * cz - fz * cx;
    *right = x * c + y * n;
    *forward = y * c - x * n;
}

// Which of the animation's numbers has this name, or -1.
static s32 number_named(u8 *iface, const char *name)
{
    return (*(s32 (**)(void *, const char **))(*(u8 **)iface + 0x2f8))(iface, &name);
}

static void set_number(u8 *iface, s32 which, f32 value)
{
    (*(void (**)(void *, s32, f32))(*(u8 **)iface + 0x80))(iface, which, value);
}

// The tilt goes to where the stick points while Link stands firm, and back to the middle when he no longer
// does. The game sets the two numbers every frame itself: while s->aiming is set, hooks.S makes those ours too.
// Returns whether Link stands firm: he does not where the animation has no such numbers to steer.
//
// Which two numbers they are is asked of each animation, and again each time Link takes his stand (`anew`):
// one that was not ready may be by now, and another may have come to the same address.
static u32 aim(struct state *s, u8 *hero, u8 *actor, u8 *iface, u32 firm, u32 anew)
{
    f32 lr = 0, ud = 0;

    if (s->aim_for != iface || anew) {
        if (s->aim_for != iface)
            s->aim_lr = s->aim_ud = 0;
        s->aim_lr_h = number_named(iface, "ShieldAimDirRatioLR");
        s->aim_ud_h = number_named(iface, "ShieldAimDirRatioUD");
        s->aim_for = iface;
    }
    if (s->aim_lr_h < 0 || s->aim_ud_h < 0)
        return 0;
    if (firm) {
        turn(hero, actor, axis(s->stick_x), axis(s->stick_y), &lr, &ud);
        if (g_set.opt[O_aim_pull])      // the N64's way: the stick pulled back raises the shield
            ud = -ud;
    }
    s->aim_lr = ease(s->aim_lr, within(lr));
    s->aim_ud = ease(s->aim_ud, within(ud));
    if (!firm && s->aim_lr == 0 && s->aim_ud == 0)
        return 0;                       // back in the middle: the numbers are the game's again
    s->aiming = 1;
    set_number(iface, s->aim_lr_h, s->aim_lr);
    set_number(iface, s->aim_ud_h, s->aim_ud);
    return firm;
}

static void run(struct state *s, u8 *hero)
{
    u8 *actor, *table, *p, *iface, *component, *equipment;
    u32 allowed = s->guard != 0, firm, was = s->planted, *flags;

    s->iface = 0;
    s->planted = s->aiming = 0;         // until aim() says otherwise, below
    actor = at(hero, 0x18);
    if (!actor)
        return;
    table = at(actor, 0x270);
    if (!table)
        return;
    p = at(table, 0x40);                // the animation, and through it the object that takes its switches
    if (!p)
        return;
    p = at(p, 0x18);
    if (!p)
        return;
    p = at(p, 0x18);
    if (!p)
        return;
    iface = at(p, 0x40);
    s->iface = iface;
    component = g_get_guard_component(actor);
    if (!component)
        return;

    s->allowed = (u8)allowed;
    flags = (u32 *)(hero + 0xe50);
    if (allowed)
        *flags |= 0x80100;
    else
        *flags &= ~0x80000u;
    flags = (u32 *)(component + 0x24);
    if (allowed)
        *flags |= 0x20;
    else
        *flags &= ~0x20u;
    if (iface)                          // switch 14 of the animation: the guard is up
        (*(void (**)(void *, u32, u32))(*(u8 **)iface + 0x88))(iface, 14, allowed);
    if (allowed && !s->was_allowed) {   // just raised: the shield comes off Link's back
        equipment = at(table, 0x200);
        if (equipment)
            g_draw_equipment(equipment, 4);
        g_set.stat[S_shield]++;
    }
    s->was_allowed = (u8)allowed;

    // Standing firm: the button is held, nothing is targeted, and Link holds his shield up on the ground (he
    // is not jumping, climbing, swimming or riding with the button down, and he has a shield to hold up).
    if (!iface || !HAVE(F_aim))
        return;
    firm = g_set.opt[O_crouch] && allowed && !s->targeting && at(table, 0x188) &&
           (g_in_action(hero, GUARD_DUCK, 0) ||
            ((g_in_action(hero, GUARD_STAND, 0) || g_in_action(hero, GUARD_WALK, 0)) &&
             (g_in_action(hero, SHIELD_HELD, 1) || g_in_action(hero, SHIELD_MOVE, 1))));
    s->planted = (u8)aim(s, hero, actor, iface, firm, firm && !was);
}

void shield_frame(struct state *s, u8 *hero)
{
    u32 on = HAVE(F_shield) && g_set.opt[O_shield];

    if (!on) {
        if (!s->player)
            return;
        s->guard = 0;                   // just switched off: once more, to lower the shield
    }
    s->player = hero;
    run(s, hero);
    if (!on) {                          // and the game has its own way again
        s->player = 0;
        s->iface = 0;
        s->allowed = s->was_allowed = 0;
        s->aiming = s->planted = 0;
        s->aim_lr = s->aim_ud = 0;
    }
}
