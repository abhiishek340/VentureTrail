# How the interface is built

Plain HTML, CSS and JavaScript, served by `server.py` to this computer only. There is no framework, no build step and no package. [Architecture](Architecture.md) covers the program behind it.

| File in `skills/venture-trail/web/` | What it does |
|---|---|
| `index.html` | The frame: menu, top bar, page, message area, and the icons as SVG symbols |
| `theme.js` | Sets light or dark before anything is drawn |
| `style.css` | Tokens, pieces, pages, narrow screens, movement |
| `app.js` | Talking to the server, shared pieces, dialogs, corrections, the pages about evidence and delivery, addresses |
| `work.js` | The pages about asking, work, goals, memory, claims, figures, skills and connections, and the search |
| `tools.js` | Calculators and checks, and the page about what really works |
| `live.js` | Watching, outside services, council results and what needs care in memory |
| `trail.js` | The map |

The scripts share one scope. A name used twice breaks all of them, and `node --check` does not see it.

## From address to page

1. The address after `#/` names a page and perhaps a record, such as `#/record/DAT-1`.
2. `render()` calls the function of that name in `views`. It returns a list of elements, and may ask the server for more first.
3. If another page was asked for in the meantime, the answer is dropped. If a page takes longer than 200 ms, a line at the top shows it. If it fails, the reason is shown with a way back.
4. After a change, `refresh()` reads the state again and draws the same page. What you chose, such as a filter, is kept for the tab.

## Rules

- **Text is inserted as text.** `h()` builds elements and never reads markup. The tests refuse `innerHTML` and its relatives.
- **The content policy stays strict.** No inline script or style, no other host, no `data:` picture. Sizes that depend on data are set through the style object.
- **The browser holds no data of its own.** The key and the choices of a tab are in `sessionStorage`. The theme is in the cookie `vt-theme`, because the address has a new port at each start and other storage belongs to one port. It holds the word light or dark.
- **The interface decides nothing.** What is current, which step can start and what a change reaches all come from the server.

## The map

`survey()` gives every point a height from smooth noise, seeded with the project name, so a project always has the same terrain. `contours()` finds the lines, `paint()` draws both to a canvas, and `landscape()` puts the route (SVG) and the steps (a list of links and buttons) on top.

The steps lie on a fixed curve. After placing the names, `crowded()` measures them. If they touch each other, the title or the edge, the map shows only the route and says where you are. The list below has all names.

It is drawn again when its size or the theme changes, not while idle.

## Checking a change

```bash
python3 -m unittest discover -s tests -k web     # rules for the files, about a second
node tools/browser_check.js                      # in a browser, see visual-qa.md
```
