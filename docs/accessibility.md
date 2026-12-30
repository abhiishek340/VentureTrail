# Accessibility

The aim is WCAG 2.2, level AA. This is a statement of what was built and checked, not a certificate. **No person who uses a screen reader has tested it.**

## What was checked

`node tools/browser_check.js access` runs axe-core 4 with the rules for WCAG 2.0, 2.1 and 2.2 A and AA and its good practices, on 18 pages, a form with a mistake, the search, the preview of a change and the open menu, in light and dark, at 1440 and 390 pixels. On 30 December 2026 it found nothing in Chromium. Automatic checks find only part of all problems.

The same command uses the keyboard: the first stop skips to the content, 45 stops in a row have a visible focus, a form takes the focus, keeps it and gives it back, and the menu on narrow screens opens, closes with Escape and cannot be reached while closed.

`layout` measures 23 window sizes, among them 320 pixels (1280 at 400% zoom) and those that match 125, 150 and 200% zoom, for sideways scrolling, cut-off buttons and targets smaller than 24 pixels.

## How it is built

- **Landmarks and headings.** One `h1` for each page, sections below it, named regions.
- **Keyboard.** Everything works without a pointer. ⌘K or Ctrl K opens the search, which has arrow keys, Enter and Escape. After a change of page the focus moves to the page.
- **Colour.** Text has at least 4.5:1 and borders of fields 3:1 in both themes, measured by a unit test. State has a shape and a word as well.
- **Map.** The picture is hidden from screen readers. The steps are an ordered list with their state, and the full list follows on the page.
- **Forms.** Every field has a label, and hints and mistakes are connected to it.
- **Movement.** None when the system asks for less.
- **Touch.** Buttons and fields are 44 pixels high on phones.
- **Tables.** One that is wider than its place can be reached and scrolled with the keyboard.

## Found and fixed in the redesign

| Problem | Now |
|---|---|
| The first Tab went past the link that skips the menu | The page takes the focus only after you move to it |
| A wide table on a phone could not be scrolled with the keyboard | It gets a name and a place in the order, only while it is too wide |
| Buttons for skill areas were announced differently from what they show | The name is the visible text |
| Forms used the browser's own message, which disappears | The mistake stays under its field |
| On narrow screens the menu was part of the page | A drawer that keeps the focus and gives it back |

## Known gaps

- Not tested with VoiceOver, NVDA, JAWS or voice control, nor in Windows contrast themes. Rules for forced colours are written but untried.
- Step names on the map are 12.5 pixels. The list below has them at normal size.
- The skill texts come from other projects and are shown as they are.
