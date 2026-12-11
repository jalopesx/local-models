package org.jalopesx.web.admin;

import java.time.OffsetDateTime;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import org.jalopesx.web.audit.AuditService;
import org.jalopesx.web.audit.AuditService.AuditRecord;
import org.jalopesx.web.audit.HousekeepingService;
import org.jalopesx.web.backup.MaintenanceMode;
import org.jalopesx.web.config.LocalModelsProperties;
import org.springframework.format.annotation.DateTimeFormat;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

/** Administration data: overview of the control room, audit log query, housekeeping on demand (administrators only). */
@RestController
@RequestMapping("/api/admin")
public class AdminController {

    private final JdbcClient _jdbc;
    private final AuditService _audit;
    private final HousekeepingService _housekeeping;
    private final MaintenanceMode _maintenance;
    private final int _retentionDays;

    public AdminController(JdbcClient jdbc, AuditService audit, HousekeepingService housekeeping, MaintenanceMode maintenance,
            LocalModelsProperties properties) {
        _retentionDays = properties.housekeeping().conversationRetentionDays();
        _jdbc = jdbc;
        _audit = audit;
        _housekeeping = housekeeping;
        _maintenance = maintenance;
    }

    /** Counts for the overview screen. Document counts come from the knowledge API (/api/knowledge/documents). */
    @GetMapping("/overview")
    public Map<String, Object> overview() {
        Map<String, Object> overview = new LinkedHashMap<>();
        overview.put("conversations", count("SELECT count(*) FROM conversations"));
        overview.put("conversationsLast24h", count("SELECT count(*) FROM conversations WHERE created_at > now() - interval '1 day'"));
        overview.put("messagesLast24h", count("SELECT count(*) FROM messages WHERE role = 'user' AND created_at > now() - interval '1 day'"));
        overview.put("activeUsersLast7d", count("SELECT count(DISTINCT user_name) FROM audit_log WHERE action = 'login' AND result = 'ok' AND \"timestamp\" > now() - interval '7 days'"));
        overview.put("blockedAddressesLast7d", count("SELECT count(*) FROM audit_log WHERE action = 'read_url blocked' AND \"timestamp\" > now() - interval '7 days'"));
        overview.put("pendingConfirmations", count("SELECT count(*) FROM pending_confirmations WHERE expires_at > now()"));
        overview.put("lastBackup", _jdbc.sql("SELECT folder, status, finished_at FROM backups WHERE kind = 'manual' ORDER BY requested_at DESC LIMIT 1")
                .query()
                .listOfRows()
                .stream()
                .findFirst()
                .orElse(Map.of()));
        overview.put("maintenance", _maintenance.isActive());
        return overview;
    }

    @GetMapping("/audit")
    public List<AuditRecord> audit(@RequestParam(required = false) String user, @RequestParam(required = false) String action,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE_TIME) OffsetDateTime from,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE_TIME) OffsetDateTime to, @RequestParam(defaultValue = "100") int limit,
            @RequestParam(defaultValue = "0") int offset) {
        return _audit.find(blank(user), blank(action), from, to, Math.min(Math.max(limit, 1), 1000), Math.max(offset, 0));
    }

    /**
     * Conversations of all users with their message count and the tools used (screen "Conversations"). The conversation itself is read with GET
     * /api/conversations/{id}, read-only for an administrator who is not its owner.
     */
    @GetMapping("/conversations")
    public List<ConversationSummary> conversations(@RequestParam(defaultValue = "500") int limit) {
        return _jdbc.sql("""
                SELECT c.id, c.user_name, c.title, c.created_at, c.last_message_at,
                       (SELECT count(*) FROM messages m WHERE m.conversation_id = c.id AND m.role IN ('user', 'assistant')) AS message_count,
                       (SELECT string_agg(DISTINCT m.tool_name, ',' ORDER BY m.tool_name) FROM messages m
                         WHERE m.conversation_id = c.id AND m.role = 'tool' AND m.tool_name IS NOT NULL) AS tools,
                       EXISTS (SELECT 1 FROM messages m WHERE m.conversation_id = c.id AND m.role = 'tool' AND m.tool_name = 'write_file'
                                 AND m.content NOT LIKE 'rejected by the user:%') AS write_approved,
                       EXISTS (SELECT 1 FROM messages m WHERE m.conversation_id = c.id AND m.role = 'tool' AND m.tool_name = 'write_file'
                                 AND m.content LIKE 'rejected by the user:%') AS write_rejected
                FROM conversations c ORDER BY c.last_message_at DESC LIMIT ?""")
                .param(Math.min(Math.max(limit, 1), 2000))
                .query((rs, row) -> {
                    String tools = rs.getString("tools");
                    OffsetDateTime last = rs.getObject("last_message_at", OffsetDateTime.class);
                    return new ConversationSummary(rs.getLong("id"), rs.getString("user_name"), rs.getString("title"), rs.getObject("created_at", OffsetDateTime.class),
                            last, rs.getLong("message_count"), tools == null ? List.of() : List.of(tools.split(",")), rs.getBoolean("write_approved"),
                            rs.getBoolean("write_rejected"), last.plusDays(_retentionDays));
                })
                .list();
    }

    @PostMapping("/housekeeping")
    public HousekeepingService.Result housekeeping() {
        return _housekeeping.run();
    }

    /** One row of the conversations of all users; deleteOn is when the housekeeping deletes it if nothing more is written. */
    public record ConversationSummary(long id, String userName, String title, OffsetDateTime createdAt, OffsetDateTime lastMessageAt, long messageCount,
            List<String> tools, boolean writeApproved, boolean writeRejected, OffsetDateTime deleteOn) {
    }

    private long count(String sql) {
        return _jdbc.sql(sql).query(Long.class).single();
    }

    private static String blank(String text) {
        return text == null || text.isBlank() ? null : text;
    }
}
