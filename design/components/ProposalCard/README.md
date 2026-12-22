# ProposalCard

One ranked way to make the trip: rank, strategy, flags, all-in price, its legs, and where to book.

- Rank is two-digit mono (`01`). The top proposal is `fs-card--winner`: `signal-tint` ground, `signal` edge, hero PriceTag. Only one winner.
- Title names the strategy then the route: "One ticket · …", "Split tickets via …", "Multi-city with 3 nights in …".
- Badges follow the title in this order: cheapest, verified/estimated, risks, info.
- Legs are LegRows, one per ticket leg, each under an uppercase eyebrow ("Leg 1 · ticket 1") when there is more than one.
- Footer: the seller with its kind (airline or agency) and the airline-direct price when it differs; the primary action is "Open in Google Flights".
- Runner-ups may collapse their legs behind "Show legs".

The consumer provides: rank, strategy title, badges, PriceTag content, legs, seller line, link.
