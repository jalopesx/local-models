package org.jalopesx.web.backup;

import java.io.IOException;
import java.io.OutputStream;
import java.io.UncheckedIOException;
import java.nio.file.DirectoryStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.regex.Pattern;
import java.util.stream.Stream;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;

import org.jalopesx.web.audit.AuditService;
import org.jalopesx.web.chat.ChatExceptions.Conflict;
import org.jalopesx.web.chat.ChatExceptions.NotFound;
import org.jalopesx.web.config.LocalModelsProperties;
import org.jalopesx.web.security.CurrentUser;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.boot.context.event.ApplicationReadyEvent;
import org.springframework.context.annotation.Lazy;
import org.springframework.context.event.EventListener;
import org.springframework.stereotype.Service;

import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * Backups and restores of the three databases, run as Kubernetes Jobs from fixed templates. Only one backup or restore runs at a time. A
 * restore always takes a safety backup first and keeps the application in maintenance mode while it runs.
 */
@Service
public class BackupService {

    private static final Logger LOG = LoggerFactory.getLogger(BackupService.class);
    private static final DateTimeFormatter FOLDER_TIME = DateTimeFormatter.ofPattern("yyyyMMdd-HHmmss");
    private static final Pattern FOLDER = Pattern.compile("backup-\\d{8}-\\d{6}(-safety)?");

    private final JdbcClient _jdbc;
    private final KubernetesJobs _jobs;
    private final MaintenanceMode _maintenance;
    private final MaintenanceBarrier _barrier;
    private final AuditService _audit;
    private final JsonMapper _json;
    private final LocalModelsProperties.Backup _settings;
    private final AtomicBoolean _running = new AtomicBoolean();

    public BackupService(JdbcClient jdbc, @Lazy KubernetesJobs jobs, MaintenanceMode maintenance, MaintenanceBarrier barrier, AuditService audit, JsonMapper json,
            LocalModelsProperties properties) {
        _jdbc = jdbc;
        _jobs = jobs;
        _maintenance = maintenance;
        _barrier = barrier;
        _audit = audit;
        _json = json;
        _settings = properties.backup();
    }

    /** A backup still marked running when the web-server starts was interrupted by a restart. */
    @EventListener(ApplicationReadyEvent.class)
    public void markInterrupted() {
        int count = _jdbc.sql("UPDATE backups SET status = 'failed', finished_at = now(), error_message = 'interrupted: the web-server restarted' WHERE status = 'running'")
                .update();
        if (count > 0) {
            LOG.warn("{} interrupted backups marked as failed", count);
        }
    }

    public List<BackupRecord> list() {
        return _jdbc.sql("SELECT id, kind, requested_by, requested_at, finished_at, status, folder, size_bytes, error_message FROM backups ORDER BY requested_at DESC, id DESC")
                .query(BackupRecord.class)
                .list();
    }

    public BackupRecord get(long id) {
        return _jdbc.sql("SELECT id, kind, requested_by, requested_at, finished_at, status, folder, size_bytes, error_message FROM backups WHERE id = ?")
                .param(id)
                .query(BackupRecord.class)
                .optional()
                .orElseThrow(() -> new NotFound("backup " + id + " not found"));
    }

    public List<RestoreRecord> restores() {
        return _jdbc.sql("SELECT id, backup_folder, safety_folder, requested_by, requested_at, finished_at, status, error_message FROM restores ORDER BY id DESC")
                .query(RestoreRecord.class)
                .list();
    }

    /** Starts a manual backup; the work runs in the background (the record has status running until it ends). */
    public BackupRecord startBackup(CurrentUser user, String clientIp) {
        acquire();
        BackupRecord record;
        try {
            record = insert("manual", user.name());
        } catch (RuntimeException e) {
            _running.set(false);
            throw e;
        }
        _audit.record(user.name(), user.profile(), "backup", record.folder(), "started", clientIp);
        Thread.ofVirtual().name("backup-" + record.id()).start(() -> {
            try {
                runBackup(record);
                _audit.record(user.name(), user.profile(), "backup", record.folder(), get(record.id()).status(), clientIp);
            } finally {
                _running.set(false);
            }
        });
        return record;
    }

    /** Starts a restore of a completed backup: safety backup, maintenance mode, restore Job, restart of the services. */
    public void startRestore(CurrentUser user, long backupId, String clientIp) {
        BackupRecord backup = get(backupId);
        if (!"completed".equals(backup.status())) {
            throw new Conflict("only a completed backup can be restored");
        }
        acquire();
        // Logged before it starts: the audit log itself is replaced by the restore.
        LOG.warn("RESTORE requested by {} from {}: backup {} ({})", user.name(), clientIp, backup.folder(), backup.requestedAt());
        _audit.record(user.name(), user.profile(), "restore", backup.folder(), "started", clientIp);
        Thread.ofVirtual().name("restore-" + backupId).start(() -> {
            try {
                runRestore(user, backup, clientIp);
            } finally {
                _running.set(false);
            }
        });
    }

    void runRestore(CurrentUser user, BackupRecord backup, String clientIp) {
        try (MaintenanceBarrier.Guard ignored = _barrier.beginRestore()) {
            Duration timeout = Duration.ofMinutes(_settings.jobTimeoutMinutes());
            _maintenance.enter("Restoring the backup of " + backup.requestedAt() + ": taking a safety backup of the current data.", user.name(),
                    backup.requestedAt().toString());
            BackupRecord safety = insert("safety", user.name());
            runBackup(safety);
            if (!"completed".equals(get(safety.id()).status())) {
                // The current data is unchanged: leave maintenance mode, nothing was restored.
                _maintenance.leave();
                _audit.record(user.name(), user.profile(), "restore", backup.folder(), "not started: the safety backup failed", clientIp);
                insertRestore(backup.folder(), safety.folder(), user.name(), "failed", "the safety backup failed; nothing was restored");
                return;
            }
            _maintenance.update(MaintenanceMode.STEP_RESTORE,
                    "Restoring the backup of " + backup.requestedAt() + ". The application will be back in a few minutes.");
            KubernetesJobs.JobResult result;
            try {
                result = _jobs.run("restore", jobName("restore"), Map.of("BACKUP_FOLDER", backup.folder()), timeout);
            } catch (RuntimeException e) {
                result = new KubernetesJobs.JobResult(false, e.getMessage());
            }
            if (!result.succeeded()) {
                // The databases may be partly restored: stay in maintenance mode until an administrator restores again (the safety backup).
                LOG.error("RESTORE of {} failed: {}", backup.folder(), result.log());
                _maintenance.update(MaintenanceMode.STEP_FAILED,
                        "The restore failed. An administrator must restore again (for example the safety backup " + safety.folder() + ").");
                String error = tail(result.log());
                tryRecord(() -> insertRestore(backup.folder(), safety.folder(), user.name(), "failed", error));
                return;
            }
            _maintenance.update(MaintenanceMode.STEP_RESTART, "Data restored. Restarting the services; the application will be back in a moment.");
            for (String deployment : _settings.restartDeployments()) {
                try {
                    _jobs.restart(deployment.strip(), timeout);
                } catch (RuntimeException e) {
                    LOG.error("restart of {} after the restore failed: {}", deployment, e.getMessage());
                }
            }
            // The backups and restores tables now hold the restored data: rebuild the list from the backup folders.
            rebuildList();
            insertRestore(backup.folder(), safety.folder(), user.name(), "completed", null);
            _audit.record(user.name(), user.profile(), "RESTORE", backup.folder(), "completed; safety backup " + safety.folder(), clientIp);
            LOG.warn("RESTORE of {} completed", backup.folder());
            _maintenance.leave();
        }
    }

    void runBackup(BackupRecord record) {
        KubernetesJobs.JobResult result;
        try {
            result = _jobs.run("backup", jobName("backup"), Map.of("BACKUP_FOLDER", record.folder(), "BACKUP_KIND", record.kind(), "BACKUP_REQUESTED_BY",
                    record.requestedBy(), "BACKUP_REQUESTED_AT", record.requestedAt().toString()), Duration.ofMinutes(_settings.jobTimeoutMinutes()));
        } catch (RuntimeException e) {
            result = new KubernetesJobs.JobResult(false, e.getMessage());
        }
        Path folder = folderPath(record.folder());
        if (result.succeeded() && Files.isRegularFile(folder.resolve("backup.json"))) {
            _jdbc.sql("UPDATE backups SET status = 'completed', finished_at = now(), size_bytes = ? WHERE id = ?").params(size(folder), record.id()).update();
        } else {
            LOG.error("backup {} failed: {}", record.folder(), result.log());
            _jdbc.sql("UPDATE backups SET status = 'failed', finished_at = now(), error_message = ? WHERE id = ?")
                    .params(result.succeeded() ? "the backup folder is incomplete" : tail(result.log()), record.id())
                    .update();
        }
    }

    /** Recreates the backups table from the backup.json files of the backup folder. */
    public int rebuildList() {
        List<BackupRecord> found = new ArrayList<>();
        Path root = Path.of(_settings.folder());
        if (Files.isDirectory(root)) {
            try (DirectoryStream<Path> folders = Files.newDirectoryStream(root)) {
                for (Path folder : folders) {
                    Path metadata = folder.resolve("backup.json");
                    if (!FOLDER.matcher(folder.getFileName().toString()).matches() || !Files.isRegularFile(metadata)) {
                        continue;
                    }
                    JsonNode node = _json.readTree(Files.readString(metadata));
                    found.add(new BackupRecord(0, node.path("kind").asString("manual"), node.path("requested_by").asString("unknown"),
                            OffsetDateTime.parse(node.path("requested_at").asString()), parseTime(node.path("finished_at").asString(null)), "completed",
                            folder.getFileName().toString(), size(folder), null));
                }
            } catch (IOException e) {
                throw new UncheckedIOException(e);
            }
        }
        found.sort((a, b) -> a.requestedAt().compareTo(b.requestedAt()));
        _jdbc.sql("DELETE FROM backups").update();
        for (BackupRecord b : found) {
            _jdbc.sql("INSERT INTO backups (kind, requested_by, requested_at, finished_at, status, folder, size_bytes) VALUES (?, ?, ?, ?, 'completed', ?, ?)")
                    .params(b.kind(), b.requestedBy(), b.requestedAt(), b.finishedAt(), b.folder(), b.sizeBytes())
                    .update();
        }
        return found.size();
    }

    /** Writes a completed backup as one zip file (streamed; nothing is kept in memory). */
    public void writeZip(BackupRecord backup, OutputStream out) throws IOException {
        if (!"completed".equals(backup.status())) {
            throw new Conflict("only a completed backup can be downloaded");
        }
        Path folder = folderPath(backup.folder());
        try (ZipOutputStream zip = new ZipOutputStream(out); Stream<Path> files = Files.list(folder)) {
            for (Path file : files.filter(Files::isRegularFile).sorted().toList()) {
                ZipEntry entry = new ZipEntry(backup.folder() + "/" + file.getFileName());
                zip.putNextEntry(entry);
                Files.copy(file, zip);
                zip.closeEntry();
            }
        }
    }

    public boolean isRunning() {
        return _running.get();
    }

    private void acquire() {
        if (!_running.compareAndSet(false, true)) {
            throw new Conflict("a backup or restore is already running");
        }
    }

    private BackupRecord insert(String kind, String userName) {
        OffsetDateTime now = OffsetDateTime.now(ZoneOffset.UTC).withNano(0);
        String folder = "backup-" + FOLDER_TIME.format(now) + ("safety".equals(kind) ? "-safety" : "");
        return _jdbc.sql("""
                INSERT INTO backups (kind, requested_by, requested_at, status, folder) VALUES (?, ?, ?, 'running', ?)
                RETURNING id, kind, requested_by, requested_at, finished_at, status, folder, size_bytes, error_message""")
                .params(kind, userName, now, folder)
                .query(BackupRecord.class)
                .single();
    }

    private void insertRestore(String backupFolder, String safetyFolder, String userName, String status, String error) {
        _jdbc.sql("INSERT INTO restores (backup_folder, safety_folder, requested_by, finished_at, status, error_message) VALUES (?, ?, ?, now(), ?, ?)")
                .params(backupFolder, safetyFolder, userName, status, error)
                .update();
    }

    private static void tryRecord(Runnable action) {
        try {
            action.run();
        } catch (RuntimeException e) {
            LOG.error("restore record not stored: {}", e.getMessage());
        }
    }

    Path folderPath(String folder) {
        if (!FOLDER.matcher(folder).matches()) {
            throw new NotFound("invalid backup folder");
        }
        return Path.of(_settings.folder()).resolve(folder);
    }

    private static long size(Path folder) {
        try (Stream<Path> files = Files.list(folder)) {
            return files.filter(Files::isRegularFile).mapToLong(file -> {
                try {
                    return Files.size(file);
                } catch (IOException e) {
                    return 0;
                }
            }).sum();
        } catch (IOException e) {
            return 0;
        }
    }

    private static OffsetDateTime parseTime(String text) {
        return text == null || text.isBlank() ? null : OffsetDateTime.parse(text);
    }

    private static String jobName(String kind) {
        return kind + "-" + FOLDER_TIME.format(OffsetDateTime.now(ZoneOffset.UTC)) + "-" + Long.toString(System.nanoTime() % 100000, 36);
    }

    private static String tail(String log) {
        if (log == null) {
            return "unknown error";
        }
        return log.length() <= 1000 ? log : log.substring(log.length() - 1000);
    }

    public record BackupRecord(long id, String kind, String requestedBy, OffsetDateTime requestedAt, OffsetDateTime finishedAt, String status, String folder,
            Long sizeBytes, String errorMessage) {
    }

    public record RestoreRecord(long id, String backupFolder, String safetyFolder, String requestedBy, OffsetDateTime requestedAt, OffsetDateTime finishedAt,
            String status, String errorMessage) {
    }
}
