package org.jalopesx.web.admin;

import java.time.OffsetDateTime;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import org.jalopesx.web.audit.AuditService;
import org.jalopesx.web.audit.AuditService.AuditRecord;
import org.jalopesx.web.audit.HousekeepingService;
import org.jalopesx.web.backup.MaintenanceMode;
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

    public AdminController(JdbcClient jdbc, AuditService audit, HousekeepingService housekeeping, MaintenanceMode maintenance) {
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

    @PostMapping("/housekeeping")
    public HousekeepingService.Result housekeeping() {
        return _housekeeping.run();
    }

    private long count(String sql) {
        return _jdbc.sql(sql).query(Long.class).single();
    }

    private static String blank(String text) {
        return text == null || text.isBlank() ? null : text;
    }
}
