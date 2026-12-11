# auth-server image: Keycloak with the BrainPlay login theme and the local-models realm.
# Build from the parent folder (src/infra/docker), passing the configuration and the logo
# as named build contexts (they live outside this build context):
#   cd src/infra/docker
#   docker build -t auth-server:1.0 --build-context auth-config=../../../config/auth-server --build-context logos=../../../docs/logos -f auth-server/Dockerfile .
ARG KEYCLOAK_IMAGE=quay.io/keycloak/keycloak:26.6.3

FROM ${KEYCLOAK_IMAGE} AS builder
# Build-time options (an optimised build starts faster and is checked once, here).
ENV KC_DB=postgres \
    KC_HEALTH_ENABLED=true \
    KC_METRICS_ENABLED=false
COPY --from=auth-config themes/brainplay /opt/keycloak/themes/brainplay
COPY --from=logos logo-brainplaysolutions.png /opt/keycloak/themes/brainplay/login/resources/img/logo-brainplaysolutions.png
RUN /opt/keycloak/bin/kc.sh build

FROM ${KEYCLOAK_IMAGE}
COPY --from=builder /opt/keycloak/ /opt/keycloak/
# Imported with --import-realm on the first start only (an existing realm is never overwritten).
# ${...} placeholders are filled from environment variables bound to Kubernetes Secrets.
COPY --from=auth-config realm-local-models.json /opt/keycloak/data/import/realm-local-models.json
ENTRYPOINT ["/opt/keycloak/bin/kc.sh"]
CMD ["start", "--optimized", "--import-realm"]
