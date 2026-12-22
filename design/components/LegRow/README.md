# LegRow

One journey leg read like a departure board: departure time and airport, the route line with its stops, arrival time and airport.

- Times are local, `price`-weight mono; a next-day arrival gets a `+1` superscript in `signal`.
- Stops are hollow discs on the `route` line, placed by elapsed time. Layovers sit under the line as code chips (`AMS 3h00`); overnight layovers use `fs-chip--overnight`.
- The flight-number line (mono, `ink-muted`) lists every segment's number, then the carriers.

The consumer provides: departure/arrival time, IATA code, date, duration, stop positions (percent of elapsed time), layover chips, flight numbers, carriers.
