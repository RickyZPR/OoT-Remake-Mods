# DSP-ADPCM decode/encode and the voice loudness plan. Part of OoT Remake Mods.
"""DSP-ADPCM decode/encode and loudness matching for swapped voice clips (port of the Dark Link v4 voice recipe's
tools/level.py and the decoder of tools/bars.py).

The game plays a voice clip at the level of its samples: the AMTA loudness field is not used for playback gain.
So every swapped clip is scaled to the loudness of the clip it replaces, using the game's own loudness field
(AMTA): gain_db = loudness(replaced clip) - loudness(new clip). Gains under MIN_DB are left out (the clip stays a
byte copy); the rest snap to STEP_DB steps with Python's round() (half to even), so entries that get the same clip
at nearly the same level keep sharing one copy in the archive. A raise that would push the decoded peak above
PEAK_CAP is lowered to fit (never below 0 dB).

Scaling a DSP-ADPCM clip means decoding it, multiplying (numpy round, half to even), and encoding it again.
encode_dsp keeps the clip's own 8 coefficient pairs and its starting history, so the BWAV keeps its size, layout
and header; only the sample data, the crc of the sample data and the first frame's predictor/scale byte change.
Each 14-sample frame takes the pair and scale that give the least squared error after decoding exactly the way
decode_dsp does; on equal error the first candidate tried wins (pairs sorted by open-loop residual, then index;
scales s0, s0+1, s0-1).

All of this is integer work except the gain plan (log10 on f32 loudness fields) and the sample scaling (one f64
product per sample), which the half-dB grid keeps stable.
"""
import struct
import zlib

import numpy as np

from . import bars

MIN_DB = 0.5            # smaller loudness differences are left alone
STEP_DB = 0.5           # gains snap to this grid
PEAK_CAP = 0.891        # -1 dBFS: a raised clip never peaks above this
BOUNDARY_EPS = 1e-9     # want values this close to a rounding boundary are reported (may differ across libms)


# ---------------------------------------------------------------- decode
def decode_dsp(data, coefs, n, hist1=0, hist2=0):
    """DSP-ADPCM -> list of int16 samples (n samples)"""
    out = []
    pairs = [(coefs[2 * i], coefs[2 * i + 1]) for i in range(8)]
    h1, h2 = hist1, hist2
    for f in range(0, len(data), 8):
        hdr = data[f]
        c1, c2 = pairs[(hdr >> 4) & 0xF]
        scale = 1 << (hdr & 0xF)
        for k in range(14):
            if len(out) >= n:
                return out
            byte = data[f + 1 + k // 2]
            nib = (byte >> 4) if k % 2 == 0 else (byte & 0xF)
            if nib >= 8:
                nib -= 16
            s = ((nib * scale) << 11) + 1024 + c1 * h1 + c2 * h2
            s >>= 11
            s = -32768 if s < -32768 else 32767 if s > 32767 else s
            out.append(s)
            h2, h1 = h1, s
    return out


def decode_bwav(b, w=0):
    """-> (rate, [samples per channel]) of the samples held in this BWAV (prefetch copies give the first part)"""
    info = bars.bwav_info(b, w)
    datas = bars.bwav_sample_data(b, w)
    chans = []
    for ch, d in zip(info['channels'], datas):
        if ch['codec'] == 1:
            chans.append(decode_dsp(d, ch['coefs'], ch['samples_here'], ch['hist1'], ch['hist2']))
        else:
            chans.append(list(struct.unpack('<%dh' % ch['samples_here'], d)))
    return info['channels'][0]['rate'], chans


# ---------------------------------------------------------------- loudness plan
def amta_audio(amta):
    """-> (peak, rms, loudness, loudness2) of a mono voice AMTA"""
    f = bars.amta_fields(amta)
    if f['data_off'] != 0x34:
        raise bars.BarsError('not the mono voice AMTA layout: ' + f['name'])
    return f['data'][1:5]


def decoded_peak(bwav):
    """largest |sample| of a BWAV's decoded audio, as a fraction of full scale"""
    x = np.asarray(decode_bwav(bwav)[1][0], dtype=np.int64)
    return float(np.abs(x).max()) / 32768.0 if len(x) else 0.0


def want_db(link_amta, boss_amta):
    """dB the loudness fields ask for: loudness(link clip) - loudness(boss clip)"""
    return float(amta_audio(link_amta)[2] - amta_audio(boss_amta)[2])


def plan_gain(link_amta, boss_amta, boss_peak):
    """-> (gain in dB to use, dB the loudness fields ask for, capped?) for putting the boss clip in Link's place.
    boss_peak: decoded_peak() of the boss's whole clip."""
    want = want_db(link_amta, boss_amta)
    if abs(want) < MIN_DB:
        return 0.0, want, False
    g = round(want / STEP_DB) * STEP_DB
    capped = False
    if g > 0 and boss_peak > 0:
        room = np.floor(20 * np.log10(PEAK_CAP / boss_peak) / STEP_DB) * STEP_DB
        if g > room:
            g, capped = max(0.0, float(room)), True
    return float(g), want, capped


def near_boundary(want, boss_peak=None, eps=BOUNDARY_EPS):
    """which rounding boundaries want (and the peak room, when boss_peak is given) sits within eps of: a list of
    'min' (|want| == MIN_DB), 'step' (want / STEP_DB at .5) and 'room' (the peak cap's floor at an integer)"""
    out = []
    if abs(abs(want) - MIN_DB) < eps:
        out.append('min')
    q = want / STEP_DB
    if abs((q - np.floor(q)) - 0.5) < eps / STEP_DB:
        out.append('step')
    if boss_peak:
        r = 20 * np.log10(PEAK_CAP / boss_peak) / STEP_DB
        if abs(r - np.round(r)) < eps / STEP_DB:
            out.append('room')
    return out


def scaled_amta(amta, gain_db):
    """the AMTA with peak/rms scaled by the gain and both loudness values moved by it (they describe the audio)"""
    g = 10 ** (gain_db / 20)
    a = bytearray(amta)
    tag, peak, rms, loud, loud2 = struct.unpack_from('<I4f', a, 0x34)
    struct.pack_into('<I4f', a, 0x34, tag, peak * g, rms * g, loud + gain_db, loud2 + gain_db)
    return bytes(a)


# ---------------------------------------------------------------- encode
def encode_dsp(x, coefs, h1=0, h2=0):
    """int16 samples -> DSP-ADPCM bytes ((n + 13) // 14 frames of 8 bytes) using the given 8 coefficient pairs.
    Closed loop: the history is the decoded output, exactly as decode_dsp rebuilds it."""
    pairs = [(coefs[2 * i], coefs[2 * i + 1]) for i in range(8)]
    n = len(x)
    nfr = (n + 13) // 14
    xs = [int(v) for v in x] + [0] * (nfr * 14 - n)
    out = bytearray(nfr * 8)
    for f in range(nfr):
        fr = xs[f * 14:f * 14 + 14]
        valid = min(14, n - f * 14)
        cands = []
        for p, (c1, c2) in enumerate(pairs):
            # open-loop residual (history = the input) gives the starting scale; the pair with the smallest
            # residual is tried first so the error bound cuts the other tries short
            a1, a2, m = h1, h2, 0
            for k in range(valid):
                r = fr[k] - ((c1 * a1 + c2 * a2 + 1024) >> 11)
                if r < 0:
                    r = -r
                if r > m:
                    m = r
                a2, a1 = a1, fr[k]
            s0 = 0
            while s0 < 12 and m > 7 << s0:
                s0 += 1
            cands.append((m, p, s0))
        cands.sort()
        best = None
        for m, p, s0 in cands:
            c1, c2 = pairs[p]
            for s in (s0, s0 + 1, s0 - 1):
                if s < 0 or s > 12:
                    continue
                step = 1 << s
                b1, b2, err, nibs = h1, h2, 0, []
                for k in range(14):
                    P = 1024 + c1 * b1 + c2 * b2
                    d = fr[k] - (P >> 11)
                    nib = (2 * d + step) // (2 * step)
                    nib = 7 if nib > 7 else -8 if nib < -8 else nib
                    v = ((nib * step) << 11) + P
                    v >>= 11
                    v = 32767 if v > 32767 else -32768 if v < -32768 else v
                    if k < valid:
                        e = fr[k] - v
                        err += e * e
                        if best is not None and err >= best[0]:
                            break           # not better: the first minimum found stays
                    nibs.append(nib)
                    b2, b1 = b1, v
                else:
                    best = (err, p, s, nibs, b1, b2)
        err, p, s, nibs, h1, h2 = best
        o = f * 8
        out[o] = (p << 4) | s
        for k in range(7):
            out[o + 1 + k] = ((nibs[2 * k] & 0xF) << 4) | (nibs[2 * k + 1] & 0xF)
    return bytes(out)


def scale_bwav(full, gain_db):
    """a whole mono DSP-ADPCM BWAV (a stream file, or an in-memory clip) with its samples scaled by gain_db and
    encoded again. Same size and header; crc32 of the sample data and the predictor/scale byte follow the data."""
    info = bars.bwav_info(full)
    ch = info['channels'][0]
    if info['prefetch'] or len(info['channels']) != 1 or ch['codec'] != 1 or ch['samples_here'] != ch['samples']:
        raise bars.BarsError('scale_bwav takes a whole mono DSP-ADPCM BWAV')
    if ch['loop_start'] not in (0, -1) or ch['loop_end'] != 0xFFFFFFFF:
        raise bars.BarsError('looping BWAV')
    old = bars.bwav_sample_data(full)[0]
    if zlib.crc32(old) != info['crc'] or old[0] != ch['ps']:
        raise bars.BarsError('BWAV crc / predictor-scale rule does not hold for the input')
    x = np.asarray(decode_bwav(full)[1][0], dtype=np.float64)
    y = np.clip(np.round(x * 10 ** (gain_db / 20)), -32768, 32767).astype(np.int64)
    data = encode_dsp(y, ch['coefs'], ch['hist1'], ch['hist2'])[:len(old)]
    if len(data) != len(old):
        raise bars.BarsError('encoded data is shorter than the original')
    new = bytearray(full)
    off = ch['data_full']
    new[off:off + len(data)] = data
    struct.pack_into('<I', new, bars.BWAV_CRC, zlib.crc32(data))
    struct.pack_into('<H', new, bars.BWAV_PS, data[0])
    return bytes(new)


def prefetch_from(full, prefetch_template):
    """the BARS prefetch copy for a stream file: the template's bytes (the boss's own prefetch copy) with the
    stream file's crc, predictor/scale byte and first samples-here samples of data"""
    pi, fi = bars.bwav_info(prefetch_template), bars.bwav_info(full)
    pc, fc = pi['channels'][0], fi['channels'][0]
    if not pi['prefetch'] or fi['prefetch'] or pc['codec'] != 1 or fc['codec'] != 1:
        raise bars.BarsError('prefetch_from takes a prefetch copy and a whole stream file')
    nb = (pc['samples_here'] + 13) // 14 * 8
    out = bytearray(prefetch_template)
    out[0x08:0x0C] = full[0x08:0x0C]
    out[0x54:0x56] = full[0x54:0x56]
    out[pc['data_pf']:pc['data_pf'] + nb] = full[fc['data_full']:fc['data_full'] + nb]
    return bytes(out)


# ---------------------------------------------------------------- checks
def active_rms_db(x):
    """loudness proxy for checks: RMS of the 10 ms frames within 30 dB of the loudest frame, in dBFS"""
    x = np.asarray(x, dtype=np.float64) / 32768.0
    w = 480
    n = max(1, (len(x) - w) // w)
    fr = np.sqrt(np.array([np.mean(x[i * w:i * w + w] ** 2) for i in range(n)])) + 1e-12
    db = 20 * np.log10(fr)
    act = fr[db > db.max() - 30]
    return float(20 * np.log10(np.sqrt(np.mean(act ** 2))))


def snr_db(ref, got):
    ref = np.asarray(ref, dtype=np.float64)
    got = np.asarray(got, dtype=np.float64)
    noise = np.sum((ref - got) ** 2)
    return float('inf') if noise == 0 else float(10 * np.log10(np.sum(ref ** 2) / noise))
