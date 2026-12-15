# `base_environment` & Data Mounts

## `base_environment` Components
Every interaction inherits the agent's `base_environment` unless overridden per run:

```python
base_environment = {
    "type": "remote",                              # managed isolated Linux container
    "sources": [],                                 # GCS buckets or registry skills
    "network": {"allowlist": [{"domain": "*"}]},   # open for dev; tighten for prod
}
```

- **`type: "remote"`**: Provisions a managed Linux container **lazily** on the first interaction (not at `create` time), keeping agent creation cheap.
- **`sources`**: Only two source types are valid — a **Cloud Storage (`gcs`) bucket** or a **Skill Registry skill**.
- **`network`**: Closed by default; open (`*`) during development and restrict to exact domains in production.

## Mounting Cloud Storage Data
- Source format (3 fields):
  ```json
  {"type": "gcs", "source": "gs://my-bucket", "target": "/.agent/data"}
  ```
- Conventional mount path: `/.agent/data`. Mounted files appear as ordinary local files inside the sandbox.

## P4SA Access Requirement
- The platform reads private buckets using its **per-project service account (P4SA)**, not your personal user credentials.
- **Gotcha**: If P4SA lacks read permission on the bucket, `agents.create` still succeeds and the mount appears configured, but reading files at runtime fails with a `"not found"` error. Grant P4SA read access when mounting the bucket.
