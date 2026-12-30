# Design system

How the interface looks and why. The values live in one place, the top of [style.css](../skills/venture-trail/web/style.css). If this page and that file disagree, the file is right.

## Principles

1. **The next decision comes first.** A page has at most one filled button outside its forms and dialogs. On Today it belongs to the most urgent item.
2. **State is never colour alone.** Current is a filled circle, needs review a diamond, waiting an empty circle, and each has a word next to it.
3. **The map is the signature.** It appears on Today and at the first launch, and nowhere else. It shows real states, so it is information before it is decoration.
4. **Quiet structure.** One border colour, one shadow for things that float, no gradients except behind the title on the map.
5. **Plain words.** A button says what happens. An empty place says what belongs there, why, and how to begin.

## Tokens

| Group | Names | Use |
|---|---|---|
| Ground | `--bg`, `--bar`, `--surface`, `--raised`, `--hover` | Page, menu, cards, inset areas such as code, and what is under the pointer |
| Lines | `--line`, `--edge` | Borders between things, and borders of fields (3:1 against the ground) |
| Words | `--text`, `--soft`, `--faint` | Main text, explanations, labels |
| Action | `--accent`, `--accent-hover`, `--on-accent`, `--tint` | Main button, links, and the chosen item |
| State | `--good`, `--warn`, `--bad`, `--info`, with `-wash` and `-line` for warnings and errors | Only for state, never as decoration |
| Focus | `--focus` | A 2 px outline on everything that can be reached with the keyboard |
| Map | `--water`, `--low` to `--snow`, `--contour`, `--case`, `--ahead` | Terrain and route |
| Space | `--s1` to `--s12` | Steps of 4 px, from 4 to 48 |
| Corners | `--r1` 6, `--r2` 8, `--r3` 12, `--r4` 16 px | Small parts, controls, cards, map and dialogs |
| Time | `--fast` 140 ms, `--page` 200 ms, `--slow` 420 ms | Pointer, pages and dialogs, the map |

`tests/test_web.py` measures the contrast of every text and state colour on every ground, in both themes, and fails below 4.5:1 for text and 3:1 for lines.

## Type

The fonts of the system, so nothing is loaded. Page title 32 px, section 20, card 16 to 17, text 15, details 13 to 14, group labels in the menu 11. Numbers have equal width where they are compared.

## Pieces

| Piece | Made by | Rule |
|---|---|---|
| Page header | `head(title, lead, {crumbs, actions, meta})` | One title. The main action stands last |
| Section | `section(title, hint, ...)` | The hint is one sentence, or missing |
| Empty place or error | `blank(icon, title, text, ...buttons)` | "Nothing found" is not the same as "nothing yet" |
| State | `tag(word)` | Quiet when all is well, filled only when something needs a person |
| Choice in a row | `segments(label, options, chosen, pick)` | Filters and tabs. Uses `aria-pressed` |
| Rows | `ul.rows` | Lists that are read from top to bottom |
| Card | `.card` | Only for things that stand alone |
| Timeline | `ul.trail` | Things in the order of time or dependency |
| Both sides | `weigh(for, against)` | Always both, also when one is empty |
| Form | `dialog(title, body, action, run)` with `input(...)` | See below |

**Forms.** Optional fields say so, all others are needed. What is wrong is written under the field, and the first such field gets the focus. Typed text is not thrown away by one click: the second one says "Discard and close". A button that is working cannot be pressed twice.

**Changes.** Every correction shows its effect first: old and new values, what needs another look, and what stays. Withdraw and Stop are red.

## Movement

Everything that moves stands in one block of the style sheet that applies only when the system does not ask for less motion. Pages fade in, the marker in the menu slides, the map draws itself once, and steps that change state do so one after the other. Nothing moves while you read.

## Themes

Light, dark, or whatever the system uses. Both use the same rules and differ only in tokens. To change a colour, change the token in both blocks and run the tests.
