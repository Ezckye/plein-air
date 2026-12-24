# Copyright (C) 2026 Ezcky
# SPDX-License-Identifier: GPL-3.0-only
"""Makes the electronic version of each instrument in docs/sounds, from arithmetic alone.

    python tools/synths.py                all twenty
    python tools/synths.py ebass eflute   only these

    epiano    electric piano: a metal bar swinging past a pickup
    eguitar   electric guitar: a plucked string, its pickup, an amplifier and a speaker
    estrings  string machine, five saws a little apart from each other
    eflute    a soft lead with a late vibrato
    emarimba  a pluck, bright for a moment and gone
    echimes   glass bells
    ebass     a fat bass that closes after the attack
    eharp     a glassy pluck that rings on, two strings a little apart
    etrumpet  synth brass: the filter opens as the note swells
    eclarinet a games console's square wave
    eorgan    electric organ: nine drawbars and a slowly turning speaker
    evibes    a music box
    eviolin   a solo lead: two saws gliding into the note, with a deep vibrato
    ehorn     a warm pad that opens slowly
    eoboe     a thin, reedy pulse whose width keeps moving
    esax      a growling lead, driven hard
    eharmonica a choir of saws singing 'ah'
    epizz     a stab: bright, short, with an octave below
    eharpsi   a clavinet: a struck string between two pickups
    ekalimba  a steel drum

Needs ffmpeg and tools/requirements.txt. The files have the same layout as the recorded ones, and the tables
in docs/index.html are updated in the same way: see tools/sounds.py. Held notes are built so that the
loop is a whole number of cycles of everything that moves, which leaves no seam to hide.
"""
import os, subprocess, sys
import numpy as np
from scipy.signal import butter, lfilter, sosfilt
from sounds import OUT, SR, build, fade, hz, update_page


def seconds(d):
    return np.arange(int(round(d * SR))) / SR


def rise(lo, hi, t):
    x = np.clip((t - lo) / (hi - lo), 0, 1)
    return x * x * (3 - 2 * x)


def sine(turns):
    return np.sin(2 * np.pi * turns)


def through(f, cut, res):
    """how much of a frequency passes two 12 dB filters in a row"""
    x = f / cut
    return 1 / ((1 - x * x) ** 2 + (x / res) ** 2)


def wave(turns, f, level, cut, res=.7, top=17000):
    """A wave as a sum of its harmonics, each scaled by the filter as it moves. Nothing above 17 kHz is made, so nothing folds back."""
    z = np.exp(2j * np.pi * turns)
    w, out = z.copy(), np.zeros(len(turns))
    for k in range(1, int(top / f) + 1):
        a = level(k)
        if np.any(a):
            out += a * through(k * f, cut, res) * w.imag
        w *= z
    return out


saw = lambda k: 1 / k
square = lambda k: k % 2 / k


def band(x, lo, hi, order=2):
    return sosfilt(butter(order, [lo / (SR / 2), min(hi, 21000) / (SR / 2)], 'band', output='sos'), x)


def low(x, f, order=2):
    return sosfilt(butter(order, f / (SR / 2), output='sos'), x)


def high(x, f, order=2):
    return sosfilt(butter(order, f / (SR / 2), 'high', output='sos'), x)


def bump(x, f, db, q):
    """a bell-shaped lift or dip"""
    a, w = 10 ** (db / 40), 2 * np.pi * f / SR
    s, c = np.sin(w) / (2 * q), np.cos(w)
    return lfilter([1 + s * a, -2 * c, 1 - s * a], [1 + s / a, -2 * c, 1 - s / a], x)


def noise(m, n):
    return np.random.default_rng(1000 + m).standard_normal(n)


def finish(x, attack=.0015, tail=.45):
    """stereo, a clean start, and the last part faded out"""
    x = x if x.ndim == 2 else np.repeat(x[:, None], 2, 1)
    n, t = int(attack * SR), int(tail * len(x))
    x[:n] *= fade(n)
    if t:
        x[-t:] *= fade(t, False)
    return x


# ---------- struck and plucked: they ring and die away ----------

def epiano(_, m, dur):
    t, f = seconds(dur), hz(m)
    env = .35 * np.exp(-t / .2) + .65 * np.exp(-t / (2.9 * 2 ** (-(m - 48) / 20)))
    swing = 2.4 * 2 ** (-(m - 45) / 30) * env

    def tine(f, turn=0):  # a bar swings past a pickup, a little off centre: the harder it swings, the more it growls
        near = 1 / (1 + (swing * sine(f * t + turn) - .45) ** 2)
        return np.gradient(near) * SR / (2 * np.pi * f)

    x = tine(f) + .45 * tine(f * 2 ** (2.4 / 1200), .1)
    x /= np.abs(x).max()
    ping = sine(min(14, int(11000 / f)) * f * t)
    x += .2 * sine(f * t + 1.8 * np.exp(-t / .12) / (2 * np.pi) * ping) * np.exp(-t / .3)
    x += .05 * low(noise(m, len(t)), 900) * np.exp(-t / .012)
    x = high(np.tanh(1.3 * x), 24)
    sway = .16 * sine(4.4 * t)
    return finish(np.stack([x * (1 + sway), x * (1 - sway)], 1)), m, None


def eguitar(_, m, dur):
    t, f = seconds(dur), hz(m)
    stiff, hold = 5e-5 * 2 ** (-(m - 40) / 18), 4 * 2 ** (-(m - 40) / 26)
    x = np.zeros(len(t))
    for k in range(1, int(9000 / f) + 1):  # the string: plucked near the bridge, heard by a pickup a fifth of the way along
        fk = k * f * np.sqrt(1 + stiff * k * k) / np.sqrt(1 + stiff)
        a, d = np.sin(np.pi * k * .13) * np.sin(np.pi * k * .21) / k, 1 / hold + 4e-7 * fk * fk
        x += a * (.75 * sine(fk * t) * np.exp(-t * d) + .3 * sine((fk + .22) * t + .3) * np.exp(-t * d * .6))
    x /= np.abs(x).max()
    x += .12 * band(noise(m, len(t)), 1500, 5000) * np.exp(-t / .004)
    x = low(x, 3900)
    x = np.tanh(3.4 * x / np.abs(x).max() + .18) - np.tanh(.18)  # the amplifier, just breaking up
    x = bump(bump(low(high(x, 85), 4800, 4), 2300, 4, 1.1), 450, -2.5, .9)
    return finish(x, .0008), m, None


def emarimba(_, m, dur):
    t, f = seconds(dur), hz(m)
    cut = np.minimum(f * (1.2 + 16 * np.exp(-t / .12)) + 250, 14000)
    x = sum(wave(f * 2 ** (c / 1200) * t + p, f, saw, cut, .95) for c, p in ((-9, 0), (9, .31))) + wave(f * t, f, square, cut, .95)
    return finish(x * np.exp(-t / (.55 * 2 ** (-(m - 60) / 30))), .0006, .3), m, None


def echimes(_, m, dur):
    t, f = seconds(dur), hz(m)
    long = 2.1 * 2 ** (-(m - 72) / 24)
    strike = 1.7 * min(1, 1500 / f) * np.exp(-t / .18)
    x = .75 * sine(f * t + strike / (2 * np.pi) * sine(3.5 * f * t)) * np.exp(-t / long)
    x += .35 * sine(f * 2 ** (1.4 / 1200) * t + .2) * np.exp(-t / long)
    x += .24 * sine(2.002 * f * t) * np.exp(-t / (.5 * long)) + .08 * sine(3.01 * f * t) * np.exp(-t / (.3 * long))
    if 7 * f < 16000:
        x += .12 * sine(7 * f * t) * np.exp(-t / .05)
    return finish(x * (1 - .1 * rise(.1, .6, t) * (1 - np.cos(2 * np.pi * 5.1 * t)) / 2), .001), m, None


def eharp(_, m, dur):
    t, f = seconds(dur), hz(m)
    long = 1.5 * 2 ** (-(m - 60) / 26)
    bite = 1.9 * min(1, 1200 / f) * np.exp(-t / .09)
    side = [sine(f * 2 ** (c / 1200) * t + bite / (2 * np.pi) * sine(2 * f * t) + .4 * bite / (2 * np.pi) * sine(5 * f * t)) for c in (-4, 4)]
    x = np.stack([side[0] + .45 * side[1], side[1] + .45 * side[0]], 1) * np.exp(-t / long)[:, None]
    return finish(x, .001), m, None


def evibes(_, m, dur):
    t, f = seconds(dur), hz(m)
    long = .95 * 2 ** (-(m - 72) / 26)
    x = sum(a * sine(r * f * t + p) * np.exp(-t / (long * d)) for r, a, p, d in ((1, 1, 0, 1), (2, .16, .1, .6), (6.27, .34, .3, .16), (17.55, .1, .2, .04)) if r * f < 16000)
    x += .06 * band(noise(m, len(t)), 2500, 9000) * np.exp(-t / .004)  # the pin letting go
    return finish(x, .0008), m, None


# ---------- held: a start, then a loop ----------

def estrings(_, m, start=.8, loop=2.0):
    t, f = seconds(start + loop + .02), hz(m)
    rng = np.random.default_rng(m)
    cut = min(9000, 4000 + 6 * f) * (.55 + .45 * rise(0, .5, t)) * (1 + .05 * sine(t / loop))
    thin = lambda k: 1 / k / np.hypot(1, 250 / (k * f))  # the old machines had little below 250 Hz, which leaves room for the bass
    x = np.zeros((len(t), 2))
    for cents, side in ((-16, -.9), (-7, .6), (0, 0), (7, -.6), (16, .9)):
        fi = round(f * 2 ** (cents / 1200) * loop) / loop
        n, p = int(rng.integers(1, 4)), rng.random()
        drift = fi * 3 / 1731 * loop / (2 * np.pi * n) * np.cos(2 * np.pi * (n * t / loop + p))  # three cents, slowly
        y = wave(fi * t + drift + rng.random(), f, thin, cut)
        x += y[:, None] * np.cos(np.pi / 4 * (1 + np.array([side, -side])))[None]
    if m < 72:
        x += .2 * wave(round(2 * f * loop) / loop * t, 2 * f, thin, cut)[:, None]
    # five saws a few cents apart have the middle one's pitch
    pitch = 69 + 12 * np.log2(round(f * loop) / loop / 440)
    return finish(x * rise(0, .16, t)[:, None], .002, 0), pitch, (start, start + loop)


def eflute(_, m, start=.8, loop=2.0):
    t = seconds(start + loop + .02)
    f = round(hz(m) * loop) / loop
    vibrato = 13 / 1731 * rise(.2, .7, t) * sine(5.5 * t)
    turns = np.cumsum(f * (1 + vibrato - 28 / 1731 * np.exp(-t / .03))) / SR
    cut = min(9500, max(1800, 8 * f)) * (1 + np.exp(-t / .05))
    tri = wave(turns, f, lambda k: k % 2 * (-1) ** (k // 2) / k ** 2, cut, .8)
    duty = .28 + .04 * np.cos(2 * np.pi * t / loop)
    x = .35 * tri + .45 * wave(turns, f, lambda k: np.sin(np.pi * k * duty) / k, cut, .8)
    x += .05 * band(noise(m, len(t)), min(1.5 * f, 6000), min(5 * f, 15000)) * np.exp(-t / .02)
    return finish(x, .01, 0), 69 + 12 * np.log2(f / 440), (start, start + loop)


def ebass(_, m, start=1.1, loop=1.5):
    n = round(loop * hz(m))
    size = round(n * SR / hz(m))
    f, loop = n * SR / size, size / SR
    t = seconds(start + loop + .02)
    gone = 1 - rise(.6, 1.05, t)  # the opening has to be over, not nearly over, when the loop begins
    cut = (4 * f + 600) * (1 + .1 * sine((t - start) / loop)) + (2800 + 9 * f) * np.exp(-t / .13) * gone
    x = wave(f * t, f, lambda k: saw(k) + .6 * square(k) + (.25 if k == 1 else 0), cut, 1.3)
    x *= .72 + .28 * np.exp(-t / .22) * gone
    return finish(np.tanh(1.6 * x / np.abs(x).max()), .003, 0), 69 + 12 * np.log2(f / 440), (start, start + loop)


def etrumpet(_, m, start=.8, loop=2.0):
    t, f = seconds(start + loop + .02), hz(m)
    cut = min(11000, 700 + 7.5 * f) * (.22 + .78 * rise(0, .13, t)) * (1 + .35 * np.exp(-((t - .13) / .1) ** 2) * (1 - rise(.4, .75, t)))
    rng, x = np.random.default_rng(m), np.zeros((len(t), 2))
    for cents, side in ((-6, -.5), (0, 0), (6, .5)):
        fi = round(f * 2 ** (cents / 1200) * loop) / loop
        fall = -45 / 1731 * f * .05 * np.exp(-t / .05) * (1 - rise(.4, .75, t))  # each note scoops up into its pitch
        x += wave(fi * t + fall + rng.random(), fi, saw, cut, .9)[:, None] * np.cos(np.pi / 4 * (1 + np.array([side, -side])))[None]
    return finish(x * rise(0, .03, t)[:, None], .002, 0), 69 + 12 * np.log2(round(f * loop) / loop / 440), (start, start + loop)


def eclarinet(_, m, start=.6, loop=2.0):
    t = seconds(start + loop + .02)
    f = round(hz(m) * loop) / loop
    turns = f * t + f * 9 / 1731 / (2 * np.pi * 6) * rise(.25, .55, t) * (1 - np.cos(2 * np.pi * 6 * t))
    x = wave(turns, f, lambda k: np.sin(np.pi * k * .25) / k, 9000, .7)
    return finish(x * (.72 + .28 * np.exp(-t / .06) * (1 - rise(.3, .55, t))), .002, 0), 69 + 12 * np.log2(f / 440), (start, start + loop)


def eorgan(_, m, start=.8, loop=2.0):
    t = seconds(start + loop + .02)
    f = round(hz(m) * loop) / loop
    turn = sine(1.5 * t)  # three turns of the speaker in a loop
    x = np.zeros((len(t), 2))
    for r, a in ((.5, .55), (1, 1), (1.5, .5), (2, .55), (3, .28), (4, .22), (6, .07), (8, .09)):
        g = round(r * f * loop) / loop
        if g < 15000:
            for c, s in ((0, 1), (1, -1)):
                x[:, c] += a * sine(g * t + .11 * r + s * .035 * min(3, r) * turn)
    x *= 1 + .09 * np.stack([turn, -turn], 1)
    x += (.5 * sine(2 * f * t) * np.exp(-t / .07) * (1 - rise(.4, .75, t)) + .08 * band(noise(m, len(t)), 1500, 7000) * np.exp(-t / .004))[:, None]
    return finish(np.tanh(.42 * x), .002, 0), 69 + 12 * np.log2(f / 440), (start, start + loop)


def lead(m, start, loop, cents, level, cut, res, attack, vibrato=0, rate=5.5, wide=.5, drive=0, scoop=0):
    """a held voice: a few waves a little apart, opening as `cut` says, with a vibrato that arrives late"""
    t, f = seconds(start + loop + .02), hz(m)
    rng, x = np.random.default_rng(m), np.zeros((len(t), 2))
    for i, c in enumerate(cents):
        side = 0 if len(cents) == 1 else wide * (2 * i / (len(cents) - 1) - 1)
        fi = round(f * 2 ** (c / 1200) * loop) / loop
        sway = fi * vibrato / 1731 / (2 * np.pi * rate) * rise(.2, .7, t) * (1 - np.cos(2 * np.pi * rate * t))
        glide = -fi * scoop / 1731 * .04 * np.exp(-t / .04) * (1 - rise(.4, .7, t))
        x += wave(fi * t + sway + glide + rng.random(), fi, level, cut(t, f), res)[:, None] * np.cos(np.pi / 4 * (1 + np.array([side, -side])))[None]
    x /= np.abs(x).max()
    if drive:
        x = np.tanh(drive * x)
    return x * rise(0, attack, t)[:, None], 69 + 12 * np.log2(round(f * loop) / loop / 440), (start, start + loop), t


def eviolin(_, m):
    x, pitch, loop, t = lead(m, .8, 2.0, (-5, 5), saw, lambda t, f: min(9000, 1500 + 6 * f) * (.6 + .4 * rise(0, .2, t)), .9, .05, 22, 5.5, .4, 0, 90)
    return finish(x, .002, 0), pitch, loop


def ehorn(_, m):
    x, pitch, loop, t = lead(m, 1.0, 2.0, (-9, -3, 3, 9), saw, lambda t, f: min(4200, 500 + 2.6 * f) * (.35 + .65 * rise(0, .7, t)), .75, .22, 6, 4.5, .9)
    return finish(x, .002, 0), pitch, loop


def eoboe(_, m):
    t, f = seconds(2.82), hz(m)
    f = round(f * 2) / 2
    turns = f * t + f * 10 / 1731 / (2 * np.pi * 5.5) * rise(.25, .7, t) * (1 - np.cos(2 * np.pi * 5.5 * t))
    duty = .16 + .07 * np.cos(2 * np.pi * (t - .8))
    x = wave(turns, f, lambda k: np.sin(np.pi * k * duty) / k, 6500, .8)
    x = bump(high(x, 180), 1300, 7, 1.6)  # the reed's nose
    x[:int(.2 * SR)] *= rise(0, .03, t[:int(.2 * SR)])
    return finish(x, .002, 0), 69 + 12 * np.log2(f / 440), (.8, 2.8)


def esax(_, m):
    grit = lambda k: saw(k) + .5 * square(k)
    x, pitch, loop, t = lead(m, .8, 2.0, (-4, 4), grit, lambda t, f: min(7000, 900 + 5 * f) * (.45 + .55 * rise(0, .09, t)), 1.6, .02, 14, 5, .25, 2.6, 60)
    return finish(x, .002, 0), pitch, loop


def eharmonica(_, m):
    sung = lambda f: (lambda k: saw(k) * sum(a / (1 + ((k * f - c) / w) ** 2) for c, w, a in ((700, 130, 1), (1150, 160, .7), (2700, 300, .35), (300, 200, .5))))
    x, pitch, loop, t = lead(m, 1.0, 2.0, (-11, -4, 4, 11), sung(hz(m)), lambda t, f: 9000 + 0 * t, .7, .14, 9, 5, .9)
    return finish(x, .002, 0), pitch, loop


def epizz(_, m, dur):
    t, f = seconds(dur), hz(m)
    cut = np.minimum(500 + f * (1.5 + 14 * np.exp(-t / .07)), 13000)
    side = [sum(wave(f * 2 ** (c / 1200) * t + p, f, saw, cut, 1.1) for c, p in ((d, .1), (-d / 2, .47))) for d in (-12, 12)]
    x = np.stack(side, 1) + .6 * wave(f / 2 * t, f / 2, square, cut, .8)[:, None]
    return finish(x * np.exp(-t / .2)[:, None], .001, .3), m, None


def eharpsi(_, m, dur):
    t, f = seconds(dur), hz(m)
    hold, x = 1.5 * 2 ** (-(m - 55) / 26), np.zeros(len(t))
    for k in range(1, int(12000 / f) + 1):
        fk = k * f * np.sqrt(1 + 6e-5 * k * k) / np.sqrt(1 + 6e-5)
        x += np.sin(np.pi * k * .09) * np.sin(np.pi * k * .27) / k ** .8 * sine(fk * t + .1 * k) * np.exp(-t * (1 / hold + 5e-7 * fk * fk))
    x = np.tanh(1.8 * x / np.abs(x).max())
    x = bump(high(x, 120), 1800, 5, 1.2) + .1 * band(noise(m, len(t)), 1800, 7000) * np.exp(-t / .004)
    return finish(low(x, 7500), .0008), m, None


def ekalimba(_, m, dur):
    t, f = seconds(dur), hz(m)
    long = .62 * 2 ** (-(m - 66) / 34)
    x = sine(f * t + .12 * np.exp(-t / .05) * sine(f * t)) * np.exp(-t / long)
    x += .75 * sine(2.003 * f * t + .2) * (1 - np.exp(-t / .012)) * np.exp(-t / (.6 * long)) + .38 * sine(3.01 * f * t + .4) * np.exp(-t / (.32 * long)) + .16 * sine(4.03 * f * t) * np.exp(-t / (.2 * long))
    x += .14 * band(noise(m, len(t)), 900, 5000) * np.exp(-t / .009)
    return finish(x, .001), m, None


# ---------- the files ----------

def smooth_joins(name, table):
    """MP3 leaves a trace of noise, different at the two ends of a loop. Any point of these loops will do, so take the one where the ends agree best."""
    raw = subprocess.run(['ffmpeg', '-loglevel', 'error', '-i', os.path.join(OUT, name + '.mp3'), '-f', 'f32le', '-ac', '1', '-'], capture_output=True, check=True).stdout
    x = np.frombuffer(raw, np.float32).astype(float)
    late = int(np.argmax(np.abs(x[:int(.19 * SR)]))) - int(.1 * SR)
    for e in table:
        if 'a' in e:
            a, b = (round(e[k] * SR) + late for k in 'ab')
            gap = (x[a - 8:a + 768] - x[b - 8:b + 768]) ** 2
            move = int(np.argmin(np.convolve(gap, np.hanning(17), 'valid')))
            e['a'], e['b'] = (round((k + move - late) / SR, 7) for k in (a, b))
    return table


SETS = {  # which notes, whether both channels are the same, and how loud: the same as the recorded instrument
    'epiano': (epiano, range(33, 99, 5), False, -20, lambda m: 5.4 if m < 52 else 4.4 if m < 66 else 3.4 if m < 78 else 2.4),
    'eguitar': (eguitar, range(38, 99, 5), True, -20, lambda m: 4.2 if m < 55 else 3.4 if m < 66 else 2.4 if m < 76 else 1.7),
    'estrings': (estrings, range(36, 101, 5), False, -23, None),
    'eflute': (eflute, range(45, 101, 5), True, -21, None),
    'emarimba': (emarimba, range(43, 103, 5), True, -20, lambda m: 1.7 if m < 60 else 1.3 if m < 78 else .9),
    'echimes': (echimes, range(45, 101, 5), True, -21, lambda m: 4.5 if m < 70 else 3.6 if m < 82 else 2.6),
    'ebass': (ebass, range(22, 79, 5), True, -19, None),
    'eharp': (eharp, range(38, 101, 5), False, -20, lambda m: 4 if m < 58 else 3.2 if m < 72 else 2.2),
    'etrumpet': (etrumpet, range(41, 101, 5), False, -21, None),
    'eclarinet': (eclarinet, range(41, 101, 5), True, -23, None),
    'eorgan': (eorgan, range(36, 101, 5), False, -22, None),
    'evibes': (evibes, range(41, 101, 5), True, -21, lambda m: 2.6 if m < 66 else 2 if m < 80 else 1.4),
    'eviolin': (eviolin, range(53, 104, 5), False, -22, None),
    'ehorn': (ehorn, range(36, 97, 5), False, -21, None),
    'eoboe': (eoboe, range(55, 101, 5), True, -22, None),
    'esax': (esax, range(38, 97, 5), False, -21, None),
    'eharmonica': (eharmonica, range(48, 102, 5), False, -22, None),
    'epizz': (epizz, range(36, 101, 5), False, -20, lambda m: .9),
    'eharpsi': (eharpsi, range(36, 101, 5), True, -21, lambda m: 2.4 if m < 60 else 1.8 if m < 76 else 1.2),
    'ekalimba': (ekalimba, range(43, 101, 5), True, -20, lambda m: 2 if m < 66 else 1.5 if m < 80 else 1),
}


if __name__ == '__main__':
    wanted = sys.argv[1:] or list(SETS)
    if set(wanted) - set(SETS):
        sys.exit(__doc__)
    os.makedirs(OUT, exist_ok=True)
    tables = {}
    for name in wanted:
        make, notes, mono, target, dur = SETS[name]
        tables[name] = smooth_joins(name, build(name, [(make, None, m, dict(dur=dur(m)) if dur else {}) for m in notes], mono, target))
    update_page(tables)
