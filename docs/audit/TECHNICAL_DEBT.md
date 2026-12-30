# Technical debt

| Item | Cost | Plan |
|---|---|---|
| Every page and command reads all current records | 0.4 s with 10,000 records, about 5 s and 1.6 GB at the peak with 100,000 | Keep states in the file and update them with each change. Only worth it when someone has such a project |
| Search index is rebuilt per query | about 50 ms with 10,000 records, 0.8 s with 100,000 | The same |
| Offline skill search matches words | Most reworded requests get no answer | Leave the choice to an assistant. A better offline search needs a model file |
| `app.js`, `work.js` and `trail.js` in `web/` share one scope | A name used twice breaks all three | Move them to modules before a fourth is added |
| The browser test is manual | Regressions in the interface are found late | Script the main journey |
| Imported skills are not measured | Some may add cost without benefit | Paired tests on the most used ones, and removal of those that do not help |
| Python 3.9 support | Some newer syntax is unavailable | Keep: it is the version macOS includes |
| Results saved by 1.0.0 may carry a wrong timing label | Someone could trust an old label | They are pointed out when read. The file is not rewritten |
