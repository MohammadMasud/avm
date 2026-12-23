import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.io.PrintWriter;
import java.math.BigDecimal;
import java.math.BigInteger;
import java.nio.charset.StandardCharsets;
import java.util.ArrayDeque;
import java.util.Deque;
import java.util.Map;
import java.util.TreeMap;
import java.util.regex.Pattern;

public class FifoInventoryTracker {

    private static final Pattern QUANTITY = Pattern.compile("[0-9]+");
    private static final Pattern AMOUNT = Pattern.compile("[0-9]+(\\.[0-9]{1,2})?");

    private static final class Lot {
        private BigInteger units;
        private final BigDecimal unitCost;

        Lot(BigInteger units, BigDecimal unitCost) {
            this.units = units;
            this.unitCost = unitCost;
        }
    }

    private static final class Stock {
        private final Deque<Lot> lots = new ArrayDeque<>();
        private BigInteger units = BigInteger.ZERO;

        void add(BigInteger quantity, BigDecimal unitCost) {
            lots.addLast(new Lot(quantity, unitCost));
            units = units.add(quantity);
        }

        /** Removes units from the oldest lots first and returns their total cost. */
        BigDecimal remove(BigInteger quantity) {
            BigDecimal cost = BigDecimal.ZERO;
            BigInteger remaining = quantity;
            while (remaining.signum() > 0) {
                Lot lot = lots.peekFirst();
                BigInteger taken = remaining.min(lot.units);
                cost = cost.add(lot.unitCost.multiply(new BigDecimal(taken)));
                lot.units = lot.units.subtract(taken);
                remaining = remaining.subtract(taken);
                if (lot.units.signum() == 0) {
                    lots.removeFirst();
                }
            }
            units = units.subtract(quantity);
            return cost;
        }

        BigDecimal value() {
            BigDecimal total = BigDecimal.ZERO;
            for (Lot lot : lots) {
                total = total.add(lot.unitCost.multiply(new BigDecimal(lot.units)));
            }
            return total;
        }
    }

    private final Map<String, Stock> inventory = new TreeMap<>();
    private BigDecimal totalProfit = BigDecimal.ZERO;

    private static String money(BigDecimal amount) {
        return amount.setScale(2).toPlainString();
    }

    private String process(String line) {
        String[] fields = line.trim().split("\\s+");
        if (fields.length != 4
                || !(fields[0].equals("BUY") || fields[0].equals("SELL"))
                || !QUANTITY.matcher(fields[2]).matches()
                || !AMOUNT.matcher(fields[3]).matches()) {
            return "INVALID " + line;
        }
        BigInteger quantity = new BigInteger(fields[2]);
        if (quantity.signum() == 0) {
            return "INVALID " + line;
        }
        BigDecimal amount = new BigDecimal(fields[3]);
        String sku = fields[1];
        return fields[0].equals("BUY")
                ? buy(sku, quantity, amount)
                : sell(sku, quantity, amount);
    }

    private String buy(String sku, BigInteger quantity, BigDecimal unitCost) {
        Stock stock = inventory.get(sku);
        if (stock == null) {
            stock = new Stock();
            inventory.put(sku, stock);
        }
        stock.add(quantity, unitCost);
        return "BOUGHT " + sku + " " + quantity + " @ " + money(unitCost);
    }

    private String sell(String sku, BigInteger quantity, BigDecimal unitPrice) {
        Stock stock = inventory.get(sku);
        BigInteger available = stock == null ? BigInteger.ZERO : stock.units;
        if (available.compareTo(quantity) < 0) {
            return "REJECTED " + sku + ": only " + available + " in stock";
        }
        BigDecimal revenue = unitPrice.multiply(new BigDecimal(quantity));
        BigDecimal cost = stock.remove(quantity);
        BigDecimal profit = revenue.subtract(cost);
        totalProfit = totalProfit.add(profit);
        return "SOLD " + sku + " " + quantity
                + " revenue=" + money(revenue)
                + " cost=" + money(cost)
                + " profit=" + money(profit);
    }

    private void run(BufferedReader in, PrintWriter out) throws IOException {
        String line;
        while ((line = in.readLine()) != null) {
            if (line.trim().isEmpty()) {
                continue;
            }
            out.print(process(line) + "\n");
        }
        out.print("INVENTORY\n");
        for (Map.Entry<String, Stock> entry : inventory.entrySet()) {
            Stock stock = entry.getValue();
            out.print(entry.getKey() + ": " + stock.units + " units, value "
                    + money(stock.value()) + "\n");
        }
        out.print("TOTAL PROFIT: " + money(totalProfit) + "\n");
        out.flush();
    }

    public static void main(String[] args) throws IOException {
        BufferedReader in = new BufferedReader(
                new InputStreamReader(System.in, StandardCharsets.UTF_8));
        PrintWriter out = new PrintWriter(
                new OutputStreamWriter(System.out, StandardCharsets.UTF_8));
        new FifoInventoryTracker().run(in, out);
    }
}
