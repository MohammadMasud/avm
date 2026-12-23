# Bank ledger

Build a small ledger that processes banking commands read from standard input, one
command per line. Amounts are in dollars with at most two decimals and must be handled
exactly. Floating-point rounding errors are not acceptable. Print every amount with
exactly two decimals.

Commands (words separated by single spaces; empty lines are ignored):

- `OPEN <account> <amount>` opens an account with an initial deposit.
  Prints `Opened <account> with <amount>`.
- `DEPOSIT <account> <amount>` prints `Deposited <amount> to <account>. Balance: <balance>`.
- `WITHDRAW <account> <amount>` prints `Withdrew <amount> from <account>. Balance: <balance>`.
- `TRANSFER <from> <to> <amount>` prints `Transferred <amount> from <from> to <to>`.
- `BALANCE <account>` prints `<account>: <balance>`.

Rules, checked in this order. The first failing rule prints its error, and the command
has no effect:
1. Unknown command word or wrong number of words: `Error: invalid command`
2. OPEN for an account that already exists: `Error: account <account> already exists`.
   Any other command naming an account that does not exist:
   `Error: unknown account <account>` (for TRANSFER, check `<from>` first, then `<to>`).
3. Amount not a valid number, or not greater than zero: `Error: amount must be positive`
4. WITHDRAW or TRANSFER of more than the available balance:
   `Error: insufficient funds in <account>`. Overdrafts are never allowed.

At the end of the input, print `--- Final balances ---` followed by one line
`<account>: <balance>` per account, sorted by account name (alphabetical, case-sensitive).
If no accounts exist, print only the header line.
