# grok-clearance-scorer

[![CI](https://github.com/Bgmiller50/grok-clearance-scorer/actions/workflows/ci.yml/badge.svg)](https://github.com/Bgmiller50/grok-clearance-scorer/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

A small Python 3.11 tool that scores retail clearance deals against resale comps and returns
**BUY / WATCH / PASS**. It uses xAI's Grok API for two narrow jobs, deciding whether a comp is
the same product and writing a short rationale. A deterministic rule engine makes the call.

> **Research only.** This tool never buys anything, places orders, or contacts retailers. A BUY
> verdict means "the numbers clear the configured bar"; it is not financial advice.

## What it does

For each clearance listing (title, optional UPC, retailer, price, URL) and its resale comps
(channel, title, sold price, sold date, fees, optional monthly sales):

1. **Match comps.** Drop comps that are not the same product and variant. A UPC on both sides
   settles it. Otherwise Grok judges the pair and returns structured JSON
   (`is_match`, `confidence`, `reason`). Without an API key, an offline fuzzy title matcher is
   used instead. It requires every number-bearing token in the listing title, such as `2`, `128gb` or `l300`, to appear in the comp title.
2. **Score each channel** (amazon, ebay, ...) with fixed rules:
   - `sell price` = **median** matched comp price from the last 90 days. It is never the highest comp.
   - `net = sell price - channel fees - shipping - buy cost`, `margin = net / sell price`
   - **BUY**: margin >= 10%, net > 0, and real sales evidence
     (`monthly_sold > 0` or >= 2 matched sales in the last 30 days)
   - **WATCH**: margin >= 10% but weak/no evidence, or margin 5-10% with strong evidence
   - **PASS**: everything else, including no matched comps
3. **Pick the best channel**: highest verdict first, then highest net.
4. **Explain**: Grok writes a 2-3 sentence rationale from the computed facts. Without a key, a
   template rationale is used.

## Why the LLM only matches and explains

Deal math has to be reproducible and auditable. The same inputs should always give the same verdict, and you
should be able to point at the exact threshold that failed. So the verdict, prices, fees and
margins come only from `engine.py`, which has no LLM dependency. Grok is used where rules are
weak: telling "AirPulse 2, Black" from "AirPulse 1" or a different color/bundle is a language
problem, and a readable explanation is nicer than a row of numbers. Grok's output can only
**remove comps** that it judges to be a different product, or supply rationale text. A test
(`test_llm_text_never_changes_verdict_or_numbers`) checks that a rationale reading "PASS"
cannot change a BUY verdict. If a Grok call fails, that step falls back to the offline logic.

## Quick start

```bash
python3.11 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

# Offline mode (no key): fuzzy matching + template rationale
python -m clearance_scorer score examples/listings.json

# Grok mode
export XAI_API_KEY=...          # from https://console.x.ai
export XAI_MODEL=grok-4.7       # optional, this is the default
python -m clearance_scorer score examples/listings.json --out results.json

pytest -q && ruff check .
```

Options: `--out PATH` (JSON results, default `results.json`), `--config PATH` (threshold
overrides, see `examples/config.example.json`), `--as-of YYYY-MM-DD` (scoring date; defaults
to the input file's `as_of`, else today).

Input is either a list of `{"listing": {...}, "comps": [...]}` items or
`{"as_of": "...", "items": [...]}`. See [`examples/listings.json`](examples/listings.json).

## Sample output

Real output from running the fixtures in **offline mode (no `XAI_API_KEY`)**. The products, retailers,
UPCs and prices in `examples/` are **fictional example data**.

```text
$ python -m clearance_scorer score examples/listings.json
Mode: offline fallback (XAI_API_KEY not set): fuzzy title match + template rationale
As of: 2026-12-01  |  research only, never auto-buys

VERDICT    BUY $   SELL $    NET $  MARGIN  CHANNEL  COMPS  TITLE
-----------------------------------------------------------------
BUY        24.99    60.50    19.81   32.7%  amazon     6/7  Brightline AirPulse 2 Wireless Earbuds, Black
WATCH      39.99    76.75    20.63   26.9%  ebay       2/2  Copperleaf 6-Quart Ceramic Dutch Oven, Sage
WATCH      22.00    34.99     2.29    6.5%  amazon     3/3  Lumio Smart LED Desk Lamp L300, White
PASS       44.99    53.50    -6.02  -11.2%  amazon     4/4  Trailhead 40L Hiking Backpack, Slate
PASS        9.99        -        -       -  -          0/2  Vantage 128GB microSD Card V30

- Brightline AirPulse 2 Wireless Earbuds, Black
  BUY: best channel is amazon, netting $19.81 (32.7% of a $60.50 median sell price) after $14.20 fees, $1.50 shipping and the $24.99 buy cost. Sales evidence: about 140 units/month sold.
- Copperleaf 6-Quart Ceramic Dutch Oven, Sage
  WATCH: best channel is ebay, netting $20.63 (26.9% of a $76.75 median sell price) after $10.12 fees, $6.00 shipping and the $39.99 buy cost. Sales evidence: 0 matched sale(s) in the recent window. Not a BUY because margin ok but sales evidence is weak.
- Lumio Smart LED Desk Lamp L300, White
  WATCH: best channel is amazon, netting $2.29 (6.5% of a $34.99 median sell price) after $9.20 fees, $1.50 shipping and the $22.00 buy cost. Sales evidence: about 60 units/month sold. Not a BUY because margin below 10% buy threshold.
- Trailhead 40L Hiking Backpack, Slate
  PASS: best channel is amazon, netting -$6.02 (-11.2% of a $53.50 median sell price) after $13.03 fees, $1.50 shipping and the $44.99 buy cost. Sales evidence: about 35 units/month sold. Not a BUY because net is not positive.
- Vantage 128GB microSD Card V30
  PASS: no matching recent comps, so there is no basis to resell.

Wrote 5 results to results.json
```

Notes on the fixtures. The earbuds include a single $89.99 outlier sale, and the median ignores it.
They also include an "AirPulse 1" comp, which the matcher rejects as a different generation. The
microSD card's comps are 64GB and 256GB variants, so nothing matches.

## Configuration

| Setting | Default | Meaning |
| --- | --- | --- |
| `XAI_API_KEY` (env) | unset | Enables Grok. If unset, offline fallback is used and the output says so. |
| `XAI_MODEL` (env) | `grok-4.7` | Any xAI chat model that supports structured outputs. |
| `buy_margin` | `0.10` | Min `net / sell price` for BUY |
| `watch_margin` | `0.05` | Min margin for WATCH with strong evidence |
| `recent_days` | `30` | Window for counting recent sold comps |
| `min_recent_sales` | `2` | Recent sold comps that count as strong evidence |
| `comp_max_age_days` | `90` | Comps older than this are ignored |
| `shipping` | `{"amazon": 1.50, "ebay": 6.00}` | Per-unit shipping cost by channel (USD, placeholder assumptions) |
| `default_shipping` | `5.00` | Shipping for channels not listed |
| `match_threshold` | `0.60` | Min match confidence (fuzzy score or Grok confidence) |

Threshold settings are loaded from a JSON file via `--config`. Comp `fees` are the total
channel fees in USD to sell one unit, and the engine uses the median across matched comps.

## Grok API details

- OpenAI-compatible endpoint `https://api.x.ai/v1` via the official `openai` Python SDK.
- Matching uses the Responses API structured outputs:
  `client.responses.parse(model=..., input=[...], text_format=MatchJudgement)`.
- The rationale uses `client.responses.create(...)` and reads `output_text`.
- No network access in tests. The client is mocked.

## Project layout

```text
clearance_scorer/
  models.py    pydantic models (ClearanceListing, Comp, results)
  config.py    configurable thresholds
  engine.py    deterministic rules: net, margin, evidence, verdict, best channel
  matching.py  UPC + offline fuzzy matcher
  grok.py      xAI client (match + rationale) and no-key fallback
  pipeline.py  match -> score -> explain for one listing
  cli.py       `python -m clearance_scorer score ...`
examples/      fictional fixtures + example config
tests/         pytest suite (rule engine, matcher, mocked Grok, CLI)
```

## Roadmap

- Comp fetchers: Keepa (Amazon sales rank / offers) and eBay sold listings, replacing hand-built JSON
- Scheduled scans of clearance feeds
- Alerts (email / Slack) for new BUY verdicts
- Per-channel fee calculators instead of comp-supplied fees

## License

MIT, see [LICENSE](LICENSE).
