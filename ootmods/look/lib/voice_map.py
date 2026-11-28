# Voice map: which adult Link voice clip gets which Dark Link boss voice clip. Part of OoT Remake Mods.
"""MAP: 115 authored rows (Link clip, boss clip, tier) for the look's voice stage (Dark Link v4 / v4.1).

Names only, no audio: the audio comes from the player's own Sound/Resource files at build time.
Names are short: Link 'X' means Player_Adult.bars entry 'Vo_PlAdult_X'; boss 'Y' means
Enemy_MiddleBoss_DarkLink.bars entry 'SE_Enemy_DarkLink_Voice_Y'.

Tiers:
  A  same take. The boss clip is this very Link recording, pitched down (3 semitones; 5 for the back flip,
     side step, roll and the scream) with its length kept.
  B  same action, another take: the boss has this action but not this take; the boss's take of that action is used.
  C  no such action in the boss's set: the nearest kind of boss clip (block grunt -> guard, big jump -> side
     step hop, elemental / fall damage -> damage, hammer swing -> big sword shout).
Everything not listed keeps Link's own voice. Child Link is never touched.

The row order matters: the voice stage scales and dedupes clips in MAP order (the first use of a (boss clip, gain)
pair encodes it, later rows share it), and the archive places shared audio at its first use.

Storage facts of the v1.1.1 files, used as the stage's input list and checked against the AMTA flags at build time:
  BOSS_IN_MEMORY   boss clips held whole in the boss archive (every other mapped boss clip streams, so its
                   Sound/Resource/Stream/<boss name>.bwav is read)
  LINK_IN_MEMORY   Link clips held in memory although their boss clip streams (they get the boss's whole clip in the
                   archive and no stream file); every other row with a streamed boss clip writes
                   Sound/Resource/Stream/<Link name>.bwav
"""

MAP = [
    # ---------------- A: same take
    ('SwordAttack_S_01', 'SwordAttack_S_01', 'A'),
    ('SwordAttack_S_02', 'SwordAttack_S_02', 'A'),
    ('SwordAttack_S_03', 'SwordAttack_S_03', 'A'),
    ('SwordAttack_M_01', 'SwordAttack_M_01', 'A'),
    ('SwordAttack_M_02', 'SwordAttack_M_02', 'A'),
    ('SwordAttack_M_03', 'SwordAttack_M_03', 'A'),
    ('SwordAttack_B_02', 'SwordAttack_B_01', 'A'),
    ('SwordAttack_B_03', 'SwordAttack_B_02', 'A'),
    ('SwordAttack_B_05', 'SwordAttack_B_03', 'A'),
    ('JumpAttack_01', 'JumpAttack_01', 'A'),
    ('JumpAttack_03', 'JumpAttack_02', 'A'),
    ('SideStep_03', 'SideStep_01', 'A'),
    ('SideStep_04', 'SideStep_02', 'A'),
    ('BackFlip_01', 'BackFlip_01', 'A'),
    ('BackFlip_02', 'BackFlip_02', 'A'),
    ('RollAttack_01', 'RollAttack_01', 'A'),
    ('Jump_S_04', 'RollAttack_03', 'A'),
    ('RotaryCut_B_01', 'ChargeAttack_01', 'A'),
    ('RotaryCut_B_02', 'ChargeAttack_02', 'A'),
    ('RotaryCut_B_03', 'ChargeAttack_03', 'A'),
    ('RC_Store_01', 'SwordCharge_01', 'A'),
    ('RC_Store_02', 'SwordCharge_02', 'A'),
    ('Shield_B_01', 'Shield_B_02', 'A'),
    ('Shield_B_02', 'Shield_B_01', 'A'),
    ('Damage_S_01', 'Damage_S_01', 'A'),
    ('Damage_S_02', 'Damage_S_02', 'A'),
    ('Damage_S_03', 'Damage_S_03', 'A'),
    ('Damage_M_01', 'Damage_M_01', 'A'),
    ('Damage_M_02', 'Damage_S_01', 'A'),
    ('Damage_M_03', 'Damage_M_03', 'A'),
    ('Damage_B_01', 'Damage_M_01', 'A'),
    ('Damage_B_02', 'Damage_M_03', 'A'),
    ('Damage_B_03', 'Damage_B_03', 'A'),
    ('FallingScream_02', 'Death_01', 'A'),
    # ---------------- B: same action, another boss take
    ('SwordAttack_S_04', 'SwordAttack_S_01', 'B'),
    ('SwordAttack_S_05', 'SwordAttack_S_03', 'B'),
    ('SwordAttack_M_04', 'SwordAttack_M_02', 'B'),
    ('SwordAttack_M_05', 'SwordAttack_M_03', 'B'),
    ('SwordAttack_B_01', 'SwordAttack_B_01', 'B'),
    ('SwordAttack_B_04', 'SwordAttack_B_03', 'B'),
    ('BigSwordAttack_S_01', 'SwordAttack_S_01', 'B'),
    ('BigSwordAttack_S_02', 'SwordAttack_S_02', 'B'),
    ('BigSwordAttack_S_03', 'SwordAttack_S_03', 'B'),
    ('BigSwordAttack_S_04', 'SwordAttack_S_01', 'B'),
    ('BigSwordAttack_S_05', 'SwordAttack_S_02', 'B'),
    ('BigSwordAttack_M_01', 'SwordAttack_M_01', 'B'),
    ('BigSwordAttack_M_02', 'SwordAttack_M_02', 'B'),
    ('BigSwordAttack_M_03', 'SwordAttack_M_03', 'B'),
    ('BigSwordAttack_M_04', 'SwordAttack_M_01', 'B'),
    ('BigSwordAttack_M_05', 'SwordAttack_M_02', 'B'),
    ('BigSwordAttack_B_01', 'SwordAttack_B_01', 'B'),
    ('BigSwordAttack_B_02', 'SwordAttack_B_02', 'B'),
    ('BigSwordAttack_B_03', 'SwordAttack_B_03', 'B'),
    ('BigSwordAttack_B_04', 'SwordAttack_B_01', 'B'),
    ('BigSwordAttack_B_05', 'SwordAttack_B_02', 'B'),
    ('JumpAttack_02', 'JumpAttack_02', 'B'),
    ('JumpAttack_04', 'JumpAttack_01', 'B'),
    ('BS_JumpAttack_01', 'JumpAttack_01', 'B'),
    ('BS_JumpAttack_02', 'JumpAttack_02', 'B'),
    ('BS_JumpAttack_03', 'JumpAttack_01', 'B'),
    ('H_JumpAttack_01', 'JumpAttack_02', 'B'),
    ('H_JumpAttack_02', 'JumpAttack_01', 'B'),
    ('H_JumpAttack_03', 'JumpAttack_02', 'B'),
    ('SideStep_01', 'SideStep_01', 'B'),
    ('SideStep_02', 'SideStep_02', 'B'),
    ('BackFlip_03', 'BackFlip_01', 'B'),
    ('RollAttack_02', 'RollAttack_03', 'B'),
    ('RollAttack_03', 'RollAttack_01', 'B'),
    ('RollAttack_04', 'RollAttack_03', 'B'),
    ('Jump_S_01', 'RollAttack_03', 'B'),
    ('Jump_S_02', 'RollAttack_01', 'B'),
    ('Jump_S_03', 'RollAttack_03', 'B'),
    ('RotaryCut_S_01', 'ChargeAttack_01', 'B'),
    ('RotaryCut_S_02', 'ChargeAttack_02', 'B'),
    ('RotaryCut_S_03', 'ChargeAttack_03', 'B'),
    ('Shield_B_03', 'Shield_B_01', 'B'),
    ('Death_01', 'Death_01', 'B'),
    ('Death_02', 'Death_01', 'B'),
    ('Death_03', 'Death_01', 'B'),
    ('FallingScream_01', 'Death_01', 'B'),
    # ---------------- C: nearest kind of boss clip
    ('Shield_S_01', 'Shield_B_01', 'C'),
    ('Shield_S_02', 'Shield_B_02', 'C'),
    ('Shield_S_03', 'Shield_B_01', 'C'),
    ('Jump_B_01', 'SideStep_01', 'C'),
    ('Jump_B_02', 'SideStep_02', 'C'),
    ('Jump_B_03', 'SideStep_01', 'C'),
    ('Jump_B_04', 'SideStep_02', 'C'),
    ('FireDamage_S_01', 'Damage_M_01', 'C'),
    ('FireDamage_S_02', 'Damage_M_02', 'C'),
    ('ElectricDamage_S_01', 'Damage_M_03', 'C'),
    ('ElectricDamage_S_02', 'Damage_M_02', 'C'),
    ('IceDamage_01', 'Damage_S_02', 'C'),
    ('IceDamage_02', 'Damage_S_03', 'C'),
    ('PoisonDamage_01', 'Damage_M_01', 'C'),
    ('PoisonDamage_02', 'Damage_M_02', 'C'),
    ('PoisonDamage_03', 'Damage_M_03', 'C'),
    ('RollAttackDamage_S_01', 'Damage_S_01', 'C'),
    ('RollAttackDamage_S_02', 'Damage_S_02', 'C'),
    ('RollAttackDamage_S_03', 'Damage_S_03', 'C'),
    ('FireDamage_L_01', 'Damage_B_02', 'C'),
    ('FireDamage_L_02', 'Damage_B_03', 'C'),
    ('ElectricDamage_L_01', 'Damage_B_02', 'C'),
    ('ElectricDamage_L_02', 'Damage_B_03', 'C'),
    ('LavaDamage_01', 'Damage_B_01', 'C'),
    ('LavaDamage_02', 'Damage_B_02', 'C'),
    ('AntlionDamage_01', 'Damage_B_01', 'C'),
    ('AntlionDamage_02', 'Damage_B_02', 'C'),
    ('AntlionDamage_03', 'Damage_B_03', 'C'),
    ('LandingDamage_01', 'Damage_B_01', 'C'),
    ('LandingDamage_02', 'Damage_B_02', 'C'),
    ('LandingDamage_03', 'Damage_B_03', 'C'),
    ('LandingDamage_04', 'Damage_B_01', 'C'),
    ('Hammer_01', 'SwordAttack_B_01', 'C'),
    ('Hammer_02', 'SwordAttack_B_02', 'C'),
    ('Hammer_03', 'SwordAttack_B_03', 'C'),
]

LINK_PREFIX = 'Vo_PlAdult_'
BOSS_PREFIX = 'SE_Enemy_DarkLink_Voice_'
ALL_TIERS = 'ABC'
STREAM_DIR = 'Sound/Resource/Stream'

BOSS_IN_MEMORY = ('RollAttack_01', 'RollAttack_03')
LINK_IN_MEMORY = ('SwordAttack_M_04', 'Jump_B_03', 'Jump_B_04')


def selected(tiers=ALL_TIERS):
    """[(link full name, boss full name, tier)] for the chosen tiers in MAP order; checks the table itself"""
    seen = set()
    out = []
    for link, boss, tier in MAP:
        if link in seen:
            raise ValueError('Link clip listed twice: ' + link)
        seen.add(link)
        if tier not in ALL_TIERS:
            raise ValueError('bad tier ' + tier)
        if tier in tiers:
            out.append((LINK_PREFIX + link, BOSS_PREFIX + boss, tier))
    return out


def stream_rel(full_name):
    return '%s/%s.bwav' % (STREAM_DIR, full_name)


def boss_streams(tiers=ALL_TIERS):
    """Stream rels of the boss clips the selected rows read (sorted, unique)"""
    return sorted({stream_rel(b) for _, b, _ in selected(tiers) if b[len(BOSS_PREFIX):] not in BOSS_IN_MEMORY})


def link_streams(tiers=ALL_TIERS):
    """Stream rels the selected rows write (sorted)"""
    return sorted(stream_rel(l) for l, b, _ in selected(tiers)
                  if b[len(BOSS_PREFIX):] not in BOSS_IN_MEMORY and l[len(LINK_PREFIX):] not in LINK_IN_MEMORY)
