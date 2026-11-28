# BARS / AMTA / BWAV sound archive reader and writer. Part of OoT Remake Mods.
"""BARS v1.2 / AMTA v5.0 / BWAV v1 reader + writer (TotK-family sound archives, as the OoT remake ships them).

Port of the Dark Link v4 voice recipe's tools/bars.py. The writer rebuilds the game's own archives byte for byte
(1,944 archives checked by the recipe's round-trip test).

BARS (little endian, BOM FF FE):
  0x00 'BARS'  0x04 u32 file size  0x08 u16 BOM  0x0A u16 version 0x0102  0x0C u32 entry count N
  0x10 u32 name hash[N]            crc32 (zlib) of the entry name, sorted ascending
  ...  {u32 amta offset, u32 bwav offset}[N]   absolute offsets, same order as the hashes
  ...  u32 M, u32 hash[M]          sorted subset of the entry hashes: the looping sounds
  AMTA blocks, one per entry, in entry order, back to back (each size is a multiple of 4)
  zero padding to 0x40, then the BWAV blobs in first-use order, each starting on 0x40 (zero padding between);
  entries whose BWAV bytes are identical share one blob (the later entry points at the first copy);
  the file ends right after the last BWAV (no trailing padding).

AMTA v5.0 (one per entry; mono voice clips are 0x4C + len(name)+1 rounded up to 4 bytes):
  0x00 'AMTA' 0x04 BOM 0x06 u16 0x0500 0x08 u32 size 0x0C u32 0
  0x10 u32 data offset (0x34 mono, 0x38 stereo, 0x40 6ch)  0x14/0x18/0x1C/0x20 u32 marker/ext/... offsets (0 here)
  0x24 u32 name offset, relative to 0x24 (0x28 -> name at 0x4C)
  0x28 u32 crc32(name)
  0x2C u32 flags: bit0 = streamed (Sound/Resource/Stream/<name>.bwav holds the whole clip), bit1 = audio data
        in the BARS (with bit0: a 14336-sample prefetch copy; without bit0: the whole clip), bit2 = loop
        (voice clips: 2 = in memory, 3 = streamed with prefetch)
  0x30 u8 1, u8 channel count, then per channel (u8, u8)        (mono: 01 01 00 04)
  data offset: u32 0x4F, f32 peak, f32 rms, f32 loudness, f32 loudness (2nd measure)  -> depend on the audio
  then (mono: 0x48) u32 extra value (0 for every voice clip), then the name (NUL-terminated)

BWAV v1:
  0x00 'BWAV' 0x04 BOM 0x06 u16 1  0x08 u32 crc32 of the full sample data  0x0C u16 is-prefetch  0x0E u16 channels
  0x10 + 0x4C*c channel info: u16 codec (0 PCM16, 1 DSP-ADPCM)  u16 pan  u32 rate  u32 samples  u32 samples here
       s16 coef[16]  u32 data offset (full)  u32 data offset (prefetch)  u32 1  u32 loop end (-1)  u32 loop start
       u16 predictor/scale  u16 hist1  u16 hist2  u16 0
  The prefetch copy in the BARS has the same crc and header as the stream file, except is-prefetch = 1 and
  "samples here" = 14336; it holds only the first 14336 samples.

Decoding and encoding the DSP-ADPCM samples lives in dsp.py.
"""
import struct
import zlib

ALIGN_BWAV = 0x40
AMTA_AUDIO_FROM = 0x2C      # flags, channel block, data block (peak/rms/loudness) and the extra value
AMTA_AUDIO_TO = 0x4C        # mono layout: name starts at 0x4C
AMTA_LEVEL_FROM = 0x38      # mono layout: f32 peak, rms, loudness, loudness2 (the fields that follow the audio)
AMTA_LEVEL_TO = 0x48
BWAV_CRC = 0x08             # u32 crc32 of the sample data
BWAV_PS = 0x10 + 0x44       # channel 0 u16 predictor/scale (first frame header)


class BarsError(Exception):
    pass


def crc(name):
    return zlib.crc32(name.encode('utf-8'))


def _align(n, a):
    return (n + a - 1) // a * a


# ---------------------------------------------------------------- BWAV
def bwav_info(b, w=0):
    if b[w:w + 4] != b'BWAV':
        raise BarsError('no BWAV at %#x' % w)
    bom, ver, ccrc, pf, nch = struct.unpack_from('<HHIHH', b, w + 4)
    if bom != 0xFEFF or ver != 1:
        raise BarsError('BWAV bom/version %#x/%d' % (bom, ver))
    chans = []
    for c in range(nch):
        o = w + 0x10 + 0x4C * c
        codec, pan, rate, ns, nhere = struct.unpack_from('<HHIII', b, o)
        coefs = struct.unpack_from('<16h', b, o + 0x10)
        doff_full, doff_pf, one, loop_end, loop_start = struct.unpack_from('<IIIIi', b, o + 0x30)
        ps, h1, h2, pad = struct.unpack_from('<HhhH', b, o + 0x44)
        chans.append(dict(codec=codec, pan=pan, rate=rate, samples=ns, samples_here=nhere, coefs=coefs,
                          data_full=doff_full, data_pf=doff_pf, one=one, loop_end=loop_end, loop_start=loop_start,
                          ps=ps, hist1=h1, hist2=h2))
    return dict(crc=ccrc, prefetch=pf, channels=chans)


def codec_bytes(codec, n):
    if codec == 1:
        # 8-byte frames of 14 samples, the last frame counted whole (some loose stream files cut it short:
        # bwav_size / bwav_sample_data clamp to the bytes present)
        return (n + 13) // 14 * 8
    if codec == 0:
        return n * 2
    raise BarsError('codec %d not handled' % codec)   # codec 2 appears only in Voice/Resource speech + a few SFX


def bwav_size(b, w=0):
    """bytes used by the BWAV at w (header + sample data of every channel, no padding)"""
    info = bwav_info(b, w)
    end = 0x10 + 0x4C * len(info['channels'])
    for ch in info['channels']:
        if not ch['samples_here']:
            continue            # header-only stub of a streamed clip (flags 1/5): no data here
        off = ch['data_pf'] if info['prefetch'] else ch['data_full']
        end = max(end, off + codec_bytes(ch['codec'], ch['samples_here']))
    return min(end, len(b) - w)


def bwav_header_size(b, w=0):
    """bytes before the first channel's sample data (header + channel infos + padding)"""
    info = bwav_info(b, w)
    offs = [ch['data_pf'] if info['prefetch'] else ch['data_full'] for ch in info['channels']]
    return min(offs) if offs else 0x10


def bwav_sample_data(b, w=0):
    """list of raw sample-data byte strings, one per channel"""
    info = bwav_info(b, w)
    out = []
    for ch in info['channels']:
        off = ch['data_pf'] if info['prefetch'] else ch['data_full']
        out.append(b[w + off:w + off + codec_bytes(ch['codec'], ch['samples_here'])])
    return out


# ---------------------------------------------------------------- AMTA
def amta_fields(a):
    if a[:4] != b'AMTA':
        raise BarsError('no AMTA')
    bom, ver, size, r0, data_off, mk, ext, r1, r2, name_rel = struct.unpack_from('<HHIIIIIIII', a, 4)
    name_at = 0x24 + name_rel
    name = a[name_at:a.index(b'\0', name_at)].decode('utf-8')
    d = dict(version=ver, size=size, data_off=data_off, offsets=(r0, mk, ext, r1, r2), name_at=name_at, name=name,
             name_crc=struct.unpack_from('<I', a, 0x28)[0], flags=struct.unpack_from('<I', a, 0x2C)[0],
             nch=a[0x31])
    if data_off == 0x34:
        d['data'] = struct.unpack_from('<I4f', a, 0x34)
        d['extra'] = struct.unpack_from('<I', a, 0x48)[0]
    return d


# ---------------------------------------------------------------- BARS
class Bars:
    def __init__(self, raw):
        b = bytes(raw)
        if b[:4] != b'BARS':
            raise BarsError('not BARS')
        size, bom, ver, n = struct.unpack_from('<IHHI', b, 4)
        if bom != 0xFEFF or ver != 0x0102:
            raise BarsError('BARS bom/version %#x/%#x' % (bom, ver))
        if size > len(b) or len(b) - size > 0x40:
            raise BarsError('size field %d != %d' % (size, len(b)))
        self.tail = b[size:]        # a handful of game archives carry stray bytes after the size field's end
        b = b[:size]
        self.version = ver
        hashes = list(struct.unpack_from('<%dI' % n, b, 16))
        offs = struct.unpack_from('<%dI' % (2 * n), b, 16 + 4 * n)
        p = 16 + 12 * n
        m = struct.unpack_from('<I', b, p)[0]
        self.loop_hashes = list(struct.unpack_from('<%dI' % m, b, p + 4))
        self.entries = []
        for i in range(n):
            a, w = offs[2 * i], offs[2 * i + 1]
            asz = struct.unpack_from('<I', b, a + 8)[0]
            amta = b[a:a + asz]
            bw = b[w:w + bwav_size(b, w)]
            f = amta_fields(amta)
            self.entries.append(dict(hash=hashes[i], name=f['name'], amta=amta, bwav=bw,
                                     _amta_off=a, _bwav_off=w))
        self._index = None

    def names(self):
        return [e['name'] for e in self.entries]

    def index(self, name):
        if self._index is None:
            self._index = {}
            for i, e in enumerate(self.entries):
                self._index.setdefault(e['name'], i)       # first entry of a name, as a linear scan finds it
        return self._index.get(name)

    def check(self):
        """structure rules every vanilla archive follows; raises on the first broken one"""
        hs = [e['hash'] for e in self.entries]
        if hs != sorted(hs) or len(set(hs)) != len(hs):
            raise BarsError('hashes not sorted/unique')
        for e in self.entries:
            if crc(e['name']) != e['hash']:
                raise BarsError('hash of %s does not match its name' % e['name'])
            f = amta_fields(e['amta'])
            if f['name_crc'] != e['hash']:
                raise BarsError('AMTA crc of %s does not match' % e['name'])
            if len(e['amta']) % 4:
                raise BarsError('AMTA size of %s not a multiple of 4' % e['name'])
            info = bwav_info(e['bwav'])
            streamed, has_pf = bool(f['flags'] & 1), bool(f['flags'] & 2)
            want_pf = streamed and has_pf
            if bool(info['prefetch']) != want_pf or (streamed and not has_pf and
                                                    any(c['samples_here'] for c in info['channels'])):
                raise BarsError('%s: AMTA flags %#x vs BWAV prefetch %d' % (e['name'], f['flags'],
                                                                            info['prefetch']))
        if self.loop_hashes != sorted(self.loop_hashes) or not set(self.loop_hashes) <= set(hs):
            raise BarsError('loop table broken')
        return True

    def build(self):
        """the archive bytes; identical BWAV bytes share one blob, placed in first-use (entry) order"""
        n = len(self.entries)
        head = 16 + 12 * n + 4 + 4 * len(self.loop_hashes)
        amta_offs = []
        p = head
        for e in self.entries:
            if len(e['amta']) % 4:
                raise BarsError('AMTA size of %s not a multiple of 4' % e['name'])
            amta_offs.append(p)
            p += len(e['amta'])
        blobs = {}
        order = []
        bwav_offs = []
        q = _align(p, ALIGN_BWAV)
        for e in self.entries:
            bw = e['bwav']
            if bw not in blobs:
                blobs[bw] = q
                order.append(bw)
                q = _align(q + len(bw), ALIGN_BWAV)
            bwav_offs.append(blobs[bw])
        total = blobs[order[-1]] + len(order[-1])
        out = bytearray(total)
        struct.pack_into('<4sIHHI', out, 0, b'BARS', total, 0xFEFF, self.version, n)
        struct.pack_into('<%dI' % n, out, 16, *[e['hash'] for e in self.entries])
        flat = []
        for a, w in zip(amta_offs, bwav_offs):
            flat += [a, w]
        struct.pack_into('<%dI' % (2 * n), out, 16 + 4 * n, *flat)
        struct.pack_into('<I%dI' % len(self.loop_hashes), out, 16 + 12 * n, len(self.loop_hashes),
                         *self.loop_hashes)
        for a, e in zip(amta_offs, self.entries):
            out[a:a + len(e['amta'])] = e['amta']
        for bw in order:
            o = blobs[bw]
            out[o:o + len(bw)] = bw
        return bytes(out) + self.tail


def replace_audio(entry, src_amta, src_bwav):
    """give `entry` (a Bars entry dict) the audio of another clip: its BWAV bytes, and the AMTA fields that
    describe the audio (0x2C..0x4C: stream flag, channel block, peak/rms/loudness, extra), keeping the entry's
    own name, name crc and AMTA size. Only the mono 0x34-data layout is accepted (all voice clips use it)."""
    mine, theirs = amta_fields(entry['amta']), amta_fields(src_amta)
    for f in (mine, theirs):
        if f['data_off'] != 0x34 or f['nch'] != 1 or f['name_at'] != AMTA_AUDIO_TO or any(f['offsets']):
            raise BarsError('AMTA layout not the mono voice layout: %s' % f['name'])
    info = bwav_info(src_bwav)
    if len(info['channels']) != 1:
        raise BarsError('source BWAV is not mono')
    a = bytearray(entry['amta'])
    a[AMTA_AUDIO_FROM:AMTA_AUDIO_TO] = src_amta[AMTA_AUDIO_FROM:AMTA_AUDIO_TO]
    entry['amta'] = bytes(a)
    entry['bwav'] = bytes(src_bwav)
