# Parcel shipping cost

Our logistics team needs a calculator for the shipping cost of one parcel.

Input: two command-line arguments, the parcel weight in kilograms (a decimal number
such as `2.5`) and the destination zone (`A`, `B` or `C`; lowercase is accepted too).

Pricing:

| Zone | Base price (covers the first kg) | Each additional started kg |
|------|------------|------------------|
| A    | 5.00       | 1.50             |
| B    | 8.00       | 2.25             |
| C    | 12.00      | 3.00             |

"Additional started kg" means that the weight is rounded up to the next whole kilogram,
and every kilogram after the first is charged. A 1.2 kg parcel counts as 2 kg, so it
pays one additional kg. A 1.0 kg parcel pays the base price only.

Output: one line, `Shipping cost: $<amount>` with exactly two decimals, e.g.
`Shipping cost: $10.25`.

Errors (print the message, exit with status code 1):
- weight is not a number, or is zero or negative: `ERROR: invalid weight`
- weight above 30 kg: `ERROR: parcel too heavy (max 30 kg)`
- unknown zone: `ERROR: unknown zone <zone as given>`
- wrong number of arguments: `ERROR: usage: <weight> <zone>`

Check the weight before the zone.
