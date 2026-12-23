# Loan amortization schedule

Lending needs a tool that prints the repayment schedule of a fixed-rate loan.

Input: three command-line arguments: principal (decimal, e.g. `5000` or `1250.50`), annual
interest rate in percent (decimal, e.g. `7.5`; zero is allowed), and number of monthly
payments (whole number, 1 to 600).

Calculation, with all money rounded half-up to cents:
- Monthly rate r = annual rate / 1200.
- Regular monthly payment = principal × r / (1 − (1 + r)^(−n)), computed in double
  precision and then rounded to cents. When the rate is zero, the payment is principal / n,
  rounded to cents.
- Each month: interest = remaining balance × annual rate / 1200, computed exactly and then
  rounded to cents. Principal part = payment − interest. New balance = balance − principal part.
- The **last** month pays off the balance exactly: its payment is
  remaining balance + that month's interest, so the final balance is 0.00.

Output, as CSV:
```
Month,Payment,Interest,Principal,Balance
1,<payment>,<interest>,<principal part>,<new balance>
...
Total interest: <sum of all interest>
Total paid: <sum of all payments>
```
All amounts are printed with exactly two decimals.

Any invalid input (wrong argument count, non-numeric values, principal ≤ 0, negative rate,
months outside 1..600, or months not a whole number) prints `ERROR: invalid input` and
exits with status code 1.
