package org.jalopesx.web.security;

import org.springframework.security.core.Authentication;
import org.springframework.security.oauth2.client.OAuth2AuthorizeRequest;
import org.springframework.security.oauth2.client.OAuth2AuthorizedClient;
import org.springframework.security.oauth2.client.OAuth2AuthorizedClientManager;
import org.springframework.stereotype.Component;

/** The user's access token, sent to the mcp-server on every call (refreshed when it expires). */
@Component
public class AccessTokens {

    private final OAuth2AuthorizedClientManager _manager;

    public AccessTokens(OAuth2AuthorizedClientManager manager) {
        _manager = manager;
    }

    public String accessToken(Authentication authentication) {
        OAuth2AuthorizedClient client = _manager.authorize(OAuth2AuthorizeRequest.withClientRegistrationId(SecurityConfig.REGISTRATION_ID).principal(authentication).build());
        if (client == null) {
            throw new IllegalStateException("no access token for " + authentication.getName() + ": sign in again");
        }
        return client.getAccessToken().getTokenValue();
    }
}
