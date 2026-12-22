# PriceTag

The all-in total a traveller actually pays — fare plus bags for the whole party — with the line items that make it up.

- **Hero** (`fs-price--hero`): the winning proposal only; total in `signal` at the `price-hero` style.
- **Default**: every other card, `price` style in `ink`.
- **Estimated** (`fs-price--estimated`): any unknown line. The total gets a dashed underline and a `+` suffix ("€580+"), the unknown line shows `?`, and each reason is listed under the box in `caution`. Never show an estimated total without its reasons.

The consumer provides: total, currency, party size, line items (label, amount or `incl.` or `?`), the seller name, and unknown reasons. Amounts are tabular mono; right-aligned.
