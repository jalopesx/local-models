{{- define "embedding-server.name" -}}
{{- .Chart.Name | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{- define "embedding-server.labels" -}}
app.kubernetes.io/name: {{ include "embedding-server.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/part-of: local-models
app.kubernetes.io/managed-by: {{ .Release.Service }}
helm.sh/chart: {{ printf "%s-%s" .Chart.Name .Chart.Version }}
{{- end -}}

{{- define "embedding-server.selectorLabels" -}}
app.kubernetes.io/name: {{ include "embedding-server.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end -}}
