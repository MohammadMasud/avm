import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.io.Writer;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;

public class PasswordPolicyChecker {

    private static final int MIN_LENGTH = 8;

    public static void main(String[] args) throws IOException {
        BufferedReader in = new BufferedReader(
                new InputStreamReader(System.in, StandardCharsets.UTF_8));
        Writer out = new BufferedWriter(
                new OutputStreamWriter(System.out, StandardCharsets.UTF_8));

        long accepted = 0;
        long rejected = 0;
        String password;
        while ((password = readLine(in)) != null) {
            if (password.isEmpty()) {
                continue;
            }
            List<String> reasons = check(password);
            out.write(password);
            if (reasons.isEmpty()) {
                accepted++;
                out.write(": OK\n");
            } else {
                rejected++;
                out.write(": REJECTED (" + String.join(", ", reasons) + ")\n");
            }
        }
        out.write("Summary: " + accepted + " accepted, " + rejected + " rejected\n");
        out.flush();
    }

    /**
     * Reads a line terminated by \n or \r\n. Unlike BufferedReader.readLine,
     * a lone \r is kept as part of the line. Returns null at end of input.
     */
    private static String readLine(BufferedReader in) throws IOException {
        StringBuilder sb = new StringBuilder();
        int c;
        while ((c = in.read()) != -1) {
            if (c == '\n') {
                int last = sb.length() - 1;
                if (last >= 0 && sb.charAt(last) == '\r') {
                    sb.setLength(last);
                }
                return sb.toString();
            }
            sb.append((char) c);
        }
        return sb.length() == 0 ? null : sb.toString();
    }

    private static List<String> check(String password) {
        boolean upper = false;
        boolean lower = false;
        boolean digit = false;
        boolean symbol = false;
        for (int i = 0; i < password.length(); i++) {
            char c = password.charAt(i);
            if (c >= 'A' && c <= 'Z') {
                upper = true;
            } else if (c >= 'a' && c <= 'z') {
                lower = true;
            } else if (c >= '0' && c <= '9') {
                digit = true;
            } else {
                symbol = true;
            }
        }

        List<String> reasons = new ArrayList<>();
        if (password.codePointCount(0, password.length()) < MIN_LENGTH) {
            reasons.add("too short");
        }
        if (!upper) {
            reasons.add("no uppercase");
        }
        if (!lower) {
            reasons.add("no lowercase");
        }
        if (!digit) {
            reasons.add("no digit");
        }
        if (!symbol) {
            reasons.add("no symbol");
        }
        return reasons;
    }
}
