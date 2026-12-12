package org.jalopesx.web.chat;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.Set;

import org.junit.jupiter.api.Test;

class UrlGuardTest {

    @Test
    void findsAddressesWithoutSentencePunctuation() {
        assertEquals(Set.of("https://example.org/a", "http://test.example/b?x=1"), UrlGuard.addressesIn("See https://example.org/a, and http://test.example/b?x=1."));
        assertEquals(Set.of("https://en.wikipedia.org/wiki/Lisbon_(city)"), UrlGuard.addressesIn("(https://en.wikipedia.org/wiki/Lisbon_(city))"));
        assertTrue(UrlGuard.addressesIn("no address here, only example.org").isEmpty());
        assertTrue(UrlGuard.addressesIn(null).isEmpty());
    }

    @Test
    void allowsOnlyAddressesTheUserWrote() {
        Set<String> written = UrlGuard.addressesIn("Read https://example.org/a and https://example.org/b/");
        assertTrue(UrlGuard.isAllowed("https://example.org/a", written));
        assertTrue(UrlGuard.isAllowed("https://example.org/a/", written));
        assertTrue(UrlGuard.isAllowed("https://example.org/b", written));
        assertFalse(UrlGuard.isAllowed("https://example.org/c", written));
        assertFalse(UrlGuard.isAllowed("https://example.org/a?leak=1", written));
        assertFalse(UrlGuard.isAllowed("http://example.org/a", written), "a different scheme is a different address");
        assertFalse(UrlGuard.isAllowed("", written));
        assertFalse(UrlGuard.isAllowed(null, written));
    }
}
