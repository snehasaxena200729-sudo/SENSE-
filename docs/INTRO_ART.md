# Story intro: paintings

The intro (`portal/static/js/intro/`) draws rough placeholder art in code. To use a real painting, put the
file in `portal/static/intro/art/` and name it in `manifest.json` in the same folder:

```json
{ "dog_sit": "dog_sit.png", "tree": "tree.png" }
```

Anything not listed keeps its placeholder, so paintings can be added one at a time.
Files are PNG or WebP with a transparent background. If your image tool cannot make one, ask for a plain
pure-white background and cut it out afterwards.

## Style line

Start every prompt with this, so the paintings match:

```
Loose wet-on-wet watercolor, almost monochrome in ivory, cream, warm taupe and pale beige, soft hazy edges
that dissolve into plain off-white paper, visible washes and paper grain, very little detail, sparse
antique-gold leaf strokes, airy luxury holiday illustration, no dark outlines, no bright colors, no shadow.
```

The guide dog (`dog_sit`) and the two walking together (`walking`, chapter two) are done. Attach that picture as a style reference for every other prompt.

## Prompts

| Name | Shape | Prompt (after the style line) |
| --- | --- | --- |
| `dog_sit` | square | A golden retriever guide dog sitting, side view facing right, wearing a soft scarf and a guide harness with a rigid gold handle, gentle expression, whole body visible, paws near the bottom edge. |
| `grandma` | 3:4 tall | A kind elderly blind woman relaxed in a wooden rocking chair, side view facing right, a soft shawl, a white cane against the chair. |
| `dog_rest` | 4:3 | The same dog lying down, side view facing left, head up. |
| `dog_walk` | 8:1 wide strip | Sprite sheet of the same golden retriever guide dog walking, side view facing right: 8 equally sized square frames in one row showing one full walk cycle, identical size and position in every frame. |
| `hills` | 16:5 wide | A long range of distant snowy hills with a few gold ridge lines, fading to nothing at the bottom, left and right edges at the same height. |
| `ground` | 4:1 wide | A band of snowy ground with a faint winding gold path, soft uneven top edge, left and right edges matching. |
| `cloud` | 8:3 wide | One soft, wispy beige cloud. |
| `moon` | square | A large pale apricot moon with a partial gold rim and a soft glow. |
| `tree` | 3:5 tall | One tall fir tree with gold-traced branches and tiny warm lights, whole tree visible. |
| `village` | 3:2 | A small hillside village with a bell tower, cypress trees, warm lit windows and gold roof lines. |
| `keys` | 5:4 | A small wooden side table with an old brass key on top, a warm glow around the key. |
| `chair` | square | A wooden chair, with a very faint copy of the same chair a little to its left to show it has moved, short gold dashes on the floor between them. |
| `doorway` | square | A warm kitchen seen through a wide arched doorway: a window, a shelf of jars, hanging copper pans, a pendant lamp, a counter with a steaming kettle and a bowl of fruit, gold linework. |
| `person` | 5:6 tall | A smiling woman waving hello, head to knees, soft simple features, four small gold corner marks around her face as if being recognised. |
| `phone` | square | A phone showing a simple rose-colored heart, with curved gold signal lines on both sides. |
| `home` | 6:5 | A cozy house at evening with two lit windows, an open door and one gold star above the roof. |
| `tag` | 2:3 tall | A cream ticket-shaped card with a gold border and a paw print in the middle. |

## The walk strip

With a painted `dog_sit` and no `dog_walk`, the dog fades from one stop to the next instead of walking.

Image tools often change the dog from frame to frame. If the strip flickers, send the sitting dog and one
standing side view; the walk can then be animated by moving cut-out legs instead.

## Movement

Small movements live in `portal/static/js/intro/motion.js`. The rocking, tail wag, breathing and blinking are traced for the
current `grandma`, `dog_rest`, `dog_sit` and `walking` pictures, so a new picture in another pose needs its bend and eye position traced
again. The placeholder props (person, keys, chair, kitchen, phone, house) have their own movements, which switch off when a
painting replaces them.

## Walking through the story

The button, scrolling, swiping up or down, and the arrow keys all move one chapter. Paw-print papers sweep over the picture
before each move. Each chapter's `tint` in `story.js` gently colours the walls and floor, and the small figure on the wallpaper
changes along the way.
