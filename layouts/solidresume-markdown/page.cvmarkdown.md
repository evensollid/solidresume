{{- $lang := .Language.Name -}}
{{- $cv := partialCached "util/cv.html" $lang $lang -}}
{{- $document := resources.Get "cv.md" | resources.ExecuteAsTemplate (path.Join $lang "resume.md") $cv -}}
{{- $document.Content -}}
