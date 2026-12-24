# Copyright (C) 2026 Ezcky
# SPDX-License-Identifier: GPL-3.0-only
"""Makes docs/sounds from five free sample libraries (all CC0).

    python tools/sounds.py <folder>               everything
    python tools/sounds.py <folder> piano drums   only these

<folder> holds a clone of each library:
    git clone https://github.com/sgossner/VCSL
    git clone https://github.com/sgossner/VSCO-2-CE
    git clone https://github.com/freepats/spanish-classical-guitar
    git clone https://github.com/sfzinstruments/karoryfer.meatbass
    git clone https://github.com/sfzinstruments/virtuosity_drums
VCSL and VSCO-2-CE are large. Needs ffmpeg and tools/requirements.txt.

Each instrument becomes one MP3 holding a handful of notes. Tuning is measured rather than assumed,
notes are matched in loudness, and strings and flute get a seamless loop. Every file starts with a
click at 0.1 s: the page finds it again after decoding, which cancels the delay that MP3 adds.
The table of notes (MAP) and the file sizes (BYTES) in docs/index.html are updated when they change.
"""
import glob, json, os, re, subprocess, sys, tempfile
import numpy as np, soundfile as sf, pyloudnorm as pyln
from scipy.ndimage import maximum_filter1d, uniform_filter1d
from scipy.signal import butter, fftconvolve, resample_poly, sosfiltfilt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT, PAGE = os.path.join(ROOT, 'docs', 'sounds'), os.path.join(ROOT, 'docs', 'index.html')
SR = 44100
TUNED = ['piano', 'guitar', 'strings', 'flute', 'marimba', 'chimes', 'bass', 'harp', 'trumpet', 'clarinet', 'organ', 'vibes',
         'violin', 'horn', 'oboe', 'sax', 'harmonica', 'pizz', 'harpsi', 'kalimba']
ORDER = TUNED + ['drums', 'kits']
FILES = ORDER + ['e' + n for n in TUNED]  # tools/synths.py makes the second lot, the electronic versions
PC = {n: i for i, n in enumerate('C C# D D# E F F# G G# A A# B'.split())} | {'eb': 3, 'gb': 6, 'a': 9, 'c': 0}
LIB = ''


def hz(m):
    return 440 * 2 ** ((m - 69) / 12)


def midi(name, octave):
    """'F#4' as a MIDI number. Two of the libraries name octaves one lower than usual, hence the offset."""
    return 12 * (int(name[-1]) + octave) + PC[name[:-1]]


def load(path):
    found = glob.glob(os.path.join(LIB, path))
    if len(found) != 1:
        sys.exit(f'missing recording: {path}')
    x, sr = sf.read(found[0], always_2d=True)
    if sr != SR:
        x = resample_poly(x, SR // 300, sr // 300, axis=0)
    return x if x.shape[1] == 2 else np.repeat(x, 2, 1)


def highpass(x, f):
    return sosfiltfilt(butter(3, f / (SR / 2), 'high', output='sos'), x, axis=0)


def envelope(x, ms):
    n = max(1, int(ms * SR / 1000))
    return np.sqrt(np.maximum(uniform_filter1d((x ** 2).mean(1), n, mode='constant'), 0) + 1e-20)


def fade(n, up=True):
    w = .5 - .5 * np.cos(np.linspace(0, np.pi, n))
    return (w if up else w[::-1])[:, None]


def loudness(x):
    """the loudest 0.4 seconds, in LUFS"""
    y = np.vstack([x, np.zeros((SR // 2, 2))]) if len(x) < SR // 2 else x
    meter, n, best = pyln.Meter(SR, block_size=.4), int(.4 * SR), -99
    for s in range(0, max(1, min(len(y) - n, int(1.2 * SR))), int(.1 * SR)):
        best = max(best, meter.integrated_loudness(y[s:s + n + 1]) if len(y) >= n + 1 else -99)
    return best


# ---------- tuning ----------

def spectral_pitch(x, lo, hi):
    """the strongest harmonic series between lo and hi, refined to a fraction of a bin"""
    x = x - x.mean()
    n, size = min(len(x), int(SR * 1.2)), 2 ** 19
    s, fr = np.abs(np.fft.rfft(x[:n] * np.hanning(n), size)), np.fft.rfftfreq(size, 1 / SR)
    logs = np.log(s + s.max() * 1e-5)
    peaks = maximum_filter1d(logs, max(3, int(3 * size / SR)))
    cand = np.exp(np.arange(np.log(lo), np.log(hi), .002))
    score = np.zeros(len(cand))
    for h, w in ((1, 1), (2, .8), (3, .6), (4, .4), (5, .25)):
        idx = np.clip((cand * h / (SR / 2) * (size / 2)).round().astype(int), 0, len(logs) - 1)
        score += w * np.where(cand * h < SR / 2, peaks[idx], logs.min())
    c = cand[np.argmax(score)]
    a, b = np.searchsorted(fr, [c * .97, c * 1.03])
    i = a + np.argmax(s[a:b])
    l, m, r = np.log(s[i - 1:i + 2] + 1e-12)
    return (i + .5 * (l - r) / (l - 2 * m + r)) * SR / size


def tune(x, m, how):
    """Measured pitch near the nominal one, as a MIDI number. 'period' averages over a second of vibrato;
    'partial' takes the loudest partial, for bars and tubes, whose overtones are not in tune with it."""
    y = highpass(x, hz(m) * .6)
    y = y.mean(1) if abs(x.mean(1)).max() > .3 * abs(x).max() else y[:, 0]
    if how == 'partial':
        return 69 + 12 * np.log2(spectral_pitch(y, hz(m) * .94, hz(m) * 1.06) / 440)
    up = 4 if m > 70 else 2
    y, rate = resample_poly(y[:int(1.4 * SR)], up, 1), SR * up
    hop, found = max(int(.05 * rate), int(rate / hz(m) * 8)), []
    for s in range(int(.06 * rate), len(y) - hop * 2, hop):
        w = y[s:s + hop * 2]
        a, b = int(rate / (hz(m) * 1.05)), int(rate / (hz(m) * .95)) + 2
        n = len(w) - b
        d = np.array([((w[:n] - w[t:t + n]) ** 2).sum() for t in range(a, b)])
        i = int(np.argmin(d))
        if 0 < i < len(d) - 1:
            found.append((rate / (a + i + .5 * (d[i - 1] - d[i + 1]) / (d[i - 1] - 2 * d[i] + d[i + 1] + 1e-12)), float((w ** 2).sum())))
    f = np.array(found)
    o = np.argsort(f[:, 0])
    c = np.cumsum(f[o, 1])
    return 69 + 12 * np.log2(f[o, 0][np.searchsorted(c, c[-1] / 2)] / 440)


# ---------- one note ----------

def struck(path, m, dur, cut=.6, how='period'):
    """a note that rings and dies away: piano, guitar, marimba, chimes, bass"""
    x = highpass(load(path), max(28, hz(m) * cut))
    e = envelope(x, 2)
    a = max(0, int(np.argmax(e > e[:int(1.5 * SR)].max() * .12)) - int(.003 * SR))
    y = x[a:a + int(dur * SR)].copy()
    n = int(.0015 * SR)
    y[:n] *= fade(n)
    pitch = tune(y[int(.05 * SR):], m, how)
    t = min(len(y) // 2, int(.45 * dur * SR))
    y[-t:] *= fade(t, False)
    return y, pitch, None


def held(path, m, start=.25, loop=2.2, xf=.45, fin=.03, settle=.9, flat=False):
    """a note that lasts as long as it is held: strings, flute. Returns the loop points too."""
    x = highpass(load(path), max(28, hz(m) * .6))
    e = envelope(x, 40)
    mid = np.median(e[int(.8 * SR):int(4 * SR)])
    y = x[max(0, int(np.argmax(e > mid * start)) - int(fin * SR)):].copy()
    n = int(fin * SR)
    y[:n] *= fade(n)
    pitch = tune(y[int(.5 * SR):int(3 * SR)], m, 'period')
    ls, xn = int(settle * SR), int(xf * SR)
    quiet = envelope(y[ls + SR:], 60) < mid * .2
    avail = (int(np.argmax(quiet)) if quiet.any() else len(quiet)) + SR
    length = min(int(loop * SR), avail - xn - int(.3 * SR))
    # level out slow swells, or the loop would pulse
    g = envelope(y, 420)
    k = np.clip(np.median(g[ls - xn:ls + length]) / g, .35, 3.2)
    gain, s0, r = np.ones(len(y)), 0 if flat else ls - xn, int(.35 * SR)
    gain[s0:] = k[s0:]
    if not flat:
        gain[max(0, s0 - r):s0] = np.linspace(1, k[s0], s0 - max(0, s0 - r))
    y *= gain[:, None]
    if flat:
        y[:n] *= fade(n)
    # the join within 30 ms where both sides of the crossfade agree best
    both = abs(y.sum(1)).max() > .3 * abs(y).max()
    src = y.sum(1) if both else y[:, 0]
    ref = src[ls - xn:ls] - src[ls - xn:ls].mean()
    w = int(.03 * SR)
    seg = src[ls + length - xn - w:ls + length + w]
    cc = fftconvolve(seg, ref[::-1], 'valid')
    power = np.sqrt(uniform_filter1d(seg ** 2, xn, mode='constant')[xn // 2:xn // 2 + len(cc)] * xn + 1e-12) * np.sqrt((ref ** 2).sum())
    cc = cc / power[:len(cc)]
    i = int(np.argmax(cc))
    le, rr = ls + length - w + i, max(0, min(1, float(cc[i])))
    t = np.linspace(0, 1, xn)[:, None]
    fi = np.sin(t * np.pi / 2) ** 2
    fo = 1 - fi
    z = y[:le + int(.02 * SR)].copy()
    z[le - xn:le] = (y[le - xn:le] * fo + y[ls - xn:ls] * fi) / np.sqrt(fi ** 2 + fo ** 2 + 2 * rr * fi * fo)
    z[le:] = y[ls:ls + len(z) - le]
    return z, pitch, (ls / SR, le / SR)


# ---------- one file ----------

def click():
    head, c = np.zeros((int(.2 * SR), 2)), int(.1 * SR)
    head[c - 22:c + 23] = np.hanning(45)[:, None] * .8
    return head


def encode(name, x, quality, joint):
    with tempfile.NamedTemporaryFile(suffix='.wav') as w:
        sf.write(w.name, x, SR, subtype='PCM_16')
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', w.name, '-c:a', 'libmp3lame', '-q:a', str(quality), *joint, os.path.join(OUT, name + '.mp3')], check=True)
    print(f'{name}: {len(x) / SR:.1f} s, {os.path.getsize(os.path.join(OUT, name + ".mp3")) // 1024} KB')


def build(name, notes, mono, target):
    parts, table = [click()], []
    pos = len(parts[0])
    for make, path, m, kw in notes:
        y, pitch, loop = make(path, m, **kw)
        if mono:  # the louder microphone: adding the two would hollow out the sound
            c = int(np.argmax((y ** 2).sum(0)))
            y = np.repeat(y[:, c:c + 1], 2, 1)
        y = y * min(10 ** ((target - loudness(y)) / 20), .89 / np.abs(y).max())
        entry = {'n': round(float(pitch), 3), 's': round(pos / SR, 4), 'd': round(len(y) / SR, 3)}
        if loop:
            entry |= {'a': round(pos / SR + loop[0], 7), 'b': round(pos / SR + loop[1], 7)}
        table.append(entry)
        gap = np.zeros((int(.08 * SR), 2))
        parts += [y, gap]
        pos += len(y) + len(gap)
    x = np.vstack(parts)
    encode(name, x[:, :1] if mono else x, 5, ['-joint_stereo', '1'])
    return table


def piano():
    path = 'VCSL/Chordophones/Zithers/Grand Piano, Steinway B/Sus/JHPiano_Sus_Close_%s_vl3_rr1.wav'
    names = [f'{n}{o}' for o in range(1, 7) for n in ('D', 'F#', 'A#')]
    dur = lambda m: 6.0 if m < 52 else 5.0 if m < 66 else 3.6 if m < 78 else 2.4
    return build('piano', [(struck, path % s, midi(s, 1), dict(dur=dur(midi(s, 1)), cut=.5)) for s in names if midi(s, 1) >= 33], False, -20)


def guitar():
    names = 'E2 G2 B2 D3 F3 G#3 B3 D4 F#4 A#4 C#5 F5 G#5 C6'.split()
    dur = lambda m: 4.2 if m < 55 else 3.2 if m < 66 else 2.2 if m < 76 else 1.3
    return build('guitar', [(struck, f'spanish-classical-guitar/samples/{s}.flac', midi(s, 1), dict(dur=dur(midi(s, 1)), cut=.7)) for s in names], True, -20)


def strings():
    cello, violins = 'VSCO-2-CE/Strings/Cello Section/susvib/susvib_%s_v1_1.wav', 'VSCO-2-CE/Strings/Violin Section/susVib/VlnEns_susVib_%s_v1.wav'
    low = [(held, cello % s, midi(s, 2), dict(start=.4, flat=True, fin=.05)) for s in 'C1 E1 G1 B1 D2 F2 A2'.split()]
    high = [(held, violins % s, midi(s, 2), dict(start=.6, flat=True, fin=.06)) for s in 'B2 D3 F#3 A3 C4 E4 G4 B4 D5'.split()]
    return build('strings', low + high, False, -23)


def flute():
    path = 'VSCO-2-CE/Woodwinds/Flute/susvib/LDFlute_susvib_%s_v1_1.wav'
    kw = dict(start=.3, loop=2.0, xf=.35, settle=.8, fin=.02)
    return build('flute', [(held, path % s, midi(s, 2), kw) for s in 'C3 E3 A3 C4 E4 A4 C5 E5 A5 C6'.split()], True, -21)


def marimba():
    path = 'VCSL/Idiophones/Struck Idiophones/Marimba/Marimba_hit_Outrigger_%s_med_01.wav'
    dur = lambda o: 2.4 if o < 3 else 1.7 if o < 4 else 1.2
    return build('marimba', [(struck, path % s, midi(s, 2), dict(dur=dur(int(s[-1])), cut=.7, how='partial')) for s in 'F1 C2 G2 B2 F3 C4 G4 B4 F5 C6'.split()], True, -20)


def chimes():
    path = 'VCSL/Idiophones/Struck Idiophones/Hand Chimes/sus_%s_r01_main.wav'
    dur = lambda o: 4.5 if o < 4 else 3.6 if o < 5 else 2.6
    return build('chimes', [(struck, path % s, midi(s, 2), dict(dur=dur(int(s[-1])), cut=.7, how='partial')) for s in 'C3 E3 G#3 C4 E4 G#4 C5 E5 G#5 C6'.split()], True, -21)


def bass():
    dur = lambda o: 2.8 if o < 2 else 2.4 if o < 3 else 1.8
    return build('bass', [(struck, f'karoryfer.meatbass/Samples/pizz/{s}_vl3_rr1.wav', midi(s, 1), dict(dur=dur(int(s[-1])), cut=.75)) for s in 'eb1 gb1 a1 c2 eb2 gb2 a2 c3 eb3 gb3 a3 c4'.split()], True, -19)


def harp():
    path = 'VCSL/Chordophones/Composite Chordophones/Concert Harp/KSHarp_%s_f*.wav'
    dur = lambda m: 4.6 if m < 58 else 3.6 if m < 70 else 2.4 if m < 80 else 1.6
    return build('harp', [(struck, path % s, midi(s, 1), dict(dur=dur(midi(s, 1)), cut=.7)) for s in 'F2 A2 C3 E3 G3 B3 D4 F4 A4 C5 E5 G5 B5 D6 F6'.split()], True, -20)


def trumpet():
    path = 'VSCO-2-CE/Brass/Trumpet/susvib/Sum_SHTrumpet_susvib_%s_v2_rr1.wav'
    kw = dict(start=.3, loop=1.7, xf=.35, settle=.8, fin=.015)
    return build('trumpet', [(held, path % s, midi(s, 2), kw) for s in 'F2 A2 C3 D#3 G3 A#3 D4 F4 A4 C5'.split()], True, -21)


def clarinet():
    path = 'VSCO-2-CE/Woodwinds/Clarinet/susLong/DCClar_susLong_%s_v2_rr1_sum.wav'
    kw = dict(start=.3, loop=2.0, xf=.35, settle=.8, fin=.02)
    return build('clarinet', [(held, path % s, midi(s, 2), kw) for s in 'D2 F2 A#2 D3 F3 A#3 D4 F4 A#4 D5'.split()], True, -21)


def organ():
    path = "VCSL/Aerophones/Edge-blown Aerophones/Renaissance Organ/8'/RenOrgan_8foot_Room_%s_rr1.wav"
    kw = dict(start=.4, loop=2.0, xf=.4, settle=.8, fin=.012)
    return build('organ', [(held, path % s, midi(s, 2), kw) for s in 'E1 A#1 E2 G#2 C3 E3 G#3 C4 E4 G#4 C5 E5'.split()], True, -22)


def vibes():
    path = 'VCSL/Idiophones/Struck Idiophones/Vibraphone/Soft Mallets/Vibes_soft_%s_v2_rr1_Main.wav'
    dur = lambda m: 3.8 if m < 70 else 3 if m < 80 else 2.2
    return build('vibes', [(struck, path % s, midi(s, 2), dict(dur=dur(midi(s, 2)), cut=.7, how='partial')) for s in 'F2 A2 C3 E3 G3 B3 D4 F4 A4 C5 E5'.split()], True, -21)


def violin():
    path = 'VSCO-2-CE/Strings/Solo Violin/Arco Vib/LLVln_ArcoVib_%s_f.wav'
    kw = dict(start=.35, loop=1.9, xf=.35, settle=.8, fin=.03)
    return build('violin', [(held, path % s, midi(s, 1), kw) for s in 'G3 C4 E4 G4 A4 C5 E5 G5 A5 C6 E6 G6 C7'.split()], True, -22)


def horn():
    path = 'VSCO-2-CE/Brass/F Horn/sus/MOHorn_sus_%s_v2_1.wav'
    kw = dict(start=.3, loop=1.9, xf=.35, settle=.8, fin=.02)
    top = [(held, f'VSCO-2-CE/Brass/F Horn/sus/MOHorn_sus_{s}_v1_1.wav', midi(s, 2), kw) for s in ('D4', 'F4')]
    return build('horn', [(held, path % s, midi(s, 2), kw) for s in 'C1 D#1 G1 A#1 D2 F2 A2 C3'.split()] + top, True, -21)


def oboe():
    path = 'VSCO-2-CE/Woodwinds/Oboe/Vib/Oboe_Vib_%s_v3_Main.wav'
    kw = dict(start=.3, loop=1.8, xf=.35, settle=.8, fin=.02)
    return build('oboe', [(held, path % s, midi(s, 2), kw) for s in 'A#2 D3 F3 A#3 D4 F4 A#4 D5 F5'.split()], True, -22)


def sax():
    path = 'VCSL/Aerophones/Reed Aerophones/Tenor Saxophone/Non-Vibrato/BrettTenor_NV_Main_%s_vl2_rr1.wav'
    kw = dict(start=.3, loop=1.7, xf=.35, settle=.7, fin=.015)
    return build('sax', [(held, path % s, midi(s, 2), kw) for s in 'G#1 C2 E2 G#2 C3 E3 G#3 C4 E4 G#4 C5 E5'.split()], True, -21)


def harmonica():
    path = 'VCSL/Aerophones/Free Aerophones/Harmonica-Hohner-Super64/Sustains/Normal/Hohner-Super64_Normal _%s.wav'
    kw = dict(start=.3, loop=1.7, xf=.35, settle=.7, fin=.02)
    return build('harmonica', [(held, path % s, midi(s, 2), kw) for s in 'C2 E2 G2 C3 E3 G3 C4 E4 G4 C5 E5 G5'.split()], True, -22)


def pizz():
    cello, violins = 'VSCO-2-CE/Strings/Cello Section/pizzT/pizzT_%s_v2_RR1.wav', 'VSCO-2-CE/Strings/Violin Section/Pizz/VlnEns_Pizz_%s_v2_rr1.wav'
    low = [(struck, cello % s, midi(s, 2), dict(dur=1.4, cut=.7)) for s in 'C1 E1 G1 B1 D2 F2'.split()]
    high = [(struck, violins % s, midi(s, 2), dict(dur=.9 if s < 'D5' else .7, cut=.7)) for s in 'G2 B2 D3 F#3 A3 C4 E4 G4 B4 D5'.split()]
    return build('pizz', low + high, False, -20)


def harpsi():
    path = 'VCSL/Chordophones/Zithers/Harpsichord, French/Sustains/Harpsi2_Normal_%s_rr1_Main.wav'
    dur = lambda m: 3.6 if m < 52 else 2.8 if m < 66 else 2 if m < 78 else 1.4
    return build('harpsi', [(struck, path % s, midi(s, 2), dict(dur=dur(midi(s, 2)), cut=.6)) for s in 'C1 E1 G#1 C2 E2 G#2 C3 E3 G#3 C4 E4 G#4 C5'.split()], True, -21)


def kalimba():
    path = 'VCSL/Idiophones/Plucked Idiophones/Kalimba, Tanzania/MBira3_pluck_Main_%s_*_50_100_rr2.wav'
    dur = lambda m: 2 if m < 66 else 1.5 if m < 80 else 1
    names = 'G1 C#2 F2 A#2 C#3 F3 A#3 C#4 G4 B4 E5 G#5 C#6'.split()
    return build('kalimba', [(struck, path % s, midi(s, 2), dict(dur=dur(midi(s, 2)), cut=.6, how='partial')) for s in names], True, -20)


# ---------- six kits of four sounds, two takes each: the first three in one file, the rest in another ----------

rng = np.random.default_rng(7)


def best(path):
    x = load(path)
    return x[:, int(np.argmax((x ** 2).sum(0)))]


def mic(name, drum, take):
    return load(f'virtuosity_drums/Samples/{name}/{drum}/{name}_{take}.flac').mean(1)


def cut(x, dur, low=30, rel=.4, on=.08):
    x = highpass(x[:, None], low)[:, 0]
    e = np.sqrt(np.maximum(uniform_filter1d(x ** 2, 88), 0) + 1e-20)
    a = max(0, int(np.argmax(e > e.max() * on)) - int(.002 * SR))
    y = x[a:a + int(dur * SR)].copy()
    n, t = int(.001 * SR), int(rel * len(y))
    y[:n] *= fade(n)[:, 0]
    y[-t:] *= fade(t, False)[:, 0]
    return y


def mix(*pairs):
    n = min(len(a) for a, _ in pairs)
    return sum(a[:n] * g for a, g in pairs)


def seconds(d):
    return np.arange(int(d * SR)) / SR


def boom(v):
    x = seconds(.75)
    f = 46 + 150 * np.exp(-x * 42) + 18 * np.exp(-x * 9)
    y = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-x * (5.2 + v))
    return np.tanh((y + .35 * np.exp(-x * 220) * rng.standard_normal(len(x)) * .5) * 1.5)


def snap(v):
    x = seconds(.34)
    b = sosfiltfilt(butter(2, [900 / (SR / 2), 5200 / (SR / 2)], 'band', output='sos'), rng.standard_normal(len(x)))
    e = sum(np.where(x >= d, np.exp(-(x - d) * a), 0) for d, a in ((0, 190), (.0105, 170), (.021, 150), (.031, 17 + v)))
    return b * e * 1.1 + np.sin(2 * np.pi * (185 * x)) * np.exp(-x * 34) * .5


def metal(d, k, v=0):
    x = seconds(d)
    y = sum(np.sign(np.sin(2 * np.pi * f * (1 + .002 * v) * x + i)) for i, f in enumerate((263, 400, 421, 474, 587, 845)))
    return sosfiltfilt(butter(4, 7200 / (SR / 2), 'high', output='sos'), y + rng.standard_normal(len(x)) * 1.2) * np.exp(-x * k)


def pack(name, hits):
    parts, table = [click()[:, 0]], {}
    pos = len(parts[0])
    for kit, lane, takes, target in hits:
        for y in takes:
            pad = np.repeat(np.concatenate([y, np.zeros(max(0, SR // 2 - len(y)))])[:, None], 2, 1)
            now = pyln.Meter(SR, block_size=.4).integrated_loudness(pad[:int(.4 * SR) + 1])
            y = y * min(10 ** ((target - now) / 20), .92 / np.abs(y).max())
            y[-200:] *= np.linspace(1, 0, 200)
            table.setdefault(kit, [[] for _ in range(4)])[lane].append([round(pos / SR, 4), round(len(y) / SR, 3)])
            gap = np.zeros(int(.07 * SR))
            parts += [y, gap]
            pos += len(y) + len(gap)
    encode(name, np.concatenate(parts), 3, [])
    return table


def drums():
    p = 'VCSL/Idiophones/Struck Idiophones/'
    kick = lambda r: mix(*((mic(m, 'kick', f'kick_snoff_vl3_rr{r}'), g) for m, g in (('kickmic', 1), ('oh', 2.2), ('mid', 1))))
    snare = lambda v: mix((mic('snaremic', 'snare', f'snare_center_vl{v}'), .7), (mic('oh', 'snare', f'snare_center_vl{v}'), 1))
    hits = [
        ('kit', 0, [cut(kick(r), .55) for r in (1, 2)], -17),
        ('kit', 1, [cut(snare(v), .6, 90) for v in (20, 22)], -19.5),
        ('kit', 2, [cut(mic('oh', 'hh', f'hh_closed_vl3_rr{r}'), .3, 300, .6) for r in (1, 2)], -27),
        ('kit', 3, [cut(mic('oh', 'ride', f'ride_ride_vl2_rr{r}'), 2.0, 250, .7) for r in (1, 2)], -27),
        ('hand', 0, [cut(best(p + f'Cajon/Cajon_hit3_f_rr{r}.wav'), .45) for r in (1, 2)], -17.5),
        ('hand', 1, [cut(best(p + f'Claps/Clap_rr{r}.wav'), .45, 200) for r in (2, 4)], -22),
        ('hand', 2, [cut(best(p + f'Shaker, Small/Mid_Shaker{f}.wav'), .17, 1800, .5, .2) for f in ('HighFaster_Down_rr1', 'LowFaster_Down_rr2')], -28),
        ('hand', 3, [cut(best(p + f'Triangles/Triangle6_Hit_v2_rr{r}_Mid.wav'), 1.4, 900, .75) for r in (1, 2)], -29),
        ('volt', 0, [boom(0), boom(.4)], -16),
        ('volt', 1, [snap(0), snap(2)], -20),
        ('volt', 2, [metal(.09, 48), metal(.09, 44, 1)], -28),
        ('volt', 3, [metal(.42, 9), metal(.42, 8.4, 1)], -27)]
    return pack('drums', hits)


def dust(kind, v):
    """a tired tape of a small kit: short, dull and a little crushed"""
    rng, x = np.random.default_rng([len(kind), v]), seconds({'kick': .4, 'snare': .26, 'hat': .07, 'open': .3}[kind])
    if kind == 'kick':
        y = np.sin(2 * np.pi * np.cumsum(52 + 70 * np.exp(-x * 34)) / SR) * np.exp(-x * (9 + v)) + .2 * np.exp(-x * 300) * rng.standard_normal(len(x))
        top = 1800
    elif kind == 'snare':
        y = rng.standard_normal(len(x)) * np.exp(-x * (21 + 2 * v)) + .9 * np.sin(2 * np.pi * 196 * x) * np.exp(-x * 30)
        top = 4200
    else:
        y = sosfiltfilt(butter(2, 5200 / (SR / 2), 'high', output='sos'), rng.standard_normal(len(x))) * np.exp(-x * (60 if kind == 'hat' else 13 + v))
        top = 8800
    y = np.round(np.repeat(y[::3], 3)[:len(x)] * 24) / 24  # a third of the sample rate, a few bits
    return cut(sosfiltfilt(butter(2, top / (SR / 2), output='sos'), np.tanh(1.4 * y)), x[-1], 40, .3)


def kits():
    i, m = 'VCSL/Idiophones/Struck Idiophones/', 'VCSL/Membranophones/Struck Membranophones/'
    return pack('kits', [
        ('latin', 0, [cut(best(m + f'Conga/Tumba_HitN_v3_rr{r}_Sum.wav'), .6) for r in (1, 2)], -18),
        ('latin', 1, [cut(best(m + f'Conga/Quinto_HitN_v3_rr{r}_Sum.wav'), .5, 80) for r in (1, 2)], -19.5),
        ('latin', 2, [cut(best(i + f'Cabasa/Cabasa1_Hit_rr{r}_Mid.wav'), .2, 1200, .5, .15) for r in (1, 2)], -28),
        ('latin', 3, [cut(best(i + f'Cowbells/Cowbell1_Normal_v{v}_rr1_Mid.wav'), .5, 300) for v in (2, 3)], -27),
        ('march', 0, [cut(best(m + f'Bass Drum 1/BDrumNew_hit_v5_rr{r}_Sum.wav'), 1.3, 26, .7) for r in (1, 2)], -17.5),
        ('march', 1, [cut(best(m + f'Snare Drum, Modern 1/Snare2_HitSN_v7_rr{r}_Mid.wav'), .5, 90) for r in (1, 2)], -20.5),
        ('march', 2, [cut(best(i + f'Tambourine 1/Tamb1_Hit_v{v}_rr1_Mid.wav'), .4, 500, .6) for v in (1, 2)], -28),
        ('march', 3, [cut(best(i + f'Suspended Cymbal 1/susCymb1_hit_{v}1.wav'), 2.6, 180, .8) for v in ('mp', 'f')], -27),
        ('dust', 0, [dust('kick', 0), dust('kick', 1)], -17),
        ('dust', 1, [dust('snare', 0), dust('snare', 1)], -20.5),
        ('dust', 2, [dust('hat', 0), dust('hat', 1)], -29),
        ('dust', 3, [dust('open', 0), dust('open', 1)], -28)])


# ---------- the tables inside the page ----------

def literal(page, name):
    """where `const NAME = {...}` stands in the page, and what it holds"""
    a = page.index('{', page.index(f'const {name} = '))
    depth, b = 0, a
    while True:
        depth += {'{': 1, '}': -1}.get(page[b], 0)
        b += 1
        if not depth:
            return a, b, json.loads(re.sub(r'(\w+):', r'"\1":', page[a:b]))


def update_page(tables):
    page = open(PAGE, encoding='utf-8').read()
    sizes = {n: os.path.getsize(os.path.join(OUT, n + '.mp3')) for n in FILES if os.path.exists(os.path.join(OUT, n + '.mp3'))}
    for name, new in (('MAP', tables), ('BYTES', sizes)):
        a, b, old = literal(page, name)
        merged = {n: new.get(n, old.get(n)) for n in FILES if n in new or n in old}
        if merged != old:
            page = page[:a] + re.sub(r'"([a-z]\w*)":', r'\1:', json.dumps(merged, separators=(', ', ': '))) + page[b:]
            print('updated', name, 'in docs/index.html')
    open(PAGE, 'w', encoding='utf-8').write(page)


if __name__ == '__main__':
    if len(sys.argv) < 2 or sys.argv[1].startswith('-'):
        sys.exit(__doc__)
    LIB = sys.argv[1]
    wanted = sys.argv[2:] or ORDER
    os.makedirs(OUT, exist_ok=True)
    update_page({n: globals()[n]() for n in ORDER if n in wanted})
