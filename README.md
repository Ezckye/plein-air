<picture><source media="(prefers-color-scheme: dark)" srcset=".github/dusk.jpg"><img src=".github/day.jpg" alt="The canvas: strokes of paint across a sky, chords along the horizon, and drums in the field below"></picture>

# Plein Air

A music composer you play by painting. Drag a brush across the sky, and recorded instruments play the notes. By day it is a field, by dusk a skyline.

**[Play it](https://pleinair.ezcky.dev/)**

- Twenty instruments share one canvas: piano, harpsichord, organ, guitar, plucked strings, harp, bass, violin, strings, flute, clarinet, oboe, sax, harmonica, trumpet, horn, marimba, vibes, chimes and kalimba. Each has its own colour.
- Each also has an electronic version, from electric piano to synth brass. Tap the bolt beside it in **Mix**, or switch all of them at once. Electronic notes are painted in light.
- Drag along a row to hold a note, or across rows for a run. A bigger brush plays louder.
- Give each bar a chord, or two. The rows that belong to it light up, so you can see which notes will fit.
- Six drum kits are painted into the field: jazz, by hand, electronic, Latin, orchestra and lo-fi. **Beats** fills the bars on screen with a pattern.
- Any key, ten scales, swing, up to 256 bars, and **Sketch**, which improvises over your chords.
- Press **Select** to drag a box around notes, then move, repeat, copy, or delete them together. **Change** harmonises, arpeggiates, strums, chops, reverses, stretches or tidies them.
- Press **Keys** to play from your computer's keyboard or a MIDI keyboard, and record it onto the canvas over a click.
- Drag the marker above the canvas, or drag along the overview, to play from any point.
- Press a bar in the overview for its menu, where one bar or several can be looped, named as a part, copied, cleared or removed.
- The brush paints single notes, octaves or whole chords, and the canvas zooms from one bar to thirty-two.
- The mixer sets volume, echo, tone, drive, chorus and place from left to right for every instrument.
- The **studio view**, a button in the header, takes the paint off: the same tune and tools as a plain, dark piano roll, where a louder note is a thicker block, with a control panel of every channel beside it.
- A **guided intro** is offered on a first visit, and stays under Help with the shortcuts.
- Open a MIDI file or a recording (WAV, MP3 and whatever else the browser plays), and it becomes a tune to edit. Choose which instrument takes each part, or leave parts out.
- Give it a picture, and it writes a tune from it: the outline becomes the melody, the colours pick the instruments, and light, warmth and detail set the scale, chords and speed. Use **Open a picture or song**, or drop or paste a file anywhere. Files never leave your device.
- Save an MP3, a picture of the painting, or MIDI and WAV for music software. **Copy as a code** turns a tune into text that opens on another device.

## Run it

The site is the `docs` folder, with no build step. It fetches its sounds, so it needs a web server rather than a double-click:

```sh
python3 -m http.server --directory docs
```

Then open http://localhost:8000.

## How it works

Everything is in `docs/index.html`, in this order: the page and its styles, scales and chords, the example tunes, the sound engine, the paint, the canvas and its gestures, then the panels, exports and saving.

- **Sound.** Each instrument is one MP3 holding 10 to 16 recorded notes. The nearest one is retuned to the note you painted. Every file starts with a click, which the page finds again after decoding to cancel the delay that MP3 adds. Exports go through the same engine as playback. The electronic versions are files of the same kind, fetched when you first switch one on; until it arrives, the acoustic one keeps playing.
- **Paint.** Strokes are worked out pixel by pixel, with bristle grooves, a thicker rim and light from the upper left, to match the paintings behind them.
- **Pictures.** The page shrinks a picture to 160 pixels across and reads it from left to right. The melody follows the strongest continuous outline, chords follow the light in each bar, bright points become chimes, and busy pictures get drums. The first take is always the same for the same picture.
- **MIDI files.** Notes snap to the coarsest grid that fits, the key is worked out from the notes, and anything outside an instrument's two octaves moves by octaves. The panel says what was changed.
- **Recordings.** `docs/listen/listen.js` runs beside the page in a few workers. It finds the beat, then the notes with [basic-pitch](https://github.com/spotify/basic-pitch-ts), a small neural network by Spotify whose arithmetic is written out there with no library, and then drops the echoes and overtones that nobody played. Drums are told apart by how sudden and noisy they are. The notes are split into a top line, a bass and what lies between.
- **Paintings.** Sky, treeline and field are separate layers, so the horizon can sit wherever the drums begin.
- **Saving.** Tunes stay in the browser that made them. The parts that mention `window.claude` run only when the page is opened as a Claude artifact, where tunes also follow the account.

Known limits:

- A tune is at most 256 bars. A longer file can start at any bar.
- A recording comes back as a sketch, not a score. In tests on tunes with known notes, a piano piece kept nearly all of its notes, while a full band with drums kept about six in ten. Voices and dense mixes do worse. Only the first ten minutes are heard.
- A tune keeps one speed and one time signature.
- MIDI keyboards work only where the browser supports them, which leaves out Safari. There is no microphone input.

## Test

```sh
pip install playwright && playwright install chromium
python tests/page.py
```

Add the name of a part, such as `picture` or `recordings`, to run only those.

## Remake the sounds and paintings

`tools/sounds.py` builds the recorded instruments in `docs/sounds` from the libraries below, `tools/synths.py` builds the electronic ones from arithmetic alone, `tools/listen.py` takes the numbers out of the basic-pitch model, `tools/art.py` builds `docs/art` from two finished paintings, and `tools/lettering.py` prints the outlines of the logo. Each explains itself at the top. Install `tools/requirements.txt` first.

## Thanks

The instruments are recordings that their makers placed in the public domain: [VCSL](https://github.com/sgossner/VCSL) and [VSCO 2](https://github.com/sgossner/VSCO-2-CE) by Versilian Studios, the [Spanish classical guitar](https://github.com/freepats/spanish-classical-guitar) by FreePats, [Meatbass](https://github.com/sfzinstruments/karoryfer.meatbass) by Karoryfer Samples, and [Virtuosity Drums](https://github.com/sfzinstruments/virtuosity_drums).

Recordings are turned into notes with [basic-pitch](https://github.com/spotify/basic-pitch-ts) by Spotify. MP3 files are made with [LAME](https://lame.sourceforge.net) through [lamejs](https://github.com/zhuker/lamejs). The lettering is [Cormorant](https://github.com/CatharsisFonts/Cormorant). Their notices are in [docs/licenses.txt](docs/licenses.txt).

Of the sixteen example tunes, five were written for this page. The rest arrange music in the public domain: Bach, Beethoven, Grieg, Leontovych, Pachelbel, Satie, Tchaikovsky, *Greensleeves* and *When the Saints Go Marching In*.

## License

Copyright (C) 2026 Ezcky

Plein Air is free software: you can redistribute it and modify it under the terms of the [GNU General Public License, version 3](LICENSE). It comes with no warranty.

The license covers the code. The Plein Air name, its lettering and the paintings, made from Ezcky's own photographs, are not included. All rights to them are reserved. If you distribute a modified version, please give it its own name and artwork.

The sounds are under [CC0](https://creativecommons.org/publicdomain/zero/1.0/), like the recordings they were made from. The MP3 encoder, the note model and the typeface have [licenses of their own](docs/licenses.txt).

The sound, pictures and files that you save from Plein Air are yours to use and share.
