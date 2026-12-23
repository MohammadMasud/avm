import java.io.BufferedInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.PrintStream;
import java.math.BigInteger;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

public class WordFrequencyReport {

    private static final int DEFAULT_TOP = 3;

    private static final Set<String> STOP_WORDS = new HashSet<String>(Arrays.asList(
            "the", "a", "an", "and", "or", "of", "to", "in", "is", "it"));

    public static void main(String[] args) {
        int top = DEFAULT_TOP;
        if (args.length > 0) {
            top = parseTop(args[0]);
            if (top < 1) {
                System.err.println("Error: N must be a positive integer, got '" + args[0] + "'");
                System.exit(1);
                return;
            }
        }

        Map<String, Long> counts;
        try {
            counts = countWords(System.in);
        } catch (IOException e) {
            System.err.println("Error: could not read standard input: " + e.getMessage());
            System.exit(1);
            return;
        }

        printReport(counts, top, System.out);
        System.out.flush();
    }

    /** Returns the parsed value (capped at Integer.MAX_VALUE), or -1 if it is not a positive integer. */
    private static int parseTop(String text) {
        if (!text.matches("[0-9]+")) {
            return -1;
        }
        BigInteger value = new BigInteger(text);
        if (value.signum() <= 0) {
            return -1;
        }
        return value.min(BigInteger.valueOf(Integer.MAX_VALUE)).intValue();
    }

    /**
     * Reads raw bytes: in UTF-8 and single-byte ASCII supersets, every byte of a
     * non-ASCII character is outside the ASCII letter range, so it acts as a separator.
     */
    private static Map<String, Long> countWords(InputStream source) throws IOException {
        Map<String, Long> counts = new HashMap<String, Long>();
        InputStream in = new BufferedInputStream(source);
        StringBuilder word = new StringBuilder();
        int b;
        while ((b = in.read()) != -1) {
            if (b >= 'a' && b <= 'z') {
                word.append((char) b);
            } else if (b >= 'A' && b <= 'Z') {
                word.append((char) (b - 'A' + 'a'));
            } else {
                addWord(counts, word);
            }
        }
        addWord(counts, word);
        return counts;
    }

    private static void addWord(Map<String, Long> counts, StringBuilder word) {
        if (word.length() == 0) {
            return;
        }
        String text = word.toString();
        word.setLength(0);
        if (!STOP_WORDS.contains(text)) {
            counts.merge(text, 1L, Long::sum);
        }
    }

    private static void printReport(Map<String, Long> counts, int top, PrintStream out) {
        if (counts.isEmpty()) {
            out.print("No words found.\n");
            return;
        }

        long total = 0;
        for (long count : counts.values()) {
            total += count;
        }

        List<Map.Entry<String, Long>> entries =
                new ArrayList<Map.Entry<String, Long>>(counts.entrySet());
        entries.sort((x, y) -> {
            int byCount = Long.compare(y.getValue(), x.getValue());
            return byCount != 0 ? byCount : x.getKey().compareTo(y.getKey());
        });

        StringBuilder report = new StringBuilder();
        report.append("Total words: ").append(total)
                .append(", distinct: ").append(entries.size()).append('\n');
        int limit = Math.min(top, entries.size());
        for (int i = 0; i < limit; i++) {
            Map.Entry<String, Long> entry = entries.get(i);
            report.append(i + 1).append(". ").append(entry.getKey())
                    .append(" (").append(entry.getValue()).append(")\n");
        }
        out.print(report);
    }
}
