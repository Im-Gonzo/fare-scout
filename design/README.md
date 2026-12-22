# Fare Scout

Fare Scout is the design system for the flight-finding report: a single HTML page that ranks every way to make a trip by what it **really** costs — fare plus bags for the whole party — and says plainly what is verified, what is estimated, and what is risky.

## Principles

1. **The all-in price is the hero.** The base fare is a line item. The total a person pays (fare + carry-on + checked bags, whole party) is the biggest number on every card.
2. **Verified looks different from estimated.** Verified is solid (`ink` fill); estimated is dashed (`ink-muted` outline) and carries a `+` and its reasons. Never by colour alone.
3. **Risk is spelled out.** Self-transfers, tight connections and agency sellers get a `caution` badge with the number that matters ("Self-transfer · 3h10").
4. **Codes read like a departure board.** Airport codes, times, flight numbers and money are IBM Plex Mono with tabular figures.
5. **Paper and ink, one signal.** Warm neutral grounds, black ink, and `signal` orange reserved for the cheapest answer and the main action. Borders, not shadows.

## Content fundamentals

- Lead with the verdict in one sentence: "Book the one-ticket KLM/Aeroméxico itinerary via Gotogate: €605 all-in, bag included."
- Money always shows its currency (€605), thousands separators, no cents unless the source has them.
- Ranges use an en dash (€99–187). Unknown amounts are `?`, never 0.
- Times are local 24-hour; next-day arrivals get `+1`.
- Say who sells the ticket and whether it is the airline or an agency.
- No exclamation marks, no emoji, no "amazing deal". Sentence case for headings; uppercase only for `label` eyebrows.

## Visual foundations

| Role | Token | Notes |
|---|---|---|
| Page | `paper` | Report background |
| Cards | `surface` on `paper`, 1px `rule` edge, `radius-lg` | No shadows |
| Recessed | `sunken` | Breakdown box, layover chips |
| Text | `ink`, secondary `ink-muted` | Both pass 4.5:1 on every ground in both themes |
| Winner | `signal-tint` ground, `signal` edge and price | One per report |
| Routes, links, focus | `route` | 2px focus ring, 2px offset |
| Risk | `caution` edge/glyph on `caution-tint` | Darker than `signal`, differs in lightness |
| Info | `route-tint` | Overnight, nearby airport |

Type: IBM Plex Sans for words, IBM Plex Mono for figures and codes (Google Fonts). Styles: `price-hero` 44/48, `price` 28/32, `code` 14/20, `title` 24/30, `heading` 17/24, `body` 15/22, `small` 13/18, `label` 11/16 uppercase.

Spacing is a 4px grid (`space-1` 4 → `space-8` 32): `space-6` pads cards on desktop, `space-8` separates sections. Radii: `radius-sm` chips, `radius-md` buttons and breakdowns, `radius-lg` cards, `radius-pill` badges.

Two themes: **Paper** (light, default) and **Night** (dark). The report follows `prefers-color-scheme`.

## Iconography

No icon set. Airport codes are the icons. The only glyphs are text: `→` for direction, `·` as separator, `+1` for next day, `!` inside the risk badge, and hollow discs for stops on the route line.

## Report anatomy

1. **Header** — route title, dates, party, bags asked for; search timestamp.
2. **Verdict** — one sentence and the winner's hero price.
3. **Proposals** — ProposalCards ranked by all-in total; the winner first and expanded.
4. **Compare** — a table of every proposal: strategy, total, fare, bags, duration, stops, flags.
5. **Price context** — Google's price level and typical range when available.
6. **Method & budget** — what was searched, what was skipped, SearchBudget, caveats.

## Components

Badge · PriceTag · LegRow · ProposalCard · SearchBudget — plain CSS in `components/bundle.css` (class prefix `fs-`), no script.
