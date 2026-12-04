# Prompt: build draft 7 of *The Hero With Infinite Faces*

You are finishing a vertical (1080×1920) philosophical video essay in the repository folder `hero-archetypes/`. Draft 6 is the base: `draft6/` (script, scenes, config), `tools/render_v6.py`, `tools/make_sound_v6.py`, `tools/v6_voice.py`, `tools/v6_align.py`, `final/hero_infinite_faces_v6_vertical.mp4`. The author called draft 6 an improvement and asked for a better draft 7. Build it as new files (`draft7/`, `tools/*_v7.py`, `final/hero_infinite_faces_v7_vertical.mp4`) and leave every earlier draft untouched. The reasoning and evidence behind this prompt are in `draft7/PLAN.md`.

## The film
A calm, exact video essay. Hero stories are maps for facing new problems. Campbell drew a detailed but parochial map of myths (17 stages, several symbolic). Popper drew the simple, universal pattern underneath (problem → tentative theory → error elimination → new problem), which fits heroes in stories and real people. Hero stories converge across cultures, and so do real people who correct errors. Because anyone can correct their own errors and treat every problem as soluble, the hero's faces have no limit. It is narrated in the author's cloned voice over an archival, crushed-black monochrome collage, with paper-white narration strips, labelled pictures, chapter cards and an original score.

## Rules that never change
- Calm, explanatory writing; nothing dramatic or blunt.
- Introduce every person, work and object with context (who or what, where, when), on screen and, where it matters, in the narration.
- No religious or heavenly imagery; no fire light, embers, gold ring or cycle arrow; no *Star Wars* or *Blade Runner 2049* posters; never quote or echo lines from *The Fellowship of the Ring* film.
- TikTok-safe: text and faces inside x 60–940 and y 220–1440 (header y 230, narration strips y 300–740, stage y 780–1430).
- Nothing paid. Local models and public-domain or properly credited images only.
- The author's voice reference stays in `assets/private/` (git-ignored). Never commit it, and never put the author's name or contact details in any file.
- Commit only to the working branch; no pull request unless asked.

## Fix these five problems

### 1. Quotation marks
- Run a smart-quote pass on every string you draw (strips, labels, chips, captions, cards, end slates): ’ for apostrophes, “ ” for quotes.
- Put quotation marks around words used as words (By “faces”, he meant people).
- Draw both marks on the quote card: “Every evil comes from a lack of knowledge.”
- Support `*italic*` in label sub-lines and in the quote attribution, and use it for titles of works.

### 2. Writing that is stilted and cuts off too early
- Script: one idea per sentence; most sentences 18 words or fewer, none over 24; natural spoken rhythm; spoken bridges at chapter changes. Keep every approved idea and the author's own phrasings (listed in `draft7/PLAN.md`, §1).
- On screen: show one whole sentence at a time as a block of strips at the top of the text band. Never scroll part of the current sentence away. Break lines for balance (minimum raggedness, no one-word last row, at most five rows). Show the whole sentence when it starts, with rows not yet spoken at 40% opacity that brighten when the voice reaches their first word (from the word alignment). Hold the finished sentence through the pause, then hand over to the next with a short rise and fade. Hold a chapter's last sentence until the chapter card covers it.

### 3. Capital letters in section titles
Chapter titles in Title Case, identical on the chapter card and in the header tag: I · Heroes, Then and Now; II · What Heroes Share; III · Convergent Evolution; IV · Correcting Errors; V · Reach; VI · Rediscovered and Improved; VII · Infinite Faces. Other headings in Title Case too ("Campbell's Monomyth: 17 Stages").

### 4. One example of biological convergence
Keep only the camera eye: octopuses and humans last shared an ancestor more than half a billion years ago, yet both evolved camera-like eyes. Show a two-branch diagram (common ancestor with simple eyespots → octopus, human) with "camera eye" landing on both tips, then the octopus engraving and the 1875 eye section. Remove the wings example and its pictures.

### 5. Soft transitions between sections
Use a 4.8 s gap between chapters. For a chapter ending at E (last word) with the next starting at S:
- hold E → E+0.9 (last sentence and picture stay);
- dissolve E+0.9 → E+1.9 into a dimmed background, never solid black, as the numeral, hairline and title fade in;
- card holds until S−1.0, while the background collage rebuilds underneath without a reset or zoom jump;
- dissolve S−1.0 → S−0.2;
- the new chapter's first picture and header tag arrive at S−0.3, and the voice at S.
Make the background drift continuous across the film and shift its tint gradually under the card. The Aurora Bloom blooms as the card reaches full, and the score's chord cycle restarts at each card.

## Keep from draft 6
The look (grade, grain, strips, obsidian labels with a crimson edge, Instrument Serif and EB Garamond), the chapter structure, the title and closing title, the further-reading slate, the approved pictures and scene ideas, word-synced pictures, chips and diagram steps, the no-empty-stage hold rule, real alpha blending for drawn lines and text, and parallel chunked rendering.

## Steps
1. Write `draft7/narration.md` to the rules above, with notes and a references table.
2. `tools/v7_voice.py`: narrate in the cloned voice (Qwen3-TTS Base, `create_voice_clone_prompt` from the private reference). Generate one line at a time, speech-check each with faster-whisper, keep the best of three takes, and add a 40 ms fade and 150 ms of air to each line. Writes `vo.wav`, `timing.json`, `voice_report.md` and captions.
3. `tools/v7_align.py`: word timings → `draft7/build/words.json`.
4. `draft7/scenes.yaml`: draft 6 scenes re-timed to the new lines (refs like `s4.9~studies`), with the biology change and the chapter IV recap.
5. `tools/render_v7.py`: draft 6 renderer plus the sentence-block text, smart quotes, italics in labels, both quote marks, Title Case titles and tags, soft transitions, continuous background, and an N-branch diagram.
6. `tools/make_sound_v7.py`: score snapped to the chapter cards, the Aurora Bloom at each card, ducking, loudness −15 LUFS / true peak −1.5 dBFS / 48 kHz.
7. Preview, contact sheets every 2.5 s, stills at every chapter change and on the safe-zone overlay. Fix everything the checklist flags, then render the final.
8. Docs: README and `render.sh` v7 targets, `draft7/DESIGN.md`, `draft7/collage_sources.md`, `sources.md` rows for new claims. Commit, push, deliver.

## Done means
Every box in the acceptance checklist in `draft7/PLAN.md` is ticked and verified on the rendered file: whole sentences only, no orphan words, Title Case titles, correct quotation marks and italics, one biology example, soft chapter changes with no cut to black, no empty stage, all fixed rules respected, and the final at 1080×1920 / 30 fps / under 100 MB / about −15 LUFS / true peak below −1 dBFS.
