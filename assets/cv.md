{{- /* CV fields are plain text. Escape Markdown punctuation before inserting them. */ -}}
{{- define "cv-text" -}}
  {{- $text := replaceRE "([\\\\`*_\\[\\]<>])" `\${1}` (strings.TrimSpace (string .)) -}}
  {{- replaceRE `(?m)^(#{1,6}|[-+])([ \t])` `\${1}${2}` $text -}}
{{- end -}}
{{- define "cv-inline-text" -}}
  {{- template "cv-text" (replaceRE `\s*[\r\n]+\s*` " " (string .)) -}}
{{- end -}}
{{- define "cv-link" -}}
  {{- $label := or .label .name .url -}}
  {{- if .url -}}
    [{{ template "cv-text" $label }}](<{{ replace (replace .url "<" "%3C") ">" "%3E" }}>)
  {{- else -}}
    {{ template "cv-text" $label }}
  {{- end -}}
{{- end -}}
{{- define "cv-date" -}}
  {{- if eq (printf "%T" .) "time.Time" }}{{ .Format "2006-01-02" }}{{ else }}{{ template "cv-inline-text" . }}{{ end -}}
{{- end -}}
{{- define "cv-period" -}}
  {{- with .start }}{{ template "cv-date" . }}{{ end -}}
  {{- if and .start .end }} – {{ end -}}
  {{- with .end }}{{ template "cv-date" . }}{{ end -}}
{{- end -}}
{{- define "cv-work-period" -}}
  {{- if not .start }}{{ i18n "work_period_until" }} {{ end -}}
  {{- template "cv-period" . -}}
  {{- if not .end }} – {{ i18n "work_period_present" }}{{ end -}}
{{- end -}}
{{- define "cv-details" -}}
  {{- if or .start .end }}{{ "\n\n" -}}
    {{- template "cv-work-period" . -}}
  {{- end -}}
  {{- with .summary }}{{ "\n\n" }}{{ template "cv-text" . }}{{ end -}}
  {{- with .bullets }}{{ "\n" }}{{ range . }}{{ "\n- " }}{{ template "cv-text" . }}{{ end }}{{ end -}}
  {{- with partial "util/experience-tags.html" .tags -}}
    {{- "\n\n" -}}
    {{- range $i, $tag := . }}{{ if $i }} · {{ end }}{{ template "cv-inline-text" $tag }}{{ end -}}
  {{- end -}}
{{- end -}}
{{- define "cv-entry-metadata" -}}
  {{- $entry := .entry -}}
  {{- $separator := .separator -}}
  {{- with $entry.date }}{{ $separator }}{{ template "cv-date" . }}{{ end -}}
  {{- with $entry.context }}{{ $separator }}{{ template "cv-inline-text" . }}{{ end -}}
  {{- if and (not .list) $entry.summary }}{{ $separator }}{{ template "cv-text" $entry.summary }}{{ end -}}
  {{- with $entry.links -}}
    {{- $separator }}{{ range $i, $link := . }}{{ if $i }} · {{ end -}}
      {{- $label := replaceRE `\s*[\r\n]+\s*` " " (or $link.label $link.url) -}}
      {{- template "cv-link" (dict "url" $link.url "label" $label) -}}
    {{- end -}}
  {{- end -}}
  {{- with $entry.role_ref -}}
    {{- with index $.roles (string .) }}{{ $separator }}{{ template "cv-inline-text" (i18n "role_reference_text" .) }}{{ end -}}
  {{- end -}}
{{- end -}}
{{- define "cv-section" -}}
{{- $section := .section -}}
{{- $list := or (eq $section.placement "highlights") (eq $section.layout "list") -}}
{{- with $section.entries }}

## {{ template "cv-inline-text" $section.title }}
{{- if $list }}{{ "\n" }}{{ end }}
{{- range . }}
{{- if $list }}
- **{{ template "cv-inline-text" .title }}**{{ with .summary }} – {{ template "cv-inline-text" . }}{{ end }}
{{- else }}

### {{ template "cv-inline-text" .title }}
{{- end }}
{{- template "cv-entry-metadata" (dict "entry" . "roles" $.roles "list" $list "separator" (cond $list "  \n  " "\n\n")) }}
{{- end }}{{ end }}
{{- end -}}
# {{ template "cv-text" .profile.name }}
{{- if or .profile.role .profile.location }}

{{ with .profile.role }}{{ template "cv-text" . }}{{ end }}{{ if and .profile.role .profile.location }} · {{ end }}{{ with .profile.location }}{{ template "cv-text" . }}{{ end }}
{{- end }}
{{- with .profile.intro }}

{{ template "cv-inline-text" . }}
{{- end }}
{{- with ._solidresume.contactItems }}

## {{ i18n "contact" }}
{{ range . }}
- {{ template "cv-link" . }}
{{- end }}{{ end }}
{{- $links := ._solidresume.legacyContact.links -}}
{{- if or .profile.summary $links }}

## {{ i18n "about" }}
{{- with .profile.summary }}

{{ template "cv-text" . }}
{{- end }}
{{- with $links }}
{{ range . }}
- {{ template "cv-link" . }}
{{- end }}{{ end }}{{ end }}
{{- range where (.sections | default slice) "placement" "highlights" -}}
  {{- template "cv-section" (dict "section" . "roles" $._solidresume.roles) -}}
{{- end -}}
{{- with .core_competencies }}

## {{ i18n "core_competencies" }}

{{ range $i, $item := . }}{{ if $i }} · {{ end }}{{ template "cv-inline-text" $item }}{{ end }}
{{- end }}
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
{{- with .earlier_experience }}

## {{ i18n "earlier_experience" }}
{{ range . }}
- {{ with .role }}{{ template "cv-inline-text" . }}{{ end }}{{ if and .role .company }} · {{ end }}{{ with .company }}{{ template "cv-inline-text" . }}{{ end }}{{ if or .start .end }} · {{ template "cv-work-period" . }}{{ end }}
{{- end }}{{ end }}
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
{{- range .sections -}}
  {{- if ne .placement "highlights" -}}
    {{- template "cv-section" (dict "section" . "roles" $._solidresume.roles) -}}
  {{- end -}}
{{- end -}}
{{- range .tag_sections }}

## {{ template "cv-inline-text" .title }}

{{ range $i, $tag := .tags }}{{ if $i }} · {{ end }}{{ template "cv-inline-text" $tag }}{{ end }}
{{- end }}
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
{{- $contact := ._solidresume.legacyContact -}}
{{- if or $contact.email $contact.details }}

## {{ i18n "contact" }}
{{ with $contact.email }}
- {{ template "cv-link" (dict "url" (print "mailto:" .) "label" .) }}
{{- end }}{{ range $contact.details }}
- {{ template "cv-link" . }}
{{- end }}{{ end }}
