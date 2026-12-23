# Copyright (C) 2026 Ezcky
# SPDX-License-Identifier: GPL-3.0-only
"""Makes docs/art from two finished paintings, one by day and one at dusk.

    python tools/art.py <folder>      # holds day.webp and dusk.webp, 2000 x 1500, such as the docs folder of Ebb

Each painting is taken apart into a sky, a distant treeline with transparency, and a field, so that the page
can put its horizon wherever the drums begin, on any screen. The numbers below belong to these two paintings:
where the trees start, how the horizon slopes, where the lamp posts stand. New paintings need new ones.
"""
import os, sys
import cv2, numpy as np

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'art')


def save(name, im, alpha=None):
    im = np.clip(im if alpha is None else np.dstack([np.clip(im, 0, 1), np.clip(alpha, 0, 1)]), 0, 1)
    path = os.path.join(OUT, name + '.webp')
    cv2.imwrite(path, (im * 255).round().astype(np.uint8), [cv2.IMWRITE_WEBP_QUALITY, 78 if alpha is None else 80])
    print(name, f'{im.shape[1]} x {im.shape[0]}', os.path.getsize(path) // 1024, 'KB')


def smooth(lo, hi, x):
    t = np.clip((x - lo) / (hi - lo), 0, 1)
    return t * t * (3 - 2 * t)


def band(im, top, bottom, slope, dark, light):
    """the strip along the horizon, levelled: its colours, and how solid each pixel is (dark is tree, light is sky)"""
    x, y = np.meshgrid(np.arange(im.shape[1], dtype=np.float32), np.arange(bottom - top, dtype=np.float32))
    y = y + top + slope[0] + (slope[1] - slope[0]) * x / im.shape[1]
    b = cv2.remap(im, x, y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    return b, 1 - smooth(dark, light, cv2.GaussianBlur(b, (0, 0), 1.2).mean(2))


def treeline(b, a, rows, haze, overlap, width=2400, height=170):
    """Repeats the strip into a long treeline, far row first. Every second copy is mirrored and lower, so the joins never look like a reflection."""
    out, solid = np.zeros((height, width, 3), np.float32), np.zeros((height, width), np.float32)
    for scale, mist, offset, first, lift in rows:
        bb = cv2.resize(b, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        aa = cv2.resize(a, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        h, w = aa.shape
        x, k = -offset, first
        while x < width:
            c, s = (bb[:, ::-1], aa[:, ::-1]) if k % 2 else (bb, aa)
            if k % 2:
                low = int(h * .74)
                c, s = cv2.resize(c, (w, low), interpolation=cv2.INTER_AREA), cv2.resize(s, (w, low), interpolation=cv2.INTER_AREA)
                c, s = np.vstack([np.repeat(c[:1], h - low, 0), c]), np.vstack([np.zeros((h - low, w), np.float32), s])
            # a far row stands a little higher, but its paint still reaches the ground
            c, s = np.vstack([c, np.repeat(c[-1:], lift, 0)]), np.vstack([s, np.repeat(s[-1:], lift, 0)])
            x0, x1 = max(0, x), min(width, x + w)
            if x1 > x0:
                cols, top = slice(x0 - x, x1 - x), height - h - lift
                skip, y0 = max(0, -top), max(0, top)
                al = s[skip:, cols][..., None]
                col = c[skip:, cols] * (1 - mist) + np.array(haze, np.float32) * mist
                under, was = out[y0:y0 + len(al), x0:x1], solid[y0:y0 + len(al), x0:x1][..., None]
                now = al + was * (1 - al)
                out[y0:y0 + len(al), x0:x1] = np.where(now > 1e-4, (col * al + under * was * (1 - al)) / np.maximum(now, 1e-4), col)
                solid[y0:y0 + len(al), x0:x1] = now[..., 0]
            x += w - int(w * (overlap if k % 2 == 0 else .02))
            k += 1
    # a gap between two trees must not reach the ground, or the field shows through it above the horizon
    for paint, filled in zip(out[-8:], solid[-8:]):
        gap = filled < .9
        if gap.any():
            paint[gap] = np.stack([np.interp(np.flatnonzero(gap), np.flatnonzero(~gap), paint[~gap, c]) for c in range(3)], 1)
            filled[gap] = 1
    return out, solid


def main(folder):
    os.makedirs(OUT, exist_ok=True)
    day, dusk = (cv2.imread(os.path.join(folder, n + '.webp')).astype(np.float32) / 255 for n in ('day', 'dusk'))
    rng = np.random.default_rng(3)

    # skies: by day everything above the trees; at dusk the lamp posts are lifted out and painted over
    save('day-sky', day[:846])
    sky = dusk[:1180].copy()
    mask = (sky.mean(2) < .2).astype(np.uint8)
    mask[:930] = 0
    mask = cv2.dilate(mask, np.ones((13, 13), np.uint8))
    small = cv2.resize((sky * 255).astype(np.uint8), None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA)
    fill = cv2.inpaint(small, cv2.resize(mask, small.shape[1::-1], interpolation=cv2.INTER_NEAREST), 9, cv2.INPAINT_TELEA)
    fill = cv2.resize(fill, sky.shape[1::-1], interpolation=cv2.INTER_CUBIC).astype(np.float32) / 255
    strokes = np.zeros_like(sky)
    strokes[600:] = np.roll(dusk[300:880] - cv2.GaussianBlur(dusk[300:880], (0, 0), 14), 610, 1)
    a = cv2.GaussianBlur(mask.astype(np.float32), (0, 0), 5)[..., None]
    save('dusk-sky', (sky * (1 - a) + (fill + strokes * .7) * a)[:1084])

    # treelines: hazier when further away. The photo cut the wood on the right in half, so its end is rounded off
    b, a = band(day, 840, 1196, (22, -18), .40, .60)
    b, a = b[:, :1910], a[:, :1910].copy()
    h, w = a.shape
    n = cv2.GaussianBlur(rng.standard_normal((1, w)).astype(np.float32), (0, 0), 5)[0]
    n += .7 * cv2.GaussianBlur(rng.standard_normal((1, w)).astype(np.float32), (0, 0), 16)[0] / .2 * .12
    n /= n.std()
    u = np.clip((np.arange(w) - (w - 330)) / 322, 0, 1)
    top = h - (h * .80) * np.sqrt(np.maximum(1 - u ** 2.4, 0)) + n * 4 * (u > 0)
    a *= np.where(u > 0, np.clip((np.arange(h)[:, None] - top) / 3, 0, 1), 1)
    save('day-trees', *treeline(b, a, [(.25, .62, 260, 1, 6), (.46, .40, 900, 0, 0)], (.745, .80, .765), .16))
    b, a = band(dusk, 1030, 1335, (0, 0), .13, .30)
    save('dusk-trees', *treeline(b[:, 236:], a[:, 236:], [(.30, .42, 420, 1, 4), (.54, .10, 250, 0, 0)], (.36, .24, .20), .05))

    # fields: at dusk it is the same field, seen by night
    x, y = np.meshgrid(np.arange(2000, dtype=np.float32), np.arange(272, dtype=np.float32))
    field = cv2.remap(day, x, y + 1228 - 48 * x / 2000, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    field = cv2.resize(field, (2000, 340), interpolation=cv2.INTER_CUBIC)
    save('day-field', field)
    down = np.linspace(0, 1, 340)[:, None, None]
    night = np.array([.20, .105, .07], np.float32) * (1 - down) + np.array([.105, .045, .03], np.float32) * down
    save('dusk-field', night * (.45 + .75 * np.clip(field.mean(2, keepdims=True) / .30, 0, 1.6)))


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
