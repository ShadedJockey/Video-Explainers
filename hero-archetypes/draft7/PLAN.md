# Draft 7 plan: *The Hero With Infinite Faces*

Draft 6 is the base (the author: "an improvement on v5 … make v7 better"). Draft 7 fixes the five problems the author noticed, plus what the investigation turned up behind them. The prompt that drives the rebuild is `draft7/PROMPT.md`; this file is the reasoning and the checklist behind it.

## The author's notes

1. Some quotation marks are missing.
2. Some of the writing is slightly stilted and cuts off too early.
3. Some capital letters are missing for the section titles.
4. The biological convergent evolution only needs one example.
5. Some transitions to a new section are too sudden.

## What the investigation found in draft 6

| # | Where in draft 6 | Cause |
|---|---|---|
| 1 | The quote card at 4:31 opens with “ but never closes. "By faces, he meant people" (0:39) uses a word as a word without quotation marks. Book titles in labels and attributions are plain text ("Méliès, A Trip to the Moon, 1902"; "…The Beginning of Infinity, ch. 9"). Straight ' and " are drawn everywhere instead of ’ “ ”. | `st_quote` draws only the opening mark; labels have no italic markup; no smart-quote pass. |
| 2a | The narration text cuts off: the column holds four rows and scrolls up as rows arrive, so a long sentence's opening leaves the screen while it is still being spoken (1:16 "journey of seventeen stages, from departure / to return. / But he was mapping myths, which are often"; 3:19 "problem that plagues their society, where / others have tried…"). | `build_text`: a scrolling column with `max_strips: 4`. |
| 2b | Rows appear by character count, not when their words are spoken. | Row times are proportional to characters, not taken from the word alignment. |
| 2c | Lines break greedily, leaving one-word last rows that read choppily: "years ago." (0:11), "reappearing." (0:31), "Time." (0:54), "failure." (2:09), "stopped." (2:21), "the challenge." (3:19). | Greedy `wrap()`. |
| 2d | A chapter's last sentence vanishes 0.75 s after its last word. | Text hidden when the chapter card is up. |
| 2e | Some sentences are long or stiff: 1.3 is 34 words; 1.12, 2.9, 3.7, 4.2 and 5.4 are 24–29; "which shows Campbell's idea in miniature", "That is the hero's reach, and why…". | Script. |
| 3 | Chapter cards are in sentence case ("What heroes share", "Convergent evolution", "Correcting errors", "Rediscovered and improved", "Infinite faces", "Heroes, then and now"), and the small header tags use other names ("Qualities", "Knowledge", "Improvement"). | Headings in `narration.md`; separate `[tag:]` names. |
| 4 | 2:46–3:01 gives two examples (wings in insects, birds and bats; camera eyes in octopuses and humans), with a three-branch diagram and two picture sets. | Script line 3.3 and its scenes. |
| 5 | The chapter card starts 0.25 s after the last word, reaches solid black in 0.5 s, holds about 1.3 s, fades in 0.5 s, and the next chapter starts 0.05 s after the card has gone (2.6 s gap in all). The background is hidden, and the score doesn't mark the change. There is no spoken bridge from Nausicaä (IV) to Deutsch (V). | `gap_between_sections: 2.6`; card timings in `render_v6.py`; score chords ignore chapters; script. |

Not a problem: the voice itself. The speech check heard every final word, and line endings fade naturally (median −54 dB in the last 20 ms), so "cuts off too early" is the on-screen text, not the audio.

## The plan

### 1. Script (`draft7/narration.md`)
- Keep every approved idea and the author's own phrasings ("Some problems spoil the wells we all drink from", "a moral value, or a place in the problem, that suits them to solve it", "in themselves, and better than the culture around them", "a revolutionary force at the level of culture", "Telling better stories about heroes is a form of error-correction too").
- One idea per sentence; most sentences 18 words or fewer, none over 24, so every sentence fits on screen in four rows or fewer.
- Spoken bridges at every chapter change: I → II opens with "So why do we keep telling these stories?"; III opens with "Biology offers a clue"; IV ends with Nausicaä's discovery as "a problem that could be understood", which V picks up ("David Deutsch turns this into a principle").
- One biological example: octopuses and humans last shared an ancestor more than half a billion years ago, yet both evolved camera-like eyes.
- Quotation marks where a word is used as a word (“faces”); typographic apostrophes; titles of works in italics.
- Chapter titles in Title Case: Heroes, Then and Now · What Heroes Share · Convergent Evolution · Correcting Errors · Reach · Rediscovered and Improved · Infinite Faces.
- Ocarina of Time first (1998, one of the highest-rated games ever), then Link as the Hero of Time, then the series and the new Link in each era.
- A calm closing line that lands the title: "The hero has infinite faces."

### 2. Voice
- Re-narrate in the author's cloned voice (Qwen3-TTS, same private reference), one line at a time, speech-checked, best of up to three takes.
- Every line gets a 40 ms fade-out and 150 ms of air after its last sound.
- Chapter gap 4.8 s (was 2.6 s) to make room for a soft chapter card; short extra pauses after the lines that carry a picture or diagram (the 17 stages, Popper's schema, "the wells", the final line).
- Word-level alignment of the new narration (`words.json`) drives the text, the pictures and the diagram steps.

### 3. On-screen narration text
- One sentence on screen at a time, as a block of paper strips at the top of the text band. Nothing of the current sentence is ever scrolled away.
- Balanced line breaks (minimum raggedness, no one-word last rows), up to five rows.
- The whole sentence appears when it starts; rows not yet spoken sit at 40% and brighten as the voice reaches them (word-timed).
- The finished sentence stays through the pause and hands over to the next with a short rise and fade. A chapter's last sentence stays until the chapter card covers it.

### 4. Titles and typography
- Chapter cards and header tags share the Title Case chapter title ("II · What Heroes Share").
- A smart-quote pass on every string drawn (strips, labels, chips, captions, cards): ’ “ ”.
- Labels and the quote attribution accept `*italic*` for titles of works.
- The quote card gets both marks: “Every evil comes from a lack of knowledge.”
- Other headings in Title Case ("Campbell's Monomyth: 17 Stages").

### 5. Chapter transitions (soft)
For a chapter that ends at E and a next chapter that starts at S = E + 4.8 s:
- E → E + 0.9: hold. The last sentence and picture stay; the score's swell begins.
- E + 0.9 → E + 1.9: the stage and text dissolve into a dimmed background (not black). The numeral fades in, the hairline draws, and the Title Case title rises in.
- E + 1.9 → S − 1.0: the card holds. Underneath, the background collage starts rebuilding for the new chapter (no reset to black, no zoom jump).
- S − 1.0 → S − 0.2: the card dissolves and the background brightens. The new chapter's first picture and header tag arrive at S − 0.3, and the voice at S.
- The Aurora Bloom blooms as the card reaches full. The score's chord cycle restarts on each card, so the music marks the chapter too.
- The background drift is continuous across the whole film (slow breathing zoom) and the tint shifts gradually under each card.

### 6. Biology, one example
A two-branch diagram ("a common ancestor, more than 500 million years ago, with simple eyespots" → octopus, human), then "camera eye" lands on both tips, then the octopus engraving and the 1875 eye section.

### 7. Scenes (`draft7/scenes.yaml`)
Draft 6 scenes re-timed to the new lines, keeping the pictures the author has seen and approved, plus:
- the stages panel reveals as soon as it appears;
- chapter IV's recap ("1 · stories converge"), then the real people ("2 · people converge");
- a chip for "a problem that could be understood" at the end of chapter IV;
- no empty stage inside a chapter (the draft 6 hold rule stays).

### 8. Sound (`tools/make_sound_v7.py`)
The draft 6 score (A minor pads, bass, shimmer, closing C major) with chord cycles snapped to the chapter cards, a gentle dip-and-swell under each card, and the Aurora Bloom on each card at full. Same loudness target: −15 LUFS, true peak −1.5 dBFS, 48 kHz.

### 9. Build, check, deliver
`v7-voice` → `v7-align` → `v7-preview` → contact sheets every 2.5 s and stills at every chapter change → fixes → `v7-final` (four parallel chunks, two-pass encode under 100 MB) → measure → docs → commit and push → send the film, contact sheet, plan and prompt.

## Acceptance checklist

- [x] No sentence on screen is ever cut off or scrolled away while spoken; at every 2.5 s sample, the text band shows one whole sentence. *Checked on the final at all 159 samples: each shows one whole sentence, or the instant of a handover.*
- [x] No one-word last rows in any sentence block. *All 68 sentences pass the break report.*
- [x] Every chapter card and header tag in Title Case, and the same title in both. *All seven checked in the chapter-change sheet.*
- [x] The quote card has opening and closing marks; “faces” is quoted; titles of works in labels are italic; no straight quotes or apostrophes on screen. *Every drawn string goes through the smart-quote step, and so do the captions.*
- [x] Exactly one biological example (octopus and human eyes).
- [x] Each chapter change follows the soft timeline (hold, dissolve, card, dissolve). No frame cuts to black, and no background jump or reset. *All six changes checked at seven points each. The black-frame scan of the final finds only the opening fade-in, the closing title plate and the last fade-out.*
- [x] No empty stage inside a chapter. *Every gap between scenes inside a chapter is bridged; the Deutsch scene now holds until the quote's words arrive.*
- [x] All draft 6 rules still hold: no religious or heavenly imagery, no fire light, gold ring or cycle arrow, no *Star Wars* or *Blade Runner 2049* posters, no lines from *The Fellowship of the Ring* film, every person and work labelled with context, TikTok-safe layout, nothing paid.
- [x] Final: 1080×1920, 30 fps, under 100 MB, about −15 LUFS, true peak below −1 dBFS, frame count = duration × 30. *88.5 MB; 11,864 frames for 395.4 s; −15.0 LUFS integrated, true peak −2.0 dBFS, loudness range 4.7 LU; AAC 48 kHz stereo.*
- [x] Drafts 1–6 untouched; the voice reference stays in `assets/private/` and is never committed. *No changes under `draft1`–`draft6` or to earlier finals; `assets/private/` is git-ignored.*

## Build notes

Where the build departed from the plan, and what the preview review added.

- **The quote card uses Deutsch's exact words**, not the paraphrase planned in §4: “All evils are caused by insufficient knowledge.” (*The Beginning of Infinity*, 2011, ch. 9, “Optimism”; sources in `sources.md`, H24). The narration keeps the spoken paraphrase (“every evil, in his view, comes from a lack of knowledge”).
- **Sentence handover is sequential.** The finished sentence fades out (0.16 s) before the next one rises in (0.24 s), so two blocks never overlap. The tightest gap between sentences (0.53 s) is exactly enough for this.
- **The Deutsch scene holds until the quote's words arrive**, so the stage is never empty before the quote card.
- **“Convergent evolution” is set as a term** at the top of the “In Biology” list, landing on the spoken word, so the chapter opens with its subject on screen.
- **Two-row diagram labels break for balance** (“a tentative / theory”, not “a / tentative theory”).
- **Background:** three pictures that the grade turns almost entirely black are left out of the collage (`exclude_ids`), and each piece tries a few crops and keeps one that is mostly picture. The face wall in chapter VII still uses two of those portraits, where they read as faces.
- **Mix:** the score ducks along a smooth curve instead of in steps. The voice gets a gentle compressor and a light lookahead limiter (at most about 3 dB off its loudest consonants). Loudness is set with one linear gain, so the score's dip and swell under each card survive.
- **Captions** (`hero_infinite_faces_v7.srt`) are timed from the word alignment, one sentence or clause per cue, with typographic quotes.
- **Voice:** line 4.9 keeps its take. The speech check hears “poison soil” in every take because the *d* of “poisoned” blends into “soil”, as in draft 6.
