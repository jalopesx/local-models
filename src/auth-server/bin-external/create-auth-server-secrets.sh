#!/usr/bin/env bash
# Creates the Kubernetes Secrets of the auth-server (Keycloak).
#   - auth-server-web-client (key "secret"): client secret of the web-server OIDC client.
#   - auth-server-first-admin (keys "username" and "password"): the first administrator of the local-models realm.
#     The password is temporary: Keycloak asks for a new one at the first sign-in.
# Values are random, sent to kubectl through standard input and never printed. Existing Secrets are never changed: the
# realm is imported (and reads them) only on Keycloak's first start. The temporary password always satisfies the realm
# password policy (12+ characters, upper case, lower case and digits); otherwise Keycloak would refuse to import the realm.
# Run by deploy-auth-server.sh. Usage: ./create-auth-server-secrets.sh [--namespace NAME] [--admin-username NAME]
set -euo pipefail
NAMESPACE="local-models"
ADMIN_USERNAME="admin"
while [ $# -gt 0 ]; do
    case "$1" in
        --namespace) NAMESPACE="$2"; shift 2 ;;
        --admin-username) ADMIN_USERNAME="$2"; shift 2 ;;
        *) echo "Unknown argument: $1" >&2; exit 2 ;;
    esac
done

if ! printf '%s' "$ADMIN_USERNAME" | grep -Eq '^[a-z0-9._-]{3,64}$'; then
    echo "--admin-username must have 3 to 64 lower-case letters, digits, '.', '_' or '-'" >&2
    exit 2
fi

random_password() {
    # 64 symbols, read from the kernel random generator; retried until the password policy is satisfied.
    local password
    while true; do
        password="$(LC_ALL=C tr -dc 'A-Za-z0-9_-' < /dev/urandom | head -c "$1")"
        if printf '%s' "$password" | grep -q '[A-Z]' && printf '%s' "$password" | grep -q '[a-z]' && printf '%s' "$password" | grep -q '[0-9]'; then
            printf '%s' "$password"
            return
        fi
    done
}

secret_exists() {
    [ -n "$(kubectl -n "$NAMESPACE" get secret "$1" --ignore-not-found -o name)" ]
}

kubectl get namespace "$NAMESPACE" > /dev/null 2>&1 || kubectl create namespace "$NAMESPACE" > /dev/null

if secret_exists auth-server-web-client; then
    echo "Secret auth-server-web-client already exists: not changed"
else
    kubectl apply -f - > /dev/null <<MANIFEST
apiVersion: v1
kind: Secret
metadata:
  name: auth-server-web-client
  namespace: $NAMESPACE
  labels:
    app.kubernetes.io/name: auth-server
    app.kubernetes.io/part-of: local-models
type: Opaque
stringData:
  secret: "$(random_password 32)"
MANIFEST
    echo "Secret auth-server-web-client created"
fi

if secret_exists auth-server-first-admin; then
    echo "Secret auth-server-first-admin already exists: not changed"
else
    kubectl apply -f - > /dev/null <<MANIFEST
apiVersion: v1
kind: Secret
metadata:
  name: auth-server-first-admin
  namespace: $NAMESPACE
  labels:
    app.kubernetes.io/name: auth-server
    app.kubernetes.io/part-of: local-models
type: Opaque
stringData:
  username: "$ADMIN_USERNAME"
  password: "$(random_password 24)"
MANIFEST
    echo "Secret auth-server-first-admin created"
fi

echo
echo "First administrator: user name '$ADMIN_USERNAME' (if the Secret was created now)."
echo "Show the temporary password (only you should see it):"
echo "  kubectl -n $NAMESPACE get secret auth-server-first-admin -o jsonpath='{.data.password}' | base64 -d"
