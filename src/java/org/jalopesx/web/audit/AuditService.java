package org.jalopesx.web.audit;

import java.time.OffsetDateTime;
import java.util.List;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Service;

import jakarta.servlet.http.HttpServletRequest;

/** Audit log of the web-server: table audit_log of the webapp database, and one log line per record. */
@Service
public class AuditService {

    private static final Logger LOG = LoggerFactory.getLogger("audit");
    private static final int MAX_TEXT = 1000;

    private final JdbcClient _jdbc;

    public AuditService(JdbcClient jdbc) {
        _jdbc = jdbc;
    }

    public void record(String userName, String profile, String action, String target, String result, HttpServletRequest request) {
        record(userName, profile, action, target, result, request == null ? null : request.getRemoteAddr());
    }

    public void record(String userName, String profile, String action, String target, String result, String clientIp) {
        String shortTarget = shorten(target);
        String shortResult = shorten(result == null ? "" : result);
        LOG.info("audit user={} profile={} action={} target={} result={} ip={}", userName, profile, action, shortTarget, shortResult, clientIp);
        try {
            _jdbc.sql("INSERT INTO audit_log (user_name, profile, action, target, result, client_ip) VALUES (?, ?, ?, ?, ?, ?)")
                    .params(userName, profile, action, shortTarget, shortResult, clientIp)
                    .update();
        } catch (RuntimeException e) {
            // The log line above is still written.
            LOG.error("audit record not stored in the database: {}", e.getMessage());
        }
    }

    public List<AuditRecord> find(String userName, String action, OffsetDateTime from, OffsetDateTime to, int limit, int offset) {
        return _jdbc.sql("""
                SELECT id, "timestamp", user_name, profile, action, target, result, client_ip FROM audit_log
                WHERE (CAST(:user AS text) IS NULL OR user_name = :user)
                  AND (CAST(:action AS text) IS NULL OR action = :action)
                  AND (CAST(:from AS timestamptz) IS NULL OR "timestamp" >= :from)
                  AND (CAST(:to AS timestamptz) IS NULL OR "timestamp" < :to)
                ORDER BY id DESC LIMIT :limit OFFSET :offset""")
                .param("user", userName)
                .param("action", action)
                .param("from", from)
                .param("to", to)
                .param("limit", limit)
                .param("offset", offset)
                .query(AuditRecord.class)
                .list();
    }

    public int deleteOlderThan(int days) {
        return _jdbc.sql("DELETE FROM audit_log WHERE \"timestamp\" < now() - make_interval(days => ?)").param(days).update();
    }

    static String shorten(String text) {
        if (text == null || text.length() <= MAX_TEXT) {
            return text;
        }
        return text.substring(0, MAX_TEXT) + "... (" + text.length() + " characters)";
    }

    public record AuditRecord(long id, OffsetDateTime timestamp, String userName, String profile, String action, String target, String result,
            String clientIp) {
    }
}
