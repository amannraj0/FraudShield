{{- define "fraudshield.name" -}}{{ .Release.Name }}-fraudshield{{- end -}}
{{- define "fraudshield.labels" -}}
app.kubernetes.io/name: fraudshield
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
{{- end -}}
