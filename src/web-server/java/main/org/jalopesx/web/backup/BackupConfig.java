package org.jalopesx.web.backup;

import org.jalopesx.web.config.LocalModelsProperties;
import org.springframework.boot.autoconfigure.condition.ConditionalOnMissingBean;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.context.annotation.Lazy;

/** The Kubernetes client is created only when first used (the web-server also starts outside Kubernetes, without backups). */
@Configuration
public class BackupConfig {

    @Bean
    @Lazy
    @ConditionalOnMissingBean(KubernetesJobs.class)
    KubernetesJobs kubernetesJobs(LocalModelsProperties properties) {
        return new KubernetesJobsClient(properties);
    }
}
