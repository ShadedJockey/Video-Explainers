# Draft 9: plan and checklist

Draft 9 revises draft 8 after the author's notes on it. Draft 8 is kept exactly as it was.

## The notes, and what draft 9 does about each

| Note | Draft 9 |
|---|---|
| The script conflates Popper's and Deutsch's ideas about error-correction, creativity and knowledge creation with the hero. They wrote about problems and solving them, never about heroes; the link is the author's inference. | Each thinker gets his own sentence. Popper: “knowledge grows in steps: a problem, a tentative theory, the elimination of errors, and a new problem.” Deutsch: “problems are soluble: knowledge can be created, and every evil comes from a lack of it.” Before them: “Two thinkers wrote about that ability, though never about heroes; the connection is mine.” After them, the inference is marked as one: “their ideas *suggest* what a hero is.” On screen: “never about heroes” and “the link to heroes: an inference”. |
| The capacity to solve problems is heroic, but not everyone has it or is born with it. It is learned and created across cultures and times, neither guaranteed nor eternal, and must constantly be maintained and improved. | “No one is born with this ability; people learn and create it, across cultures and centuries. It is never guaranteed, never permanent, and must be constantly maintained and improved.” On screen, the gallery wall of real problem-solvers dims on “never guaranteed” and lights up again on “maintained and improved”. The close follows from it: “anyone who *learns* to correct their own errors”. |
| Campbell noticed an underlying pattern of the Hero recurring, not one hero returning in different lives. | “…the mythologist Joseph Campbell traced one pattern recurring beneath them all.” Caption: “one pattern, recurring beneath many heroes”. |
| In Zelda, a new Link is born in each game: a different person with the qualities of the Hero of Time. The specifics change; the values needed to solve his world's problems stay invariant. | “In *The Legend of Zelda*, a new Link is born in each age: a different person, with the qualities of the Hero of Time. The details change; the values needed to solve his world’s problems do not.” Caption: “the details change; the values do not”. |
| Convergent Evolution in capitals, and it should not sound like a question. | “Convergent Evolution” in capitals on screen and in the narration. The term is no longer the last word of its sentence: “Biology calls such echoes **Convergent Evolution**: the octopus and the human evolved camera-like eyes separately.” The voice check now measures the pitch of each line's last words and sets aside any take whose full stop rises. The draft 8 take of the old line rose 4.3 semitones; the limit is 2.5. |
| Each section should end and start smoothly. | Each chapter ends on a line the next one picks up. “…belong to those stories, not to ours” leads to “From those stories, we keep…”. “…what remains is the ability to solve problems” leads to “Two thinkers wrote about that ability…”. “That is the hero’s reach” leads to “Stories hand that reach on…”. The chapter cards hold and dissolve a little longer than in draft 8 (`cards:` in `config.yaml`). |
| About three minutes. | 32 sentences, about 475 words; the film runs 3:25. Eighteen lines keep their draft 8 wording and their draft 8 takes; the other fourteen are narrated afresh. |
| Keep the collage style. | Unchanged: draft 8's pictures and thirteen layouts. Two scenes are new: the two thinkers side by side (3.1), and Shackleton's *Endurance* in the ice, seen through a porthole, for “the ability to solve problems” (2.9). |

## Steps

1. Script: `narration.md`. ✓
2. Voice: `./render.sh v9-voice` (reuses unchanged draft 8 takes, checks endings), then `./render.sh v9-align`.
3. Scenes: `scenes.yaml`; check with `./render.sh v9-still --safe s3.7@0.98`.
4. Preview: `./render.sh v9-preview` (540×960), plus a contact sheet.
5. Review with the author; the 1080p final (`./render.sh v9-final`) waits for approval.
