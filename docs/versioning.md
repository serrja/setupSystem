# Versioning

The host wheel versions the application and its embedded SDK together. Independently installed plugins declare their host compatibility using normal Python dependencies and keep their own distribution versions. The shared provider allocates the host release version from the source `pyproject.toml`. See [release delivery](release_guide.md).
