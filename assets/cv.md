{{- /* CV fields are plain text. Escape Markdown punctuation before inserting them. */ -}}
{{- define "cv-text" -}}
  {{- $text := replaceRE "([\\\\`*_\\[\\]<>])" `\${1}` (strings.TrimSpace (string .)) -}}
  {{- replaceRE `(?m)^(#{1,6}|[-+])([ \t])` `\${1}${2}` $text -}}
{{- end -}}
{{- define "cv-link" -}}
  {{- $label := or .label .name .url -}}
  {{- if .url -}}
    [{{ template "cv-text" $label }}](<{{ replace (replace .url "<" "%3C") ">" "%3E" }}>)
  {{- else -}}
    {{ template "cv-text" $label }}
  {{- end -}}
{{- end -}}
{{- define "cv-period" -}}
  {{- with .start }}{{ template "cv-text" . }}{{ end -}}
  {{- if and .start .end }} – {{ end -}}
  {{- with .end }}{{ template "cv-text" . }}{{ end -}}
{{- end -}}
{{- define "cv-details" -}}
  {{- if or .start .end }}{{ "\n\n" }}{{ template "cv-period" . }}{{ end -}}
  {{- with .summary }}{{ "\n\n" }}{{ template "cv-text" . }}{{ end -}}
  {{- with .bullets }}{{ "\n" }}{{ range . }}{{ "\n- " }}{{ template "cv-text" . }}{{ end }}{{ end -}}
{{- end -}}
# {{ template "cv-text" .profile.name }}
{{- if or .profile.role .profile.location }}

{{ with .profile.role }}{{ template "cv-text" . }}{{ end }}{{ if and .profile.role .profile.location }} · {{ end }}{{ with .profile.location }}{{ template "cv-text" . }}{{ end }}
{{- end }}
{{- if or .profile.summary .profile.links }}

## {{ i18n "about" }}
{{- with .profile.summary }}

{{ template "cv-text" . }}
{{- end }}
{{- with .profile.links }}
{{ range . }}
- {{ template "cv-link" . }}
{{- end }}{{ end }}{{ end }}
{{- with .experience }}

## {{ i18n "experience" }}
{{- range . }}
{{- $company := .company }}
{{- with .company }}

### {{ template "cv-text" . }}
{{- end }}
{{- if .roles }}{{ template "cv-details" . }}{{ end }}
{{- range .roles | default (slice .) }}
{{- with .role }}

{{ if $company }}####{{ else }}###{{ end }} {{ template "cv-text" . }}
{{- end }}{{ template "cv-details" . }}
{{- end }}{{ end }}{{ end }}
{{- with .education }}

## {{ i18n "education" }}
{{- range . }}
{{- if or .degree .school }}

### {{ with .degree }}{{ template "cv-text" . }}{{ end }}{{ if and .degree .school }} — {{ end }}{{ with .school }}{{ template "cv-text" . }}{{ end }}
{{- end }}
{{- if or .start .end }}

{{ template "cv-period" . }}
{{- end }}{{ end }}{{ end }}
{{- with .projects }}

## {{ i18n "projects" }}
{{- range . }}
{{- if or .name .url }}

### {{ template "cv-link" . }}
{{- end }}
{{- with .summary }}

{{ template "cv-text" . }}
{{- end }}{{ end }}{{ end }}
{{- with .skills }}

## {{ i18n "skills" }}
{{ range . }}
- {{ template "cv-text" . }}
{{- end }}{{ end }}
{{- with .spoken_languages }}

## {{ i18n "languages" }}
{{ range . }}
- {{ template "cv-text" .name }}{{ with .level }} — {{ template "cv-text" . }}{{ end }}
{{- end }}{{ end }}
{{- $contact := uniq (slice .profile.email .contact.email .profile.url .contact.website) -}}
{{- if or .profile.email .contact.email .profile.url .contact.website }}

## {{ i18n "contact" }}
{{ range $contact }}{{ with . }}
- {{ . }}
{{- end }}{{ end }}{{ end }}
