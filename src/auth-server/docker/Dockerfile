# auth-server image: Keycloak with the BrainPlay login theme and the local-models realm.
# Build context: src/auth-server (only config/ is sent: Dockerfile.dockerignore); the logo comes from docs/logos
# as the named build context "logos". Normally built by src/auth-server/build-auth-server.ps1 (mvn -Pimage):
#   docker build -t auth-server:<version> --build-arg KEYCLOAK_IMAGE=<keycloak.image> --build-context logos=docs/logos -f src/auth-server/docker/Dockerfile src/auth-server
# Image version and Keycloak base image: pom.xml (auth-server.image.tag, keycloak.image).
ARG KEYCLOAK_IMAGE=quay.io/keycloak/keycloak:26.6.3

FROM ${KEYCLOAK_IMAGE} AS builder
# Build-time options (an optimised build starts faster and is checked once, here).
ENV KC_DB=postgres \
    KC_HEALTH_ENABLED=true \
    KC_METRICS_ENABLED=false
COPY config/themes/brainplay /opt/keycloak/themes/brainplay
COPY --from=logos logo-brainplaysolutions.png /opt/keycloak/themes/brainplay/login/resources/img/logo-brainplaysolutions.png
RUN /opt/keycloak/bin/kc.sh build

FROM ${KEYCLOAK_IMAGE}
COPY --from=builder /opt/keycloak/ /opt/keycloak/
# Imported with --import-realm on the first start only (an existing realm is never overwritten).
# ${...} placeholders are filled from environment variables bound to Kubernetes Secrets.
COPY config/realm-local-models.json /opt/keycloak/data/import/realm-local-models.json
ENTRYPOINT ["/opt/keycloak/bin/kc.sh"]
CMD ["start", "--optimized", "--import-realm"]
