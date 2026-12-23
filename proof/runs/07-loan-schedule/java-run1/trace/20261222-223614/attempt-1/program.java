import java.io.PrintStream;
import java.math.BigDecimal;
import java.math.BigInteger;
import java.math.RoundingMode;
import java.util.regex.Pattern;

public class LoanAmortizationSchedule {

    private static final Pattern DECIMAL =
            Pattern.compile("[+-]?([0-9]+(\\.[0-9]*)?|\\.[0-9]+)");
    private static final Pattern INTEGER = Pattern.compile("[+-]?[0-9]+");
    private static final BigDecimal TWELVE_HUNDRED = new BigDecimal(1200);
    private static final BigInteger MAX_MONTHS = BigInteger.valueOf(600);

    public static void main(String[] args) {
        String output;
        try {
            output = run(args);
        } catch (IllegalArgumentException e) {
            System.out.print("ERROR: invalid input\n");
            System.out.flush();
            System.exit(1);
            return;
        }
        PrintStream out = System.out;
        out.print(output);
        out.flush();
    }

    private static String run(String[] args) {
        if (args.length != 3) {
            throw new IllegalArgumentException("argument count");
        }
        BigDecimal principal = parseDecimal(args[0]).setScale(2, RoundingMode.HALF_UP);
        BigDecimal rate = parseDecimal(args[1]);
        int months = parseMonths(args[2]);
        if (principal.signum() <= 0 || rate.signum() < 0) {
            throw new IllegalArgumentException("out of range");
        }

        BigDecimal regular = regularPayment(principal, rate, months);
        BigDecimal balance = principal;
        BigDecimal totalInterest = new BigDecimal("0.00");
        BigDecimal totalPaid = new BigDecimal("0.00");

        StringBuilder sb = new StringBuilder();
        sb.append("Month,Payment,Interest,Principal,Balance\n");
        for (int month = 1; month <= months; month++) {
            BigDecimal interest = balance.multiply(rate)
                    .divide(TWELVE_HUNDRED, 2, RoundingMode.HALF_UP);
            BigDecimal payment;
            BigDecimal principalPart;
            if (month == months) {
                principalPart = balance;
                payment = balance.add(interest);
            } else {
                payment = regular;
                principalPart = payment.subtract(interest);
            }
            balance = balance.subtract(principalPart);
            totalInterest = totalInterest.add(interest);
            totalPaid = totalPaid.add(payment);

            sb.append(month).append(',')
              .append(money(payment)).append(',')
              .append(money(interest)).append(',')
              .append(money(principalPart)).append(',')
              .append(money(balance)).append('\n');
        }
        sb.append("Total interest: ").append(money(totalInterest)).append('\n');
        sb.append("Total paid: ").append(money(totalPaid)).append('\n');
        return sb.toString();
    }

    private static BigDecimal regularPayment(BigDecimal principal, BigDecimal rate, int months) {
        if (rate.signum() > 0) {
            double r = rate.doubleValue() / 1200.0;
            // 1 - (1 + r)^(-n), evaluated without cancellation for tiny rates
            double denominator = -Math.expm1(-months * Math.log1p(r));
            double payment = principal.doubleValue() * r / denominator;
            if (Double.isNaN(payment) || Double.isInfinite(payment)) {
                if (r > 1.0) {
                    // Beyond double range: the denominator is effectively 1
                    return principal.multiply(rate)
                            .divide(TWELVE_HUNDRED, 2, RoundingMode.HALF_UP);
                }
            } else if (payment > 0.0) {
                return BigDecimal.valueOf(payment).setScale(2, RoundingMode.HALF_UP);
            }
        }
        // Zero rate, or a rate too small to be represented in double precision
        return principal.divide(new BigDecimal(months), 2, RoundingMode.HALF_UP);
    }

    private static BigDecimal parseDecimal(String text) {
        if (!DECIMAL.matcher(text).matches()) {
            throw new IllegalArgumentException("not a decimal");
        }
        return new BigDecimal(text);
    }

    private static int parseMonths(String text) {
        if (!INTEGER.matcher(text).matches()) {
            throw new IllegalArgumentException("not a whole number");
        }
        BigInteger value = new BigInteger(text);
        if (value.signum() <= 0 || value.compareTo(MAX_MONTHS) > 0) {
            throw new IllegalArgumentException("months out of range");
        }
        return value.intValue();
    }

    private static String money(BigDecimal amount) {
        return amount.setScale(2, RoundingMode.HALF_UP).toPlainString();
    }
}
