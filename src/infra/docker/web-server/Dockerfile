# web-server: Spring Boot application (chat, knowledge administration, conversations, audit, backups).
# Build the jar first (mvn verify), then from the parent folder (src/infra/docker):
#   docker build -t web-server:1.0 --build-context web-jar=../../../target -f web-server/Dockerfile .
FROM eclipse-temurin:26-jre
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin web
WORKDIR /app
COPY --from=web-jar local-models-web-server.jar /app/web-server.jar
# Settings: /config/application.yaml (a ConfigMap in Kubernetes) overrides the defaults of the jar.
# Secrets: WEBAPP_DB_PASSWORD and WEB_SERVER_CLIENT_SECRET (Kubernetes Secrets).
ENV SPRING_CONFIG_ADDITIONAL_LOCATION=optional:file:/config/ \
    JAVA_TOOL_OPTIONS="-XX:MaxRAMPercentage=75 -Djava.security.egd=file:/dev/urandom"
USER 10001
EXPOSE 8080
ENTRYPOINT ["java", "-jar", "/app/web-server.jar"]
