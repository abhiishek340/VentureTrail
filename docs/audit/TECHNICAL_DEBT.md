# Technical debt

| Item | Cost | Plan |
|---|---|---|
| `web/app.js` is one file of 650 lines | Hard to extend | Split by view when views are added |
| `cli.py` holds every command | Grows with each feature | New areas register commands from their own module |
| Search index is rebuilt per query | Time grows with the project | Measure at 100,000 records before adding a stored index |
| The browser test is manual | Regressions in the interface are found late | Script the main journey |
| Python 3.9 support | Some newer syntax is unavailable | Keep: it is the version macOS includes |
| Results saved by 1.0.0 may carry a wrong timing label | Someone could trust an old label | They are pointed out when read. The file is not rewritten |
