# SearchBudget

How many SerpApi searches the run spent against its own budget and the month's plan quota.

Bars fill in `route`; a bar past 80% switches to `fs-budget__fill--warn` (`caution`). Numbers are mono `used / limit`. Cached searches are free and are not counted. The consumer provides both pairs of numbers and the month name.
