package org.jalopesx.web.chat;

import java.util.LinkedHashSet;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** read_url may only open addresses that the user wrote in a message of the conversation. */
public final class UrlGuard {

    private static final Pattern URL = Pattern.compile("https?://[^\\s<>\"'`{}|\\\\^\\[\\]]+", Pattern.CASE_INSENSITIVE);

    private UrlGuard() {
    }

    /** Addresses written in a text; sentence punctuation after them is not part of the address. */
    public static Set<String> addressesIn(String text) {
        Set<String> addresses = new LinkedHashSet<>();
        if (text == null) {
            return addresses;
        }
        Matcher matcher = URL.matcher(text);
        while (matcher.find()) {
            String address = matcher.group();
            while (!address.isEmpty() && ".,;:!?)".indexOf(address.charAt(address.length() - 1)) >= 0) {
                if (address.endsWith(")") && count(address, '(') >= count(address, ')')) {
                    break; // a balanced parenthesis belongs to the address (Wikipedia style)
                }
                address = address.substring(0, address.length() - 1);
            }
            addresses.add(address);
        }
        return addresses;
    }

    /** The exact address must have been written by the user (also accepted without a final "/"). */
    public static boolean isAllowed(String requested, Set<String> written) {
        if (requested == null || requested.isBlank()) {
            return false;
        }
        String address = requested.strip();
        return written.contains(address) || (address.endsWith("/") && written.contains(address.substring(0, address.length() - 1)))
                || written.contains(address + "/");
    }

    private static long count(String text, char c) {
        return text.chars().filter(x -> x == c).count();
    }
}
