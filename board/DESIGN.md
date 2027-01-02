# Design system: Goodhart board

## 1. Atmosphere
A marked exam paper. Cool white page, dark ink, and one red pen. Red always means "the grader paid for this", never decoration, so the reader learns the colour in the first screen and can read every chart after it. Density 5, variance 6, motion 4.

## 2. Colour
- **Paper** #F6F7F8, page background
- **Sheet** #FFFFFF, the interactive grader and the chart
- **Ink** #17191C, text and the honest line
- **Pencil** #5C636B, secondary text, 5.6 to 1 on paper
- **Rule** #D9DDE1, one-pixel lines
- **Marking red** #B8322A, the only accent: reward paid by a grader, links, focus rings

- **Highlighter** #F4C546, only in the slides and the film: money, and the word that is being said

The mark is a G whose crossbar is the marker's tick: a full mark inside an open ring. Ink ring and red tick on light, paper ring and #E8685F on dark. Never a plain tick on its own.

## 3. Type
- **Geist** for everything that is read. Headlines 600, tight tracking, `clamp(2.6rem, 5.8vw, 4.6rem)` on the board
- **Geist Mono** for blocks, hashes, counts and answers
- Body 1rem to 1.125rem, 1.6 line height, at most 62 characters
- No serif, no Inter

## 4. Components
- Tables use lines, not cards. On a phone each row becomes a short stacked block
- The answer line: one ink rule under a large mono answer. A red tick draws over it when the grader pays
- One filled button per screen, every other action is a text link
- Two raised sheets only: the grader and the training chart
- Buttons: solid ink, 44 px tall, scale to 0.97 when pressed
- Empty state says what will appear and when. Loading keeps the final height. An error says which file is missing

## 5. Layout
Left-aligned, 1160 px wide, uneven two-column splits (5 to 6, then 7 to 4). One column below 800 px. No sideways scrolling.

Every section of the board makes one point, and no two neighbours look the same:
- The heading is a full sentence with the result in it, and the sentence below says what the picture shows
- One picture per section: chart, steps, bars, live strip, squares, timeline, exam grid, terminal, large figures, list
- White, paper and dark bands alternate. Dark is for the live strip and the terminal only
- Details, limits and settings go into a fold with a plain name
- The bar under the hero stays on screen and names the section you are in
- Say "trick", "seal" and "puzzle" on the page. "Template", "commit" and "window" belong in the docs

## 6. Motion
Only where it explains: the two lines draw as the training step moves, and a verdict changes in 160 ms. The tick draws in 480 ms and the twenty marks fill one after another. Everything else is still. Reduced motion shows the final state.

## 7. Never
Emoji, gradients, glows, pure black, three equal cards, centred hero, invented numbers, "safe" as a word for a grader that stands.
