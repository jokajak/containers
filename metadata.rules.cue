// Schema for apps/<name>/metadata.yaml. Validated by .github/scripts/apps.py.

#App: {
	name:    =~"^[a-z0-9][a-z0-9_-]{0,63}$" // must equal the directory name
	version: =~"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$"
	smoke: [...string] & [_, ...] // argv run inside the image, no credentials
}
