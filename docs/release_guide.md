# Release guide

Propose changes directly to `main`. The `CI / required` job waits for quality, compatibility and packaging. Branch protections and rulesets are GitHub settings and require a separate reviewed change if their checks differ.

A successful push to `main` can allocate a version through the pinned shared Python release provider. The builder checks out the allocated SHA, injects the Python version in its build checkout, builds the host wheel and sdist and runs installed verification outside that checkout. Its receipt and attestation identify the original event, allocation and actual builder attempt.

The publisher reuses the recorded artifact ID when the provider returns `build-required=false`. Rerun the whole original workflow to recover an interrupted release. The provider verifies the original event and artifacts independently. The Debian workflow verifies the canonical host release and publishes its own offline companion package and plugin wheels. Preserve existing tags and release assets.

The active schema and receipt are defined by the [pinned provider contract](https://github.com/pokerlost/.github/blob/3b732e1e77db9cc78a0bd97eb24c1bff9db35169/docs/python_release_contract.md).
