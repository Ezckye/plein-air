# Copyright (C) 2026 Ezcky
# SPDX-License-Identifier: GPL-3.0-only
"""Prints the outlines of the Plein Air lettering, for the two paths inside #mark in docs/index.html.

    python tools/lettering.py

Set in Cormorant 600 italic, 1000 units to the em. The dots of both i's are left out: the page paints them.
"""
import os
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

FONT = TTFont(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'cormorant-italic.woff2'))
GLYPHS, CMAP = FONT.getGlyphSet(), FONT.getBestCmap()


def contours(ch):
    pen, out, now = DecomposingRecordingPen(GLYPHS), [], []
    GLYPHS[CMAP[ord(ch)]].draw(pen)
    for op, args in pen.value:
        now.append((op, args))
        if op in ('closePath', 'endPath'):
            out.append(now)
            now = []
    return out


def bounds(contour):
    pen = BoundsPen(None)
    for op, args in contour:
        getattr(pen, op)(*args)
    return pen.bounds


def word(text, tracking, kerning):
    x, path, dots = 0, '', []
    for i, ch in enumerate(text):
        shapes = contours(ch)
        if ch == 'i':
            shapes.sort(key=lambda c: bounds(c)[1])
            b = bounds(shapes.pop())
            dots.append((round(x + (b[0] + b[2]) / 2), round(-(b[1] + b[3]) / 2)))
        pen = SVGPathPen(GLYPHS, ntos=lambda v: str(round(v)))
        for shape in shapes:
            t = TransformPen(pen, (1, 0, 0, -1, x, 0))
            for op, args in shape:
                getattr(t, op)(*args)
        path += pen.getCommands()
        x += GLYPHS[CMAP[ord(ch)]].width + tracking + kerning.get(text[i:i + 2], 0)
    return path, x, dots


if __name__ == '__main__':
    for text, kerning in (('Plein', {'Pl': -26}), ('Air', {'Ai': -14})):
        path, width, dots = word(text, -34, kerning)
        print(f'{text}: {width} wide, dot at {dots}\n{path}\n')
