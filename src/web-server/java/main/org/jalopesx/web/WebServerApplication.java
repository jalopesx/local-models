package org.jalopesx.web;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.context.properties.ConfigurationPropertiesScan;
import org.springframework.scheduling.annotation.EnableScheduling;

/** web-server: chat with the local LLM, knowledge-base administration, conversations, audit and backups. */
@SpringBootApplication
@ConfigurationPropertiesScan
@EnableScheduling
public class WebServerApplication {

    public static void main(String[] args) {
        SpringApplication.run(WebServerApplication.class, args);
    }
}
