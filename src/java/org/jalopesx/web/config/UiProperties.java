package org.jalopesx.web.config;

import org.springframework.boot.context.properties.ConfigurationProperties;

/**
 * Settings shown by the front end (local-models.ui).
 *
 * @param maxUploadMb      largest document upload, shown in the upload area (the limit itself is checked by the mcp-server: keep both equal)
 * @param usersConsoleUrl  user management for administrators: the realm administration console of the auth-server
 */
@ConfigurationProperties("local-models.ui")
public record UiProperties(Integer maxUploadMb, String usersConsoleUrl) {

    public UiProperties {
        maxUploadMb = maxUploadMb == null ? 20 : maxUploadMb;
        usersConsoleUrl = usersConsoleUrl == null ? "http://localhost:8180/admin/local-models/console/" : usersConsoleUrl;
    }
}
