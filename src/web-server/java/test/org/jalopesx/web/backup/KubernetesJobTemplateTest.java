package org.jalopesx.web.backup;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;

import org.jalopesx.web.config.LocalModelsProperties;
import org.junit.jupiter.api.Test;

import io.kubernetes.client.openapi.JSON;
import io.kubernetes.client.openapi.models.V1Container;
import io.kubernetes.client.openapi.models.V1EnvVar;
import io.kubernetes.client.openapi.models.V1Job;
import io.kubernetes.client.openapi.models.V1PodSpec;

/** The fixed Job templates of the backup and the restore. */
class KubernetesJobTemplateTest {

    private static final LocalModelsProperties.Backup SETTINGS = new LocalModelsProperties.Backup("/backups", "/run/desktop/mnt/host/c/work/local-models-backups",
            "local-models", "pgvector/pgvector:1.0.0-pg18-trixie", "vector-db-server.local-models.svc.cluster.local", 30, List.of("auth-server", "mcp-server"));

    @Test
    void backupJobUsesTheReadOnlyUserAndTheBackupFolder() throws Exception {
        V1Job job = KubernetesJobsClient.job(SETTINGS, "backup", "backup-test", Map.of("BACKUP_FOLDER", "backup-20261211-120000"), Duration.ofMinutes(30));
        V1PodSpec pod = job.getSpec().getTemplate().getSpec();
        V1Container container = pod.getContainers().getFirst();
        Map<String, V1EnvVar> env = container.getEnv().stream().collect(Collectors.toMap(V1EnvVar::getName, e -> e));

        assertEquals("vector-db-backup", env.get("PGPASSWORD").getValueFrom().getSecretKeyRef().getName());
        assertEquals("vector-db-server.local-models.svc.cluster.local", env.get("PGHOST").getValue());
        assertEquals("backup-20261211-120000", env.get("BACKUP_FOLDER").getValue());
        assertEquals("pgvector/pgvector:1.0.0-pg18-trixie", container.getImage());
        assertEquals(List.of("sh", "-c"), container.getCommand().subList(0, 2));
        assertTrue(container.getCommand().get(2).contains("pg_dump"));
        assertEquals("/run/desktop/mnt/host/c/work/local-models-backups", pod.getVolumes().getFirst().getHostPath().getPath());
        assertEquals("/backups", container.getVolumeMounts().getFirst().getMountPath());
        assertEquals("Never", pod.getRestartPolicy());
        assertFalse(pod.getAutomountServiceAccountToken(), "the job does not talk to Kubernetes");
        assertEquals(0, job.getSpec().getBackoffLimit());
        assertEquals(1800L, job.getSpec().getActiveDeadlineSeconds());
        assertFalse(container.getSecurityContext().getAllowPrivilegeEscalation());

        // Written for the manual check in the cluster (docs/dev/k8s-deployment): kubectl create -f target/web-server/build/backup-job-template.json
        Path buildDirectory = Path.of(System.getProperty("build.directory", "target"));
        Files.createDirectories(buildDirectory);
        Files.writeString(buildDirectory.resolve("backup-job-template.json"), new JSON().serialize(job));
    }

    @Test
    void restoreJobUsesTheRestoreUser() {
        V1Job job = KubernetesJobsClient.job(SETTINGS, "restore", "restore-test", Map.of("BACKUP_FOLDER", "backup-20261211-120000"), Duration.ofMinutes(30));
        V1Container container = job.getSpec().getTemplate().getSpec().getContainers().getFirst();
        assertEquals("vector-db-restore", container.getEnv().stream().filter(e -> e.getName().equals("PGPASSWORD")).findFirst().orElseThrow().getValueFrom().getSecretKeyRef().getName());
        assertTrue(container.getCommand().get(2).contains("pg_restore"));
    }

    @Test
    void onlyTheTwoFixedTemplatesExist() {
        assertThrows(IllegalArgumentException.class, () -> KubernetesJobsClient.job(SETTINGS, "shell", "x", Map.of(), Duration.ofMinutes(1)));
    }
}
