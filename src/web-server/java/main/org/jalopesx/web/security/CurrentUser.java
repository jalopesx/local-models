package org.jalopesx.web.security;

import java.util.Set;
import java.util.stream.Collectors;

import org.springframework.security.core.Authentication;
import org.springframework.security.core.GrantedAuthority;

/** The signed-in user: name (Keycloak preferred_username) and profile. */
public record CurrentUser(String name, boolean administrator) {

    public static final String ROLE_USER = "ROLE_user";
    public static final String ROLE_ADMINISTRATOR = "ROLE_administrator";

    public static CurrentUser of(Authentication authentication) {
        Set<String> roles = authentication.getAuthorities().stream().map(GrantedAuthority::getAuthority).collect(Collectors.toSet());
        return new CurrentUser(authentication.getName(), roles.contains(ROLE_ADMINISTRATOR));
    }

    public String profile() {
        return administrator ? "administrator" : "user";
    }
}
