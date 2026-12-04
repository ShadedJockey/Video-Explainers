# Draft 8: plan and checklist

Draft 8 is a three-minute rebuild of draft 7 (about 6:35). Draft 7 is kept exactly as it was.

## The notes, and what draft 8 does about each

| # | Note | Draft 8 |
|---|---|---|
| 1 | The script shouldn't say most people don't meet goddesses; say briefly that the supernatural is in those stories, not ours. | “Campbell mapped the hero’s journey in seventeen stages, but his map was drawn from myth. Its goddesses and magic belong to those stories, not to ours.” On screen, the five supernatural stages turn crimson under the caption “goddesses and magic: in the myths, not in our lives”. Nothing is struck through. |
| 2 | Stop reusing Frodo, Aragorn, Link and so on; new hero pictures in the foreground. | 55 new pictures in `assets/v8` (`tools/harvest_v8.py`, credits in `draft8/collage_sources.md`). No still from drafts 1–7 appears in the foreground. Each new picture appears once on the stage. The face wall at the end gathers them all, with public-domain portraits from the background pool. |
| 3 | More epic heroes: new, old, real and fictional. | Old: Gilgamesh and Enkidu against Humbaba, Exekias's Achilles, Sigurd, Tomoe Gozen, Raikō, Cú Chulainn, Rostam, Hua Mulan, Momotarō, Theseus, Yoshitsune and Benkei, King Arthur three times. Real: Semmelweis, the Wright brothers, Nightingale, Harriet Tubman, Mary Seacole, Ada Lovelace, Tesla, Ramanujan, Matthew Henson, Katherine Johnson, Frederick Douglass, Buzz Aldrin, Shackleton's *Endurance*, Earhart. New: Samus Aran, Lara Croft, a Zelda cover for each era, Ashitaka and San, Pazu, Moana, Aang. |
| 4 | Permission to use any tools and environments. | Free sources only: Wikimedia (thumbnails), the Library of Congress, the Art Institute of Chicago, the Cleveland Museum of Art, Wellcome Collection and Studio Ghibli's free-use stills. Nothing paid. |
| 5 | Be more creative with how the centre pictures are shown. | Thirteen layouts in `tools/v8_layouts.py`, and no two hero beats in a row share one: spotlight, split, slats, timeline, pinboard, aperture, mappins, triptych, salon, redraw, lineup, reveal, fullbleed. See `DESIGN.md`. |
| 6 | About three minutes. | 32 sentences, about 430 words, four chapters (draft 7: 68 sentences, 915 words, seven chapters). Chapter changes are shorter (`cards:` in `config.yaml`). |
| 7 | Cut conceptual overlap and clunky language. | Jung is folded into Campbell. *Ocarina of Time* and the Zelda series are one line. The six attitudes are three. Writing and stories converging are one line. Real people, Popper and Deutsch are one chapter. The full list is in `narration.md`. |
| 8 | Redo the voice with slightly more lyrical prose; review before a full render. | Re-narrated in the cloned voice (Qwen3-TTS, four takes a line, checked by speech recognition), then a 540p preview. The 1080p final waits for approval. |

## Steps

1. Script: `narration.md`. ✓
2. Voice: `./render.sh v8-voice`, then `./render.sh v8-align` (word times for the scenes, captions). ✓
3. Pictures: `python3 tools/harvest_v8.py` (patient with Wikimedia's rate limits; skips what it already has). ✓
4. Layouts and scenes: `tools/v8_layouts.py`, `scenes.yaml`; test with `./render.sh v8-still s3.3@0.6`. ✓
5. Preview: `./render.sh v8-preview` (540×960), plus a contact sheet. ✓
6. Review with the author. **The 1080p final (`./render.sh v8-final`) waits for approval.**

## Checks before the preview

- [x] Every hero picture in the foreground is new and appears once (the face wall excepted).
- [x] Every person and work on screen has a label with context (who, what, when).
- [x] No religious or heavenly imagery; no firelight, ember, gold ring or cycle arrow.
- [x] No nudity: the Benouville *Achilles* and the Pompeii *Theseus* are cropped above the waist.
- [x] Text and faces inside x 60–940, y 220–1440 (`./render.sh v8-still --safe <ref>`).
- [x] Nothing from the Star Wars or *Blade Runner 2049* posters; no lines from *The Fellowship of the Ring* film.
- [x] The voice reference stays in `assets/private/` (git-ignored).
