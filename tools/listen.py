# Copyright (C) 2026 Ezcky
# SPDX-License-Identifier: GPL-3.0-only
"""Makes docs/listen/notes.bin, the trained numbers that docs/listen/listen.js uses to hear notes, and its compiled inner loop.

    npm pack @spotify/basic-pitch@1.0.1 && tar xf spotify-basic-pitch-1.0.1.tgz
    python tools/listen.py package/model

The model is basic-pitch by Spotify (github.com/spotify/basic-pitch-ts, Apache License 2.0). Nothing is retrained or rounded: only the
numbers its layers use are kept, in the order they are used, as 32-bit floats. The loop in tools/listen.c is compiled with clang
and written into listen.js as text. Needs numpy, clang and lld.
"""
import base64, json, os, re, subprocess, sys, tempfile
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), 'docs', 'listen')


def weights(folder):
    model = json.load(open(os.path.join(folder, 'model.json')))
    raw, found, at = open(os.path.join(folder, 'group1-shard1of1.bin'), 'rb').read(), {}, 0
    for w in model['weightsManifest'][0]['weights']:
        kind, n = np.dtype({'float32': 'f4', 'int32': 'i4', 'bool': 'u1'}[w['dtype']]), int(np.prod(w['shape']))
        found[w['name']] = np.frombuffer(raw, kind, n, at)
        at += n * kind.itemsize
    last = lambda end: next(v for k, v in found.items() if k.endswith(end))
    # the spectrum: one halving filter, a pair of kernels for an octave, and a correction for each pitch. All octaves share them.
    first = {n['name'].split('/')[-1]: found[n['input'][1]] for n in model['modelTopology']['node'] if n['op'] == 'Conv2D' and 'cq_t' in n['name']}
    parts = [first['conv1d_2'], first['conv1d'], first['conv1d_1'], last('cq_t2010v2_1/Sqrt')]
    for name in ('conv2d_1/Conv2D_weights conv2d_1/Conv2D_bn_offset', 'conv2d_4/Conv2D_weights conv2d_4/Conv2D_bn_offset',
                 *(f'{n}/Conv2D/ReadVariableOp {n}/BiasAdd/ReadVariableOp' for n in ('contours-reduced', 'conv2d_2', 'conv2d_3', 'conv2d_5'))):
        parts += [last(n) for n in name.split()]
    return np.concatenate(parts).astype('<f4').tobytes()


def loop():
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, 'loop.wasm')
        subprocess.run(['clang', '--target=wasm32', '-msimd128', '-O3', '-nostdlib', '-Wl,--no-entry', '-Wl,--export=run', '-Wl,--import-memory', '-Wl,--strip-all',
                        '-o', out, os.path.join(HERE, 'listen.c')], check=True)
        return base64.b64encode(open(out, 'rb').read()).decode()


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    with open(os.path.join(OUT, 'notes.bin'), 'wb') as f:
        f.write(weights(sys.argv[1]))
    page = os.path.join(OUT, 'listen.js')
    text = open(page, encoding='utf-8').read()
    open(page, 'w', encoding='utf-8').write(re.sub(r"(QUICK =\s*')[^']*", lambda m: m[1] + loop(), text))
