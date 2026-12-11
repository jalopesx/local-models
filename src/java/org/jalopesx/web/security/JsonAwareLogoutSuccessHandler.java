package org.jalopesx.web.security;

import java.io.IOException;
import java.util.Map;

import org.springframework.http.MediaType;
import org.springframework.security.core.Authentication;
import org.springframework.security.oauth2.client.oidc.web.logout.OidcClientInitiatedLogoutSuccessHandler;
import org.springframework.security.oauth2.client.registration.ClientRegistrationRepository;

import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import tools.jackson.databind.json.JsonMapper;

/**
 * Logout of the single-page application: the session is ended by a POST from JavaScript (with the CSRF header), which cannot follow the redirect to the
 * auth-server. A request that accepts JSON therefore gets the auth-server logout address ({"redirectUrl": ...}) and the browser goes there; any other
 * request is redirected as usual.
 */
public class JsonAwareLogoutSuccessHandler extends OidcClientInitiatedLogoutSuccessHandler {

    private final JsonMapper _json = JsonMapper.builder().build();

    public JsonAwareLogoutSuccessHandler(ClientRegistrationRepository registrations) {
        super(registrations);
    }

    @Override
    public void onLogoutSuccess(HttpServletRequest request, HttpServletResponse response, Authentication authentication) throws IOException, ServletException {
        String accept = request.getHeader("Accept");
        if (accept == null || !accept.contains(MediaType.APPLICATION_JSON_VALUE)) {
            super.onLogoutSuccess(request, response, authentication);
            return;
        }
        String target = determineTargetUrl(request, response, authentication);
        response.setStatus(HttpServletResponse.SC_OK);
        response.setContentType(MediaType.APPLICATION_JSON_VALUE);
        response.getWriter().write(_json.writeValueAsString(Map.of("redirectUrl", target)));
    }
}
