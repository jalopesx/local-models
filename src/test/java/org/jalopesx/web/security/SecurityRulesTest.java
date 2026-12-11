package org.jalopesx.web.security;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyInt;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.ArgumentMatchers.isNull;
import static org.mockito.Mockito.atLeastOnce;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.csrf;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.oidcLogin;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.delete;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.forwardedUrl;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.util.List;

import org.jalopesx.web.audit.AuditService;
import org.jalopesx.web.audit.HousekeepingService;
import org.jalopesx.web.backup.BackupService;
import org.jalopesx.web.backup.KubernetesJobs;
import org.jalopesx.web.backup.MaintenanceMode;
import org.jalopesx.web.chat.ChatStore;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.OidcLoginRequestPostProcessor;
import org.springframework.test.context.TestPropertySource;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;

/** Role checks on every endpoint, CSRF protection, maintenance mode and the API audit log (no database: the stores are mocked). */
@SpringBootTest
@AutoConfigureMockMvc
@TestPropertySource(properties = {"spring.autoconfigure.exclude=org.springframework.boot.jdbc.autoconfigure.DataSourceAutoConfiguration,"
        + "org.springframework.boot.flyway.autoconfigure.FlywayAutoConfiguration", "local-models.mcp.url=http://127.0.0.1:9", "local-models.oidc.client-secret=test"})
class SecurityRulesTest {

    @Autowired
    private MockMvc _mvc;
    @Autowired
    private MaintenanceMode _maintenance;
    @Autowired
    private org.springframework.security.oauth2.client.registration.ClientRegistrationRepository _registrations;
    @MockitoBean
    private JdbcClient _jdbc;
    @MockitoBean
    private ChatStore _store;
    @MockitoBean
    private AuditService _audit;
    @MockitoBean
    private BackupService _backups;
    @MockitoBean
    private HousekeepingService _housekeeping;
    @MockitoBean
    private KubernetesJobs _jobs;
    @MockitoBean
    private AccessTokens _tokens;

    @AfterEach
    void leaveMaintenance() {
        _maintenance.leave();
    }

    private static OidcLoginRequestPostProcessor user() {
        return oidcLogin().idToken(token -> token.subject("ana")).authorities(new SimpleGrantedAuthority(CurrentUser.ROLE_USER));
    }

    private static OidcLoginRequestPostProcessor admin() {
        return oidcLogin().idToken(token -> token.subject("root"))
                .authorities(new SimpleGrantedAuthority(CurrentUser.ROLE_USER), new SimpleGrantedAuthority(CurrentUser.ROLE_ADMINISTRATOR));
    }

    /** Signed in but without any of the application's roles. */
    private static OidcLoginRequestPostProcessor noRole() {
        return oidcLogin().idToken(token -> token.subject("guest")).authorities(List.of());
    }

    @Test
    void anonymousRequestsAreRefused() throws Exception {
        _mvc.perform(get("/api/me")).andExpect(status().isUnauthorized());
        _mvc.perform(get("/api/conversations")).andExpect(status().isUnauthorized());
        _mvc.perform(get("/").accept(MediaType.TEXT_HTML)).andExpect(status().is3xxRedirection()).andExpect(header().string("Location", "/oauth2/authorization/keycloak"));
        _mvc.perform(get("/health")).andExpect(status().isOk());
    }

    @Test
    void userWithoutRoleIsRefused() throws Exception {
        _mvc.perform(get("/api/conversations").with(noRole())).andExpect(status().isForbidden());
    }

    @Test
    void userEndpoints() throws Exception {
        when(_store.list(eq("ana"), anyInt())).thenReturn(List.of());
        _mvc.perform(get("/api/me").with(user())).andExpect(status().isOk()).andExpect(jsonPath("$.name").value("ana")).andExpect(jsonPath("$.profile").value("user"));
        _mvc.perform(get("/api/conversations").with(user())).andExpect(status().isOk());
        _mvc.perform(get("/api/conversations?all=true").with(user())).andExpect(status().isForbidden());
        _mvc.perform(get("/api/me").with(user()))
                .andExpect(jsonPath("$.settings.conversationRetentionDays").value(30))
                .andExpect(jsonPath("$.settings.maxUploadMb").value(20))
                .andExpect(jsonPath("$.settings.usersConsoleUrl").doesNotExist());
        _mvc.perform(get("/api/admin/overview").with(user())).andExpect(status().isForbidden());
        _mvc.perform(get("/api/admin/conversations").with(user())).andExpect(status().isForbidden());
        _mvc.perform(get("/api/admin/audit").with(user())).andExpect(status().isForbidden());
        _mvc.perform(get("/api/admin/backups").with(user())).andExpect(status().isForbidden());
        _mvc.perform(post("/api/admin/backups").with(user()).with(csrf())).andExpect(status().isForbidden());
        _mvc.perform(post("/api/admin/backups/1/restore").with(user()).with(csrf()).contentType(MediaType.APPLICATION_JSON).content("{\"confirmation\":\"RESTORE\"}"))
                .andExpect(status().isForbidden());
        _mvc.perform(post("/api/admin/housekeeping").with(user()).with(csrf())).andExpect(status().isForbidden());
        _mvc.perform(post("/api/knowledge/themes").with(user()).with(csrf()).contentType(MediaType.APPLICATION_JSON).content("{\"name\":\"x\"}"))
                .andExpect(status().isForbidden());
        _mvc.perform(delete("/api/knowledge/documents/1").with(user()).with(csrf())).andExpect(status().isForbidden());
        // Reading the knowledge base is allowed to users: the request reaches the proxy (no mcp-server here: 502).
        _mvc.perform(get("/api/knowledge/themes").with(user())).andExpect(status().isBadGateway());
    }

    @Test
    void administratorEndpoints() throws Exception {
        when(_store.list(isNull(), anyInt())).thenReturn(List.of());
        when(_backups.list()).thenReturn(List.of());
        when(_audit.find(any(), any(), any(), any(), anyInt(), anyInt())).thenReturn(List.of());
        _mvc.perform(get("/api/me").with(admin()))
                .andExpect(jsonPath("$.administrator").value(true))
                .andExpect(jsonPath("$.settings.usersConsoleUrl").value("http://localhost:8180/admin/local-models/console/"));
        _mvc.perform(get("/api/conversations?all=true").with(admin())).andExpect(status().isOk());
        _mvc.perform(get("/api/admin/backups").with(admin())).andExpect(status().isOk());
        _mvc.perform(get("/api/admin/audit").with(admin())).andExpect(status().isOk());
        _mvc.perform(post("/api/admin/backups/1/restore").with(admin()).with(csrf()).contentType(MediaType.APPLICATION_JSON).content("{\"confirmation\":\"yes\"}"))
                .andExpect(status().isBadRequest());
        _mvc.perform(post("/api/knowledge/themes").with(admin()).with(csrf()).contentType(MediaType.APPLICATION_JSON).content("{\"name\":\"x\"}"))
                .andExpect(status().isBadGateway());
    }

    @Test
    void changesNeedTheCsrfToken() throws Exception {
        _mvc.perform(post("/api/conversations").with(user()).contentType(MediaType.APPLICATION_JSON).content("{}")).andExpect(status().isForbidden());
        _mvc.perform(post("/api/admin/backups").with(admin())).andExpect(status().isForbidden());
    }

    @Test
    void maintenanceModeRefusesTheApi() throws Exception {
        _maintenance.enter("restoring", "root", "2026-12-11T09:00Z");
        _mvc.perform(get("/api/conversations").with(user())).andExpect(status().isServiceUnavailable()).andExpect(jsonPath("$.error").value("maintenance"));
        _mvc.perform(get("/api/me").with(user())).andExpect(status().isOk());
        _mvc.perform(get("/api/status").with(user()))
                .andExpect(jsonPath("$.maintenance").value(true))
                .andExpect(jsonPath("$.step").value(MaintenanceMode.STEP_SAFETY_BACKUP))
                .andExpect(jsonPath("$.startedBy").value("root"));
        _mvc.perform(get("/api/admin/restores/current").with(admin())).andExpect(status().isOk());
        _mvc.perform(get("/api/admin/backups").with(admin())).andExpect(status().isServiceUnavailable());
    }

    @Test
    void afterAFailedRestoreAdministratorsCanRestoreAgain() throws Exception {
        when(_backups.list()).thenReturn(List.of());
        _maintenance.enter("restoring", "root", "2026-12-11T09:00Z");
        _maintenance.update(MaintenanceMode.STEP_FAILED, "The restore failed.");
        _mvc.perform(get("/api/admin/backups").with(admin())).andExpect(status().isOk());
        _mvc.perform(post("/api/admin/backups/7/restore").with(admin()).with(csrf()).contentType(MediaType.APPLICATION_JSON)
                .content("{\"confirmation\":\"RESTORE\"}"))
                .andExpect(status().isAccepted());
        verify(_backups).startRestore(any(), eq(7L), anyString());
        _mvc.perform(post("/api/admin/backups").with(admin()).with(csrf())).andExpect(status().isServiceUnavailable());
        _mvc.perform(get("/api/admin/backups/7/download").with(admin())).andExpect(status().isServiceUnavailable());
        _mvc.perform(get("/api/admin/backups").with(user())).andExpect(status().isForbidden());
        _mvc.perform(get("/api/conversations").with(admin())).andExpect(status().isServiceUnavailable());
    }

    @Test
    void frontEndRoutesLoadTheSamePage() throws Exception {
        for (String route : List.of("/", "/chat/12", "/knowledge", "/admin/backups", "/admin/conversations/7")) {
            _mvc.perform(get(route).with(user())).andExpect(status().isOk()).andExpect(forwardedUrl("/index.html"));
        }
    }

    @Test
    void logoutFromJavaScriptGetsTheAuthServerAddress() throws Exception {
        // Signed in through the real client registration, which knows the auth-server logout address.
        OidcLoginRequestPostProcessor signedIn = user().clientRegistration(_registrations.findByRegistrationId(SecurityConfig.REGISTRATION_ID));
        _mvc.perform(post("/logout").with(signedIn).with(csrf()).accept(MediaType.APPLICATION_JSON))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.redirectUrl").value(org.hamcrest.Matchers.startsWith("http://localhost:8180/realms/local-models/protocol/openid-connect/logout")));
        _mvc.perform(post("/logout").with(user()).accept(MediaType.APPLICATION_JSON)).andExpect(status().isForbidden());
    }

    @Test
    void everyApiRequestIsAudited() throws Exception {
        _mvc.perform(get("/api/admin/overview").with(user())).andExpect(status().isForbidden());
        verify(_audit, atLeastOnce()).record(eq("ana"), eq("user"), eq("api GET"), eq("/api/admin/overview"), eq("403"), any(jakarta.servlet.http.HttpServletRequest.class));
    }
}
