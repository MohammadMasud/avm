import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.io.PrintWriter;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.nio.charset.StandardCharsets;
import java.util.Map;
import java.util.TreeMap;
import java.util.regex.Pattern;

public class BankLedger {
    private static final String INVALID_COMMAND = "Error: invalid command";
    private static final String INVALID_AMOUNT = "Error: amount must be positive";
    private static final Pattern AMOUNT = Pattern.compile("\\+?([0-9]+(\\.[0-9]{0,2})?|\\.[0-9]{1,2})");

    private final Map<String, BigDecimal> accounts = new TreeMap<>();

    public static void main(String[] args) throws IOException {
        BufferedReader in = new BufferedReader(
                new InputStreamReader(System.in, StandardCharsets.UTF_8));
        PrintWriter out = new PrintWriter(
                new OutputStreamWriter(System.out, StandardCharsets.UTF_8));
        BankLedger ledger = new BankLedger();
        String line;
        while ((line = in.readLine()) != null) {
            if (line.trim().isEmpty()) {
                continue;
            }
            out.print(ledger.process(line) + "\n");
        }
        out.print("--- Final balances ---\n");
        for (Map.Entry<String, BigDecimal> e : ledger.accounts.entrySet()) {
            out.print(e.getKey() + ": " + format(e.getValue()) + "\n");
        }
        out.flush();
    }

    private String process(String line) {
        String[] words = line.split(" ", -1);
        for (String word : words) {
            if (word.isEmpty()) {
                return INVALID_COMMAND;
            }
        }
        int expected;
        switch (words[0]) {
            case "OPEN":
            case "DEPOSIT":
            case "WITHDRAW":
                expected = 3;
                break;
            case "TRANSFER":
                expected = 4;
                break;
            case "BALANCE":
                expected = 2;
                break;
            default:
                return INVALID_COMMAND;
        }
        if (words.length != expected) {
            return INVALID_COMMAND;
        }
        switch (words[0]) {
            case "OPEN":
                return open(words[1], words[2]);
            case "DEPOSIT":
                return deposit(words[1], words[2]);
            case "WITHDRAW":
                return withdraw(words[1], words[2]);
            case "TRANSFER":
                return transfer(words[1], words[2], words[3]);
            default:
                return balance(words[1]);
        }
    }

    private String open(String account, String amountText) {
        if (accounts.containsKey(account)) {
            return "Error: account " + account + " already exists";
        }
        BigDecimal amount = parseAmount(amountText);
        if (amount == null) {
            return INVALID_AMOUNT;
        }
        accounts.put(account, amount);
        return "Opened " + account + " with " + format(amount);
    }

    private String deposit(String account, String amountText) {
        if (!accounts.containsKey(account)) {
            return unknown(account);
        }
        BigDecimal amount = parseAmount(amountText);
        if (amount == null) {
            return INVALID_AMOUNT;
        }
        BigDecimal updated = accounts.get(account).add(amount);
        accounts.put(account, updated);
        return "Deposited " + format(amount) + " to " + account
                + ". Balance: " + format(updated);
    }

    private String withdraw(String account, String amountText) {
        if (!accounts.containsKey(account)) {
            return unknown(account);
        }
        BigDecimal amount = parseAmount(amountText);
        if (amount == null) {
            return INVALID_AMOUNT;
        }
        BigDecimal current = accounts.get(account);
        if (amount.compareTo(current) > 0) {
            return insufficient(account);
        }
        BigDecimal updated = current.subtract(amount);
        accounts.put(account, updated);
        return "Withdrew " + format(amount) + " from " + account
                + ". Balance: " + format(updated);
    }

    private String transfer(String from, String to, String amountText) {
        if (!accounts.containsKey(from)) {
            return unknown(from);
        }
        if (!accounts.containsKey(to)) {
            return unknown(to);
        }
        BigDecimal amount = parseAmount(amountText);
        if (amount == null) {
            return INVALID_AMOUNT;
        }
        if (amount.compareTo(accounts.get(from)) > 0) {
            return insufficient(from);
        }
        // Sequential updates keep a self-transfer balance unchanged.
        accounts.put(from, accounts.get(from).subtract(amount));
        accounts.put(to, accounts.get(to).add(amount));
        return "Transferred " + format(amount) + " from " + from + " to " + to;
    }

    private String balance(String account) {
        if (!accounts.containsKey(account)) {
            return unknown(account);
        }
        return account + ": " + format(accounts.get(account));
    }

    private static String unknown(String account) {
        return "Error: unknown account " + account;
    }

    private static String insufficient(String account) {
        return "Error: insufficient funds in " + account;
    }

    /** Returns the amount with scale 2, or null if it is invalid or not positive. */
    private static BigDecimal parseAmount(String text) {
        if (!AMOUNT.matcher(text).matches()) {
            return null;
        }
        BigDecimal value = new BigDecimal(text);
        if (value.signum() <= 0) {
            return null;
        }
        return value.setScale(2, RoundingMode.UNNECESSARY);
    }

    private static String format(BigDecimal value) {
        return value.setScale(2, RoundingMode.UNNECESSARY).toPlainString();
    }
}
