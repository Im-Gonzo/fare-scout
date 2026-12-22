# Badge

A one-to-four-word flag on a proposal; the kind is told apart by fill and edge, never by hue alone.

| Variant | Means | Look |
|---|---|---|
| `fs-badge--cheapest` | Lowest all-in total in the report. Exactly one per report. | `signal` fill, `surface` text |
| `fs-badge--verified` | Bag policy read from a booking option. | solid `ink` fill |
| `fs-badge--estimated` | Bag fees not fetched or unknown; total may rise. | dashed `ink-muted` outline, no fill |
| `fs-badge--risk` | Self-transfer, tight connection, unknown seller. | `caution-tint` fill, `caution` edge, `!` glyph |
| `fs-badge--info` | Neutral facts: overnight layover, nearby airport. | `route-tint` fill |

The consumer provides the text. Keep it a noun phrase; put numbers in it when they matter ("Tight connection · 1h40").
