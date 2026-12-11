package org.jalopesx.spike;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;

/** Spike S2: Spring Boot on JDK 26 with OIDC login, MCP client, Flyway and the Kubernetes client. Throwaway code. */
@SpringBootApplication
public class SpikeApplication {

    public static void main(String[] args) {
        SpringApplication.run(SpikeApplication.class, args);
    }
}
