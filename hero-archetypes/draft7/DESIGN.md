# The Hero With Infinite Faces: design of the finished film (draft 7)

A vertical video essay (1080×1920, about 6 minutes) narrated in the author's own cloned voice. Script: `draft7/narration.md`. What appears on each line: `draft7/scenes.yaml`. Settings: `draft7/config.yaml`. Why draft 7 differs from draft 6: `draft7/PLAN.md` (findings, plan, acceptance checklist); the prompt that drove the rebuild: `draft7/PROMPT.md`. Ideas and sources: `THEMES_SYNTHESIS.md`, `sources.md`.

## Thesis, in pictures

Hero stories are maps for facing new problems. Campbell drew a detailed but parochial map of the myths; Popper drew the simple, universal pattern underneath (problem → tentative theory → error elimination → new problem). Stories converge across cultures, and so do real people. Because anyone can correct their own errors and treat every problem as soluble, the hero's faces have no limit. The film should *show* each step of that argument, not decorate it.

## What draft 7 changes (from the author's notes on draft 6)

| Note | Draft 7 |
|---|---|
| Some quotation marks are missing | Every string drawn passes through a smart-quote step (’ ‘ “ ”). Words used as words are quoted (By “faces”, he meant people). The quote card draws both marks around Deutsch's words. Titles of works are italic in labels, chips and the attribution (`*italic*` markup in `scenes.yaml`). |
| The writing is slightly stilted and cuts off too early | The script was rewritten for spoken rhythm: one idea per sentence, most under 18 words, none over 24. On screen, one whole sentence is shown at a time as a block of paper strips, with lines broken for balance (no one-word last rows), and nothing of the current sentence is ever scrolled away. Rows not yet spoken wait at 40% and brighten as the voice reaches them. A chapter's last sentence stays until the chapter card covers it. |
| Capital letters missing in section titles | Chapter titles in Title Case, identical on the chapter card and the header tag: Heroes, Then and Now · What Heroes Share · Convergent Evolution · Correcting Errors · Reach · Rediscovered and Improved · Infinite Faces. Other headings follow (“Campbell’s Monomyth: 17 Stages”, “The Attitudes”, “In Biology”). |
| Biological convergence needs one example | Only the camera eye: octopuses and humans, whose last common ancestor (over 500 million years ago) had simple eyespots, both evolved camera-like eyes. A two-branch diagram, then the octopus engraving and an 1875 section of the human eye. The wings example and its pictures are gone. |
| Some transitions are too sudden | A 4.8 s gap between chapters with a soft card (below), spoken bridges at each chapter change, a continuous background, and a score that marks each chapter. |

## Art direction

- **Look:** crushed-black monochrome archival collage with fine grain, paper-white narration strips, obsidian labels with a crimson edge, hairline-framed pictures. Colour comes only from the pictures and the crimson accent.
- **No** fire light, embers, gold ring, cycle arrows, religious or heavenly imagery, or anything dramatic for its own sake. Calm, exact, generous with space.
- **Type:** EB Garamond for the narration strips and labels (italic for titles of works); Instrument Serif for the title, chapter cards and diagrams.
- **Structure:** a title, seven chapters, a close. Each chapter opens with a soft chapter card (Roman numeral in crimson, a hairline, the Title Case chapter title) while the Aurora Bloom rises and opens out.
- **Context on screen:** every person, work or object is labelled (who or what, where, when); books are shown as covers or typographic plates when they are named.
- **Sync:** pictures, chips, diagram steps and the brightening of each text row land on the spoken word (word-level alignment of the narration, `tools/v7_align.py`).
- **Continuity:** the stage is never empty inside a chapter. A scene holds until the next scene's first picture appears (for the quote card, its words), the two cross over for 0.3 s, and the last scene of each chapter holds until its card covers it.
- **TikTok-safe:** text and faces stay inside x 60–940, y 220–1440. Header tags at y 230, narration strips y 300–740, stage y 780–1430.

## The narration text

- One sentence at a time, at the top of the text band, as a block of up to five paper strips.
- Line breaks are chosen for balance, like good subtitles: rows of similar width, breaks after punctuation or before a new clause, never inside a name or a title of a work, never after a word that leans on the next ("the", "of", "a lot of"…), and no one-word last row (`wrap_balanced` in `tools/render_v7.py`).
- When a sentence starts, the whole block appears; rows not yet spoken sit at 40% and brighten as the voice reaches their first word.
- The finished sentence holds through the pause, then fades out (0.16 s) just before the next one rises in (0.24 s, starting 0.32 s before its first word), so two sentences never overlap.

## Chapter changes (soft)

For a chapter whose last word ends at E, with the next chapter's first word at S (S − E ≈ 4.95 s):

| Time | What happens |
|---|---|
| E → E + 0.9 | Hold: the last sentence and picture stay; the score dips gently. |
| E + 0.9 → E + 1.9 | The stage and the sentence dissolve into the dimmed background (50%, never black). The numeral fades in at E + 1.35, the hairline draws from E + 1.5, the title rises in from E + 1.65. |
| E + 1.9 | The card is full; the Aurora Bloom blooms; the score's chord cycle restarts and swells back. |
| E + 1.9 → S − 1.0 | The card holds. Underneath, new pieces slide into the background collage; it never resets or jumps, and its tint glides toward the next chapter's. |
| S − 1.0 → S − 0.3 | The card dissolves and the background brightens. |
| S − 0.3 | The new chapter's first picture and header tag arrive; the voice starts at S. |

The background breathes slowly (a gentle zoom and drift) across the whole film, so there is no zoom jump at any chapter change.

## Sound

- The author's cloned voice (Qwen3-TTS Base, voice cloning from a private reference), each line speech-checked (faster-whisper, best of up to three takes), with a 40 ms fade and 150 ms of air after each line. Lines unchanged from draft 6 reuse the draft 6 takes.
- An original generated score (`tools/make_sound_v7.py`): slow pad chords in A minor (Am9 – Fmaj7 – Cadd9 – G6), a soft bass, a high shimmer that grows in the last chapters, a bell motif on the title and the close, and a resolution to C major on the closing title. Each chapter holds a whole number of chords, restarting on every card; the score dips as a chapter ends and swells as the card comes up.
- The Aurora Bloom (chosen by the author) on the title, every chapter card at full and the closing title.
- Mix (`mix_audio` in `tools/render_v7.py`):
  - The score is ducked 6 dB under the voice along a smooth curve, so there are no level steps at line edges. It starts to dip 0.3 s before a line, stays down through short gaps, and rises over about half a second when a pause opens.
  - The voice gets a gentle compressor (2:1 above −22 dB), then a lookahead limiter that takes at most about 3 dB off its loudest consonants, then make-up gain back to its original loudness. The balance between voice and score is unchanged; only the peaks are tamed.
  - Loudness is set in two passes: measure, then one linear gain to −15 LUFS (true peak about −2 dBFS, 48 kHz). The level is never ridden, so the score's dip and swell at each chapter card survive.

## Background

The collage is built once and only ever added to, so it never resets. Three pictures that the grade turns almost entirely black are left out of it (`exclude_ids` in `config.yaml`), because they read as holes in the wall. Each piece also tries a few crops and keeps the first that is mostly picture; bright pictures keep the crop earlier drafts used.

## The beats (what the viewer sees)

| Ch. | Line(s) | On the stage |
|---|---|---|
| Title | | *The Hero With Infinite Faces* over the Gilgamesh flood tablet; five heroes appear one by one |
| I | 1–4 | A museum shelf slides past: Gilgamesh relief, flood tablet, Achilles, a Codex Manesse knight (chivalric romance), Aragorn (epic fantasy), Méliès's moon (science fiction), Link (video games) |
| I | 5–7 | Jung; Campbell and the 1949 first edition; five heroes in a row: “faces”: different people, one figure |
| I | 8–11 | *Ocarina of Time* (1998); Link, the Hero of Time; Links from different eras: the same heroic spirit |
| I | 12–15 | Old maps; Campbell's map of maps: all 17 stages appear; the symbolic ones dim, and the goddess and the father are struck through |
| I | 16–18 | Popper and *Objective Knowledge* (1972): P₁ → TT → EE → P₂ builds word by word, then keeps extending: in stories, in real lives |
| II | 1–3 | Bahram Gur and the dragon: “how the monster was defeated” is struck through → “the values the hero holds” |
| II | 4–11 | The attitudes, each with its picture (an engraving of the senses; Aragorn and Frodo; Galileo's telescope; “shame to hide” becoming “information to correct”; Sam and Frodo) |
| II | 12–14 | *Monster Soup* (1828) and John Snow's Broad Street map (1854); the attitudes as one list; the world map: cultures that never met |
| III | 1–3 | “In Biology”, under the term “convergent evolution”: distantly related species, the same problem, similar solutions; the two-branch tree: a common ancestor with simple eyespots → octopus, human; “camera eye” lands on both; the octopus engraving and the 1875 eye section |
| III | 4–9 | Writing in Mesopotamia, China, Mesoamerica; hero stories from four cultures (“1 · stories converge”); a problem that plagues society; a moral value, a place in the problem; courage, wit, tenacity, ingenuity |
| IV | 1–4 | The story heroes return for a moment (“1 · stories converge”), then real people: “2 · people converge”, Zhang Heng, Ibn al-Haytham, Galileo, Marie Curie, John Snow; held back by most societies |
| IV | 5–7 | *Conjectures and Refutations* (1963): find the error, correct it, in yourself, better than your culture: a revolutionary force |
| IV | 8–10 | Nausicaä (Hayao Miyazaki, 1984): the toxic jungle; she studies it; the clean garden; “feared” → “a problem that could be understood” |
| V | 1–6 | Deutsch and *The Beginning of Infinity*; the quote card: “All evils are caused by insufficient knowledge.”; a monster, a famine, a disease: all things to understand; REACH |
| VI | 1–7 | Heroes in a chain; describe · explain · criticise; Gilgamesh and Achilles, each strong in one domain and bound in others; better stories: error-correction |
| VII | 1–4 | A thousand faces; a fortress (static cultures); the grid divides again and again until the faces are uncountable |
| Close | | The title; further reading (Campbell, Popper, Deutsch, Toelken, Homer, Gilgamesh, Miyazaki) |
