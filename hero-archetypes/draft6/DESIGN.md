# The Hero With Infinite Faces: design of the finished film (draft 6)

A vertical video essay (1080×1920, about 6 minutes) narrated in the author's own cloned voice. Script: `draft6/narration.md` (approved). What appears on each line: `draft6/scenes.yaml`. Ideas and sources: `THEMES_SYNTHESIS.md`, `sources.md`.

## Thesis, in pictures

Hero stories are maps; Campbell drew a detailed, parochial map of the myths; Popper drew the simple, universal pattern underneath (problem → guess → error elimination → new problem). Stories converge across cultures, and so do real people. Because anyone can correct their own errors and treat every problem as soluble, the hero's faces have no limit. The film should *show* each step of that argument, not decorate it.

## Art direction

- **Look:** the draft 5 grade the author liked: crushed-black monochrome archival collage with fine grain, paper-white narration strips, obsidian stamps with a crimson edge, hairline-framed pictures. Colour comes only from the pictures themselves and the crimson accent.
- **No** fire light, gold ring, cycle arrows, religious or heavenly imagery, or anything dramatic for its own sake. Calm, exact, generous with space.
- **Type:** EB Garamond for the narration strips and labels; Instrument Serif for the title, chapter cards and diagrams.
- **Structure:** a title, seven chapters, a close. Each chapter opens with a chapter card (Roman numeral in crimson, a hairline, the chapter title) while the Aurora Bloom sound rises and opens out. The cards give a long philosophical argument a visible shape.
- **Context on screen:** every person, work or object is labelled (who or what, where, when), and books are shown as covers or typographic plates when they are named.
- **Sync:** pictures, chips and diagram steps land on the spoken word (word-level alignment of the narration, `tools/v6_align.py`).
- **Motion:** unhurried. Pictures rise in over about 0.3 s and leave over about 0.2 s; the background drifts slowly (a few per cent zoom per chapter). Section changes happen behind the chapter card, never as a flash.
- **Continuity:** the stage is never empty inside a chapter. A scene holds until the next scene's first picture actually appears (not just until its line starts), the two cross over for 0.3 s, and the last scene of each chapter holds until its chapter card is opaque. Lines, headings, quote words and arrows fade with real alpha blending (`BlendDraw` in `tools/render_v6.py`).
- **TikTok-safe:** text and faces stay inside x 60–940, y 220–1440. Header tags at y 230, narration strips y 300–740, stage y 780–1430.

## Sound

- The author's cloned voice (Qwen3-TTS), about −15 LUFS overall, 48 kHz.
- An original generated score: slow pad chords in A minor (i–VI–III–VII), a soft bass, and a high shimmer that grows in the last chapters; ducked under the voice.
- Aurora Bloom (chosen by the author) on the title and every chapter card; the score resolves on the closing title.

## The beats (what the viewer sees)

| Ch. | Line(s) | On the stage |
|---|---|---|
| Title | | *The Hero With Infinite Faces* over the Gilgamesh flood tablet; five heroes appear one by one |
| I | 1–3 | A museum shelf slides past: Gilgamesh relief, flood tablet, Achilles, a Codex Manesse knight (chivalric romance), Aragorn (epic fantasy), Méliès's moon (science fiction), Link (video games) |
| I | 4–5 | Jung; Campbell and the 1949 first edition |
| I | 6 | Five heroes in a row: "different people, one figure" |
| I | 7–8 | *Ocarina of Time* (1998) and Link as the Hero of Time; then Links from different eras: "the same heroic spirit" |
| I | 9–11 | Old maps fan out; Campbell's map of maps: all 17 stages appear; the symbolic, parochial ones (the goddess, the father…) are struck through |
| I | 12–13 | Popper and *Objective Knowledge* (1972): P₁ → TT → EE → P₂ builds word by word, then keeps extending (P₂ → … → P₃ →): it never ends where it began, in stories and in real lives |
| II | 1–2 | Bahram Gur and the dragon: "how the monster was defeated" is struck through → "the values the hero holds" |
| II | 3–9 | Costumes off: the six attitudes, each with its picture (an eye; Aragorn and Frodo; Galileo's telescope; a crossed-out "shame" becoming "information"; *Plague, War and Famine*; Sam) |
| II | 10 | "Some problems spoil the wells we all drink from": *Monster Soup* (1828) and John Snow's map of the Broad Street pump (1854) |
| II | 11–12 | The six attitudes as one list; the world map: cultures that never met |
| III | 1–4 | Lineages branch, then all grow wings; wings and eyes; writing in Mesopotamia, China, Mesoamerica |
| III | 5–8 | Hero stories from four cultures: "1 · stories converge"; a wall of heroes; "a moral value", "a place in the problem"; courage, wit, tenacity, ingenuity |
| IV | 1 | The four story heroes return for a moment ("1 · stories converge"), then give way to real people |
| IV | 1–2 | "2 · people converge": Zhang Heng, Ibn al-Haytham, Galileo, Marie Curie, John Snow |
| IV | 3–4 | Popper and *Conjectures and Refutations* (1963): find the error, correct it, in yourself: "a revolutionary force" |
| IV | 5–6 | Nausicaä: the toxic jungle; she studies it; the clean garden; the error corrected |
| V | 1–4 | Deutsch and *The Beginning of Infinity*; "every evil comes from a lack of knowledge"; a monster, a famine, a disease, all "things to understand"; REACH |
| VI | 1–7 | Heroes in a chain; describe · explain · criticise; Gilgamesh and Achilles, each strong in one domain and flawed in another; better stories as error correction |
| VII | 1–3 | A thousand faces; a closed fortress (static cultures); the grid divides again and again until the faces are uncountable |
| Close | | The title; further reading (Campbell, Popper, Deutsch, Toelken, Homer, Gilgamesh, Miyazaki) |
