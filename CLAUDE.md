# CLAUDE.md

My business rules, definitions and assumptions for this tool. Claude Code reads this file before it changes anything, so the code follows these definitions; people can read it as the tool's documentation. If the math and this file ever disagree, this file is the intent and the code is the bug. — Nola

## What this tool is for

A seasonal SKU has a fixed amount of supply for the season. When retailer orders run above forecast, a planner has to choose how much to fill. Filling more now uses up supply faster, so the season can end early. In the real situation this is based on, marketing then asked to start the next season early, but next season's supply had not arrived yet.

The tool answers three questions for a chosen **fill %**:

1. **(a) Needed rate:** what we would need to ship each week after the order book to still last the planned season.
2. **(b) Runout:** when the season ends if we keep shipping the weekly plan.
3. **(c) Next-season gap:** how many weeks the shelf is empty before next season's supply lands, plus the **highest safe fill %**.

It also splits short supply across buyers (**allocation priorities**) and flags whether higher orders are real demand or retailers stocking up.

## Business rules (the definitions the code must follow)

- **Fill %** is a cap on every remaining week: ship `min(orders, fill % x forecast)`. 105% means "up to 5% over forecast, never more than was ordered." Below 100% rations every remaining week, not only the promo weeks.
- **Expected orders:** the open order book (SAP open order lines) where it exists. Beyond the order book we assume orders = forecast (the plan holds). July 4th promo orders (weeks 15-16) are booked early, so they are on the book from the start.
- **Order book end** (for the needed rate) = the last week of the unbroken run of open orders after today, so early-booked promo weeks don't hide the gap.
- **Season supply** = starting DC stock + all of this season's purchase orders (SS27). Assumption: in-season POs arrive before they are needed (no timing check).
- **Elapsed weeks** use actual shipments. The fill % only affects future weeks.
- **Runout week** is fractional: 13.84 means supply runs out 84% of the way through week 14. `stockout_week` = the week supply first runs short (`floor(runout) + 1`).
- **Covers the season** = supply lasts through the last planned week (week 16, which holds the July 4th promo).
- **Highest safe fill %** = the highest fill % that still covers the season, rounded down to 0.1%. If filling every order is safe, it is the highest orders/forecast ratio.
- **Needed rate (a)** = supply left after the order book / planned units after the order book. Over 100% means spare stock; under 100% means we must ration.
- **Empty weeks before next supply** = (next supply week - 1) - the week product runs out (or week 16 if it lasts). With no overfill this is the planned 1-week gap (week 17).
- **Forecast accuracy is measured against orders**, not shipments, because shipments are capped by our own fill decision.

## Formulas

| Measure | Formula | Notes |
|---|---|---|
| MAPE | mean over weeks of \|actual - forecast\| / actual | weeks with actual = 0 are skipped |
| WAPE | sum \|actual - forecast\| / sum actual | weights big weeks more; preferred for SKUs with uneven weeks |
| Bias | (sum actual - sum forecast) / sum forecast | **positive = demand above forecast** (we under-forecast) |
| Fill rate | units shipped / units ordered | |
| OTIF | order lines shipped in full and delivered no later than the requested week / all lines | line-level |
| Weeks of supply | future weeks of forecast covered by DC on-hand + remaining in-season POs | fractional |
| Sell-through | consumer POS units / units available at the retailer (opening store stock + our shipments) | season to date |

## Allocation priorities (who gets product when it's short)

Minimum fill rates (for example "Northstar Home at 98%") are honored first, then one rule splits the rest:

- `fair_share`: every buyer ends at the same fill rate (raised for any buyer with a minimum).
- `max_otif`: complete as many order lines in full as possible, smallest lines first. This maximizes OTIF %, usually at the big account's expense.
- `priority`: fill buyers completely in a ranked order; buyers not ranked share what is left.

The default rule is `max_otif` (ship complete order lines first), which is also how the pre-demo weeks were shipped. If the minimums need more units than are available, they are scaled down proportionally. The app shows the **minimum fill % your priorities need**, and flags a conflict when that is above the highest safe fill %.

## Trend flags

Look-back: the last 3 weeks of orders (actuals plus the next booked weeks) and the last 3 weeks of consumer POS.

| Flag | Rule | Recommendation |
|---|---|---|
| Real demand trend | order bias >= +8% and POS bias >= +5% | overfill up to the highest safe fill % |
| Retailer stocking up | order bias >= +8% and POS bias < +3% | hold at 100%, don't overfill |
| Demand below plan | order bias <= -8% and POS bias <= -5% | watch for excess stock |
| On track | anything else | none |

Thresholds live in `overfill/config.py`.

## The AI's role, and its limits

- **Python does all the math. Claude explains it.** Claude never computes a number that goes on screen: the brief, the chat and the priorities parser get numbers from Python (the chat calls a `run_scenario` tool).
- **Plain-English priorities** are turned into a structured `AllocationRules` object (validated schema), shown back to the planner to confirm, and only then applied.
- **Model choice:** a strong model (Claude Opus, in Claude Code) wrote the code. The app uses **Claude Haiku 5.5** (`claude-haiku-5-5`, set in `overfill/config.py`): the in-app tasks are short summaries and simple extraction over numbers we already computed, so a fast, low-cost model fits, at low effort.
- **Spending guard:** answers are cached per scenario, each browser session gets a limited number of calls, there is a daily cap, and `max_tokens` is small. With no API key, the app still works and uses written templates instead.
- **Data care:** `ui.ai_context()` is the only thing Claude sees: SKU-level totals and percentages. Never send order lines, order numbers, DC names or retailer volumes.
- **Output check:** `verify.py` matches every number and date in the brief to the context. A mismatch shows a warning instead of the "verified" badge.
- The API key comes from Streamlit secrets or the `ANTHROPIC_API_KEY` environment variable. Never commit it.

## Money (fictional)

Prices, costs and OTIF fine rates live in `data/generator.py`. Dollars at risk (rest of season) = lost margin on unfilled orders + OTIF fines (fine rate x value of each line not shipped in full) + leftover stock x cost x 30% + the July 4th promo spend ($120k, deck box only) if supply runs out before week 16. At the demo state, the safe fill % has the lowest total.

## Data (all fictional)

"Evergrove Outdoor" is a made-up brand. SKUs, retailers and numbers are invented. Do not add real company data.

- Season SS27: 16 weeks, week 1 = Mon Mar 15 2027, week 12 = Memorial Day, week 15 = July 4th retailer load-in, week 16 = Jun 28 - Jul 4 (July 4th sale). The plan spikes back to Memorial Day levels for the sale. Fall (FW27) supply lands week 18.
- The demo opens at the end of week 2, as week 3 orders arrive.
- Hero SKU `EG-DB150` (150-gal deck box), supply 186,400: Northstar Home runs an unplanned promo from week 3, so total orders run about 118% of forecast through Memorial Day. Consumer sales are up too, and July 4th orders are booked 10% over plan. Highest safe fill is 107.3%. At 110% it runs short late in the July 4th week (about 2,300 planned units). At 118% it runs out at the start of the July 4th week (about 11,700 planned units uncovered).
- Contrast SKU `EG-SH64` (storage shed): Northstar orders up 40% (store load-in), consumer sales flat, so the flag says don't overfill even though supply could cover about 112%.
- `tests/test_story.py` pins these numbers. If you change the generator, run it.

Tables (`overfill/data/warehouse.py`): `sap_orders`, `pos_sales`, `inventory_snapshot`, `inbound_po`, `season_plan`, `dim_sku`, `dim_retailer`, `decision_log`, `meta`. One connector per source in `overfill/connectors.py`. In production only the connector bodies change.

## Code map

- `overfill/scenario.py`: pure scenario math (no I/O)
- `overfill/allocation.py`: buyer priorities
- `overfill/measures.py`: MAPE, WAPE, bias, OTIF, weeks of supply, sell-through, trend rules
- `overfill/insights.py`: per-SKU measures, flags, per-retailer outlook
- `overfill/state.py`: connector data to scenario inputs
- `overfill/data/`: fictional data generator and SQLite warehouse
- `overfill/finance.py`: dollars at risk (lost margin, OTIF fines, leftover cost, July 4th promo spend)
- `overfill/promo.py`: baseline demand vs promo lift
- `overfill/ai.py`: Claude features, guard, fallbacks
- `overfill/verify.py`: checks every number and date in Claude's text against Python's results
- `overfill/decisions.py`: S&OP decision log
- `overfill/export.py`: Power BI-ready tables
- `overfill/ui.py`: shared Streamlit pieces (per-visitor warehouse, sidebar, `compute()`, the AI context)
- `overfill/theme.py`: the look (navy/slate with a teal accent, Inter); every color, status pill and page style
- `overfill/charts.py`: Plotly charts shared by the pages (plan gray dashed, orders teal, supply navy)
- `streamlit_app.py`, `views/`: entry point and the guided flow: Step 1 Before you decide, Step 2 Scenario planner, Step 3 Decide, Step 4 Explain to stakeholders, then Notes and next steps

## Working rules

- Any change to the math needs a hand-calculated test in `tests/` first. Run `pytest` before committing.
- Keep the scenario functions pure, so they stay testable.
- Plain language in the UI. Planners and marketers read it, not engineers.
- Small commits with clear messages.
