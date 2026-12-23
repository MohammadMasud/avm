# Invoice calculator

Finance needs a tool that turns order lines into an invoice summary.

Input on standard input: one order line per row, formatted `<item name>;<quantity>;<unit price>`.
Quantity is a positive whole number. Unit price is a decimal amount such as `19.99`. Item names
may contain spaces. Ignore empty rows.

Computation (all money rounded to cents, half-up, at every step):
- line total = quantity × unit price
- subtotal = sum of line totals
- discount = 10% of the subtotal when the subtotal is 500.00 or more, otherwise 0.00
- tax = 8.25% of (subtotal − discount)
- total = subtotal − discount + tax

Output: for each order line, in input order,
`<item name> x<quantity> @ <unit price> = <line total>`
then these four lines:
```
Subtotal: <subtotal>
Discount: <discount>
Tax: <tax>
Total: <total>
```
Every amount is printed with exactly two decimals and no currency symbol or thousands
separator. If a row is malformed (wrong number of fields, quantity not a positive integer,
or price not a non-negative number), print `Invalid line: <row>` in its place, skip it, and
carry on.
