package org.jalopesx.web.backup;

import java.io.IOException;
import java.io.InputStream;
import java.io.UncheckedIOException;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.time.Instant;
import java.time.OffsetDateTime;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

import org.jalopesx.web.config.LocalModelsProperties;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import io.kubernetes.client.custom.V1Patch;
import io.kubernetes.client.openapi.ApiClient;
import io.kubernetes.client.openapi.ApiException;
import io.kubernetes.client.openapi.apis.AppsV1Api;
import io.kubernetes.client.openapi.apis.BatchV1Api;
import io.kubernetes.client.openapi.apis.CoreV1Api;
import io.kubernetes.client.openapi.models.V1Capabilities;
import io.kubernetes.client.openapi.models.V1Container;
import io.kubernetes.client.openapi.models.V1Deployment;
import io.kubernetes.client.openapi.models.V1DeploymentStatus;
import io.kubernetes.client.openapi.models.V1EnvVar;
import io.kubernetes.client.openapi.models.V1EnvVarSource;
import io.kubernetes.client.openapi.models.V1HostPathVolumeSource;
import io.kubernetes.client.openapi.models.V1Job;
import io.kubernetes.client.openapi.models.V1JobSpec;
import io.kubernetes.client.openapi.models.V1JobStatus;
import io.kubernetes.client.openapi.models.V1ObjectMeta;
import io.kubernetes.client.openapi.models.V1Pod;
import io.kubernetes.client.openapi.models.V1PodSpec;
import io.kubernetes.client.openapi.models.V1PodTemplateSpec;
import io.kubernetes.client.openapi.models.V1ResourceRequirements;
import io.kubernetes.client.openapi.models.V1SecretKeySelector;
import io.kubernetes.client.openapi.models.V1SecurityContext;
import io.kubernetes.client.openapi.models.V1Volume;
import io.kubernetes.client.openapi.models.V1VolumeMount;
import io.kubernetes.client.custom.Quantity;
import io.kubernetes.client.util.ClientBuilder;
import io.kubernetes.client.util.PatchUtils;

/**
 * Kubernetes client of the web-server (service account web-server; its Role only allows Jobs, reading pod logs and restarting the
 * auth-server and mcp-server Deployments). The Job templates are fixed here: only the backup folder and its metadata vary.
 */
public class KubernetesJobsClient implements KubernetesJobs {

    private static final Logger LOG = LoggerFactory.getLogger(KubernetesJobsClient.class);
    private static final Duration POLL = Duration.ofSeconds(2);

    private final ApiClient _client;
    private final BatchV1Api _batch;
    private final CoreV1Api _core;
    private final AppsV1Api _apps;
    private final LocalModelsProperties.Backup _settings;

    public KubernetesJobsClient(LocalModelsProperties properties) {
        try {
            _client = ClientBuilder.cluster().build();
        } catch (IOException e) {
            throw new UncheckedIOException("not running in Kubernetes: " + e.getMessage(), e);
        }
        _batch = new BatchV1Api(_client);
        _core = new CoreV1Api(_client);
        _apps = new AppsV1Api(_client);
        _settings = properties.backup();
    }

    @Override
    public JobResult run(String kind, String name, Map<String, String> environment, Duration timeout) {
        String ns = _settings.namespace();
        try {
            // The client models carry empty lists for fields newer than the cluster may know (for example
            // evictionResponders): unknown fields are ignored instead of refused (the template is typed, nothing is misspelled).
            _batch.createNamespacedJob(ns, job(_settings, kind, name, environment, timeout)).fieldValidation("Ignore").execute();
            LOG.info("job {} created", name);
            Instant deadline = Instant.now().plus(timeout).plusSeconds(60);
            while (Instant.now().isBefore(deadline)) {
                V1JobStatus status = _batch.readNamespacedJobStatus(name, ns).execute().getStatus();
                if (status != null && status.getSucceeded() != null && status.getSucceeded() > 0) {
                    return new JobResult(true, logs(name));
                }
                if (status != null && status.getFailed() != null && status.getFailed() > 0) {
                    return new JobResult(false, logs(name));
                }
                Thread.sleep(POLL);
            }
            return new JobResult(false, "the job did not end within " + timeout.toMinutes() + " minutes\n" + logs(name));
        } catch (ApiException e) {
            return new JobResult(false, "Kubernetes API error " + e.getCode() + ": " + e.getResponseBody());
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            return new JobResult(false, "interrupted");
        }
    }

    @Override
    public void restart(String deployment, Duration timeout) {
        String ns = _settings.namespace();
        String patch = "{\"spec\":{\"template\":{\"metadata\":{\"annotations\":{\"kubectl.kubernetes.io/restartedAt\":\"" + OffsetDateTime.now() + "\"}}}}}";
        try {
            PatchUtils.patch(V1Deployment.class, () -> _apps.patchNamespacedDeployment(deployment, ns, new V1Patch(patch)).buildCall(null),
                    V1Patch.PATCH_FORMAT_STRATEGIC_MERGE_PATCH, _client);
            LOG.info("deployment {} restarted", deployment);
            Instant deadline = Instant.now().plus(timeout);
            while (Instant.now().isBefore(deadline)) {
                V1Deployment current = _apps.readNamespacedDeployment(deployment, ns).execute();
                if (ready(current)) {
                    return;
                }
                Thread.sleep(POLL);
            }
            throw new IllegalStateException(deployment + " is not ready after " + timeout.toMinutes() + " minutes");
        } catch (ApiException e) {
            throw new IllegalStateException("restart of " + deployment + " failed: HTTP " + e.getCode() + " " + e.getResponseBody(), e);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new IllegalStateException("interrupted", e);
        }
    }

    static boolean ready(V1Deployment deployment) {
        V1DeploymentStatus status = deployment.getStatus();
        int wanted = deployment.getSpec() == null || deployment.getSpec().getReplicas() == null ? 1 : deployment.getSpec().getReplicas();
        return status != null && deployment.getMetadata() != null && status.getObservedGeneration() != null
                && status.getObservedGeneration() >= deployment.getMetadata().getGeneration() && nz(status.getUpdatedReplicas()) == wanted
                && nz(status.getAvailableReplicas()) == wanted && nz(status.getReplicas()) == wanted;
    }

    private static int nz(Integer value) {
        return value == null ? 0 : value;
    }

    /** The fixed Job template. */
    static V1Job job(LocalModelsProperties.Backup settings, String kind, String name, Map<String, String> environment, Duration timeout) {
        boolean restore = "restore".equals(kind);
        if (!restore && !"backup".equals(kind)) {
            throw new IllegalArgumentException("unknown job kind " + kind);
        }
        List<V1EnvVar> env = new ArrayList<>();
        env.add(new V1EnvVar().name("PGHOST").value(settings.databaseHost()));
        env.add(new V1EnvVar().name("PGPASSWORD")
                .valueFrom(new V1EnvVarSource().secretKeyRef(new V1SecretKeySelector().name(restore ? "vector-db-restore" : "vector-db-backup").key("password"))));
        environment.forEach((key, value) -> env.add(new V1EnvVar().name(key).value(value)));
        V1Container container = new V1Container().name(kind)
                .image(settings.databaseImage())
                .imagePullPolicy("IfNotPresent")
                .command(List.of("sh", "-c", script(kind)))
                .env(env)
                .volumeMounts(List.of(new V1VolumeMount().name("backups").mountPath("/backups")))
                .securityContext(new V1SecurityContext().allowPrivilegeEscalation(false).capabilities(new V1Capabilities().drop(List.of("ALL"))))
                .resources(new V1ResourceRequirements().limits(Map.of("memory", Quantity.fromString("1Gi"))).requests(Map.of("memory", Quantity.fromString("128Mi"))));
        V1PodSpec pod = new V1PodSpec().restartPolicy("Never")
                .automountServiceAccountToken(false)
                .containers(List.of(container))
                .volumes(List.of(new V1Volume().name("backups").hostPath(new V1HostPathVolumeSource().path(settings.hostFolder()).type("DirectoryOrCreate"))));
        Map<String, String> labels = Map.of("app.kubernetes.io/name", "database-" + kind, "app.kubernetes.io/part-of", "local-models",
                "app.kubernetes.io/managed-by", "web-server");
        return new V1Job().apiVersion("batch/v1")
                .kind("Job")
                .metadata(new V1ObjectMeta().name(name).labels(labels))
                .spec(new V1JobSpec().backoffLimit(0)
                        .ttlSecondsAfterFinished(86400)
                        .activeDeadlineSeconds(timeout.toSeconds())
                        .template(new V1PodTemplateSpec().metadata(new V1ObjectMeta().labels(labels)).spec(pod)));
    }

    static String script(String kind) {
        try (InputStream in = KubernetesJobsClient.class.getResourceAsStream("/backup/" + kind + ".sh")) {
            if (in == null) {
                throw new IllegalStateException("backup/" + kind + ".sh is missing");
            }
            return new String(in.readAllBytes(), StandardCharsets.UTF_8);
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }

    private String logs(String jobName) {
        try {
            List<V1Pod> pods = _core.listNamespacedPod(_settings.namespace()).labelSelector("job-name=" + jobName).execute().getItems();
            StringBuilder text = new StringBuilder();
            for (V1Pod pod : pods) {
                String log = _core.readNamespacedPodLog(pod.getMetadata().getName(), _settings.namespace()).tailLines(50).execute();
                text.append(log == null ? "" : log);
            }
            return text.toString();
        } catch (ApiException e) {
            return "(logs not available: HTTP " + e.getCode() + ")";
        }
    }
}
