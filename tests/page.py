# Copyright (C) 2026 Ezcky
# SPDX-License-Identifier: GPL-3.0-only
"""Opens the page in a real browser and uses it: painting by mouse, finger and keyboard, chords, sketching, saving and exporting.

    pip install playwright && playwright install chromium
    python tests/page.py
"""
import array, base64, functools, http.server, io, math, os, struct, sys, tempfile, threading, wave, zipfile
from playwright.sync_api import sync_playwright

DOCS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs')
# The page keeps everything to itself, so the test adds one line to the copy it opens.
HOOK = '''window.T = { get S() { return S; }, get L() { return L; }, get panel() { return panel; }, P, TUNES, make, whole, view, snap, total, rowsOf, rowY,
  events, bounce, toCode, fromCode, setScale, setBars, setBeats, double, clean, midi, wav, ready, PARTS, openFile, kitFile, chosen, jam, inTune, get loop() { return loop; }, get brought() { return brought; },
  get head() { return head; }, where, dab, get tour() { return tour; } };\n'''
failed = []


def check(name, ok, seen=''):
    print('ok  ' if ok else 'FAIL', name, '' if ok else seen)
    if not ok:
        failed.append(name)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def open_page(browser, url, width, height, touch=False, new=False):
    ctx = browser.new_context(viewport={'width': width, 'height': height}, has_touch=touch, is_mobile=touch, accept_downloads=True)
    page = ctx.new_page()
    if not new:  # someone who has been here before is not offered the guided intro
        page.add_init_script("if (!localStorage.getItem('plein-air:v1')) localStorage.setItem('plein-air:v1', JSON.stringify({ cur: null, tunes: {}, toured: 1 }))")
    page.errors = []
    page.on('pageerror', lambda e: page.errors.append(str(e)))

    def hooked(route):
        html = open(os.path.join(DOCS, 'index.html'), encoding='utf-8').read()
        i = html.rindex('}', 0, html.rindex('</script>'))
        route.fulfill(body=html[:i] + HOOK + html[i:], content_type='text/html')
    page.route('**/index.html', hooked)
    page.goto(url)
    page.wait_for_function('window.T')
    return ctx, page


def cell(page, step, row):
    """the middle of a cell on screen; rows below zero are the drums"""
    return page.evaluate('''([s, r]) => { const b = document.querySelector('#board').getBoundingClientRect(), L = T.L;
      return [b.left + L.gx + (s + 0.5 - T.view.off * L.sp) * L.sw, b.top + (r >= 0 ? T.rowY(r) + L.rh / 2 : L.dy + (-1 - r + 0.5) * L.lh)]; }''', [step, row])


def drag(page, *cells):
    page.mouse.move(*cell(page, *cells[0]))
    page.mouse.down()
    for c in cells[1:]:
        page.mouse.move(*cell(page, *c), steps=6)
    page.mouse.up()
    page.wait_for_timeout(40)


def notes(page):
    """(instrument, step, length in steps, semitones above the lowest row)"""
    return page.evaluate('T.S.notes.map(n => [n.p, n.t / 6, n.l / 6, n.s])')


def by_mouse(browser, url):
    ctx, page = open_page(browser, url, 1440, 900)
    page.click('#blank')
    page.wait_for_timeout(1500)
    check('a blank canvas is blank', notes(page) == [])
    drag(page, (0, 4), (3, 4))
    check('dragging along a row holds one note', notes(page) == [[0, 0, 4, 7]], notes(page))
    drag(page, (4, 4), (5, 6), (6, 8), (7, 8))
    check('dragging across rows paints a run', [n[1:] for n in notes(page)[1:]] == [[4, 1, 7], [5, 1, 11], [6, 2, 14]], notes(page))
    drag(page, (1, 4))
    check('a tap takes a note off', len(notes(page)) == 3)
    page.click('#undo')
    check('undo brings it back', len(notes(page)) == 4)
    drag(page, (2, 4), (3, 5))
    check('dragging a note changes its length and pitch', [0, 0, 5, 9] in notes(page), notes(page))
    drag(page, (0, -1), (7, -1))
    drag(page, (2, -1), (5, -1))
    check('drums paint and wipe along their lane', page.evaluate('T.S.hits.map(h => h.t / 6)') == [0, 1, 6, 7], page.evaluate('T.S.hits'))
    page.focus('#board')
    n = len(notes(page))
    for key in ('ArrowRight', 'ArrowUp', 'Enter', 'Shift+ArrowRight'):
        page.keyboard.press(key)
    check('the keyboard paints and lengthens', len(notes(page)) == n + 1 and notes(page)[-1][2] == 2, notes(page)[-1])

    page.click('#chords button >> nth=0')
    page.click('#sheet .grid4 button >> nth=5')
    page.click('text=Change halfway')
    page.click('#sheet .grid4 >> nth=1 >> button >> nth=1')
    check('a bar can hold two chords, one borrowed', page.evaluate('T.S.ch.slice(0, 2)') == [6, 'b7'], page.evaluate('T.S.ch'))
    page.keyboard.press('Escape')
    fits = 'p => { const R = T.rowsOf(), a = T.S.notes.filter(n => n.p === p); return a.length > 0 && a.every(n => R.includes(n.s) && n.l > 0 && n.t + n.l <= T.total()); }'
    for i in range(7):
        page.click(f'#palette button >> nth={i}')
        page.keyboard.press('Escape')
        page.click('#sketch')
        page.wait_for_timeout(80)
        check(f'sketch, instrument {i + 1}', page.evaluate(fits, i))
    page.click('#play')

    before = page.evaluate('T.snap()')
    for scale in ('minor', 'penta', 'chrom'):
        page.evaluate('s => T.setScale(s)', scale)
        check(f'every note fits after changing to {scale}', page.evaluate('T.S.notes.every(n => T.rowsOf().includes(n.s))'))
    for _ in range(3):
        page.click('#undo')
    check('three undos restore the tune exactly', page.evaluate('T.snap()') == before)
    inside = 'T.S.notes.every(n => n.t + n.l <= T.total()) && T.S.ch.length === T.S.bars * 2'
    for change in ('double()', 'setBars(3)', 'setBeats(3)'):
        page.evaluate('T.' + change)
        check(change + ' leaves nothing outside the tune', page.evaluate(inside))
    check('a code opens as the same tune', page.evaluate('T.toCode().then(T.fromCode).then(o => JSON.stringify(o) === T.snap())'))
    check('a broken code is refused', page.evaluate("T.fromCode('plein-air:zAAAA').then(() => false, () => true)"))
    page.click('#tune')
    check('the credits link to ezcky.dev', page.eval_on_selector_all('#sheet .note a', 'all => all[0].textContent + " " + all[0].href') == 'Ezcky https://ezcky.dev/')
    check('the licenses are linked and complete', page.evaluate("""fetch(document.querySelector('#sheet a[href$=".txt"]').href).then(r => r.ok ? r.text() : '')
      .then(t => ['GNU GENERAL PUBLIC LICENSE', 'GNU LESSER GENERAL PUBLIC LICENSE', 'SIL OPEN FONT LICENSE', 'CC0 1.0'].every(x => t.includes(x)))"""))
    page.keyboard.press('Escape')
    now = page.evaluate('T.snap()')
    page.wait_for_timeout(500)
    page.reload()
    page.wait_for_function('window.T')
    check('the tune is still there after a reload', page.evaluate('T.snap()') == now)
    check('no errors, mouse', not page.errors, page.errors)
    ctx.close()


def by_finger(browser, url):
    ctx, page = open_page(browser, url, 390, 720, touch=True)
    cdp = ctx.new_cdp_session(page)
    page.tap('#blank')
    page.wait_for_timeout(1400)

    def touch(kind, *points):
        cdp.send('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': [{'x': x, 'y': y, 'id': i} for i, (x, y) in enumerate(points)]})
        page.wait_for_timeout(16)
    (x0, y0), (x1, y1) = cell(page, 1, 7), cell(page, 5, 7)
    touch('touchStart', (x0, y0))
    for i in range(1, 11):
        touch('touchMove', (x0 + (x1 - x0) * i / 10, y0 + (y1 - y0) * i / 10))
    touch('touchEnd')
    check('a finger holds a note', notes(page) == [[0, 1, 5, 12]], notes(page))
    (x0, y0), (x1, y1) = cell(page, 4, 10), cell(page, 10, 6)
    touch('touchStart', (x0, y0))
    touch('touchStart', (x0, y0), (x1, y1))
    for i in range(1, 9):
        touch('touchMove', (x0 - i * 18, y0), (x1 - i * 18, y1))
    touch('touchEnd')
    page.wait_for_timeout(500)
    check('two fingers slide the canvas and paint nothing', len(notes(page)) == 1 and page.evaluate('T.view.off') == 1, page.evaluate('T.view.off'))
    check('no errors, touch', not page.errors, page.errors)
    ctx.close()


def examples_and_exports(browser, url):
    ctx, page = open_page(browser, url, 1440, 900)
    page.click('#hear')
    page.wait_for_function('T.P.on', timeout=60000)
    page.click('#play')
    odd = page.evaluate("""() => T.TUNES.filter(x => { const t = T.make(x), say = Object.values(x.n).flat().join(' ').split(/[\\s|]+/).filter(w => w && w[0] !== '-').length, end = t.bars * t.beats * 12;
      return t.notes.length !== say || t.notes.some(n => n.s < 0 || n.s > 24 || n.t + n.l > end) || x.ch.split(' ').length !== t.bars; }).map(x => x.title)""")
    check('every example keeps all the notes written for it', odd == [], odd)
    check('the examples use every instrument', page.evaluate('new Set(T.TUNES.flatMap(x => [...Object.keys(x.n), x.set.cs.i])).size === T.PARTS.length'))
    for i in range(page.evaluate('T.TUNES.length')):
        title, sound = page.evaluate('''async i => { const t = T.make(T.TUNES[i]); T.S.title; Object.assign(T.S, t); T.whole(); const b = await T.bounce();
          return [t.title, b.getChannelData(0).some(x => Math.abs(x) > 0.2)]; }''', i)
        check(f'{title} renders', sound)
    page.click('#export')
    kinds = {'Sound': '.mp3', 'Picture': '.png', 'For music software': '.zip'}
    for label, end in kinds.items():
        with page.expect_download(timeout=90000) as d:
            page.click(f'#sheet .item:has-text("{label}")')
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'file')
            d.value.save_as(path)
            data = open(path, 'rb').read()
        good = {'.mp3': data[:2] in (b'\xff\xfb', b'\xff\xfa'), '.png': data[:4] == b'\x89PNG'}.get(end)
        if end == '.zip':
            z = zipfile.ZipFile(io.BytesIO(data))
            good = z.testzip() is None and [z.read(n)[:4] for n in z.namelist()] == [b'MThd', b'RIFF']
        check(f'{label} is saved as {end[1:].upper()}', good and d.value.suggested_filename.endswith(end), d.value.suggested_filename)
        page.wait_for_timeout(200)
    check('no errors, export', not page.errors, page.errors)
    ctx.close()


def electronic(browser, url):
    ctx, page = open_page(browser, url, 1440, 900)
    page.click('#hear')
    page.wait_for_function('T.P.on', timeout=60000)
    voices = "() => [...new Set([...T.events().values()].flat().map(e => e.i || 'drums'))].sort().join(' ')"
    before = page.evaluate(voices)
    page.click('#mix')
    page.click('[aria-label="Electronic piano"]')
    after = sorted('epiano' if v == 'piano' else v for v in before.split())
    check('one switch changes one instrument', 'piano' in before.split() and sorted(page.evaluate(voices).split()) == after, (before, page.evaluate(voices)))
    page.wait_for_function("T.ready('epiano')", timeout=60000)
    check('the tune plays on through a switch', page.evaluate('T.P.on') and page.get_attribute('[aria-label="Electronic piano"]', 'aria-pressed') == 'true')
    check('its colour in the dock says so', page.get_attribute('#palette button >> nth=0', 'aria-label') == 'Piano, electronic')
    check('the keyboard stays on the switch', page.evaluate('document.activeElement.ariaLabel') == 'Electronic piano', page.evaluate('document.activeElement.outerHTML.slice(0, 80)'))
    page.keyboard.press('Control+z')
    check('undo switches back', page.evaluate(voices) == before and page.get_attribute('[aria-label="Electronic piano"]', 'aria-pressed') == 'false')
    page.click('#sheet .seg button:has-text("By hand")')
    page.click('#sheet .seg button:has-text("Electronic") >> nth=0')
    every = "() => T.PARTS.every(p => T.S.mix[p.id].e) && T.S.mix.chords.e === 1 && T.S.kit === 'volt'"
    check('one switch changes them all, chords and drums too', page.evaluate(every) and all(v == 'drums' or v[0] == 'e' for v in page.evaluate(voices).split()), page.evaluate(voices))
    check('a code keeps them electronic', page.evaluate('T.toCode().then(T.fromCode).then(o => JSON.stringify(o) === T.snap())'))
    programs = page.evaluate('''() => { const m = [...T.midi()], out = {};
      for (let i = 0; i < m.length - 8; i++) if (String.fromCharCode(...m.slice(i, i + 4)) === 'MTrk') {
        const at = i + 12 + m[i + 11];  // each track opens with its name, then its program
        if (m[at] === 0 && m[at + 1] >> 4 === 12) out[String.fromCharCode(...m.slice(i + 12, at))] = m[at + 2];
      }
      return out; }''')
    check('music software gets electronic instruments', programs == {'Electric piano': 4, 'Synth strings': 50, 'Synth lead': 80, 'Glass bells': 98, 'Synth bass': 38, 'Digital harp': 88,
                                                                     'Chords': 27, 'Drums': 0}, programs)
    page.click('#sheet .seg button:has-text("Acoustic")')
    check('and back, to the drum kit that was there', page.evaluate("T.S.kit === 'hand' && Object.values(T.S.mix).every(m => !m.e)"), page.evaluate('T.S.kit'))
    page.click('#play')
    for i in range(page.evaluate('T.PARTS.length')):
        sound = page.evaluate('''async i => { const t = T.make({ title: 't', set: { bars: 1 }, n: {}, ch: '-' }); t.notes = [{ p: i, t: 0, l: 24, s: 7, v: 1 }]; for (const k in t.mix) t.mix[k].e = +(k !== 'drums');
          Object.assign(T.S, t); T.whole(); const x = (await T.bounce()).getChannelData(0), a = x.slice(6000, 6000 + 8192), m = 60 + 7 + (T.PARTS[i].shift || 0), want = 44100 / (440 * 2 ** ((m - 69) / 12));
          let best = 0, at = 0; for (let l = Math.floor(want * 0.7); l < want * 1.4; l++) { let s = 0; for (let k = 0; k < 6000; k++) s += a[k] * a[k + l]; if (s > best) { best = s; at = l; } }
          return [Math.max(...a.map(Math.abs)), 12 * Math.log2(want / at)]; }''', i)
        check(f"electronic {page.evaluate('i => T.PARTS[i].name', i).lower()} sounds, in tune", sound[0] > 0.1 and abs(sound[1]) < 0.4, sound)
    check('a tune saved before this existed opens acoustic', page.evaluate("() => { const o = JSON.parse(T.snap()); for (const k in o.mix) delete o.mix[k].e; const c = T.clean(o); return Object.values(c.mix).every(m => m.e === 0); }"))
    check('no errors, electronic', not page.errors, page.errors)
    ctx.close()

    ctx, page = open_page(browser, url, 390, 720, touch=True)
    page.route('**/sounds/e*.mp3', lambda r: r.abort())
    page.tap('#hear')
    page.wait_for_function('T.P.on', timeout=60000)
    page.tap('#mix')
    page.tap('#sheet .seg button:has-text("Electronic") >> nth=0')
    page.wait_for_function("document.querySelector('#say').textContent.includes('could not be fetched')")
    check('without a connection the acoustic ones play on', page.evaluate('T.P.on') and not page.errors, page.errors)
    ctx.close()


def picture(browser, url):
    ctx, page = open_page(browser, url, 1440, 900)
    # sky over a field, with a hill that climbs to the right, drawn on the spot
    draw = '''async ([name, sky, land, lights]) => { const c = document.createElement('canvas'); c.width = 900; c.height = 600; const g = c.getContext('2d');
      g.fillStyle = sky; g.fillRect(0, 0, 900, 600); g.fillStyle = land; g.beginPath(); g.moveTo(0, 520); g.lineTo(900, 160); g.lineTo(900, 600); g.lineTo(0, 600); g.fill();
      g.fillStyle = '#fffbe0'; for (let i = 0; i < lights; i++) { g.beginPath(); g.arc(70 + i * 90, 50 + (i % 3) * 20, 6, 0, 7); g.fill(); }
      const f = new File([await new Promise(r => c.toBlob(r))], name, { type: 'image/png' }), d = new DataTransfer(); d.items.add(f);
      window.dispatchEvent(new DragEvent('drop', { dataTransfer: d, bubbles: true, cancelable: true })); }'''
    shown = "t => document.querySelector('#tune span').textContent === t && T.panel?.kind === 'picture'"
    tune = "() => T.S.notes.filter(n => T.PARTS[n.p].id === 'flute').sort((a, b) => a.t - b.t).map(n => n.s)"
    fits = 'T.S.notes.length > 20 && T.S.notes.every(n => T.rowsOf().includes(n.s) && n.t + n.l <= T.total()) && T.S.ch.filter(c => c != null).length === T.S.bars'
    page.evaluate(draw, ['Day_hill.png', '#a9d0ec', '#7fb0d8', 0])
    page.wait_for_function(shown, arg='Day hill')
    page.wait_for_function('T.P.on', timeout=60000)
    up, day = page.evaluate(tune), page.evaluate('T.snap()')
    check('a dropped picture becomes a tune and plays', page.evaluate(fits), day)
    check('a hill that climbs is a tune that climbs, on the instrument of its colour', len(up) > 12 and sum(up[-6:]) / 6 - sum(up[:6]) / 6 > 7, up)
    page.click('#again')
    check('another take is a different tune, and fits too', page.evaluate(fits) and page.evaluate('T.snap()') != day)
    page.keyboard.press('Escape')
    page.click('#undo')
    check('undo goes back to the first take', page.evaluate('T.snap()') == day)
    page.evaluate(draw, ['IMG_2041.png', '#0b1233', '#05060f', 9])
    page.wait_for_function("T.S.title !== 'Day hill' && T.panel?.kind === 'picture'")
    check('a camera name is not a title', page.evaluate('T.S.title').startswith('Study in '), page.evaluate('T.S.title'))
    check('a dark picture is in minor, and its stars are chimes', page.evaluate("T.S.scale === 'minor' && T.S.notes.filter(n => T.PARTS[n.p].id === 'chimes').length >= 6"), page.evaluate('T.S.scale'))
    page.evaluate(draw, ['Day_hill.png', '#a9d0ec', '#7fb0d8', 0])
    page.wait_for_function(shown, arg='Day hill')
    check('the same picture gives the same tune', page.evaluate('T.snap()') == day)
    page.set_input_files('#file', {'name': 'notes.png', 'mimeType': 'image/png', 'buffer': b'not a picture'})
    page.wait_for_function("document.querySelector('#say').textContent.includes('could not be opened')")
    check('a broken picture leaves the tune alone', page.evaluate('T.snap()') == day)
    page.keyboard.press('Escape')
    page.click('#tune')
    with page.expect_file_chooser() as chooser:
        page.click('#frompic')
    check('the tune menu asks for a picture', not chooser.value.is_multiple())
    check('no errors, picture', not page.errors, page.errors)
    ctx.close()


def midi_file(*tracks, kind=1, ppq=96):
    """each track is a list of (ticks since the last event, bytes)"""
    def num(n):
        out = [n & 127]
        while n := n >> 7:
            out.insert(0, n & 127 | 128)
        return bytes(out)
    out = b'MThd' + struct.pack('>IHHH', 6, kind, len(tracks), ppq)
    for t in tracks:
        body = b''.join(num(d) + bytes(e) for d, e in t) + b'\0\xff\x2f\0'
        out += b'MTrk' + struct.pack('>I', len(body)) + body
    return out


def give(page, name, data):
    """hands the page a file as if it had been chosen, and waits until it has been dealt with"""
    page.evaluate("async ([n, b]) => { await T.openFile(new File([Uint8Array.from(atob(b), c => c.charCodeAt(0))], n)); }", [name, base64.b64encode(data).decode()])


HEARD = "T.S.notes.map(n => [T.PARTS[n.p].id, n.t / 12, n.l / 12, (T.S.key >= 7 ? 48 : 60) + T.S.key + n.s + (T.PARTS[n.p].shift || 0) + 12 * T.S.mix[T.PARTS[n.p].id].o]).sort((a, b) => a[1] - b[1] || a[3] - b[3])"


def midi_files(browser, url):
    ctx, page = open_page(browser, url, 1440, 900)
    page.evaluate('() => { const t = T.make(T.TUNES[0]); t.ch = t.ch.map(() => null); Object.assign(T.S, T.clean(t)); T.whole(); window.was = JSON.parse(T.snap()); }')
    page.evaluate("() => T.openFile(new File([T.midi()], 'Out_and-back.mid'))")
    page.wait_for_function('T.P.on', timeout=60000)
    check('a tune saved as MIDI comes back note for note', page.evaluate("""() => { const f = S => S.notes.map(n => [n.p, n.t, n.s].join()).sort().join(' ');
      return f(T.S) === f(was) && ['key', 'scale', 'bpm', 'beats', 'bars'].every(k => T.S[k] === was[k]); }"""), page.evaluate('T.snap()')[:300])
    check('its drums come back', page.evaluate("Math.abs(T.S.hits.length - was.hits.length) < 9 && T.S.hits.length > 60"), page.evaluate('T.S.hits.length'))
    check('its name comes from the file', page.evaluate('T.S.title') == 'Out and back', page.evaluate('T.S.title'))
    check('its chords are guessed, and silent', page.evaluate("T.S.ch.filter(c => c != null).length >= T.S.bars && T.S.mix.chords.m === 1"))
    # one track for everything, notes that repeat without a status byte, and a note off written as a note on with no force
    tune = [(0, b'\xff\x51\x03\x09\x27\xc0'), (0, b'\xff\x58\x04\x03\x02\x18\x08'), (0, b'\xc0\x28'), (0, b'\xc1\x20'), (0, b'\x91\x24\x60'), (0, b'\x90\x43\x60')]
    for a, b in ((67, 69), (69, 71), (71, 72), (72, 74), (74, 72), (72, 71), (71, 67)):
        tune += [(96, [a, 0]), (0, [b, 96])]
    tune += [(192, [67, 0]), (0, [0x81, 36, 0])]
    give(page, 'waltz.mid', midi_file(tune, kind=0))
    seen = page.evaluate(HEARD)
    check('a plain old MIDI file is read: a violin and a bass, in three', [n[3] for n in seen if n[0] == 'violin'] == [67, 69, 71, 72, 74, 72, 71, 67] and ['bass', 0, 9, 36] in seen
          and page.evaluate('[T.S.bpm, T.S.beats, T.S.bars, T.S.key, T.S.scale].join()') in ('100,3,3,0,major', '100,3,3,7,major'), (seen, page.evaluate('[T.S.bpm, T.S.beats, T.S.bars, T.S.key, T.S.scale]')))
    page.select_option('#sheet select >> nth=1', label='Trumpet')
    check('a voice can be given to another instrument', page.evaluate("T.S.notes.filter(n => T.PARTS[n.p].id === 'trumpet').length") == 8)
    page.select_option('#sheet select >> nth=0', label='Leave out')
    check('or left out', page.evaluate("new Set(T.S.notes.map(n => n.p)).size") == 1)
    page.keyboard.press('Escape')
    page.click('#undo')
    page.click('#undo')
    check('undo gives it back', [n[0] for n in page.evaluate(HEARD)].count('violin') == 8)
    page.click('#tune')
    page.click('#sheet button:has-text("Change how the file was read")')
    check('the choices can be opened again', page.evaluate('T.panel?.kind') == 'bring')
    page.keyboard.press('Escape')
    long = [(0, b'\xc0\0')] + [e for i in range(1200) for e in ((0, [0x90, 60 + i // 4 % 12, 90]), (96, [0x80, 60 + i // 4 % 12, 0]))]
    give(page, 'long.mid', midi_file(long))
    first = page.evaluate('T.S.notes[0].s')
    page.evaluate("() => { const r = document.querySelector('#bring-from'); r.value = 3; r.dispatchEvent(new Event('input', { bubbles: true })); r.dispatchEvent(new Event('change', { bubbles: true })); }")
    check('a file longer than the canvas can start later', page.evaluate('T.S.bars') == 256 and page.evaluate("(T.S.notes.find(n => n.t === 0).s - %d + 12) %% 12" % first) == 2, (page.evaluate('T.S.bars'), first, page.evaluate('T.S.notes[0].s')))
    was = page.evaluate('T.snap()')
    check('a long tune fits in a code', page.evaluate('T.toCode().then(T.fromCode).then(o => JSON.stringify(o) === T.snap())'))
    for name, data in (('empty.mid', midi_file([(0, b'\xc0\0')])), ('cut.mid', b'MThd\0\0'), ('noise.mid', bytes(range(256)) * 4), ('noise.wav', b'RIFF\0\0\0\0WAVE' + bytes(range(256)))):
        give(page, name, data)
        check(f'{name}, which holds no tune, leaves the canvas alone', page.evaluate('T.snap()') == was and 'file' in page.inner_text('#say') or 'could not' in page.inner_text('#say'), page.inner_text('#say'))
    give(page, 'cut short.mid', midi_file(tune, kind=0)[:-40])
    check('a file cut short gives the notes it still has', 3 <= page.evaluate('T.S.notes.length') < 9, page.evaluate('T.S.notes.length'))
    check('no errors, MIDI', not page.errors, page.errors)
    ctx.close()


def recordings(browser, url):
    """a tune played on a plain synthetic string, so that every note is known"""
    rate, beat, line = 22050, 0.5, [60, 64, 67, 72, 71, 67, 65, 62, 64, 67, 72, 76, 74, 71, 67, 67]
    x = array.array('f', bytes(4 * int(rate * (len(line) * beat + 1))))
    for i, m in enumerate(line):
        f, at = 440 * 2 ** ((m - 69) / 12), int(i * beat * rate)
        for k in range(int(rate * beat * 0.95)):
            t = k / rate
            x[at + k] += min(1, t * 200) * math.exp(-3 * t) * sum(math.sin(2 * math.pi * f * h * t) / h ** 1.5 for h in range(1, 5)) * 0.3
    out = io.BytesIO()
    with wave.open(out, 'wb') as w:
        w.setparams((1, 2, rate, 0, 'NONE', ''))
        w.writeframes(array.array('h', (int(max(-1, min(1, v)) * 32000) for v in x)).tobytes())
    for how in ('compiled', 'plain'):
        ctx, page = open_page(browser, url, 1440, 900)
        if how == 'plain':  # where WebAssembly is not allowed
            page.route('**/listen/listen.js', lambda r: r.fulfill(body='WebAssembly.instantiate = () => Promise.reject(1);\n' + open(os.path.join(DOCS, 'listen', 'listen.js'), encoding='utf-8').read(), content_type='text/javascript'))
        give(page, 'Slow song.wav', out.getvalue())
        seen = page.evaluate(HEARD)
        near = sum(any(abs(n[1] - n0 - i) < 0.3 and n[3] == m for n in seen) for n0 in [seen[0][1] if seen else 0] for i, m in enumerate(line))
        check(f'a recording becomes its notes, {how}', near >= 14 and len(seen) <= 20, (near, seen))
        check(f'its beat is found, {how}', page.evaluate('T.S.bpm') in (60, 119, 120, 121), page.evaluate('T.S.bpm'))
        check(f'it is in C, {how}', page.evaluate('T.S.key') == 0 and page.evaluate('T.S.title') == 'Slow song', page.evaluate('T.S.key'))
        if how == 'compiled':
            bpm = page.evaluate('T.S.bpm')
            page.click('#sheet .seg button:has-text("Half")')
            check('the beat can be halved', abs(page.evaluate('T.S.bpm') - bpm / 2) <= 1, page.evaluate('T.S.bpm'))
            page.click('#sheet .seg button:text-is("3")')
            check('and counted in three', page.evaluate('T.S.beats') == 3)
            page.click('#bar-right')
            was = page.evaluate('T.snap()')
            quiet = io.BytesIO()
            with wave.open(quiet, 'wb') as w:
                w.setparams((1, 2, rate, 0, 'NONE', ''))
                w.writeframes(bytes(rate * 6))
            give(page, 'quiet.wav', quiet.getvalue())
            check('silence is said to be silence', 'silent' in page.inner_text('#say') and page.evaluate('T.snap()') == was, page.inner_text('#say'))
        check(f'no errors, recording, {how}', not page.errors, page.errors)
        ctx.close()


def long_tunes(browser, url):
    """many bars, bars that go round, and several bars at once"""
    ctx, page = open_page(browser, url, 1440, 900)
    page.click('#hear')
    page.wait_for_function('T.P.on', timeout=60000)
    page.click('#play')
    page.evaluate('() => { while (T.S.bars * 2 <= 256) T.double(); T.setBars(256); }')
    page.wait_for_timeout(600)
    wide = page.eval_on_selector_all('#rail button', 'all => [all.length, Math.min(...all.map(b => b.getBoundingClientRect().width))]')
    check('256 bars fit in the overview, in groups big enough to press', wide[0] < 80 and wide[1] >= 19, wide)
    check('a long tune fits in a code', page.evaluate('T.toCode().then(T.fromCode).then(o => JSON.stringify(o) === T.snap())'))
    now = page.evaluate('T.snap()')
    page.reload()
    page.wait_for_function('window.T')
    check('a long tune is still there after a reload', page.evaluate('T.S.notes.length') > 1200 and page.evaluate('T.snap()') == now)
    rail = page.locator('#rail').bounding_box()
    page.mouse.click(rail['x'] + rail['width'] * 201.5 / 256, rail['y'] + 12)
    page.wait_for_timeout(500)
    check('a press on the overview goes to the bar under it', page.evaluate('T.view.to') == 200, page.evaluate('T.view.to'))

    page.evaluate('T.setBars(8)')
    page.click('#rail button >> nth=0')
    page.wait_for_timeout(400)
    if page.evaluate('T.panel === null'):
        page.click('#rail button >> nth=0')
    page.select_option('#bar-z', label='2')
    bars = "([a, b]) => T.S.notes.filter(n => n.t >= a * 48 && n.t < b * 48).map(n => [n.p, n.t - a * 48, n.s].join()).sort().join(' ')"
    first = page.evaluate(bars, [0, 2])
    page.click('text=Copy them to the end')
    check('two bars can be copied to the end', page.evaluate('T.S.bars') == 10 and first != '' and page.evaluate(bars, [8, 10]) == first, page.evaluate('T.S.bars'))
    page.evaluate('() => { T.view.to = T.view.off = 0; T.whole(); }')
    page.keyboard.press('Escape')
    page.focus('#board')
    page.keyboard.press('l')
    check('L loops the bars on screen', page.evaluate('[T.loop.a, T.loop.b]') == [0, 4], page.evaluate('T.loop'))
    check('a count that grows stays inside the loop', page.evaluate('[0, 191, 192, 200, 400].map(T.inTune)') == [0, 191, 0, 8, 16], page.evaluate('[0, 191, 192, 200, 400].map(T.inTune)'))
    page.keyboard.press('l')
    check('and L again lets the whole tune play', page.evaluate('T.loop') is None)
    plain, echo = page.evaluate("""async () => { const loud = async () => { const x = (await T.bounce()).getChannelData(0), n = x.length; let s = 0; for (let i = 88200; i < 132300; i++) s += x[i] * x[i]; return [n, s]; };
      Object.assign(T.S, T.clean({ bars: 1, notes: [{ p: 0, t: 0, l: 12, s: 7, v: 2 }] })); T.whole(); const a = await loud(); T.S.mix.piano.d = 1; T.whole(); return [a, await loud()]; }""")
    check('an echo rings on after the note, and is saved with it', echo[0] > plain[0] and echo[1] > 4 * plain[1], (plain, echo))
    check('a tune saved before this existed has no echo, and its parts where they were', page.evaluate("() => { const o = JSON.parse(T.snap()); for (const k in o.mix) for (const f of 'dfp') delete o.mix[k][f]; const m = T.clean(o).mix; return m.guitar.p === -0.34 && Object.values(m).every(x => x.d === 0 && x.f === 1); }"))
    check('no errors, long tunes', not page.errors, page.errors)
    ctx.close()


def selecting(browser, url):
    ctx, page = open_page(browser, url, 1440, 900)
    page.click('#blank')
    page.wait_for_timeout(1500)
    drag(page, (0, 4), (1, 4))
    drag(page, (4, 6), (5, 6))
    drag(page, (2, -1), (2, -1))
    page.click('#select')
    drag(page, (0, 10), (6, -1.2))
    check('a box selects notes and drums', page.evaluate('T.chosen.size') == 3, page.evaluate('T.chosen.size'))
    drag(page, (0, 4), (2, 5))
    moved = page.evaluate('[T.S.notes.map(n => [n.t / 6, n.s]), T.S.hits.map(h => h.t / 6)]')
    check('dragging one of them moves them all', moved == [[[2, 9], [6, 12]], [4]], moved)
    page.keyboard.press('Control+d')
    check('repeating puts a copy in the next bar', page.evaluate('T.S.notes.map(n => n.t / 6)') == [2, 6, 10, 14] and page.evaluate('T.S.hits.length') == 2, page.evaluate('T.S.notes'))
    page.keyboard.press('ArrowUp')
    check('the arrows move only the copy', page.evaluate('T.S.notes.map(n => n.s)') == [9, 12, 11, 14], page.evaluate('T.S.notes.map(n => n.s)'))
    page.click('#change')
    page.click('#sheet button:has-text("Harmony")')
    page.keyboard.press('Escape')
    check('harmony adds a voice two rows above', sorted(page.evaluate('T.S.notes.slice(4).map(n => n.s)')) == [14, 17], page.evaluate('T.S.notes'))
    page.select_option('#acts select', label='Flute')
    check('they can change instrument', page.evaluate('T.S.notes.filter(n => T.PARTS[n.p].id === "flute").length') == 2, page.evaluate('T.S.notes'))
    page.keyboard.press('Delete')
    check('and be deleted', page.evaluate('T.S.notes.length') == 4 and page.evaluate('T.S.hits.length') == 1, page.evaluate('T.S.notes.length'))
    for _ in range(6):
        page.keyboard.press('Control+z')
    check('every step can be undone', page.evaluate('T.S.notes.map(n => [n.t / 6, n.s])') == [[0, 7], [4, 11]], page.evaluate('T.S.notes'))
    page.keyboard.press('Control+a')
    page.keyboard.press('Control+c')
    page.evaluate('() => { T.setBars(1); }')
    page.keyboard.press('Control+v')
    page.keyboard.press('Control+d')
    check('a copy that needs room makes the tune longer', page.evaluate('T.S.bars') == 2 and page.evaluate('T.S.notes.length') == 4, page.evaluate('T.S.bars'))
    page.keyboard.press('Escape')
    page.keyboard.press('Escape')
    check('escape goes back to painting', page.is_visible('#palette') and not page.is_visible('#acts'))
    check('no errors, selecting', not page.errors, page.errors)
    ctx.close()


def playing_live(browser, url):
    ctx, page = open_page(browser, url, 1440, 900)
    page.click('#blank')
    page.wait_for_function("T.ready('piano') && T.ready('drums')", timeout=60000)
    page.wait_for_timeout(1300)
    before = page.evaluate('T.snap()')
    page.keyboard.press('k')
    page.keyboard.press('d')
    check('keys play without painting when nothing is recorded', page.evaluate('T.snap()') == before and page.is_visible('#jam'))
    page.click('#jam button:has-text("Record")')
    page.wait_for_function('T.P.on')
    page.keyboard.down('a')  # held from before the count is over, so it is not part of the take
    page.keyboard.up('a')
    page.wait_for_function('document.querySelector("#chords .now") || performance.now() && T.P.pos > 14', timeout=20000)
    page.keyboard.down('q')
    page.wait_for_timeout(1250)
    page.keyboard.up('q')
    page.keyboard.press('1')
    held = page.evaluate('T.S.notes.map(n => [n.t % 6, n.l / 12, n.s])')
    check('a held key becomes a held note on the grid, an octave up', len(held) == 1 and held[0][0] == 0 and 1 <= held[0][1] <= 3 and held[0][2] == 12, held)
    check('a number plays a drum into the take', page.evaluate('T.S.hits.map(h => [h.d, h.t % 6].join())') == ['0,0'], page.evaluate('T.S.hits'))
    page.click('#jam button:has-text("Stop")')
    check('stopping the take stops the tune', not page.evaluate('T.P.on') and not page.evaluate('T.jam.rec'))
    page.keyboard.press('Control+z')
    check('one undo takes the whole take off', page.evaluate('T.snap()') == before)
    page.click('#jam button:has-text("Done")')
    check('the tools come back', page.is_visible('#tools') and not page.is_visible('#jam'))
    check('no errors, live', not page.errors, page.errors)
    ctx.close()


def studio_view(browser, url):
    for w, h in ((1440, 900), (1000, 700), (390, 720)):
        ctx, page = open_page(browser, url, w, h, touch=w < 900)
        page.click('#hear')
        page.wait_for_function('T.P.on', timeout=60000)
        tune = page.evaluate('T.snap()')
        inside = "() => [...document.querySelectorAll('#bar > :not(i), #dock button, #tools > *')].filter(e => e.offsetWidth && !e.closest('#palette, #acts')).every(e => { const r = e.getBoundingClientRect(); return r.left >= -0.5 && r.right <= innerWidth + 0.5 && r.bottom <= innerHeight + 0.5; })"
        check(f'every tool is on screen at {w} x {h}', page.evaluate(inside))
        page.click('#studio')
        page.wait_for_timeout(700)
        check(f'the studio view plays on, with the same tune, at {w} x {h}', page.evaluate('T.P.on') and page.evaluate('T.snap()') == tune and page.evaluate("getComputedStyle(document.querySelector('#art')).visibility") == 'hidden')
        check(f'every tool is on screen in the studio view at {w} x {h}', page.evaluate(inside) and page.evaluate('document.documentElement.scrollWidth') <= w)
        if w == 1440:
            page.click('#play')
            page.evaluate('T.setBars(4)')
            page.click('#voices')
            page.click('.sounds button:has-text("Flute")')
            page.keyboard.press('Escape')
            n = page.evaluate('T.S.notes.length')
            drag(page, (9, 14), (11, 14))
            check('painting works in the studio view', page.evaluate('T.S.notes.length') == n + 1)
            page.reload()
            page.wait_for_function('window.T')
            check('the studio view is remembered', page.evaluate("document.documentElement.dataset.look") == 'studio' and page.is_visible('#pos'))
        page.click('#studio')
        check(f'and the painting comes back at {w} x {h}', page.evaluate("getComputedStyle(document.querySelector('#art')).visibility") == 'visible')
        check(f'no errors, studio, {w} x {h}', not page.errors, page.errors)
        ctx.close()


def play_bar(browser, url):
    ctx, page = open_page(browser, url, 1440, 900)
    page.click('#blank')
    page.wait_for_timeout(400)
    page.evaluate("Object.assign(T.S, T.make(T.TUNES.find(t => t.title === 'Waltz of the Flowers'))); T.whole()")
    r = page.locator('#rail').bounding_box()
    page.mouse.move(r['x'] + 5, r['y'] + 10)
    page.mouse.down()
    page.mouse.move(r['x'] + r['width'] * 52 / 96 + 1, r['y'] + 10, steps=5)
    page.mouse.up()
    page.wait_for_timeout(400)
    check('a drag along the overview puts the play bar at that bar', page.evaluate('T.head') == 52 * page.evaluate('T.total() / T.S.bars') and page.evaluate('T.view.to') == 52 and not page.evaluate('T.panel'), page.evaluate('[T.head, T.view.to]'))
    page.keyboard.press('Space')
    page.wait_for_function('T.P.on && T.where() > 0', timeout=60000)
    bar = 'T.inTune(Math.max(0, T.where())) / (T.total() / T.S.bars)'
    check('play starts there', 52 <= page.evaluate(bar) < 53.5, page.evaluate(bar))
    r = page.locator('#ruler').bounding_box()
    page.mouse.click(r['x'] + r['width'] * 0.75, r['y'] + 8)
    page.wait_for_timeout(300)
    check('a press on the strip moves a tune that is playing', page.evaluate('T.P.on') and 55 <= page.evaluate(bar) < 56.2, page.evaluate(bar))
    page.keyboard.press('Space')
    check('stopping goes back to where the bar was put', page.evaluate('T.head / (T.total() / T.S.bars)') == 55, page.evaluate('T.head'))
    page.focus('#grip')
    page.keyboard.press('PageDown')
    page.keyboard.press('ArrowRight')
    check('the arrow keys move it by a beat and by a bar', page.get_attribute('#grip', 'aria-valuetext') == 'Bar 55, beat 2' or page.evaluate('T.head / (T.total() / T.S.bars)') == 54 + 1 / 3, page.evaluate('T.head'))
    page.evaluate('document.activeElement.blur()')
    page.keyboard.press('.')
    check('a full stop goes to the next bar', page.evaluate('T.head / (T.total() / T.S.bars)') == 55, page.evaluate('T.head'))
    page.keyboard.press('Home')
    page.wait_for_timeout(700)
    check('Home goes to the beginning', page.evaluate('T.head') == 0 and page.evaluate('T.view.to') == 0)
    page.wait_for_selector('#grip')
    g = page.locator('#grip').bounding_box()
    page.mouse.move(g['x'] + 18, g['y'] + 12)
    page.mouse.down()
    page.mouse.move(r['x'] + r['width'] - 4, r['y'] + 8, steps=4)
    page.wait_for_timeout(900)
    page.mouse.up()
    check('held at the end of the strip, the canvas moves on', page.evaluate('T.view.to') >= 2, page.evaluate('[T.view.to, T.head]'))
    check('moving it changes nothing in the tune', page.locator('#undo').is_disabled())
    page.click('#rail button >> nth=12')
    page.wait_for_timeout(300)
    check('a press on the overview still only goes there', page.evaluate('T.view.to') > 8)
    check('no errors, play bar', not page.errors, page.errors)
    ctx.close()


def panel_and_tools(browser, url):
    ctx, page = open_page(browser, url, 1440, 900)
    page.click('#blank')
    page.click('#studio')
    page.wait_for_timeout(500)
    drag(page, (0, 7), (3, 7))
    check('the panel stands beside the canvas', page.evaluate("document.querySelector('#stage').getBoundingClientRect().right <= document.querySelector('#panel').getBoundingClientRect().left + 1"))
    check('nothing in the panel runs over its edge', page.evaluate("[...document.querySelectorAll('#panel *')].every(e => e.getBoundingClientRect().right <= innerWidth) && document.querySelector('#panel').scrollWidth <= 324"))
    page.click('#t-loop')
    page.keyboard.press('Space')
    page.wait_for_function('T.P.on', timeout=60000)
    check('Space plays after a button was clicked', page.evaluate('!!T.loop'))
    page.keyboard.press('Space')
    page.click('#t-loop')
    k = page.locator('#panel [aria-label="Piano, volume"]').bounding_box()
    page.mouse.move(k['x'] + 14, k['y'] + 14)
    page.mouse.down()
    page.mouse.move(k['x'] + 14, k['y'] + 54, steps=6)
    page.mouse.up()
    v = page.evaluate('T.S.mix.piano.v')
    check('a knob turns down', 0.3 < v < 0.75, v)
    page.click('#undo')
    check('one undo puts the knob back', page.evaluate('T.S.mix.piano.v') > v and len(notes(page)) == 1)
    page.focus('#panel [aria-label="Piano, echo"]')
    page.keyboard.press('ArrowUp')
    check('the arrow keys turn it', page.evaluate('T.S.mix.piano.d') == 0.05 and page.evaluate('document.activeElement.ariaLabel') == 'Piano, echo', page.evaluate('T.S.mix.piano.d'))
    page.click('#panel [aria-label="Mute Piano"]')
    check('a light mutes its channel', page.evaluate('T.S.mix.piano.m') == 1)
    page.click('#panel [aria-label="Mute Piano"]')
    page.click('#panel .add')
    page.click('.sounds button:has-text("Flute")')
    page.keyboard.press('Escape')
    page.click('#panel .seg button:text-is("Chord")')
    n = len(notes(page))
    drag(page, (8, 2), (9, 2))
    got = page.evaluate('T.S.notes.slice(-3).map(n => [n.p, n.t, n.l, T.rowsOf().indexOf(n.s)])')
    check('the chord brush stacks three notes, with the instrument picked in the panel', len(notes(page)) == n + 3 and sorted(x[3] for x in got) == [2, 4, 6] and {x[0] for x in got} == {3}, got)
    page.click('#panel .seg button:text-is("One note")')
    bpm = page.evaluate('T.S.bpm')
    for _ in range(5):
        page.evaluate("document.querySelector('#panel .tap').click()")
        page.wait_for_timeout(400)
    check('tapping sets the tempo', page.evaluate('T.S.bpm') != bpm and 125 < page.evaluate('T.S.bpm') < 156, page.evaluate('T.S.bpm'))
    page.evaluate('T.setBars(16)')
    page.wait_for_timeout(200)
    a = page.evaluate('T.view.n')
    page.keyboard.press('-')
    b = page.evaluate('T.view.n')
    page.click('#nearer')
    page.click('#nearer')
    check('zoom shows more bars, and fewer', b > a > page.evaluate('T.view.n'), (a, b, page.evaluate('T.view.n')))
    page.evaluate("T.chosen.clear()")
    page.keyboard.press('s')
    page.keyboard.press('Control+a')
    n = len(notes(page))
    page.click('#change')
    page.click('#sheet button:has-text("Chop")')
    chopped = notes(page)
    check('chop cuts notes into steps', len(chopped) > n and all(x[2] == 1 for x in chopped), chopped)
    page.click('#sheet button:has-text("Reverse")')
    end = max(x[1] + x[2] for x in chopped)
    start = min(x[1] for x in chopped)
    check('reverse turns them round', sorted(x[1] for x in notes(page)) == sorted(start + end - x[1] - x[2] for x in chopped), notes(page))
    page.keyboard.press('Escape')
    page.keyboard.press('Home')
    page.evaluate('document.querySelector("#rail").children[0].click()')
    page.fill('#partname', 'Verse')
    page.keyboard.press('Enter')
    check('a part can be named', page.evaluate('JSON.stringify(T.S.marks)') == '[{"b":0,"n":"Verse"}]' and 'Verse' in page.inner_text('#rail'), page.evaluate('T.S.marks'))
    check('a code keeps the name', page.evaluate('T.toCode().then(T.fromCode).then(o => T.clean(o).marks[0].n)') == 'Verse')
    check('broken names are dropped', page.evaluate("T.clean({ ...JSON.parse(T.snap()), marks: [null, { b: 99, n: 'x' }, { b: 1 }, { b: 2.5, n: 'y' }, { b: 3, n: 'ok' }] }).marks") == [{'b': 3, 'n': 'ok'}])
    # loudness is thickness, whichever instrument is in hand
    tall = page.evaluate("[0, 1, 2].map(v => T.dab({ p: 5, t: 0, l: 6, s: 7, v }).h)")
    check('a louder note is a thicker block', tall[0] < tall[1] * 0.7 and tall[1] < tall[2] * 0.7, tall)
    page.keyboard.press('Escape')
    page.click('#beats')
    page.click('#sheet button:has-text("Funk")')
    hits = page.evaluate('T.S.hits.filter(h => h.t < 48).map(h => h.d * 100 + h.t)')
    check('a drum pattern fills the bars on screen', {0, 6, 21, 30} <= set(hits) and page.evaluate('T.P.on && T.S.div') == 4 and page.evaluate('Math.max(...T.S.hits.map(h => h.t)) < (T.view.to + T.view.n) * 48'), hits)
    page.click('#sheet button:has-text("No drums")')
    check('and can be taken out again', page.evaluate('T.S.hits.length') == 0)
    page.keyboard.press('Escape')
    page.evaluate('T.P.on') and page.click('#play')
    page.keyboard.press('p')
    check('the panel closes, and gives its room back', not page.is_visible('#panel') and page.evaluate("document.querySelector('#stage').getBoundingClientRect().right") > 1400)
    check('no errors, panel', not page.errors, page.errors)
    ctx.close()


def changes(browser, url):
    ctx, page = open_page(browser, url, 1440, 900)
    page.click('#blank')
    page.wait_for_timeout(500)
    page.keyboard.press('c')
    page.keyboard.press('c')  # a chord under each stroke
    drag(page, (0, 2), (7, 2))
    page.keyboard.press('s')
    page.keyboard.press('Control+a')
    do = lambda t: page.click(f'#sheet button:has-text("{t}")')
    page.click('#change')
    before = page.evaluate('T.snap()')
    do('Arpeggio')
    got = sorted(n[1:] for n in notes(page))
    check('an arpeggio plays the chord one note at a time', [n[0] for n in got] == list(range(8)) and {n[1] for n in got} == {1} and len({n[2] for n in got}) == 3, got)
    page.click('#undo')
    check('undo gives the chord back', page.evaluate('T.snap()') == before)
    page.keyboard.press('Escape')
    page.is_visible('#acts') or page.keyboard.press('s')
    page.keyboard.press('Control+a')
    page.click('#change')
    do('Strum')
    check('a strum spreads it a little', page.evaluate('T.S.notes.map(n => [n.t, n.t + n.l]).sort()') == [[0, 48], [1, 48], [2, 48]], page.evaluate('T.S.notes'))
    do('Tidy')
    check('tidy puts it back on the grid', page.evaluate('T.S.notes.map(n => [n.t, n.l])') == [[0, 48]] * 3, page.evaluate('T.S.notes'))
    do('Twice as fast')
    check('half the time', page.evaluate('T.S.notes.map(n => n.l)') == [24] * 3)
    for _ in range(4):
        do('Twice as slow')
    check('double the time makes room when it runs out', page.evaluate('[T.S.notes[0].l, T.S.bars, T.S.ch.length]') == [384, 8, 16], page.evaluate('[T.S.notes[0].l, T.S.bars, T.S.ch.length]'))
    page.keyboard.press('Escape')
    page.keyboard.press('Escape')
    # a plain piano note in the first bar is the yardstick, because an export sets its own level
    sound = """async m => { const t = T.make({ title: 't', set: { bars: 2, air: 0 }, n: {}, ch: '-' }); t.notes = [{ p: 0, t: 0, l: 48, s: 7, v: 1 }, { p: 1, t: 48, l: 48, s: 7, v: 1 }]; Object.assign(t.mix.guitar, m); Object.assign(T.S, t); T.whole();
      const b = await T.bounce(), bar = 44100 * 60 / T.S.bpm * T.S.beats | 0, cut = (c, i) => b.getChannelData(c).slice(i + 4000, i + 40000), rms = a => Math.sqrt(a.reduce((s, v) => s + v * v, 0) / a.length);
      const l = cut(0, bar), r = cut(1, bar), f = 440 * 2 ** ((67 + (T.PARTS[1].shift || 0) - 69) / 12) / 44100;
      const at = k => { let c = 0, s = 0; l.forEach((v, i) => { const w = 0.5 - 0.5 * Math.cos(2 * Math.PI * i / l.length); c += v * w * Math.cos(2 * Math.PI * f * k * i); s += v * w * Math.sin(2 * Math.PI * f * k * i); }); return Math.hypot(c, s); };
      return [rms(l) / rms(cut(0, 0)), (at(3) + at(5) + at(7)) / at(1), rms(l.map((v, i) => v - r[i])) / rms(l)]; }"""
    plain, some, wide, driven = (page.evaluate(sound, {'p': 0, **m}) for m in ({}, {'r': 0.25}, {'c': 1}, {'r': 1}))
    check('drive adds overtones and keeps the level', driven[1] > plain[1] * 2 and all(0.6 < x[0] / plain[0] < 1.6 for x in (some, driven)), (plain, some, driven))
    check('chorus makes it wide', plain[2] < 0.05 and wide[2] > 0.15, (plain, wide))
    check('they are saved with the tune', page.evaluate('T.toCode().then(T.fromCode).then(o => T.clean(o).mix.guitar.r)') == 1)
    page.keyboard.press('i')
    check('every instrument is in the list, once', page.evaluate("[...document.querySelectorAll('.sounds b')].map(b => b.textContent.replace(' •', '')).sort().join() === T.PARTS.map(p => p.name).sort().join()"))
    page.keyboard.press('Escape')
    page.keyboard.press('v')
    page.evaluate("Object.assign(T.S, T.make(T.TUNES.find(t => t.title === 'Harbour Fair'))); T.whole()")
    page.click('#play')
    page.wait_for_function("+getComputedStyle(document.querySelector('#level')).getPropertyValue('--v') > 0.3 && +getComputedStyle(document.querySelector('.vu[data-b=harmonica]')).getPropertyValue('--v') > 0.2", timeout=60000)
    check('the meters move with the music, and only where there is some', page.evaluate("+(document.querySelector('.vu[data-b=violin]').style.getPropertyValue('--v') || 0)") < 0.1)
    page.click('#play')
    check('no errors, changes', not page.errors, page.errors)
    ctx.close()


def guided_intro(browser, url):
    for w, h in ((1440, 900), (390, 720)):
        ctx, page = open_page(browser, url, w, h, new=True)
        page.click('#blank')
        page.click('#tour button:text-is("Show me")', timeout=5000)
        page.wait_for_timeout(500)
        step = lambda t: page.wait_for_function('t => document.querySelector("#tour h2")?.textContent === t', arg=t, timeout=8000)
        fits = "() => { const r = document.querySelector('#tour').getBoundingClientRect(); return r.left >= 0 && r.top >= 0 && r.right <= innerWidth && r.bottom <= innerHeight; }"
        drag(page, (1, 9), (3, 9))
        step('Pick another instrument')
        page.wait_for_timeout(450)
        ok = page.evaluate(fits)
        page.click('#palette button >> nth=2')
        step('Give a bar its chord')
        page.click('#chords button >> nth=0')
        page.locator('#sheet button').filter(has_text='Am').first.click()
        page.keyboard.press('Escape') if page.evaluate('!!T.panel') else None
        step('Add a beat')
        page.wait_for_timeout(450)
        ok = ok and page.evaluate(fits)
        x, y = page.evaluate("(() => { const r = document.querySelector('#board').getBoundingClientRect(); return [r.left + T.L.gx + T.L.sw / 2, r.top + T.L.dy + T.L.lh / 2]; })()")
        page.mouse.click(x, y)
        step('Listen')
        page.wait_for_timeout(450)
        page.click('#play')
        step('Stuck? Let it improvise')
        page.wait_for_timeout(450)
        page.click('#sketch')
        step('That is all you need')
        page.wait_for_timeout(450)
        check(f'the guided intro can be done step by step at {w} x {h}', ok and page.evaluate(fits))
        page.click('#tour button:text-is("Start painting")')
        check(f'and ends at {w} x {h}', not page.is_visible('#tour') and not page.is_visible('#ring'))
        page.reload()
        page.wait_for_function('window.T')
        if page.is_visible('#blank'):
            page.click('#blank')
        page.wait_for_timeout(1800)
        check(f'it is offered once at {w} x {h}', not page.is_visible('#tour'))
        check(f'no errors, intro, {w} x {h}', not page.errors, page.errors)
        ctx.close()
    ctx, page = open_page(browser, url, 1440, 900, new=True)
    page.click('#blank')
    page.wait_for_selector('#tour button')
    drag(page, (1, 9), (3, 9))
    page.wait_for_timeout(300)
    check('someone who starts painting is left alone', not page.is_visible('#tour') and len(notes(page)) == 1)
    page.keyboard.press('?')
    page.click('#showme')
    page.wait_for_timeout(300)
    check('help starts it again, on a blank canvas, with the tune kept', notes(page) == [] and page.is_visible('#ring') and page.evaluate("Object.values(JSON.parse(localStorage['plein-air:v1']).tunes).filter(t => !t.gone).length") >= 1)
    page.keyboard.press('Escape')
    check('Escape leaves it', not page.is_visible('#tour') and not page.errors, page.errors)
    ctx.close()


def sounds(browser, url):
    ctx, page = open_page(browser, url, 1440, 900)
    page.click('#blank')
    solo = """async o => { const t = T.make({ title: 't', set: { bars: 1 }, n: {}, ch: '-' }); Object.assign(t, o); Object.assign(T.S, t); T.whole();
      const x = (await T.bounce()).getChannelData(0), a = x.slice(6000, 14192); let top = 0; for (const v of x) top = Math.max(top, Math.abs(v)); let best = 0, at = 0;
      const m = o.notes[0] ? 67 + (T.PARTS[o.notes[0].p].shift || 0) : 60, want = 44100 / (440 * 2 ** ((m - 69) / 12));
      for (let l = Math.floor(want * 0.7); l < want * 1.4; l++) { let s = 0; for (let k = 0; k < 6000; k++) s += a[k] * a[k + l]; if (s > best) { best = s; at = l; } }
      return [top, 12 * Math.log2(want / at)]; }"""
    for i, name in enumerate(page.evaluate('T.PARTS.map(p => p.name)')):
        seen = page.evaluate(solo, {'notes': [{'p': i, 't': 0, 'l': 24, 's': 7, 'v': 1}], 'hits': []})
        check(f'{name.lower()} sounds, in tune', seen[0] > 0.1 and abs(seen[1]) < 0.4, seen)
    page.click('#mix')
    kits = page.locator('#sheet .seg:has(button:text-is("Jazz kit")) button')
    names = kits.all_inner_texts()
    for i, name in enumerate(names):
        kits.nth(i).click()
        kit = page.evaluate('T.S.kit')
        loud = [page.evaluate(solo, {'notes': [], 'hits': [{'d': d, 't': 0, 'v': 1}], 'kit': kit})[0] for d in range(4)]
        check(f'every sound of the {name.lower()} kit is there', min(loud) > 0.05, loud)
    check('there are twenty instruments and six kits', page.evaluate('T.PARTS.length') == 20 and len(names) == 6, names)
    check('no errors, sounds', not page.errors, page.errors)
    ctx.close()


# what can be pressed on the opening screen: big enough for a finger, inside the window, and not under anything
OPENING = '''[...document.querySelectorAll('#title button, #title a')].map(e => {
  const r = e.getBoundingClientRect(), top = document.elementFromPoint((r.left + r.right) / 2, (r.top + r.bottom) / 2);
  return [e.href || e.id, Math.min(r.width, r.height) >= 44 && r.left >= 0 && r.top >= 0 && r.right <= innerWidth && r.bottom <= innerHeight && e.contains(top)];
})'''


def every_screen(browser, url):
    for w, h in ((1920, 1080), (1200, 650), (820, 1180), (390, 720), (320, 568), (844, 390), (667, 340)):
        ctx, page = open_page(browser, url, w, h, touch=w < 900)
        seen = page.evaluate(OPENING)
        check(f'the buttons and the link to ezcky.dev can be pressed at {w} x {h}', seen == [['hear', True], ['blank', True], ['look', True], ['https://ezcky.dev/', True]], seen)
        check(f'the opening words are on the dark ground at {w} x {h}', page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--hz') <= document.querySelector('#title p').offsetTop"))
        page.click('#blank')
        page.wait_for_timeout(300)
        check(f'nothing sticks out at {w} x {h}', page.evaluate('document.documentElement.scrollWidth') <= w and not page.errors, page.errors)
        ctx.close()
    ctx, page = open_page(browser, url, 390, 720, touch=True)
    ctx.route('https://ezcky.dev/**', lambda route: route.fulfill(body='Ezcky'))
    with ctx.expect_page() as other:
        page.tap('#title a')
    check('the link opens ezcky.dev beside the page', other.value.url == 'https://ezcky.dev/' and page.url == url, (other.value.url, page.url))
    ctx.close()


if __name__ == '__main__':
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=DOCS))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f'http://127.0.0.1:{server.server_port}/index.html'
    with sync_playwright() as p:
        browser = p.chromium.launch(args=['--autoplay-policy=no-user-gesture-required'])
        only = sys.argv[1:]  # name parts to run just those
        for part in (by_mouse, by_finger, examples_and_exports, electronic, sounds, picture, midi_files, recordings, every_screen, long_tunes, selecting, playing_live, studio_view, play_bar, panel_and_tools, changes, guided_intro):
            if not only or part.__name__ in only:
                part(browser, url)
        browser.close()
    print(f'{len(failed)} failed' if failed else 'All passed')
    sys.exit(bool(failed))
