package org.jalopesx.web.backup;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyMap;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.reset;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.time.OffsetDateTime;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

import org.jalopesx.web.admin.AdminController;
import org.jalopesx.web.audit.AuditService;
import org.jalopesx.web.audit.HousekeepingService;
import org.jalopesx.web.backup.BackupService.BackupRecord;
import org.jalopesx.web.chat.ChatStore;
import org.jalopesx.web.chat.ChatStore.Conversation;
import org.jalopesx.web.chat.ChatStore.Source;
import org.jalopesx.web.security.AccessTokens;
import org.jalopesx.web.security.CurrentUser;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.testcontainers.service.connection.ServiceConnection;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.postgresql.PostgreSQLContainer;
import org.testcontainers.utility.DockerImageName;

/**
 * The webapp database on a disposable PostgreSQL (the image of the vector-db-server): Flyway migration, conversations, audit, housekeeping,
 * and the backup / restore orchestration with a fake Kubernetes client that writes the backup folders. Skipped without Docker.
 */
@SpringBootTest(properties = {"local-models.oidc.client-secret=test", "local-models.housekeeping.cron=-"})
@Testcontainers(disabledWithoutDocker = true)
class WebappDatabaseIntegrationTest {

    @Container
    @ServiceConnection
    static final PostgreSQLContainer POSTGRES = new PostgreSQLContainer(DockerImageName.parse("pgvector/pgvector:1.0.0-pg18-trixie").asCompatibleSubstituteFor("postgres"))
            .withDatabaseName("webapp")
            .withUsername("webapp");

    @TempDir
    static Path backups;

    @DynamicPropertySource
    static void properties(DynamicPropertyRegistry registry) {
        registry.add("local-models.backup.folder", () -> backups.toString());
    }

    private static final CurrentUser ADMIN = new CurrentUser("root", true);

    @Autowired
    private JdbcClient _jdbc;
    @Autowired
    private ChatStore _store;
    @Autowired
    private AuditService _audit;
    @Autowired
    private HousekeepingService _housekeeping;
    @Autowired
    private BackupService _backups;
    @Autowired
    private MaintenanceMode _maintenance;
    @Autowired
    private AdminController _admin;
    @MockitoBean
    private KubernetesJobs _jobs;
    @MockitoBean
    private AccessTokens _tokens;

    @BeforeEach
    void clean() throws IOException {
        _jdbc.sql("TRUNCATE conversations, audit_log, backups, restores CASCADE").update();
        _maintenance.leave();
        reset(_jobs);
        try (var files = Files.walk(backups)) {
            files.sorted((a, b) -> b.compareTo(a)).filter(p -> !p.equals(backups)).forEach(p -> p.toFile().delete());
        }
    }

    @Test
    void conversationsMessagesSourcesAndConfirmations() {
        Conversation c = _store.create("ana", "First");
        long user = _store.addMessage(c.id(), "user", "Read https://example.org", null);
        long answer = _store.addMessage(c.id(), "assistant", "Done", null);
        _store.addSources(answer, List.of(new Source("knowledge", "hr.pdf", 3L, null, "HR", 2, null, 0.8, "excerpt"),
                new Source("web", "Example", null, "https://example.org", null, null, null, null, null)));

        assertTrue(user < answer);
        assertEquals(List.of("Read https://example.org"), _store.userTexts(c.id()));
        assertEquals(2, _store.sources(c.id()).size());
        assertEquals(1, _store.list("ana", 10).size());
        assertEquals(0, _store.list("bruno", 10).size());
        assertEquals(1, _store.list(null, 10).size());

        UUID id = UUID.randomUUID();
        _store.savePending(id, c.id(), "ana", "write_file", "{\"filename\":\"a.txt\"}", "{\"index\":0}", OffsetDateTime.now().plusMinutes(10));
        assertEquals("write_file", _store.pendingOf(c.id()).orElseThrow().toolName());
        assertTrue(_store.findPending(id).orElseThrow().arguments().contains("a.txt"));
        assertTrue(_store.deletePending(id));
        assertFalse(_store.deletePending(id), "a confirmation is answered only once");

        _store.delete(c.id());
        assertTrue(_store.find(c.id()).isEmpty());
    }

    @Test
    void conversationsOfAllUsersAreSummarised() {
        Conversation ana = _store.create("ana", "CSV export");
        _store.addMessage(ana.id(), "user", "write it", null);
        _store.addMessage(ana.id(), "tool", "write_file {\"filename\":\"a.py\"}\n{\"written\":true}", "write_file");
        _store.addMessage(ana.id(), "tool", "rejected by the user: write_file {\"filename\":\"b.py\"}", "write_file");
        _store.addMessage(ana.id(), "assistant", "Done", null);
        Conversation bruno = _store.create("bruno", "Supplier audit");
        _store.addMessage(bruno.id(), "user", "Summarise https://example.org", null);
        _store.addMessage(bruno.id(), "tool", "read_url {\"url\":\"https://example.org\"}\ntext", "read_url");
        _store.addMessage(bruno.id(), "tool", "search_knowledge {}\n{}", "search_knowledge");
        _jdbc.sql("UPDATE conversations SET last_message_at = now() - interval '1 day' WHERE id = ?").param(ana.id()).update();

        List<AdminController.ConversationSummary> list = _admin.conversations(500);
        assertEquals(List.of("Supplier audit", "CSV export"), list.stream().map(AdminController.ConversationSummary::title).toList(), "newest first");
        AdminController.ConversationSummary first = list.get(1);
        assertEquals("ana", first.userName());
        assertEquals(2, first.messageCount(), "questions and answers only, not tool calls");
        assertEquals(List.of("write_file"), first.tools());
        assertTrue(first.writeApproved());
        assertTrue(first.writeRejected());
        assertEquals(first.lastMessageAt().plusDays(30).toInstant(), first.deleteOn().toInstant(), "deleted by the housekeeping after the retention");
        AdminController.ConversationSummary second = list.get(0);
        assertEquals(List.of("read_url", "search_knowledge"), second.tools());
        assertFalse(second.writeApproved());
        assertEquals(1, _admin.conversations(1).size());
    }

    @Test
    void housekeepingDeletesOldConversationsAndAuditRecords() {
        Conversation old = _store.create("ana", "old");
        Conversation recent = _store.create("ana", "recent");
        _store.addMessage(old.id(), "user", "x", null);
        _jdbc.sql("UPDATE conversations SET last_message_at = now() - interval '31 days' WHERE id = ?").param(old.id()).update();
        _audit.record("ana", "user", "login", null, "ok", (String) null);
        _audit.record("ana", "user", "login", null, "ok", (String) null);
        _jdbc.sql("UPDATE audit_log SET \"timestamp\" = now() - interval '40 days' WHERE id = (SELECT min(id) FROM audit_log)").update();

        HousekeepingService.Result result = _housekeeping.run();

        assertEquals(1, result.conversations());
        assertEquals(1, result.auditRecords());
        assertTrue(_store.find(old.id()).isEmpty());
        assertTrue(_store.find(recent.id()).isPresent());
        // The housekeeping run is itself audited.
        assertEquals(1, _audit.find(null, "housekeeping", null, null, 10, 0).size());
        assertEquals(1, _audit.find("ana", "login", null, null, 10, 0).size());
    }

    @Test
    void backupCompletesWithItsSize() throws Exception {
        when(_jobs.run(eq("backup"), anyString(), anyMap(), any())).thenAnswer(call -> writeBackup(call.getArgument(2)));
        BackupRecord started = _backups.startBackup(ADMIN, "127.0.0.1");
        assertEquals("running", started.status());

        BackupRecord done = waitFor(started.id());
        assertEquals("completed", done.status());
        assertTrue(done.sizeBytes() > 0);

        ByteArrayOutputStream zip = new ByteArrayOutputStream();
        _backups.writeZip(done, zip);
        List<String> names = new ArrayList<>();
        try (ZipInputStream in = new ZipInputStream(new ByteArrayInputStream(zip.toByteArray()))) {
            for (ZipEntry e = in.getNextEntry(); e != null; e = in.getNextEntry()) {
                names.add(e.getName());
            }
        }
        assertEquals(List.of(done.folder() + "/backup.json", done.folder() + "/keycloak.dump", done.folder() + "/knowledge.dump", done.folder() + "/webapp.dump"), names);
    }

    @Test
    void failedBackupKeepsTheJobLog() throws Exception {
        when(_jobs.run(eq("backup"), anyString(), anyMap(), any())).thenReturn(new KubernetesJobs.JobResult(false, "pg_dump: connection refused"));
        BackupRecord done = waitFor(_backups.startBackup(ADMIN, "127.0.0.1").id());
        assertEquals("failed", done.status());
        assertTrue(done.errorMessage().contains("connection refused"));
    }

    @Test
    void restoreTakesASafetyBackupRestartsTheServicesAndRebuildsTheList() throws Exception {
        when(_jobs.run(eq("backup"), anyString(), anyMap(), any())).thenAnswer(call -> writeBackup(call.getArgument(2)));
        BackupRecord backup = waitFor(_backups.startBackup(ADMIN, "127.0.0.1").id());
        Thread.sleep(1100); // the safety backup gets another folder name (one-second resolution)
        when(_jobs.run(eq("restore"), anyString(), anyMap(), any())).thenAnswer(call -> {
            assertTrue(_maintenance.isActive(), "maintenance mode during the restore");
            // The restored webapp database does not know the backups made after it.
            _jdbc.sql("DELETE FROM backups").update();
            return new KubernetesJobs.JobResult(true, "restore completed");
        });

        _backups.runRestore(ADMIN, backup, "127.0.0.1");

        verify(_jobs).run(eq("restore"), anyString(), eq(Map.of("BACKUP_FOLDER", backup.folder())), any(Duration.class));
        verify(_jobs).restart(eq("auth-server"), any());
        verify(_jobs).restart(eq("mcp-server"), any());
        assertFalse(_maintenance.isActive());
        List<BackupRecord> list = _backups.list();
        assertEquals(2, list.size(), "the list is rebuilt from the backup folders");
        assertTrue(list.stream().anyMatch(b -> b.kind().equals("safety")));
        assertEquals("completed", _backups.restores().getFirst().status());
        assertEquals(1, _audit.find(null, "RESTORE", null, null, 10, 0).size());
    }

    @Test
    void restoreDoesNotStartWhenTheSafetyBackupFails() throws Exception {
        when(_jobs.run(eq("backup"), anyString(), anyMap(), any())).thenAnswer(call -> writeBackup(call.getArgument(2)));
        BackupRecord backup = waitFor(_backups.startBackup(ADMIN, "127.0.0.1").id());
        when(_jobs.run(eq("backup"), anyString(), anyMap(), any())).thenReturn(new KubernetesJobs.JobResult(false, "disk full"));

        _backups.runRestore(ADMIN, backup, "127.0.0.1");

        verify(_jobs, never()).run(eq("restore"), anyString(), anyMap(), any());
        assertFalse(_maintenance.isActive());
        assertEquals("failed", _backups.restores().getFirst().status());
    }

    @Test
    void failedRestoreStaysInMaintenance() throws Exception {
        when(_jobs.run(eq("backup"), anyString(), anyMap(), any())).thenAnswer(call -> writeBackup(call.getArgument(2)));
        BackupRecord backup = waitFor(_backups.startBackup(ADMIN, "127.0.0.1").id());
        Thread.sleep(1100);
        when(_jobs.run(eq("restore"), anyString(), anyMap(), any())).thenReturn(new KubernetesJobs.JobResult(false, "pg_restore: error"));
        _backups.runRestore(ADMIN, backup, "127.0.0.1");

        assertTrue(_maintenance.isActive());
        assertTrue(_maintenance.message().contains("failed"));
        verify(_jobs, never()).restart(anyString(), any());
        assertEquals("failed", _backups.restores().getFirst().status());
    }

    /** What the backup Job writes (backup.sh), done by the fake Kubernetes client. */
    private static KubernetesJobs.JobResult writeBackup(Map<String, String> env) {
        try {
            Path folder = Files.createDirectories(backups.resolve(env.get("BACKUP_FOLDER")));
            for (String db : List.of("knowledge", "webapp", "keycloak")) {
                Files.writeString(folder.resolve(db + ".dump"), "dump of " + db);
            }
            Files.writeString(folder.resolve("backup.json"), "{\"format\":1,\"folder\":\"" + env.get("BACKUP_FOLDER") + "\",\"kind\":\"" + env.get("BACKUP_KIND")
                    + "\",\"requested_by\":\"" + env.get("BACKUP_REQUESTED_BY") + "\",\"requested_at\":\"" + env.get("BACKUP_REQUESTED_AT") + "\",\"finished_at\":\""
                    + OffsetDateTime.now() + "\"}");
            return new KubernetesJobs.JobResult(true, "ok");
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }

    private BackupRecord waitFor(long id) throws InterruptedException {
        for (int i = 0; i < 100; i++) {
            BackupRecord record = _backups.get(id);
            if (!"running".equals(record.status()) && !_backups.isRunning()) {
                return record;
            }
            Thread.sleep(100);
        }
        throw new AssertionError("backup " + id + " did not end");
    }
}
