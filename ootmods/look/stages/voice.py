# Look stage voice: adult Link's combat voice becomes the Dark Link boss's voice. Part of OoT Remake Mods.
"""Stage voice (Dark Link v4 / v4.1; port of the recipe's v4/voice/build_voice.py, all three tiers).

Changes:
  Sound/Resource/Player_Adult.bars.zs          adult Link's sound archive; only the mapped Vo_PlAdult_* entries
                                               change (their BWAV and the audio fields of their AMTA, names and
                                               hashes kept).
  Sound/Resource/Stream/Vo_PlAdult_<X>.bwav    for every mapped clip the game streams: the boss's stream file
                                               (raw, like every file in that folder; 104 files).
Inputs: the vanilla Player_Adult and Enemy_MiddleBoss_DarkLink archives and the boss's stream files.

Level (opts.voice_level): "match" (v4.1 and later) scales each boss clip to the loudness of the vanilla Link clip
it replaces (lib/dsp.py: 0.5 dB steps, none under 0.5 dB, raises capped at -1 dBFS peak) and encodes it again;
"off" (ladder level v4) copies the boss clips byte for byte.

Storage rule (each Link entry keeps working the way the engine expects for its AMTA flags):
  Link streamed  + boss streamed   -> prefetch copy in the BARS (AMTA flags 3) + Stream/<Link name>.bwav
  Link in memory + boss streamed   -> the boss's whole clip in the BARS (AMTA flags 2), no stream file
  either         + boss in memory  -> the boss's in-memory clip in the BARS (AMTA flags 2); a vanilla loose
                                      stream file of that name stays and goes unused

tolerance(ours, ref) is the design's section 4.2 voice check (structure exact, audio within 2 LSB) for the
selftest's tolerant class.
"""
from ..lib import bars, dsp, voice_map
from ..stage import LookError

NAME = "voice"
BARS_REL = "Sound/Resource/Player_Adult.bars.zs"
BOSS_REL = "Sound/Resource/Enemy_MiddleBoss_DarkLink.bars.zs"
TIERS = voice_map.ALL_TIERS
LEVELS = ("match", "off")

# The vanilla files this stage reads, plus the Link stream files it replaces (build() compares those with vanilla).
INPUTS = tuple([BARS_REL, BOSS_REL] + voice_map.boss_streams(TIERS) + voice_map.link_streams(TIERS))
NEEDS = ("numpy",)


def wanted(opts):
    return bool(opts.look) and opts.at_least("v4")


def _err(rel, why):
    return LookError("%s: %s: %s" % (NAME, rel, why))


def _parse(data, rel):
    try:
        b = bars.Bars(data)
        b.check()
    except (bars.BarsError, ValueError) as e:
        raise _err(rel, e) from None
    return b


def make(link_raw, ref_raw, boss_raw, read_stream, level="match", tiers=TIERS):
    """-> (new BARS bytes, {stream rel: bytes}, rows). Pure: link_raw is the archive to edit, ref_raw the vanilla
    Link archive (loudness reference; pass the same object when they are equal to parse it once), boss_raw the
    boss archive, read_stream(rel) gives a boss stream file."""
    if level not in LEVELS:
        raise _err(BARS_REL, "voice level %r (choose from %s)" % (level, ", ".join(LEVELS)))
    link = _parse(link_raw, BARS_REL)
    ref = link if ref_raw is link_raw else _parse(ref_raw, BARS_REL)
    boss = _parse(boss_raw, BOSS_REL)
    ref_amta = {}       # taken before any edit, so ref may be the archive being edited
    for lname, _, _ in voice_map.selected(tiers):
        i = ref.index(lname)
        if i is None:
            raise _err(BARS_REL, "Link clip %s not in the vanilla archive" % lname)
        ref_amta[lname] = ref.entries[i]['amta']
    want_streams = set(voice_map.link_streams(tiers))
    streams, rows = {}, []
    scaled = {}         # (boss clip, gain) -> scaled whole BWAV: one encode each (MAP order), identical bytes shared
    peaks = {}
    try:
        for lname, bname, tier in voice_map.selected(tiers):
            i = link.index(lname)
            j = boss.index(bname)
            if i is None:
                raise _err(BARS_REL, "Link clip %s not in the archive" % lname)
            if j is None:
                raise _err(BOSS_REL, "boss clip %s not in the archive" % bname)
            le, be = link.entries[i], boss.entries[j]
            lflags = bars.amta_fields(le['amta'])['flags']
            bflags = bars.amta_fields(be['amta'])['flags']
            if lflags not in (2, 3) or bflags not in (2, 3):
                raise _err(BARS_REL, "unexpected AMTA flags %d/%d on %s/%s" % (lflags, bflags, lname, bname))
            if (bflags == 3) == (bname[len(voice_map.BOSS_PREFIX):] in voice_map.BOSS_IN_MEMORY):
                raise _err(BOSS_REL, "%s: AMTA flags %d disagree with voice_map.BOSS_IN_MEMORY" % (bname, bflags))
            if bflags == 3:
                bstream = read_stream(voice_map.stream_rel(bname))
                bwhole = bstream[:bars.bwav_size(bstream)]
            else:
                bstream, bwhole = None, be['bwav']
            want = dsp.want_db(ref_amta[lname], be['amta'])
            boundary = []
            if level == "off":
                g, capped = 0.0, False
            else:
                if bname not in peaks:
                    peaks[bname] = dsp.decoded_peak(bwhole)
                g, want, capped = dsp.plan_gain(ref_amta[lname], be['amta'], peaks[bname])
                boundary = dsp.near_boundary(want, peaks[bname] if g > 0 else None)
            if g:
                if (bname, g) not in scaled:
                    scaled[(bname, g)] = dsp.scale_bwav(bwhole, g)
                nwhole = scaled[(bname, g)]
                amta = dsp.scaled_amta(be['amta'], g)
            else:
                nwhole, amta = bwhole, be['amta']
            if bflags == 3:
                if lflags == 3:
                    pre = dsp.prefetch_from(nwhole, be['bwav']) if g else be['bwav']
                    bars.replace_audio(le, amta, pre)
                    rel = voice_map.stream_rel(lname)
                    if rel not in want_streams:
                        raise _err(rel, "streamed Link clip not expected (voice_map.LINK_IN_MEMORY is stale)")
                    streams[rel] = nwhole + bstream[len(bwhole):]
                    how = "streamed"
                else:
                    bars.replace_audio(le, amta, nwhole)
                    a = bytearray(le['amta'])
                    a[0x2C:0x30] = (2).to_bytes(4, 'little')      # in memory: data here, not streamed
                    le['amta'] = bytes(a)
                    how = "in memory (Link entry was in memory)"
            else:
                bars.replace_audio(le, amta, nwhole)
                how = "in memory (boss clip is in memory)"
            rows.append(dict(link=lname, boss=bname, tier=tier, link_flags=lflags,
                             new_flags=bars.amta_fields(le['amta'])['flags'], how=how,
                             gain_db=g, want_db=want, capped=capped, boundary=boundary))
        link.check()
        out = link.build()
    except bars.BarsError as e:
        raise _err(BARS_REL, e) from None
    if set(streams) != want_streams:
        raise _err(voice_map.STREAM_DIR, "wrote %d stream files, voice_map expects %d"
                   % (len(streams), len(want_streams)))
    return out, streams, rows


def apply(ctx, opts):
    level = opts.voice_level
    link_raw = ctx.load(BARS_REL)
    ref_raw = ctx.vanilla(BARS_REL)
    if link_raw is not ref_raw and link_raw == ref_raw:
        ref_raw = link_raw
    out, streams, rows = make(link_raw, ref_raw, ctx.vanilla(BOSS_REL), ctx.vanilla, level)
    ctx.put(BARS_REL, out, NAME)
    for rel in sorted(streams):
        ctx.put(rel, streams[rel], NAME)
    tiers = {}
    for r in rows:
        tiers[r['tier']] = tiers.get(r['tier'], 0) + 1
    ctx.report[NAME] = dict(
        level=level, tiers=tiers, rows=len(rows), streams=len(streams),
        scaled=sum(1 for r in rows if r['gain_db']), capped=[r['link'] for r in rows if r['capped']],
        boundary=[(r['link'], r['boundary']) for r in rows if r['boundary']],
        plan=[(r['link'], r['boss'], r['gain_db']) for r in rows],
        bars_size=len(out), vanilla_size=len(ref_raw))
    return [BARS_REL] + sorted(streams)


# ---------------------------------------------------------------- section 4.2 voice check
def _amta_masked(a):
    return a[:bars.AMTA_LEVEL_FROM] + a[bars.AMTA_LEVEL_TO:]


def _bwav_masked(b):
    h = bars.bwav_header_size(b)
    m = bytearray(b[:h])
    m[bars.BWAV_CRC:bars.BWAV_CRC + 4] = b"\0\0\0\0"
    if len(m) >= bars.BWAV_PS + 2:
        m[bars.BWAV_PS:bars.BWAV_PS + 2] = b"\0\0"
    return bytes(m)


def _pcm_diff(a, b):
    sa, sb = dsp.decode_bwav(a)[1], dsp.decode_bwav(b)[1]
    if [len(x) for x in sa] != [len(x) for x in sb]:
        return None
    return max((max((abs(p - q) for p, q in zip(x, y)), default=0) for x, y in zip(sa, sb)), default=0)


def tolerance(ours, ref, ours_plan=None, ref_plan=None, max_lsb=2, max_db=0.01):
    """design section 4.2, voice: {rel: dec bytes} of our voice files against a reference's -> list of problems
    (empty = pass). Structure must be exact (BARS hash/offset tables and dedupe layout, AMTA bytes except
    peak/rms/loudness, BWAV headers except crc32@0x08 and ps@0x54, file sizes); the decoded audio of every
    differing clip within max_lsb; loudness fields within max_db; gain plans (report['plan']) identical."""
    probs = []
    if set(ours) != set(ref):
        probs.append("file sets differ: only ours %s, only ref %s"
                     % (sorted(set(ours) - set(ref))[:5], sorted(set(ref) - set(ours))[:5]))
    if ours_plan is not None and ref_plan is not None and list(ours_plan) != list(ref_plan):
        diff = [(a, b) for a, b in zip(ours_plan, ref_plan) if a != b]
        probs.append("gain plans differ (%d rows, first %s)" % (len(diff) or abs(len(ours_plan) - len(ref_plan)),
                                                              diff[:1]))
    for rel in sorted(set(ours) & set(ref)):
        a, b = ours[rel], ref[rel]
        if len(a) != len(b):
            probs.append("%s: size %d != %d" % (rel, len(a), len(b)))
            continue
        if a == b:
            continue
        if rel == BARS_REL:
            try:
                pa, pb = bars.Bars(a), bars.Bars(b)
            except bars.BarsError as e:
                probs.append("%s: %s" % (rel, e))
                continue
            n = len(pa.entries)
            head = 16 + 12 * n + 4 + 4 * len(pa.loop_hashes)
            if a[:head] != b[:head]:
                probs.append("%s: hash/offset/loop tables differ (dedupe layout)" % rel)
                continue
            for ea, eb in zip(pa.entries, pb.entries):
                if ea['amta'] == eb['amta'] and ea['bwav'] == eb['bwav']:
                    continue
                nm = ea['name']
                if _amta_masked(ea['amta']) != _amta_masked(eb['amta']):
                    probs.append("%s: %s: AMTA differs outside peak/rms/loudness" % (rel, nm))
                    continue
                if ea['amta'] != eb['amta']:
                    fa, fb = bars.amta_fields(ea['amta']), bars.amta_fields(eb['amta'])
                    if 'data' in fa and 'data' in fb:
                        la, lb = fa['data'][3:5], fb['data'][3:5]
                        if any(abs(x - y) > max_db for x, y in zip(la, lb)):
                            probs.append("%s: %s: loudness %s vs %s" % (rel, nm, la, lb))
                if ea['bwav'] != eb['bwav']:
                    if len(ea['bwav']) != len(eb['bwav']) or _bwav_masked(ea['bwav']) != _bwav_masked(eb['bwav']):
                        probs.append("%s: %s: BWAV header or size differs" % (rel, nm))
                        continue
                    d = _pcm_diff(ea['bwav'], eb['bwav'])
                    if d is None or d > max_lsb:
                        probs.append("%s: %s: decoded audio differs by %s LSB" % (rel, nm, d))
        else:
            try:
                if _bwav_masked(a) != _bwav_masked(b):
                    probs.append("%s: BWAV header differs" % rel)
                    continue
                d = _pcm_diff(a, b)
            except bars.BarsError as e:
                probs.append("%s: %s" % (rel, e))
                continue
            if d is None or d > max_lsb:
                probs.append("%s: decoded audio differs by %s LSB" % (rel, d))
    return probs
