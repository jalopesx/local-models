package org.jalopesx.web.config;

import java.util.LinkedHashMap;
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
    private final LocalModelsProperties _properties;
    private final UiProperties _ui;

    public StatusController(MaintenanceMode maintenance, LocalModelsProperties properties, UiProperties ui) {
        _maintenance = maintenance;
        _properties = properties;
        _ui = ui;
    }

    /** The user and the settings the front end shows (retention, limits, the user management address). */
    @GetMapping("/api/me")
    public Map<String, Object> me(Authentication authentication) {
        CurrentUser user = CurrentUser.of(authentication);
        Map<String, Object> settings = new LinkedHashMap<>();
        settings.put("conversationRetentionDays", _properties.housekeeping().conversationRetentionDays());
        settings.put("confirmationTimeoutMinutes", _properties.chat().confirmationTimeoutMinutes());
        settings.put("maxMessageChars", _properties.chat().maxMessageChars());
        settings.put("maxPagesPerMessage", _properties.readUrl().maxPagesPerMessage());
        settings.put("maxUploadMb", _ui.maxUploadMb());
        if (user.administrator()) {
            settings.put("usersConsoleUrl", _ui.usersConsoleUrl());
        }
        Map<String, Object> me = new LinkedHashMap<>();
        me.put("name", user.name());
        me.put("profile", user.profile());
        me.put("administrator", user.administrator());
        me.put("settings", settings);
        return me;
    }

    @GetMapping("/api/status")
    public Map<String, Object> status() {
        return _maintenance.snapshot();
    }

    @GetMapping("/health")
    public Map<String, String> health() {
        return Map.of("status", "ok");
    }
}
