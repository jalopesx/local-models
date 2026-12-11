package org.jalopesx.web.config;

import java.util.List;

import org.springframework.boot.context.properties.ConfigurationProperties;

/** Settings of the web-server (prefix local-models in application.yaml). */
@ConfigurationProperties("local-models")
public record LocalModelsProperties(Oidc oidc, Llm llm, Mcp mcp, Chat chat, ReadUrl readUrl, Housekeeping housekeeping, Backup backup) {

    /** browserUrl: issuer and login pages; internalUrl: token, keys and user info from inside the cluster. */
    public record Oidc(String browserUrl, String internalUrl, String clientId, String clientSecret) {
    }

    public record Llm(String url, String model, double temperature, int timeoutSeconds, boolean enableThinking) {
    }

    public record Mcp(String url, int maxToolRounds) {
    }

    public record Chat(int confirmationTimeoutMinutes, int historyTokenBudget, int maxMessageChars) {
    }

    public record ReadUrl(int maxPagesPerMessage) {
    }

    public record Housekeeping(int conversationRetentionDays, int auditRetentionDays, String cron) {
    }

    public record Backup(String folder, String hostFolder, String namespace, String databaseImage, String databaseHost, int jobTimeoutMinutes,
            List<String> restartDeployments) {
    }
}
