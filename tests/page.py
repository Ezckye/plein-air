# Copyright (C) 2026 Ezcky
# SPDX-License-Identifier: GPL-3.0-only
"""Opens the page in a real browser and uses it: painting by mouse, finger and keyboard, chords, sketching, saving and exporting.

    pip install playwright && playwright install chromium
    python tests/page.py
"""
import functools, http.server, io, os, sys, tempfile, threading, zipfile
from playwright.sync_api import sync_playwright

DOCS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs')
# The page keeps everything to itself, so the test adds one line to the copy it opens.
HOOK = '''window.T = { get S() { return S; }, get L() { return L; }, get panel() { return panel; }, P, TUNES, make, whole, view, snap, total, rowsOf, rowY,
  events, bounce, toCode, fromCode, setScale, setBars, setBeats, double, clean, midi, ready, PARTS };\n'''
failed = []


def check(name, ok, seen=''):
    print('ok  ' if ok else 'FAIL', name, '' if ok else seen)
    if not ok:
        failed.append(name)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def open_page(browser, url, width, height, touch=False):
    ctx = browser.new_context(viewport={'width': width, 'height': height}, has_touch=touch, is_mobile=touch, accept_downloads=True)
    page = ctx.new_page()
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
    check('music software gets electronic instruments', programs == {'Electric piano': 4, 'Synth strings': 50, 'Synth lead': 80, 'Glass bells': 98, 'Synth bass': 38,
                                                                     'Chords': 27, 'Drums': 0}, programs)
    page.click('#sheet .seg button:has-text("Acoustic")')
    check('and back, to the drum kit that was there', page.evaluate("T.S.kit === 'hand' && Object.values(T.S.mix).every(m => !m.e)"), page.evaluate('T.S.kit'))
    page.click('#play')
    for i in range(7):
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
        for part in (by_mouse, by_finger, examples_and_exports, electronic, picture, every_screen):
            if not only or part.__name__ in only:
                part(browser, url)
        browser.close()
    print(f'{len(failed)} failed' if failed else 'All passed')
    sys.exit(bool(failed))
