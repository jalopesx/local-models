package org.jalopesx.web.security;

import java.util.Collection;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

import org.jalopesx.web.audit.ApiAuditFilter;
import org.jalopesx.web.audit.AuditService;
import org.jalopesx.web.backup.MaintenanceMode;
import org.jalopesx.web.config.LocalModelsProperties;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.HttpMethod;
import org.springframework.http.HttpStatus;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.core.GrantedAuthority;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.authority.mapping.GrantedAuthoritiesMapper;
import org.springframework.security.oauth2.client.AuthorizedClientServiceOAuth2AuthorizedClientManager;
import org.springframework.security.oauth2.client.InMemoryOAuth2AuthorizedClientService;
import org.springframework.security.oauth2.client.OAuth2AuthorizedClientManager;
import org.springframework.security.oauth2.client.OAuth2AuthorizedClientProviderBuilder;
import org.springframework.security.oauth2.client.OAuth2AuthorizedClientService;
import org.springframework.security.oauth2.client.oidc.web.logout.OidcClientInitiatedLogoutSuccessHandler;
import org.springframework.security.oauth2.client.registration.ClientRegistration;
import org.springframework.security.oauth2.client.registration.ClientRegistrationRepository;
import org.springframework.security.oauth2.client.registration.InMemoryClientRegistrationRepository;
import org.springframework.security.oauth2.client.web.AuthenticatedPrincipalOAuth2AuthorizedClientRepository;
import org.springframework.security.oauth2.client.web.OAuth2AuthorizedClientRepository;
import org.springframework.security.oauth2.core.AuthorizationGrantType;
import org.springframework.security.oauth2.core.ClientAuthenticationMethod;
import org.springframework.security.oauth2.core.oidc.user.OidcUserAuthority;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.security.web.access.ExceptionTranslationFilter;
import org.springframework.security.web.access.intercept.AuthorizationFilter;
import org.springframework.security.web.authentication.HttpStatusEntryPoint;
import org.springframework.security.web.servlet.util.matcher.PathPatternRequestMatcher;

/**
 * Backend-for-Frontend security: OpenID Connect login against the auth-server (Keycloak), session on the server, tokens never sent to the
 * browser, CSRF protection for the single-page application, realm roles mapped to ROLE_user / ROLE_administrator.
 */
@Configuration
public class SecurityConfig {

    public static final String REGISTRATION_ID = "keycloak";

    @Bean
    SecurityFilterChain securityFilterChain(HttpSecurity http, ClientRegistrationRepository registrations, AuditService audit, MaintenanceMode maintenance)
            throws Exception {
        http.authorizeHttpRequests(requests -> requests
                .requestMatchers("/actuator/health", "/health", "/error", "/favicon.ico").permitAll()
                .requestMatchers("/api/admin/**").hasRole("administrator")
                .requestMatchers(HttpMethod.GET, "/api/knowledge/**").hasRole("user")
                .requestMatchers("/api/knowledge/**").hasRole("administrator")
                .requestMatchers("/api/**").hasRole("user")
                .anyRequest().authenticated());
        http.oauth2Login(login -> login
                .userInfoEndpoint(userInfo -> userInfo.userAuthoritiesMapper(realmRolesMapper()))
                .successHandler(new AuditingLoginHandlers.Success(audit))
                .failureHandler(new AuditingLoginHandlers.Failure(audit)));
        OidcClientInitiatedLogoutSuccessHandler logoutSuccess = new OidcClientInitiatedLogoutSuccessHandler(registrations);
        logoutSuccess.setPostLogoutRedirectUri("{baseUrl}/");
        http.logout(logout -> logout.addLogoutHandler(new AuditingLoginHandlers.Logout(audit)).logoutSuccessHandler(logoutSuccess));
        // The REST API answers 401 instead of redirecting to the login page.
        http.exceptionHandling(exceptions -> exceptions.defaultAuthenticationEntryPointFor(new HttpStatusEntryPoint(HttpStatus.UNAUTHORIZED),
                PathPatternRequestMatcher.withDefaults().matcher("/api/**")));
        http.csrf(csrf -> csrf.spa());
        http.headers(headers -> headers.contentSecurityPolicy(csp -> csp.policyDirectives(
                "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'; form-action 'self'")));
        http.addFilterAfter(new MaintenanceFilter(maintenance), AuthorizationFilter.class);
        // Before the exception handling, so that refused requests (401, 403) are audited too.
        http.addFilterBefore(new ApiAuditFilter(audit), ExceptionTranslationFilter.class);
        return http.build();
    }

    /** Built here (no discovery): the browser and the pods reach the auth-server at different addresses. */
    @Bean
    ClientRegistrationRepository clientRegistrationRepository(LocalModelsProperties properties) {
        LocalModelsProperties.Oidc oidc = properties.oidc();
        String browser = oidc.browserUrl();
        String internal = oidc.internalUrl();
        ClientRegistration registration = ClientRegistration.withRegistrationId(REGISTRATION_ID)
                .clientId(oidc.clientId())
                .clientSecret(oidc.clientSecret())
                .clientAuthenticationMethod(ClientAuthenticationMethod.CLIENT_SECRET_BASIC)
                .authorizationGrantType(AuthorizationGrantType.AUTHORIZATION_CODE)
                .redirectUri("{baseUrl}/login/oauth2/code/{registrationId}")
                .scope("openid", "profile")
                .issuerUri(browser)
                .authorizationUri(browser + "/protocol/openid-connect/auth")
                .tokenUri(internal + "/protocol/openid-connect/token")
                .jwkSetUri(internal + "/protocol/openid-connect/certs")
                .userInfoUri(internal + "/protocol/openid-connect/userinfo")
                .userNameAttributeName("preferred_username")
                .providerConfigurationMetadata(Map.of("end_session_endpoint", browser + "/protocol/openid-connect/logout"))
                .clientName("Local Models")
                .build();
        return new InMemoryClientRegistrationRepository(registration);
    }

    @Bean
    OAuth2AuthorizedClientService authorizedClientService(ClientRegistrationRepository registrations) {
        return new InMemoryOAuth2AuthorizedClientService(registrations);
    }

    @Bean
    OAuth2AuthorizedClientRepository authorizedClientRepository(OAuth2AuthorizedClientService service) {
        return new AuthenticatedPrincipalOAuth2AuthorizedClientRepository(service);
    }

    /** Gives a valid access token of the user, refreshing it when needed; also usable outside the request thread (chat streams). */
    @Bean
    OAuth2AuthorizedClientManager authorizedClientManager(ClientRegistrationRepository registrations, OAuth2AuthorizedClientService service) {
        AuthorizedClientServiceOAuth2AuthorizedClientManager manager = new AuthorizedClientServiceOAuth2AuthorizedClientManager(registrations, service);
        manager.setAuthorizedClientProvider(OAuth2AuthorizedClientProviderBuilder.builder().authorizationCode().refreshToken().build());
        return manager;
    }

    /** Realm roles (claim realm_access.roles of the ID token) become ROLE_user and ROLE_administrator. */
    static GrantedAuthoritiesMapper realmRolesMapper() {
        return authorities -> {
            Set<GrantedAuthority> mapped = new HashSet<>();
            for (GrantedAuthority authority : authorities) {
                if (authority instanceof OidcUserAuthority oidc) {
                    Object realmAccess = oidc.getIdToken().getClaims().get("realm_access");
                    if (realmAccess instanceof Map<?, ?> map && map.get("roles") instanceof Collection<?> roles) {
                        for (Object role : roles) {
                            if ("user".equals(role) || "administrator".equals(role)) {
                                mapped.add(new SimpleGrantedAuthority("ROLE_" + role));
                            }
                        }
                    }
                }
            }
            return List.copyOf(mapped);
        };
    }
}
