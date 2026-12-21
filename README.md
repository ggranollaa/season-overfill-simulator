# Season Overfill Simulator

**A what-if tool for seasonal demand planning.** When retailer orders come in above forecast, how much should we fill, and what does that do to the rest of the season?

Designed by Nola Bailey and built with **Claude Code** as a case study. All data is fictional: "Evergrove Outdoor" is a made-up outdoor storage brand, and no real company's data is used.

## How I built this

**I designed it, Claude Code built it, and I validated it.**

The idea comes from a real situation from my seasonal supply chain work. Orders came in well over forecast. We had to decide whether to fill above plan, knowing the season would end early. Marketing then asked to start the next season early, but that season's supply wasn't in yet. This tool is the version of that analysis I wish we'd had: rebuilt from scratch on made-up data, with no employer information.

**What I decided**
- **The problem and the question:** given a fill % over forecast, when does the season end, what weekly rate keeps the planned season length, and what happens to the next season.
- **The business rules:** these live in [`CLAUDE.md`](CLAUDE.md). That's the context Claude Code works from, so the code follows my definitions (what fill % means, what counts as covering the season, measuring accuracy against orders, not shipments).
- **The storyline and numbers:** an unplanned big-box promo, a July 4th promo at risk, and fall supply landing week 18. I asked for realistic, non-round numbers instead of a simple 100,000-unit example.
- **The "highest safe fill %"** as the answer stakeholders actually need, and **buyer priorities** (key-account minimums, maximizing OTIF, fair share), because in real life the question is also *who* gets the product.
- **Judgment, not just math:** a contrast SKU where orders are up but shoppers aren't, so the right call is *not* to overfill.
- **What to cut:** I kept data care and an S&OP decision log. I left a product-transition feature for "next steps" so the core story stays clear. I kept Power BI as an export rather than the main tool (no Windows access to test it).
- **How to check results:** hand-calculated test cases the math has to pass, and an automatic check that every number in Claude's brief matches the model.

**What Claude Code did:** wrote the Python, the Streamlit pages, the mock data and the tests from a written plan I approved. It also proposed options (like the dollars-at-risk view and the promo lift split), and I chose which to keep. Claude Haiku 5.5 runs inside the app to write the plain-English brief and chat answers. Python does every calculation.

## The problem

A seasonal SKU has a fixed amount of supply, and the season ends with a big July 4th sale that marketing has already committed to. Early in the season, a big-box retailer runs an unplanned promo and orders jump to about 118% of forecast. Filling more now feels like good service, but it uses supply faster:

- the season can end early, so a promo that marketing already committed to (here, July 4th) has no product, and
- the next season can't start early, because its supply hasn't landed yet.

Planners usually work this out by hand in a spreadsheet under time pressure. This tool answers it in seconds and explains it in plain English for marketing and sales.

## What it does

Pick a SKU and a **fill %** (how much of forecast we're willing to ship when orders run higher). The tool shows:

1. **When supply runs out** if we keep shipping the weekly plan, and whether the July 4th promo is covered.
2. **The weekly rate needed** after the order book to make supply last the full season.
3. **The gap to next season:** empty weeks before fall supply lands.
4. **The highest safe fill %**: the most we can fill and still cover the season, including the July 4th sale (107.3% in the demo; at 118% the deck box runs out at the start of the July 4th week).
5. **Dollars at risk** for each fill option: lost margin, retailer OTIF fines, leftover stock cost, and promo spend at risk.
6. **Buyer priorities:** who gets product when it's short (fair share, maximize OTIF, ranked, plus minimum fill rates for key accounts), with per-buyer fill rate and OTIF. Priorities can be typed in plain English ("keep Northstar at 98%, maximize OTIF for everyone else"). Claude turns that into rules, which are shown back for you to confirm.
7. **Is the surge real?** It splits the order surge into baseline demand vs promo lift, and flags each SKU by comparing orders with consumer POS sales:
   - **Real demand trend** (orders and shoppers both up): overfill up to the safe %.
   - **Retailer stocking up** (orders up, shoppers flat): hold at 100%, even if supply could cover more.
8. **Season-to-date measures:** MAPE, WAPE, forecast bias, fill rate, OTIF, weeks of supply, sell-through.

### Pages: a guided flow

| Step | Page | Answers | What's on it |
|---|---|---|---|
| 1 | Before you decide | Is the extra demand real? | Trend flag, order inflation (baseline vs promo lift), orders vs shoppers for every SKU, forecast health (MAPE, WAPE, bias, fill rate, OTIF) |
| 2 | Scenario planner | What does each fill % do to the season? | Headline numbers, weekly chart, fill options side by side with dollars at risk, SKU measures, weekly detail |
| 3 | Decide | Who gets the product, and what are we committing to? | Buyer priorities (plain English or manual), per-buyer fill rate and OTIF, conflict check, what-if chat, S&OP decision log |
| 4 | Explain to stakeholders | What do marketing and sales need to know? | Three headline cards, one overall chart, the brief from Claude with a **verified** badge |
| | Notes and next steps | How does it fit and what's next? | Power BI export (**not yet tested in Power BI**), how Claude is used, data care, assumptions and precautions, next steps |

The SKU and fill % sit in the sidebar, so your choice follows you through the steps.

**Pull latest week** in the sidebar ships next week's orders at your chosen fill % and buyer rules, then loads the new week's orders, POS and inventory through the connectors. Everything recalculates.

## How it works

```
Source systems (mocked)          Python                                  Streamlit app
SAP sales orders   ─┐
Retailer POS feed  ─┼─> connectors.py ─> state.py ─> scenario.py   ─┐
Inventory + POs    ─┘   (one per source)            allocation.py   ├─> pages
Season plan (IBP)  ─┘                               measures.py     │
                                                    finance.py      │
                                                    promo.py        │
                                    Claude Haiku 5.5 <── ai.py ─────┘  (words only; numbers come from Python)
                                                        verify.py checks every number Claude writes
```

- **Data:** a fixed-seed generator builds the season, and a small SQLite database stands in for the data warehouse. `connectors.py` has one function per source system. In production only those function bodies change, to call SAP S/4HANA or IBP, the retailer POS portal or EDI 852 feed, and so on.
- **Math:** pure Python functions with no I/O, so they can be tested against hand calculations.
- **AI:** Claude writes the stakeholder brief, answers what-if questions and reads plain-English priorities. It never calculates. The chat calls a `run_scenario` tool, so every number comes from Python.

The business rules, formulas and assumptions are in [`CLAUDE.md`](CLAUDE.md). That file is also the context Claude Code reads before it changes anything.

## How results are checked

- **Hand-calculated tests** (`tests/`, run with `pytest`): every formula is checked against numbers worked out on paper first. For example: plan 100,000 over 10 weeks, and week 1 ships 20,000, so supply runs out after week 9, and the remaining weeks need 80,000 ÷ 9 = 8,889 a week. There are also cases for 105% fill, under-filling, the safe-fill finder, MAPE/WAPE/bias, OTIF and every allocation rule.
- **Writing tests caught an ambiguity:** the first hand-calculated test assumed under-filling only applied to the promo weeks, but the code applied it to every remaining week. The rule was settled (fill % caps every remaining week), written into `CLAUDE.md`, and the test was corrected.
- **Story tests** (`tests/test_story.py`) pin the demo numbers (118% orders, the July 4th spike, 107.3% safe fill, 118% running out at the start of the July 4th week, safe fill having the lowest dollars at risk) and check that inventory reconciles (DC stock = received − shipped).
- **AI output check:** every number and date in Claude's brief is pulled out and matched against the values Python computed. The brief shows **Verified**, or names the numbers that don't match.
- **Click-through test** of every page in a headless browser.

## Data care

Only SKU-level totals and percentages go to Claude. No order lines, order numbers, DC names or retailer volumes leave the app. The "How Claude is used" tab on Notes and next steps shows exactly what is sent for the current scenario.

## Model choice

- **Building:** Claude Code with a strong model (Claude Opus) for the code, math and tests.
- **In the app:** **Claude Haiku 5.5** (`claude-haiku-5-5`) at low effort. The in-app tasks are short summaries and simple extraction over numbers that are already computed, so a fast, low-cost model fits.
- **Spending guard for the public link:** cached answers, 20 AI calls per browser session, 400 per day for the whole app, and small response limits. With no API key, the app still works and uses built-in templates instead.

## Run it locally

```bash
git clone https://github.com/ggranollaa/season-overfill-simulator.git
cd season-overfill-simulator
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pytest                      # all tests should pass
streamlit run streamlit_app.py
```

The AI features need a Claude API key. Copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` and paste your key, or run `export ANTHROPIC_API_KEY=...`. The secrets file is git-ignored.

## Deploy on Streamlit Community Cloud (free)

1. Go to [share.streamlit.io](https://share.streamlit.io), sign in with GitHub, and click **Create app**.
2. Choose this repository, branch `main`, and main file `streamlit_app.py`.
3. Under **Advanced settings > Secrets**, paste: `ANTHROPIC_API_KEY = "sk-ant-..."`
4. Click **Deploy**.
5. In the [Claude Console](https://console.anthropic.com), set a monthly spend limit for the key.

## Next steps (not built)

- **Product transitions:** offer the new-model deck box as a substitute to cover the gap.
- Live connectors to SAP IBP and retailer portals, and a scheduled weekly refresh.
- Power BI report built on the export, once I'm on Windows.
- PO timing check: in-season POs currently count as available all season.

## Project layout

```
streamlit_app.py        entry point and navigation
views/                  step pages + notes
overfill/charts.py      shared charts
overfill/scenario.py    runout, needed rate, safe fill (pure math)
overfill/allocation.py  buyer priorities
overfill/measures.py    MAPE, WAPE, bias, OTIF, weeks of supply, sell-through, trend rules
overfill/finance.py     dollars at risk
overfill/promo.py       baseline vs promo lift
overfill/insights.py    per-SKU measures and buyer outlook
overfill/ai.py          Claude features, spending guard, fallbacks
overfill/verify.py      checks Claude's numbers against Python's
overfill/decisions.py   S&OP decision log
overfill/export.py      Power BI-ready tables
overfill/connectors.py  one connector per source system
overfill/data/          fictional data generator and SQLite warehouse
tests/                  hand-calculated tests
```
