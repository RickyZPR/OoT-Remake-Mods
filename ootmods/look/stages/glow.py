# Look stage glow: the Master Sword's glow turns red; "always" keeps it on all the time. Part of OoT Remake Mods.
"""Stage 11 (design sections 2.1 and 6.3; recipe probe/build_probe S5, probe/flare S5b, S6).

Weapon_Sword_Master vsetb (decompressed, same size): the ordered patch sets of opts.glow_sets, each guarded by the
sha256 of its input (an unknown input raises LookError; append new sets at the end of SETS):
  s5     the 36 colour literals of the VSGanonSecondHalf emitters (colour0 / colour1 pairs and the two point-light
         colours) become (M, 0.12 M, 0.10 M, a), M = the colour's brightest channel; the 52 listed shader
         immediates that carry those colours get the same rule per channel (M x 0.11 for one shared by G and B;
         45 of them change)
  flare  the Flare_Apeature_01 flash: 2 vertex-shader instruction words, so its colour0 / colour1 green follow
         red x 0.12 / x 1.8 like the other lens emitters
  slash  the streak of each swing (emitter Glow_2Layer): its pixel shader makes its own colour and reads no emitter
         colour, so s5 cannot reach it; 6 words of its clamp block make that colour (M, 0.12 M, 0.10 M) with
         M = max(R, G, B) in [0, 100] (probe 4, seen red in the game)
glow always, S6: in Pack/Actor/Weapon_Sword_Master.pack.zs, AI/Weapon_Sword_Master.root.ainb node
QuerySelectS32ByBool gets FalseValue 1 (= its TrueValue), so the glow property is 1 whatever the game state says.
Same size, patched in place inside the pack.
"""
import hashlib
import struct

from ..lib import sarc
from ..lib.ainb import Ainb, AinbError, set_input
from ..lib.vfx3 import Ptcl, PtclError, LITERAL, SASS_IMM_OPS, sass_op
from ..lib.vsetb import Vsetb, VsetbError
from ..stage import PACK_SWORD_MASTER, LookError

NAME = "glow"
VSETB = "Effect/Weapon_Sword_Master.Nin_Ounce_NVN2.vsetb.byml.zs"
INPUTS = (VSETB, PACK_SWORD_MASTER)
NEEDS = ()

# decompressed sha256 of each set's input: s5 takes the game's file, flare the s5 result, slash the flare result
SHA_VANILLA = "a1cd22ba319909f8850f152d3e3936a8239bb3b581496557ef2c64cc1645ae23"
SHA_S5 = "4fd82cd7fa467b4ebad0b7310045a2649c7c3ddb032b89e1bb2c538607507c71"
SHA_FLARE = "f3c33da588d0a7e2d0803fc951ad20955068ecea965cbdd548f5e13dcdad265b"

# ---------------------------------------------------------------- s5
RED = (1.0, 0.12, 0.10)
RED_GB = 0.11            # one immediate feeds both G and B (the colour had G == B): the mean of 0.12 and 0.10
ESET_KEY = "VSGanonSecondHalf"
LIT_KIND = 9
POINT_FIELD = 0x68
# the colour literals the rule must find (decompressed offsets of the float4): no more, no less
EXPECTED_LITS = {0x3600, 0x3620, 0x6e90, 0x6eb0, 0xa7e8, 0xa808, 0xe3b0, 0xe3d0, 0x11dd8, 0x11df8, 0x24908, 0x24928,
                 0x43ff8, 0x44018, 0x47880, 0x478a0, 0x4b1b0, 0x4b1d0, 0x4eb28, 0x4eb48, 0x525e8, 0x52608, 0x56088,
                 0x560a8, 0x6c388, 0x6c3a8, 0x6fe30, 0x6fe50, 0x738d8, 0x738f8, 0x78d00, 0x78d20, 0x80758, 0x80778,
                 0x41fc8, 0x76cd0}
# shader immediates (PtclBin offset of the 32-bit immediate, PtclBin offset of the colour literal record whose
# channel it carries, channel); the immediate must be bit-equal to that channel before the change
_A0, _A1, _B0, _B1, _C0, _C1 = 0x025f0, 0x02610, 0x05e80, 0x05ea0, 0x097d8, 0x097f8
_D0, _D1, _E0, _E1, _F0, _F1 = 0x4db18, 0x4db38, 0x46870, 0x46890, 0x10dc8, 0x10de8
_L0, _L0c1, _L1, _L1c1 = 0x6b378, 0x6b398, 0x6ee20, 0x6ee40
SHADER_SITES = (
    (0x100f84, _A0, "R"), (0x100d44, _A0, "GB"), (0x100fa4, _A1, "R"), (0x100ff4, _A1, "G"), (0x100fb4, _A1, "B"),
    (0x0d12f4, _B0, "R"), (0x0d1274, _B0, "GB"), (0x0d1364, _B1, "R"), (0x0d1374, _B1, "G"), (0x0d1324, _B1, "B"),
    (0x0d57b4, _C0, "R"), (0x0d5744, _C0, "GB"), (0x0d58e4, _C1, "R"), (0x0d5904, _C1, "G"), (0x0d5914, _C1, "B"),
    (0x0da484, _C0, "R"), (0x0da4c4, _C0, "GB"), (0x0da4a4, _C1, "R"), (0x0da4b4, _C1, "G"), (0x0da054, _C1, "B"),
    (0x0e7984, _D0, "R"), (0x0e7944, _D0, "GB"), (0x0e6b44, _D1, "R"), (0x0e6b54, _D1, "G"), (0x0e6b34, _D1, "B"),
    (0x0e2634, _E0, "R"), (0x0e2324, _E0, "GB"), (0x0e2684, _E1, "R"), (0x0e2674, _E1, "G"), (0x0e2694, _E1, "B"),
    (0x0dbbb4, _F0, "R"), (0x0db934, _F0, "GB"), (0x0db9a4, _F1, "R"), (0x0dbb94, _F1, "G"), (0x0dbbc4, _F1, "B"),
    (0x0f6804, _L0, "R"), (0x0f67a4, _L0, "G"), (0x0f6814, _L0, "B"), (0x0f6824, _L0c1, "R"), (0x0f6834, _L0c1, "G"),
    (0x0f6864, _L0c1, "B"),
    (0x0fb3c4, _L0, "R"), (0x0fb424, _L0, "G"), (0x0fb534, _L0, "B"), (0x0fb624, _L0c1, "R"), (0x0fb654, _L0c1, "G"),
    (0x0fb5f4, _L0c1, "B"),
    # Flare_Apeature_01: colour0 G is 1.0, the compiler dropped the x1.0, so it has no immediate (set flare)
    (0x0fa1c4, _L1, "R"), (0x0fa334, _L1, "B"), (0x0fa484, _L1c1, "R"), (0x0fa434, _L1c1, "G"), (0x0fa3d4, _L1c1, "B"),
)
SHADER_BLOB = (0x88000, 0x88000 + 580936)      # PtclBin range of the graphics-program blob

# ---------------------------------------------------------------- flare
# PtclBin offset -> new 16-byte SASS instruction (control bits kept):
#   FMUL R17, R24, 0.12   colour0.G = base.R x 0.12      FMUL R13, R24, 1.8   colour1.G = base.R x 1.8
FLARE_WORDS = {0xfa210: "207811188fc2f53d0000410000e41f00", 0xfa430: "20780d186666e63f0000410000e24f00"}

# ---------------------------------------------------------------- slash
# Glow_2Layer of eset Wpn_Sword_Slash_VSGanonSecondHalf_00 draws with graphics program 6111336209729515598 = BNSH
# blob 1 variation 37; no other program shares its two shader ranges (PtclBin offsets), whose sha256 must still be the
# game's. Registers after the clamp: R7 red, R1 green, R0 blue. A stall count changes only where a new back-to-back
# dependency needs 4 cycles.
SLASH_STAGES = (((0x10ab00, 0x10bf00), "a6e0b83bb7aae7a8effc3245d9edb2461d71737e902f59add3969772f8f73429"),   # vertex
                ((0x10bf00, 0x10e500), "648f096a521e25be8f5b9220f30235a60662898c86be2f8d19cf9d0b29dd90be"))   # pixel
# PtclBin offset -> (old 16-byte SASS instruction, new one)
SLASH_WORDS = {
    0x10d0a0: ("097207ff070000000000810700c40f00", "09720707010000000000810700c40f00"),   # R7 = max(R7, R1)
    0x10d100: ("097201ff010000000000810700e40f00", "09720707140000000000810700e80f00"),   # R7 = max(R7, R20), stall 4
    0x10d110: ("097807070000c8420000810300e20f00", "097807070000c8420000810300e80f00"),   # R7 = min(R7, 100), stall 4
    0x10d130: ("097801010000c8420000810300c60f00", "09720707ff0000000000810700c60f00"),   # R7 = max(R7, 0): red = M
    0x10d170: ("097200ff140000000000810700c80f00", "20780007cdcccc3d0000410000c80f00"),   # R0 = R7 x 0.10: blue
    0x10d180: ("097800000000c8420000810300e20f00", "207801078fc2f53d0000410000e20f00"),   # R1 = R7 x 0.12: green
}

# ---------------------------------------------------------------- S6
AINB = "AI/Weapon_Sword_Master.root.ainb"
AINB_NODE = "QuerySelectS32ByBool"
AINB_NODE_INDEX = 4
AINB_INPUT = "FalseValue"


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def select_colour_literals(d):
    """[(eset, emitter, kind, field, decompressed offset of the float4, (r, g, b, a))] of the VSGanonSecondHalf
    colour literals, and the Vsetb"""
    V = Vsetb(d)
    p = V.ptcl()
    P = Ptcl(p)
    sel = []
    for e in P.esets():
        en = e["name"] or ""
        if ESET_KEY not in en:
            continue
        for em in e["emitters"]:
            emn = P.emitter(em)["name"] or ""
            lits = [(k, off, V.ptcl_off + at, v) for k, off, at, v in P.literals(em)]
            if emn.startswith("Pointlight"):
                sel += [(en, emn) + l for l in lits if l[0] == LIT_KIND and l[1] == POINT_FIELD and min(l[3][:3]) >= 0]
                continue
            cand = [l for l in lits if l[0] == LIT_KIND and l[1] != 0 and min(l[3][:3]) >= 0]
            for a, b in zip(cand, cand[1:]):
                if b[1] == a[1] + 8:
                    sel += [(en, emn) + a, (en, emn) + b]
                    break
    return sel, V


def set_s5(d):
    sel, V = select_colour_literals(d)
    got = {s[4] for s in sel}
    if got != EXPECTED_LITS or len(sel) != len(EXPECTED_LITS):
        raise LookError("glow: %s: colour literals differ from the expected set (%s)"
                        % (VSETB, sorted(hex(o) for o in got ^ EXPECTED_LITS)[:6]))
    nd = bytearray(d)
    allowed = set()
    for s in sel:
        v = s[5]
        m = max(v[:3])
        struct.pack_into("<4f", nd, s[4], m * RED[0], m * RED[1], m * RED[2], v[3])
        allowed.update(range(s[4], s[4] + 12))
    po = V.ptcl_off
    seen = set()
    for imm, rec, ch in SHADER_SITES:
        if not (SHADER_BLOB[0] <= imm - 4 and imm + 12 <= SHADER_BLOB[1] and (imm - SHADER_BLOB[0]) % 16 == 4):
            raise LookError("glow: shader site %#x not an instruction immediate" % imm)
        if imm in seen:
            raise LookError("glow: shader site %#x listed twice" % imm)
        seen.add(imm)
        if sass_op(d, po + imm) not in SASS_IMM_OPS:
            raise LookError("glow: %s: shader site %#x is not FMUL / MOV / UMOV" % (VSETB, imm))
        col = struct.unpack_from("<3f", d, po + rec + 16)
        for k in {"R": [0], "G": [1], "B": [2], "GB": [1, 2]}[ch]:
            if d[po + imm:po + imm + 4] != d[po + rec + 16 + 4 * k:po + rec + 20 + 4 * k]:
                raise LookError("glow: %s: shader site %#x does not hold channel %s" % (VSETB, imm, ch))
        new = max(col) * (RED_GB if ch == "GB" else RED["RGB".index(ch)])
        struct.pack_into("<f", nd, po + imm, new)
        if nd[po + imm:po + imm + 4] != d[po + imm:po + imm + 4]:
            allowed.update(range(po + imm, po + imm + 4))
    nd = bytes(nd)
    if len(nd) != len(d) or any(nd[i] != d[i] for i in range(len(d)) if i not in allowed):
        raise LookError("glow: s5 changed bytes outside its literals and shader sites")
    sel2, _ = select_colour_literals(nd)
    if [s[:5] for s in sel2] != [s[:5] for s in sel]:
        raise LookError("glow: s5 result reads back different records")
    return nd


def set_flare(d):
    po = Vsetb(d).ptcl_off
    nd = bytearray(d)
    for off, word in sorted(FLARE_WORDS.items()):
        w = bytes.fromhex(word)
        nd[po + off:po + off + len(w)] = w
    return bytes(nd)


def set_slash(d):
    po = Vsetb(d).ptcl_off
    for (lo, hi), want in SLASH_STAGES:
        if _sha(d[po + lo:po + hi]) != want:
            raise LookError("glow: %s: the swing streak's shader at %#x is not the one set slash knows" % (VSETB, lo))
    nd = bytearray(d)
    for off, (old, new) in sorted(SLASH_WORDS.items()):
        a = po + off
        if bytes(nd[a:a + 16]) != bytes.fromhex(old):
            raise LookError("glow: %s: shader word %#x is not the expected one" % (VSETB, off))
        nd[a:a + 16] = bytes.fromhex(new)
    return bytes(nd)


# name -> (input sha256, patch function); applied in GLOWFIX order, each on the previous set's output
SETS = {"s5": (SHA_VANILLA, set_s5), "flare": (SHA_S5, set_flare), "slash": (SHA_FLARE, set_slash)}


def apply_sets(d, names):
    for name in names:
        if name not in SETS:
            raise LookError("glow: unknown patch set %r" % name)
        want, fn = SETS[name]
        got = _sha(d)
        if got != want:
            raise LookError("glow: %s: patch set %s does not know this input (decompressed sha256 %s...)"
                            % (VSETB, name, got[:12]))
        d = fn(d)
    return d


def ainb_always(pack):
    """the sword pack with the root AINB's QuerySelectS32ByBool FalseValue 0 -> 1, same size, in place"""
    meta = [m for m in sarc.read_full(pack)["meta"] if m["name"] == AINB]
    if len(meta) != 1:
        raise LookError("glow: %s: %s not found once" % (PACK_SWORD_MASTER, AINB))
    s, e = meta[0]["start"], meta[0]["end"]
    a = Ainb(pack[s:e])
    hits = a.find(AINB_NODE)
    if hits != [AINB_NODE_INDEX]:
        raise LookError("glow: %s: node %s at %s, expected only at %d" % (AINB, AINB_NODE, hits, AINB_NODE_INDEX))
    true = [p["value"] for p in a.inputs(AINB_NODE_INDEX, 0) if p["name"] == "TrueValue"]
    if true != [1]:
        raise LookError("glow: %s: %s TrueValue is %s, expected 1" % (AINB, AINB_NODE, true))
    new = set_input(pack[s:e], AINB_NODE_INDEX, AINB_INPUT, 0, 1, 0)
    out = bytes(pack[:s]) + new + bytes(pack[e:])
    if len(out) != len(pack) or sarc.read_full(out)["files"][AINB] != new:
        raise LookError("glow: %s: pack reads back wrong" % PACK_SWORD_MASTER)
    return out


def inputs(opts):
    return [VSETB] + ([PACK_SWORD_MASTER] if opts.glow == "always" else [])


def apply(ctx, opts):
    sets = tuple(opts.glow_sets)
    out = []
    try:
        if sets:
            nd = apply_sets(ctx.load(VSETB), sets)
            ctx.put(VSETB, nd, NAME)
            out.append(VSETB)
        if opts.glow == "always":
            ctx.put(PACK_SWORD_MASTER, ainb_always(ctx.load(PACK_SWORD_MASTER)), NAME)
            out.append(PACK_SWORD_MASTER)
    except (VsetbError, PtclError, AinbError, sarc.SarcError, ValueError, IndexError, struct.error) as e:
        raise LookError("%s: %s" % (NAME, e)) from None
    ctx.report[NAME] = {"sets": list(sets), "always": opts.glow == "always"}
    return out
