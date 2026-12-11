package org.jalopesx.web.audit;

import org.jalopesx.web.config.LocalModelsProperties;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/** Deletes old conversations, old audit records and expired confirmations (scheduled, every day by default). */
@Service
public class HousekeepingService {

    private static final Logger LOG = LoggerFactory.getLogger(HousekeepingService.class);

    private final JdbcClient _jdbc;
    private final AuditService _audit;
    private final LocalModelsProperties.Housekeeping _settings;

    public HousekeepingService(JdbcClient jdbc, AuditService audit, LocalModelsProperties properties) {
        _jdbc = jdbc;
        _audit = audit;
        _settings = properties.housekeeping();
    }

    @Scheduled(cron = "${local-models.housekeeping.cron}")
    public void scheduledRun() {
        try {
            run();
        } catch (RuntimeException e) {
            LOG.error("housekeeping failed", e);
            _audit.record(null, null, "housekeeping", null, "failed: " + e.getMessage(), (String) null);
        }
    }

    @Transactional
    public Result run() {
        // Only one replica runs it at a time (transaction-scoped advisory lock).
        _jdbc.sql("SELECT pg_advisory_xact_lock(72000101)").query().singleValue();
        int conversations = _jdbc.sql("DELETE FROM conversations WHERE last_message_at < now() - make_interval(days => ?)")
                .param(_settings.conversationRetentionDays())
                .update();
        int confirmations = _jdbc.sql("DELETE FROM pending_confirmations WHERE expires_at < now() - interval '1 day'").update();
        int audit = _audit.deleteOlderThan(_settings.auditRetentionDays());
        Result result = new Result(conversations, audit, confirmations);
        LOG.info("housekeeping: {}", result);
        _audit.record(null, null, "housekeeping", null, "deleted " + conversations + " conversations, " + audit + " audit records, " + confirmations
                + " expired confirmations", (String) null);
        return result;
    }

    public record Result(int conversations, int auditRecords, int expiredConfirmations) {
    }
}
