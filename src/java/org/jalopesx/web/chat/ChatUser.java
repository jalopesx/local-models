package org.jalopesx.web.chat;

import java.util.function.Supplier;

/** Who is chatting: name and profile (audit), access token for the mcp-server, client address. */
public record ChatUser(String name, String profile, Supplier<String> accessToken, String clientIp) {
}
