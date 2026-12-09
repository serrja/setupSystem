# Docker

Choose a daemon mode in Settings and review an existing local context with **Set up mode**.
The preview shows the service, socket, context and Engine ID. The confirmed action stores the
selection in the current user's setupSystem configuration directory. Prune rechecks that
context, socket and Engine identity before removing the selected image.

Use the separate actions to create a context, configure the rootless daemon, or start and stop
the reviewed service. Access to the rootful socket grants root-equivalent control. Prune requires
an explicit dangling image selection and preserves volumes. [Docker contexts](https://docs.docker.com/engine/manage-resources/contexts/).
