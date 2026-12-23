import java.math.BigDecimal;
import java.math.RoundingMode;

public class ParcelShippingCost {

    private static final BigDecimal MAX_WEIGHT = new BigDecimal("30");

    public static void main(String[] args) {
        if (args.length != 2) {
            fail("ERROR: usage: <weight> <zone>");
            return;
        }

        BigDecimal weight;
        try {
            weight = new BigDecimal(args[0]);
        } catch (NumberFormatException e) {
            fail("ERROR: invalid weight");
            return;
        }
        if (weight.signum() <= 0) {
            fail("ERROR: invalid weight");
            return;
        }
        if (weight.compareTo(MAX_WEIGHT) > 0) {
            fail("ERROR: parcel too heavy (max 30 kg)");
            return;
        }

        String zone = args[1];
        BigDecimal base;
        BigDecimal rate;
        if (zone.equals("A") || zone.equals("a")) {
            base = new BigDecimal("5.00");
            rate = new BigDecimal("1.50");
        } else if (zone.equals("B") || zone.equals("b")) {
            base = new BigDecimal("8.00");
            rate = new BigDecimal("2.25");
        } else if (zone.equals("C") || zone.equals("c")) {
            base = new BigDecimal("12.00");
            rate = new BigDecimal("3.00");
        } else {
            fail("ERROR: unknown zone " + zone);
            return;
        }

        // Weights up to 1 kg are handled directly, which also avoids rescaling extremely small values.
        int billableKg = weight.compareTo(BigDecimal.ONE) <= 0
                ? 1
                : weight.setScale(0, RoundingMode.CEILING).intValueExact();

        BigDecimal cost = base.add(rate.multiply(BigDecimal.valueOf(billableKg - 1L)));
        System.out.println("Shipping cost: $" + cost.setScale(2, RoundingMode.UNNECESSARY).toPlainString());
    }

    private static void fail(String message) {
        System.out.println(message);
        System.out.flush();
        System.exit(1);
    }
}
