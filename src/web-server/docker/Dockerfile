# web-server: Spring Boot application (chat, knowledge administration, conversations, audit, backups).
# Build context: target/web-server (only web-server.jar is sent: Dockerfile.dockerignore).
# Normally built by src/web-server/build-web-server.ps1 (mvn -Pimage), which builds the jar first:
#   docker build -t web-server:<version> -f src/web-server/docker/Dockerfile target/web-server
# Image version: pom.xml (web-server.image.tag).
FROM eclipse-temurin:26-jre
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin web
WORKDIR /app
COPY web-server.jar /app/web-server.jar
# Settings: /config/application.yaml (a ConfigMap in Kubernetes) overrides the defaults of the jar.
# Secrets: WEBAPP_DB_PASSWORD and WEB_SERVER_CLIENT_SECRET (Kubernetes Secrets).
ENV SPRING_CONFIG_ADDITIONAL_LOCATION=optional:file:/config/ \
    JAVA_TOOL_OPTIONS="-XX:MaxRAMPercentage=75 -Djava.security.egd=file:/dev/urandom"
USER 10001
EXPOSE 8080
ENTRYPOINT ["java", "-jar", "/app/web-server.jar"]
