/* Copyright (C) 2026 Ezcky
   SPDX-License-Identifier: GPL-3.0-only

   The inner loop of docs/listen/listen.js, four sums at a time. See tools/listen.py. */
#include <wasm_simd128.h>
void run(const float *kernel, const float *bias, const float *wide, float *y, int frames, int out, int to, int h, int n, int row, int hop) {
  for (int t = 0; t < frames; t++)
    for (int f = 0; f < out; f++)
      for (int o = 0; o < to; o++) {
        const float *q = kernel + o * h * n;
        v128_t a = wasm_f32x4_splat(0), b = a, c = a, d = a;
        float s = bias[o];
        for (int r = 0; r < h; r++) {
          const float *p = wide + (t + r) * row + f * hop, *end = q + n;
          for (; q + 16 <= end; q += 16, p += 16) {
            a = wasm_f32x4_add(a, wasm_f32x4_mul(wasm_v128_load(q), wasm_v128_load(p)));
            b = wasm_f32x4_add(b, wasm_f32x4_mul(wasm_v128_load(q + 4), wasm_v128_load(p + 4)));
            c = wasm_f32x4_add(c, wasm_f32x4_mul(wasm_v128_load(q + 8), wasm_v128_load(p + 8)));
            d = wasm_f32x4_add(d, wasm_f32x4_mul(wasm_v128_load(q + 12), wasm_v128_load(p + 12)));
          }
          for (; q + 4 <= end; q += 4, p += 4) a = wasm_f32x4_add(a, wasm_f32x4_mul(wasm_v128_load(q), wasm_v128_load(p)));
          for (; q < end; q++, p++) s += *q * *p;
        }
        a = wasm_f32x4_add(wasm_f32x4_add(a, b), wasm_f32x4_add(c, d));
        *y++ = s + wasm_f32x4_extract_lane(a, 0) + wasm_f32x4_extract_lane(a, 1) + wasm_f32x4_extract_lane(a, 2) + wasm_f32x4_extract_lane(a, 3);
      }
}
