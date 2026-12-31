# Checking the interface

The interface has two kinds of checks. The unit tests in `tests/test_web.py` need nothing and are part of `tools/verify.py`. The browser check needs Node and two packages that are not part of VentureTrail, so it runs only when you ask for it:

```bash
npm install --no-save --prefix /tmp/vt-browser playwright-core axe-core
NODE_PATH=/tmp/vt-browser/node_modules VT_BROWSER="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" node tools/browser_check.js
```

| Command | What it does | Result on 30 December 2026 |
|---|---|---|
| `layout` | 22 pages at 23 sizes from 320 x 568 to 2560 x 1440, and 6 pages with very long names: nothing sticks out, is cut off or too small, no names touch on the map | No problem. Chromium for 1.3.0, also WebKit for 1.2.0 |
| `journey` | 52 uses of every page and form, then the theme across two starts | All pass. Chromium for 1.3.0, also WebKit for the 46 of 1.2.0 |
| `access` | axe-core and keyboard, see [Accessibility](accessibility.md) | No problem in Chromium |
| `pictures DIR` | Saves 66 pictures in an empty folder, of the full page unless it is very long. The next time it compares and reports pages where more than 0.2% of the points differ | Two runs in a row were the same |

Pictures are not in the repository: fonts differ between systems and the demo follows the calendar. Save them before a change and compare after it, on the same day.

WebKit is the engine of Safari, in the build that Playwright provides. Safari itself, Firefox, real phones and Windows were not tested.

## By eye

A check does not see that something is ugly. Look at these after a change, in both themes:

- Today when all is well, after leaving out the duplicate order (row 3 of DAT-1), and in a new project.
- Today at 1470 x 801, a laptop with the bars of the browser: all 17 pages can be reached in the menu, the last ones after scrolling it.
- The preview of a change, and a form with an empty field that is needed.
- A step that can start and one that waits for a decision, in Work.

![Today in a new day of the demo, dark: the route is whole up to the review.](images/today-ready.png)

![Today in light colours on a laptop.](images/today-light.png)

![Claims, with the evidence for and against next to each other.](images/claims-light.png)

![The areas of the skill catalog.](images/skills.png)

| Phone | Menu |
|---|---|
| ![Today on a phone. The map shows only the route.](images/mobile.png) | ![The menu on a phone.](images/mobile-menu.png) |

## Speed

Measured on an Apple laptop with the demo project, in headless Chromium at twice the density: first content after 68 ms, pages change in 5 to 36 ms, one task longer than 50 ms while the map is drawn, and no work at all while the page is idle. All files together are 193 kB, uncompressed. Large projects are slower because the server reads every record; see [Evaluation](Evaluation.md).
