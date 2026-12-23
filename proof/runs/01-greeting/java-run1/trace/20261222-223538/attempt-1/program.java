public class Greeting {

    public static void main(String[] args) {
        String name = strip(String.join(" ", args));
        if (name.isEmpty()) {
            name = "stranger";
        }
        System.out.print("Hello, " + name + "! Welcome to AVM.\n");
        System.out.flush();
    }

    private static String strip(String s) {
        int start = 0;
        int end = s.length();
        while (start < end && isBlank(s.charAt(start))) {
            start++;
        }
        while (end > start && isBlank(s.charAt(end - 1))) {
            end--;
        }
        return s.substring(start, end);
    }

    private static boolean isBlank(char c) {
        return Character.isWhitespace(c) || Character.isSpaceChar(c);
    }
}
