# FIFO inventory and profit tracker

The warehouse needs to track stock and profit using FIFO (first in, first out) costing.

Transactions arrive on standard input, one per line (empty lines ignored):

- `BUY <sku> <quantity> <unit cost>` adds a lot of stock at that unit cost.
  Prints `BOUGHT <sku> <quantity> @ <unit cost>`.
- `SELL <sku> <quantity> <unit price>` sells stock. Units are taken from the oldest
  remaining lots first. Revenue = quantity × unit price. Cost = the sum of the units taken
  from each lot × that lot's unit cost. Profit = revenue − cost. Prints
  `SOLD <sku> <quantity> revenue=<revenue> cost=<cost> profit=<profit>`.
  If the SKU has fewer units in stock than requested, nothing is sold and it prints
  `REJECTED <sku>: only <units in stock> in stock`.

Quantities are positive whole numbers. Prices and costs are decimal amounts with at most
two decimals. Money must be exact (no floating-point drift) and printed with exactly two
decimals. Profit can be negative and is printed with a leading minus sign, e.g. `-3.50`.
Any line that is not a valid BUY or SELL prints `INVALID <line>`.

After the last line, print `INVENTORY`, then one line per SKU that has ever been bought,
sorted alphabetically: `<sku>: <units> units, value <remaining value at cost>`. Then print
`TOTAL PROFIT: <sum of profit over all sales>`.
