package org.jalopesx.web.config;

import java.util.Map;

import org.jalopesx.web.backup.MaintenanceMode;
import org.jalopesx.web.security.CurrentUser;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

/** Signed-in user, application status and the liveness check. */
@RestController
public class StatusController {

    private final MaintenanceMode _maintenance;

    public StatusController(MaintenanceMode maintenance) {
        _maintenance = maintenance;
    }

    @GetMapping("/api/me")
    public Map<String, Object> me(Authentication authentication) {
        CurrentUser user = CurrentUser.of(authentication);
        return Map.of("name", user.name(), "profile", user.profile(), "administrator", user.administrator());
    }

    @GetMapping("/api/status")
    public Map<String, Object> status() {
        return Map.of("maintenance", _maintenance.isActive(), "message", _maintenance.message());
    }

    @GetMapping("/health")
    public Map<String, String> health() {
        return Map.of("status", "ok");
    }
}
