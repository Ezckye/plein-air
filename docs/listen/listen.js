/* Copyright (C) 2026 Ezcky
   SPDX-License-Identifier: GPL-3.0-only

   Works out which notes a recording holds, where its beats fall and what the drums play. It runs beside the page, as a worker,
   so the page stays responsive, and nothing leaves the device.

   The notes come from basic-pitch by Spotify (Apache License 2.0), a small neural network. Its trained numbers are in notes.bin,
   taken out of the published model by tools/listen.py, and the arithmetic is written out below. The decoding follows Spotify's
   reference code: https://github.com/spotify/basic-pitch-ts. The beats and the drums are found by plain arithmetic. */
const SR = 22050,
  HOP = 256,
  FRAMES = 172, // the network looks at two seconds at a time
  SIZE = SR * 2 - HOP,
  BINS = 309, // thirds of a semitone
  LAP = 30, // its windows overlap by thirty frames, half of them dropped at each end
  STEP = SIZE - LAP * HOP,
  KEEP = FRAMES - LAP;

// Several workers share the listening. The first is given the whole recording; the others get every so many windows of it.
onmessage = async e => {
  const { x, part, of } = e.data;
  try {
    if (of) return await windows(x, part, of, (i, f, o) => postMessage({ i, f, o }, [f.buffer, o.buffer]));
    const beat = pulse(x);
    postMessage({ done: { notes: await transcribe(x), ...beat, long: x.length / SR } });
  } catch (err) {
    postMessage({ failed: String(err?.message || err) });
  }
};

/* ---------- notes ---------- */
const count = x => Math.ceil((x.length + (LAP / 2) * HOP) / STEP);
async function windows(x, part, of, each) {
  const net = network(new Float32Array(await (await fetch('notes.bin')).arrayBuffer()), await quick());
  for (let i = part; i < count(x); i += of) {
    const a = i * STEP - (LAP / 2) * HOP,
      from = Math.max(0, a),
      w = new Float32Array(SIZE);
    w.set(x.subarray(from, Math.max(from, Math.min(x.length, a + SIZE))), from - a);
    each(i, ...net(w));
    await new Promise(r => setTimeout(r)); // let messages through
  }
}
async function transcribe(x) {
  const n = count(x),
    total = Math.floor(x.length / HOP),
    on = new Float32Array(total * 88),
    held = new Float32Array(total * 88),
    many = typeof Worker === 'function' ? Math.max(1, Math.min(4, (navigator.hardwareConcurrency || 2) - 1, Math.ceil(n / 6))) : 1,
    helpers = [];
  let ready = 0;
  const take = (i, f, o) => {
      const rows = Math.min(KEEP, total - i * KEEP) * 88,
        s = (LAP / 2) * 88;
      if (rows > 0) {
        held.set(f.subarray(s, s + rows), i * KEEP * 88);
        on.set(o.subarray(s, s + rows), i * KEEP * 88);
      }
      postMessage({ part: ++ready / n });
    },
    work = Array.from({ length: many - 1 }, (_, k) => {
      let got = 0;
      const due = Math.ceil((n - k - 1) / many);
      return new Promise((done, stop) => {
        const w = new Worker('listen.js');
        helpers.push(w);
        w.onerror = stop;
        w.onmessage = ({ data: d }) => {
          if (d.failed) return stop(Error(d.failed));
          take(d.i, d.f, d.o);
          if (++got === due) done();
        };
        w.postMessage({ x, part: k + 1, of: many });
      });
    });
  try {
    await Promise.all([windows(x, 0, many, take), ...work]);
  } finally {
    helpers.forEach(w => w.terminate());
  }
  return played(decode(on, held, total));
}

// The inner loop again, compiled from tools/listen.c, does four sums at once. Where that isn't allowed the plain one below is used.
const QUICK =
  'AGFzbQEAAAABDwFgC39/f39/f39/f39/AAIPAQNlbnYGbWVtb3J5AgACAwIBAAYIAX8BQYCIBAsHBwEDcnVuAAAKgQgB/gcDEX8BfQR7AkAgBEEBSA0AIAVBAUgNACAGQQFIDQBBACELAkAgB0EASg0AIAZBA3EhDCAGQXxxIg1BAnQhCCAGQQRJIQcDQEEAIQ4DQAJAAkACQCAHDQAgAyABa0EQSQ0AIAMgCGohDyANIRAgASERA0AgAyAR/QACAP0MAAAAAAAAAAAAAAAAAAAAAP3kAf0LAgAgA0EQaiEDIBFBEGohESAQQXxqIhANAAsgDSESIA8hAyANIAZGDQIMAQsgAyEPQQAhEgsCQAJAIAwNACAPIQMgEiETDAELIAwgEmohEyABIBJBAnRqIREgDCEQA0AgDyARKgIAQwAAAACSOAIAIBFBBGohESAPQQRqIQ8gEEF/aiIQDQALIA8hAwsgEiAGa0F8Sw0AIAYgE2shDyABIBNBAnRqIREDQCADIBEqAgBDAAAAAJI4AgAgA0EEaiARQQRqKgIAQwAAAACSOAIAIANBCGogEUEIaioCAEMAAAAAkjgCACADQQxqIBFBDGoqAgBDAAAAAJI4AgAgA0EQaiEDIBFBEGohESAPQXxqIg8NAAsLIA5BAWoiDiAFRw0ACyALQQFqIgsgBEcNAAwCCwsgCCAHbCEUIApBAnQhFSAJQQJ0IRNBACEWIAhBEEghCyACIRcDQCAXIRhBACEZA0AgAiAZIApsQQJ0aiEaQQAhGwNAIAAgFCAbbEECdGohESABIBtBAnRqKgIAIRwgGCEMQQAhDf0MAAAAAAAAAAAAAAAAAAAAACIdIR4gHSEfIB0hIANAIBEgCEECdGohDgJAAkAgC0UNACAaIA0gFmogCWxBAnRqIQ8MAQtBACEPA0AgICARIA9qIhD9AAAAIAwgD2oiEv0AAAD95gH95AEhICAdIBBBMGr9AAAAIBJBMGr9AAAA/eYB/eQBIR0gHiAQQSBq/QAAACASQSBq/QAAAP3mAf3kASEeIB8gEEEQav0AAAAgEkEQav0AAAD95gH95AEhHyARIA9BwABqIg9qIhBBwABqIA5NDQALIAwgD2ohDyAQIRELAkAgEUEQaiAOSw0AA0AgICAR/QAAACAP/QAAAP3mAf3kASEgIBFBIGohECARQRBqIREgD0EQaiEPIBAgDk0NAAsLAkAgESAOTw0AA0AgESoCACAPKgIAlCAckiEcIA9BBGohDyARQQRqIhEgDkkNAAsLIAwgE2ohDCANQQFqIg0gB0cNAAsgAyAgIB/95AEgHiAd/eQB/eQBIiD9HwMgIP0fAiAg/R8BIBwgIP0fAJKSkpI4AgAgA0EEaiEDIBtBAWoiGyAGRw0ACyAYIBVqIRggGUEBaiIZIAVHDQALIBcgE2ohFyAWQQFqIhYgBEcNAAsLCw==';
async function quick() {
  try {
    const memory = new WebAssembly.Memory({ initial: 160 }),
      { instance } = await WebAssembly.instantiate(
        Uint8Array.from(atob(QUICK), c => c.charCodeAt(0)),
        { env: { memory } }
      );
    return { run: instance.exports.run, buffer: memory.buffer, end: 1 << 17 };
  } catch {
    return null;
  }
}
function network(all, fast) {
  let at = 0;
  // the compiled loop can only see its own memory, so the kernels live there, and after them one layer at a time
  const room = n => (fast ? new Float32Array(fast.buffer, (fast.end += n * 4) - n * 4, n) : new Float32Array(n)),
    next = n => all.subarray(at, (at += n)),
    low = next(256), // a filter that keeps the lower half of the sound
    turn = [0, 1].map(() => {
      const k = next(256 * 36);
      return Array.from({ length: 36 }, (_, b) => Float32Array.from({ length: 256 }, (_, i) => k[i * 36 + b]));
    }),
    even = next(BINS),
    // a layer keeps its numbers grouped by what comes out, so that each result is one run along the picture
    layer = (h, w, from, to, step = 1) => {
      const k = next(h * w * from * to),
        kernel = room(k.length),
        n = h * w * from;
      for (let i = 0; i < n; i++) for (let o = 0; o < to; o++) kernel[o * n + i] = k[i * to + o];
      const bias = room(to);
      bias.set(next(to));
      return { h, w, from, to, step, kernel, bias };
    },
    a1 = layer(3, 39, 8, 8),
    b1 = layer(5, 5, 8, 32, 3),
    a2 = layer(5, 5, 8, 1),
    a3 = layer(7, 7, 1, 32, 3),
    a4 = layer(7, 3, 32, 1),
    b2 = layer(3, 3, 33, 1);

  function run(x, W, { h, w, from, to, step, kernel, bias }, squash) {
    const out = W / step,
      left = ((out - 1) * step + w - W) >> 1,
      top = h >> 1,
      row = (W + w) * from,
      base = fast?.end,
      wide = room(row * (FRAMES + h)),
      y = room(FRAMES * out * to),
      n = w * from;
    if (fast) {
      fast.end = base;
      wide.fill(0);
    }
    for (let t = 0; t < FRAMES; t++) wide.set(x.subarray(t * W * from, (t + 1) * W * from), (t + top) * row + left * from);
    if (fast) fast.run(kernel.byteOffset, bias.byteOffset, wide.byteOffset, y.byteOffset, FRAMES, out, to, h, n, row, step * from);
    else
      for (let t = 0, j = 0; t < FRAMES; t++)
        for (let f = 0; f < out; f++)
          for (let o = 0, q = 0; o < to; o++, j++) {
            let s0 = bias[o],
              s1 = 0,
              s2 = 0,
              s3 = 0;
            for (let r = 0; r < h; r++) {
              let p = (t + r) * row + f * step * from;
              const end = q + n;
              for (; q + 3 < end; q += 4, p += 4) {
                s0 += kernel[q] * wide[p];
                s1 += kernel[q + 1] * wide[p + 1];
                s2 += kernel[q + 2] * wide[p + 2];
                s3 += kernel[q + 3] * wide[p + 3];
              }
              for (; q < end; q++, p++) s0 += kernel[q] * wide[p];
            }
            y[j] = s0 + s1 + s2 + s3;
          }
    return y.map(squash ? v => 1 / (1 + Math.exp(-v)) : v => (v > 0 ? v : 0));
  }

  // How loud each third of a semitone is over nine octaves: the top octave first, then the sound at half the speed, and so on down.
  function spectrum(x) {
    const y = new Float32Array(FRAMES * BINS);
    let top = -Infinity,
      least = Infinity;
    for (let oct = 8, hop = HOP; oct >= 0; oct--, hop /= 2) {
      const n = x.length,
        wide = new Float32Array(n + 256);
      wide.set(x, 128);
      for (let i = 0; i < 128; i++) {
        wide[127 - i] = x[i + 1];
        wide[n + 128 + i] = x[n - 2 - i];
      }
      for (let b = 0; b < 36; b++) {
        const bin = oct * 36 + b - (324 - BINS);
        if (bin < 0) continue;
        const c = turn[0][b],
          d = turn[1][b];
        for (let t = 0; t < FRAMES; t++) {
          let re = 0,
            im = 0;
          for (let i = 0, p = t * hop; i < 256; i++, p++) {
            re += c[i] * wide[p];
            im += d[i] * wide[p];
          }
          const v = 10 * Math.log10((re * re + im * im) * even[bin] ** 2 + 1e-10);
          y[t * BINS + bin] = v;
          if (v > top) top = v;
          if (v < least) least = v;
        }
      }
      if (!oct) break;
      const half = new Float32Array(((n + 254 - 256) >> 1) + 1);
      for (let i = 0; i < half.length; i++) {
        let s = 0;
        for (let k = Math.max(0, 127 - 2 * i), p = 2 * i - 127 + k; k < 256 && p < n; k++, p++) s += low[k] * x[p];
        half[i] = s;
      }
      x = half;
    }
    for (let i = 0; i < y.length; i++) y[i] = (top > least ? (y[i] - least) / (top - least) : 0) * 2.480741024017334 - 0.8769183158874512;
    return y;
  }

  return x => {
    const y = spectrum(x),
      stack = new Float32Array(FRAMES * 264 * 8); // each note beside its overtones
    [-36, 0, 36, 57, 72, 84, 93, 101].forEach((up, h) => {
      for (let t = 0; t < FRAMES; t++)
        for (let f = Math.max(0, -up); f < 264 && f + up < BINS; f++) stack[(t * 264 + f) * 8 + h] = y[t * BINS + f + up];
    });
    const held = run(run(run(run(stack, 264, a1), 264, a2, true), 264, a3), 88, a4, true),
      struck = run(stack, 264, b1),
      both = new Float32Array(FRAMES * 88 * 33);
    for (let i = 0; i < FRAMES * 88; i++) {
      both[i * 33] = held[i];
      both.set(struck.subarray(i * 32, i * 32 + 32), i * 33 + 1);
    }
    return [held, run(both, 88, b2, true)];
  };
}

// From two pictures of the keyboard over time, how likely each key is being struck and how likely it is sounding, to a list of notes.
function decode(on, held, T, sure = 0.5, still = 0.3, least = 5, gap = 11) {
  let mo = 0,
    md = 0;
  const rise = new Float32Array(on.length);
  for (let i = 0; i < on.length; i++) mo = Math.max(mo, on[i]);
  for (let t = 2; t < T; t++)
    for (let k = 0; k < 88; k++) {
      const i = t * 88 + k;
      rise[i] = Math.max(0, Math.min(held[i] - held[i - 88], held[i] - held[i - 176]));
      md = Math.max(md, rise[i]);
    }
  for (let i = 0; i < on.length; i++) rise[i] = Math.max(on[i], md ? (rise[i] * mo) / md : 0);
  const left = held.slice(),
    notes = [],
    clear = (t, k) => {
      left[t * 88 + k] = 0;
      if (k < 87) left[t * 88 + k + 1] = 0;
      if (k) left[t * 88 + k - 1] = 0;
    },
    add = (a, b, k) => {
      let s = 0;
      for (let t = a; t < b; t++) s += held[t * 88 + k];
      notes.push({
        s: (a * HOP) / SR,
        e: (b * HOP) / SR,
        m: k + 21,
        a: s / (b - a),
        o: Math.max(on[a * 88 + k], on[(a - 1) * 88 + k] || 0, on[(a + 1) * 88 + k] || 0)
      });
    };
  for (let t = T - 2; t > 0; t--)
    for (let k = 87; k >= 0; k--) {
      const v = rise[t * 88 + k];
      if (v <= sure || v <= rise[(t - 1) * 88 + k] || v <= rise[(t + 1) * 88 + k]) continue;
      let i = t + 1,
        q = 0;
      while (i < T - 1 && q < gap) {
        q = left[i * 88 + k] < still ? q + 1 : 0;
        i++;
      }
      i -= q;
      if (i - t <= least) continue;
      for (let j = t; j < i; j++) clear(j, k);
      add(t, i, k);
    }
  // what is still sounding without a clear start, loudest first
  const rest = [];
  for (let i = 0; i < left.length; i++) if (left[i] > still) rest.push(i);
  rest.sort((a, b) => left[b] - left[a]);
  for (const at of rest) {
    if (left[at] <= still) continue;
    const mid = Math.floor(at / 88),
      k = at % 88,
      walk = d => {
        let i = mid + d,
          q = 0;
        while (i > 0 && i < T - 1 && q < gap) {
          q = left[i * 88 + k] < still ? q + 1 : 0;
          clear(i, k);
          i += d;
        }
        return i - d * (q + 1);
      };
    left[at] = 0;
    const b = walk(1),
      a = walk(-1);
    if (b - a > least) add(a, b, k);
  }
  return notes.sort((a, b) => a.s - b.s || a.m - b.m);
}

// Rooms, echoes and overtones all leave notes that nobody played. What gives them away is a soft start, a faint sound, the same
// key having just been down, or a louder note an octave or more below. The weights were fitted to tunes whose notes are known.
function played(notes) {
  const last = {};
  return notes.filter(n => {
    const p = last[n.m],
      again = p && n.s - p.e < 0.6 ? p.a : 0;
    let under = 0,
      over = 0;
    for (const o of notes) {
      if (o.s > n.s + 0.06) break;
      if (o.a > under && o.e > n.s + 0.05 && [12, 19, 24, 28, 31].includes(n.m - o.m)) under = o.a;
      if (o.a > over && n.s - o.s < 0.06 && [12, 24].includes(o.m - n.m)) over = o.a;
    }
    last[n.m] = n;
    return 5.9 * n.o + 5.25 * n.a + 1.23 * Math.min(1, n.e - n.s) - 3.45 * again - under - 0.8 * over > 5.6;
  });
}

/* ---------- beats and drums ---------- */
function fft(re, im) {
  const n = re.length;
  for (let i = 1, j = 0; i < n; i++) {
    let b = n >> 1;
    for (; j & b; b >>= 1) j ^= b;
    j ^= b;
    if (i < j) {
      [re[i], re[j]] = [re[j], re[i]];
      [im[i], im[j]] = [im[j], im[i]];
    }
  }
  for (let len = 2; len <= n; len <<= 1) {
    const h = len >> 1,
      s = n / len;
    for (let k = 0; k < h; k++) {
      const c = COS[k * s],
        d = SIN[k * s];
      for (let i = k; i < n; i += len) {
        const j = i + h,
          a = re[j] * c - im[j] * d,
          b = re[j] * d + im[j] * c;
        re[j] = re[i] - a;
        im[j] = im[i] - b;
        re[i] += a;
        im[i] += b;
      }
    }
  }
}
const WIN = 1024,
  COS = Float32Array.from({ length: WIN / 2 }, (_, i) => Math.cos((2 * Math.PI * i) / WIN)),
  SIN = Float32Array.from({ length: WIN / 2 }, (_, i) => -Math.sin((2 * Math.PI * i) / WIN));

// How suddenly each band of the sound grows, frame by frame.
function pulse(x) {
  const T = Math.max(8, Math.floor(x.length / HOP)),
    edges = [0, 1, 2, 3, 4, 5, 6, 8, 10, 13, 17, 22, 28, 36, 46, 59, 75, 95, 120, 152, 193, 245, 310, 393, 512],
    B = edges.length - 1,
    mag = new Float32Array(T * B),
    re = new Float32Array(WIN),
    im = new Float32Array(WIN);
  for (let t = 0; t < T; t++) {
    for (let i = 0; i < WIN; i++) {
      re[i] = (x[t * HOP + i - WIN / 2] || 0) * (0.5 - 0.5 * Math.cos((2 * Math.PI * i) / WIN));
      im[i] = 0;
    }
    fft(re, im);
    for (let b = 0; b < B; b++) {
      let s = 0;
      for (let k = edges[b]; k < edges[b + 1]; k++) s += re[k] * re[k] + im[k] * im[k];
      mag[t * B + b] = s;
    }
  }
  let top = 0;
  for (const v of mag) top = Math.max(top, v);
  const db = mag.map(v => Math.log10(v / (top || 1) + 1e-6)),
    flux = new Float32Array(T);
  for (let t = 2; t < T; t++)
    for (let b = 0; b < B; b++) flux[t] += Math.max(0, db[t * B + b] - Math.max(db[(t - 1) * B + b], db[(t - 2) * B + b]));
  const { beats, bpm } = track(level(flux));
  return { beats, bpm, drums: drums(mag, db, T, B) };
}
function level(f) {
  const R = 43,
    out = new Float32Array(f.length);
  let s = 0,
    peak = 0;
  for (let i = -R; i < f.length; i++) {
    s += f[i + R] || 0;
    s -= f[i - R - 1] || 0;
    if (i >= 0) {
      out[i] = Math.max(0, f[i] - s / (2 * R + 1));
      peak = Math.max(peak, out[i]);
    }
  }
  return out.map(v => v / (peak || 1));
}
// The steadiest pulse between 50 and 210 beats a minute, then the path of beats that follows it best and may drift with the player.
function track(f) {
  const fps = SR / HOP,
    n = f.length,
    soft = f.map((v, i) => 0.25 * (f[i - 1] || 0) + 0.5 * v + 0.25 * (f[i + 1] || 0)),
    ac = lag => {
      const a = Math.floor(lag),
        w = lag - a;
      let s = 0;
      for (let i = 0; i + a + 1 < n; i++) s += soft[i] * (soft[i + a] * (1 - w) + soft[i + a + 1] * w);
      return s / Math.max(1, n - lag);
    };
  let best = 0,
    P = (fps * 60) / 100;
  for (let b = 50; b <= 210; b *= 1.006) {
    const p = (fps * 60) / b,
      v = (ac(p) + 0.5 * ac(2 * p) + 0.25 * ac(4 * p) + 0.2 * ac(p / 2)) * Math.exp(-0.5 * (Math.log2(b / 108) / 0.75) ** 2);
    if (v > best) {
      best = v;
      P = p;
    }
  }
  const score = new Float32Array(n),
    from = new Int32Array(n).fill(-1);
  for (let t = 0; t < n; t++) {
    let m = 0;
    for (let q = Math.round(P * 0.6); q <= P * 1.6 && q <= t; q++) {
      const v = score[t - q] - 6 * Math.log(q / P) ** 2 * 4;
      if (v > m) {
        m = v;
        from[t] = t - q;
      }
    }
    score[t] = soft[t] + m;
  }
  let t = n - 1;
  for (let i = Math.max(0, n - Math.round(P)); i < n; i++) if (score[i] > score[t]) t = i;
  const path = [];
  for (; t >= 0; t = from[t]) path.unshift(t);
  // music made on a computer keeps perfect time: if a straight line fits, use it
  const k = path.length;
  let beats = path.map(p => p / fps);
  if (k > 7) {
    let a = 0,
      p = P / fps;
    for (let r = 0; r < 4; r++) {
      const use = beats.map((b, i) => [i, b]).filter(([i, b]) => !r || Math.abs(b - a - p * i) < 0.06),
        mi = use.reduce((s, u) => s + u[0], 0) / use.length,
        mb = use.reduce((s, u) => s + u[1], 0) / use.length;
      if (use.length < k * 0.6) break;
      p = use.reduce((s, u) => s + (u[0] - mi) * (u[1] - mb), 0) / use.reduce((s, u) => s + (u[0] - mi) ** 2, 0);
      a = mb - p * mi;
    }
    const off = beats.filter((b, i) => Math.abs(b - a - p * i) > 0.05).length;
    if (off < k * 0.12) beats = beats.map((_, i) => a + p * i);
  }
  const gaps = beats
    .slice(1)
    .map((b, i) => b - beats[i])
    .sort((a, b) => a - b);
  return { beats, bpm: 60 / (gaps[gaps.length >> 1] || 0.6) };
}
// Drums are sudden, noisy and gone at once. Without enough of that the recording is taken to have none.
function drums(mag, db, T, B) {
  const sum = (t, a, b) => {
      let s = 0;
      for (let i = a; i < b; i++) s += mag[t * B + i] || 0;
      return s;
    },
    band = (a, b) => {
      const f = new Float32Array(T);
      for (let t = 2; t < T; t++)
        for (let i = a; i < b; i++) f[t] += Math.max(0, db[t * B + i] - Math.max(db[(t - 1) * B + i], db[(t - 2) * B + i])) / (b - a);
      return f;
    },
    hi = band(21, 24), // above 5 kHz
    mid = band(12, 19),
    lo = band(1, 4), // 20 to 90 Hz
    peaks = (f, least) => {
      const out = [];
      for (let t = 2; t < T - 2; t++)
        if (f[t] > least && f[t] >= f[t - 1] && f[t] > f[t + 1] && f[t] >= f[t - 2] && f[t] > f[t + 2])
          if (!out.length || t - out[out.length - 1] > 5) out.push(t);
      return out;
    },
    found = [],
    crisp = peaks(hi, 0.45).filter(t => {
      const now = Math.max(sum(t, 21, 24), sum(t + 1, 21, 24)),
        all = Math.max(sum(t, 0, 24), sum(t + 1, 0, 24));
      return now > all * 0.004;
    });
  if (crisp.length < (T * HOP) / SR / 2.5) return [];
  for (const t of crisp) {
    const m = Math.max(mid[t], mid[t - 1], mid[t + 1]),
      body = Math.max(sum(t, 12, 19), sum(t + 1, 12, 19));
    found.push({ t: (t * HOP) / SR, d: m > 0.55 && body > sum(Math.max(0, t - 3), 12, 19) * 4 ? 1 : 2, v: Math.min(1, hi[t]) });
  }
  for (const t of peaks(lo, 0.5)) {
    const now = Math.max(sum(t, 1, 4), sum(t + 1, 1, 4), sum(t + 2, 1, 4)),
      later = sum(Math.min(T - 1, t + 26), 1, 4);
    if (now > later * 6) found.push({ t: (t * HOP) / SR, d: 0, v: Math.min(1, lo[t]) });
  }
  return found.sort((a, b) => a.t - b.t);
}
