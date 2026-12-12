package org.jalopesx.web.backup;

import java.time.Duration;
import java.util.Map;

/** The Kubernetes operations used by backups and restores (fixed templates; the implementation is replaced in the unit tests). */
public interface KubernetesJobs {

    /**
     * Creates a Job from a fixed template and waits until it ends.
     *
     * @param kind backup or restore (selects the template, the image command and the database Secret)
     * @param environment values passed to the script (folder, metadata)
     */
    JobResult run(String kind, String name, Map<String, String> environment, Duration timeout);

    /** Restarts a Deployment (like kubectl rollout restart) and waits until it is ready again. */
    void restart(String deployment, Duration timeout);

    record JobResult(boolean succeeded, String log) {
    }
}
