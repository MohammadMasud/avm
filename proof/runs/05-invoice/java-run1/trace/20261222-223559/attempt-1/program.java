import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.io.PrintWriter;
import java.math.BigDecimal;
import java.math.BigInteger;
import java.math.RoundingMode;
import java.nio.charset.StandardCharsets;
import java.util.regex.Pattern;

public class InvoiceCalculator {

    private static final Pattern QUANTITY = Pattern.compile("\\+?[0-9]+");
    private static final Pattern PRICE = Pattern.compile("\\+?([0-9]+(\\.[0-9]*)?|\\.[0-9]+)");

    private static final BigDecimal DISCOUNT_THRESHOLD = new BigDecimal("500.00");
    private static final BigDecimal DISCOUNT_RATE = new BigDecimal("0.10");
    private static final BigDecimal TAX_RATE = new BigDecimal("0.0825");

    public static void main(String[] args) throws IOException {
        BufferedReader in = new BufferedReader(
                new InputStreamReader(System.in, StandardCharsets.UTF_8));
        PrintWriter out = new PrintWriter(
                new OutputStreamWriter(System.out, StandardCharsets.UTF_8));

        BigDecimal subtotal = cents(BigDecimal.ZERO);
        String row;
        while ((row = in.readLine()) != null) {
            if (row.trim().isEmpty()) {
                continue;
            }
            OrderLine line = OrderLine.parse(row);
            if (line == null) {
                out.print("Invalid line: " + row + "\n");
                continue;
            }
            BigDecimal lineTotal = cents(line.unitPrice.multiply(new BigDecimal(line.quantity)));
            subtotal = subtotal.add(lineTotal);
            out.print(line.name + " x" + line.quantity + " @ " + format(line.unitPrice)
                    + " = " + format(lineTotal) + "\n");
        }

        BigDecimal discount = subtotal.compareTo(DISCOUNT_THRESHOLD) >= 0
                ? cents(subtotal.multiply(DISCOUNT_RATE))
                : cents(BigDecimal.ZERO);
        BigDecimal taxable = subtotal.subtract(discount);
        BigDecimal tax = cents(taxable.multiply(TAX_RATE));
        BigDecimal total = cents(taxable.add(tax));

        out.print("Subtotal: " + format(subtotal) + "\n");
        out.print("Discount: " + format(discount) + "\n");
        out.print("Tax: " + format(tax) + "\n");
        out.print("Total: " + format(total) + "\n");
        out.flush();
    }

    private static BigDecimal cents(BigDecimal value) {
        return value.setScale(2, RoundingMode.HALF_UP);
    }

    private static String format(BigDecimal value) {
        return cents(value).toPlainString();
    }

    private static final class OrderLine {
        final String name;
        final BigInteger quantity;
        final BigDecimal unitPrice;

        private OrderLine(String name, BigInteger quantity, BigDecimal unitPrice) {
            this.name = name;
            this.quantity = quantity;
            this.unitPrice = unitPrice;
        }

        /** Returns the parsed order line, or null when the row is malformed. */
        static OrderLine parse(String row) {
            String[] fields = row.split(";", -1);
            if (fields.length != 3) {
                return null;
            }
            String name = fields[0].trim();
            String quantityText = fields[1].trim();
            String priceText = fields[2].trim();
            if (!QUANTITY.matcher(quantityText).matches()
                    || !PRICE.matcher(priceText).matches()) {
                return null;
            }
            BigInteger quantity = new BigInteger(quantityText);
            if (quantity.signum() <= 0) {
                return null;
            }
            return new OrderLine(name, quantity, new BigDecimal(priceText));
        }
    }
}
