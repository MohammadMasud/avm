# Password policy checker

Security wants a batch tool that checks candidate passwords against the company policy.

Passwords arrive on standard input, one per line. Skip empty lines.

A password is accepted only if it satisfies all of these rules:
1. at least 8 characters long
2. contains an uppercase letter (A-Z)
3. contains a lowercase letter (a-z)
4. contains a digit (0-9)
5. contains a symbol (any character that is not an ASCII letter or digit)

For each password, print one line:
- `<password>: OK` when it is accepted
- `<password>: REJECTED (<reasons>)` otherwise. Reasons are listed in the rule order above
  and separated by `, `. They are: `too short`, `no uppercase`, `no lowercase`, `no digit`,
  `no symbol`.

After all passwords, print `Summary: <n> accepted, <m> rejected`.

Example: the input line `hello` produces
`hello: REJECTED (too short, no uppercase, no digit, no symbol)`.
