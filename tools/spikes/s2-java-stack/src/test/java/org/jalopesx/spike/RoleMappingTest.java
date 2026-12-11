package org.jalopesx.spike;

import static org.junit.jupiter.api.Assertions.assertTrue;

import java.time.Instant;
import java.util.List;
import java.util.Map;

import org.junit.jupiter.api.Test;
import org.springframework.security.core.GrantedAuthority;
import org.springframework.security.oauth2.core.oidc.OidcIdToken;
import org.springframework.security.oauth2.core.oidc.user.OidcUserAuthority;

/** JUnit 5 check that realm roles become ROLE_* authorities. */
class RoleMappingTest {

    @Test
    void mapsRealmRoles() {
        OidcIdToken token = new OidcIdToken("t", Instant.now(), Instant.now().plusSeconds(60), Map.of("sub", "1", "realm_access", Map.of("roles", List.of("user", "administrator"))));
        var mapped = new SecurityConfig().realmRolesMapper().mapAuthorities(List.of(new OidcUserAuthority(token)));
        List<String> names = mapped.stream().map(GrantedAuthority::getAuthority).toList();
        assertTrue(names.contains("ROLE_administrator"));
        assertTrue(names.contains("ROLE_user"));
    }
}
