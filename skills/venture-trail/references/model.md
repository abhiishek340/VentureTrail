<!-- Modified by VentureTrail contributors in 2026. Excerpt only, lines 173-267 from founder-skills/founder-skills/skills/financial-model-review/references/checklist-criteria.md. See sources.json and licenses/founder-skills/LICENSE. -->

## Category 3 — Expenses, Cash & Runway (13 items)

### `CASH_20`
**Label:** Headcount plan drives expenses
**Stage:** all | **Geography:** all | **Sector:** all | **Model format:** spreadsheet only
**Pass:** Role-based hiring plan with timing; 80%+ of OpEx.
**Warn:** Headcount exists but not costed.
**Fail:** Payroll missing or "% of revenue" only.

### `CASH_21`
**Label:** Benefits/tax burden included
**Stage:** all | **Geography:** all | **Sector:** all | **Model format:** spreadsheet only
**Pass:** Fully loaded comp (25-35% US; 30-45%+ EU).
**Warn:** Some load missing.
**Fail:** No benefits or taxes modeled.

### `CASH_22`
**Label:** Working capital modeled (where material)
**Stage:** all | **Geography:** all | **Sector:** all | **Model format:** spreadsheet only
**Pass:** AR/AP/inventory timing reflected in cash. Material by construction for a project builder: progress billings, retentions, supplier deposits and work in progress.
**Warn:** Simplified but noted.
**Fail:** Ignores working capital in cash-heavy models.

### `CASH_23`
**Label:** Cash runway computed correctly
**Stage:** all | **Geography:** all | **Sector:** all | **Model format:** spreadsheet only
**Pass:** Runway = net cash / burn; consistent monthly.
**Warn:** Some inconsistency.
**Fail:** Runway math missing or wrong.

### `CASH_24`
**Label:** Runway length adequate
**Stage:** all | **Geography:** all | **Sector:** all | **Model format:** spreadsheet only
**Pass:** Pre-seed >=18mo; Seed/A >=24mo (24-36mo typical).
**Warn:** >=12mo but under the stage bar (Pre-seed 12-18; Seed/A 18-24), with rationale. Evidence that hedges ("slightly short") is a warn, not a pass.
**Fail:** <12 months with no plan.

### `CASH_25`
**Label:** Cash-out date explicit
**Stage:** all | **Geography:** all | **Sector:** all | **Model format:** spreadsheet only
**Pass:** Clear month when cash hits zero.
**Warn:** Calculable but not highlighted.
**Fail:** Not computable.

### `CASH_26`
**Label:** Step costs captured
**Stage:** all | **Geography:** all | **Sector:** all | **Model format:** spreadsheet only
**Pass:** New hires, infrastructure thresholds.
**Warn:** Some missing.
**Fail:** Expenses flat while revenue scales.

### `CASH_27`
**Label:** OpEx scales with revenue
**Stage:** all | **Geography:** all | **Sector:** all | **Model format:** spreadsheet only
**Pass:** Expense growth broadly aligned.
**Warn:** Some disconnect.
**Fail:** 10x revenue with flat team.

### `CASH_28`
**Label:** FX sensitivity modeled
**Stage:** all | **Geography:** ["multi-currency"] | **Sector:** all | **Model format:** spreadsheet only
**Pass:** FX assumptions stated; +/-10-15% sensitivity on ILS/USD (or relevant pair).
**Warn:** Simplified or static rate.
**Fail:** No FX consideration despite material foreign-currency costs.

### `CASH_29`
**Label:** Entity-level cash solvent
**Stage:** all | **Geography:** ["israel", "multi-entity"] | **Sector:** all | **Model format:** spreadsheet only
**Pass:** Each entity's ending cash >=0; intercompany transfers timed.
**Warn:** Consolidated-only view noted.
**Fail:** Subsidiary can't make payroll; no entity-level view.

### `CASH_30`
**Label:** Israel statutory costs itemized
**Stage:** all | **Geography:** ["israel"] | **Sector:** all | **Model format:** spreadsheet only
**Pass:** NI + pension + severance + KH policy stated.
**Warn:** Generic "burden %" without breakdown.
**Fail:** Benefits/taxes omitted for Israeli team.

### `CASH_31`
**Label:** Government grants modeled (IIA etc.)
**Stage:** all | **Geography:** ["israel"] | **Sector:** all | **Model format:** spreadsheet only
**Pass:** Grant inflows, approval assumptions, royalty repayment liabilities.
**Warn:** Grants mentioned but not modeled.
**Fail:** IIA grants received but royalties/IP constraints omitted.

### `CASH_32`
**Label:** VAT/indirect tax cash timing
**Stage:** all | **Geography:** ["israel"] | **Sector:** all | **Model format:** spreadsheet only
**Pass:** Input VAT refund timing modeled where material; current rate reflected.
**Warn:** Simplified.
**Fail:** VAT treated as non-issue when it creates cash troughs.

---

