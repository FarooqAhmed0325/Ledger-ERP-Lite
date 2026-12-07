# Private files

Locally, authenticated attachments and normalized company logos are stored under `private_uploads/`. The directory is never published as a static web folder. Setup creates it automatically. Back it up together with the database and encryption keys.

For production containers it is mounted at `/data/private_uploads`. Multiple backend replicas on one Docker host can share the volume. For multiple hosts, provision a shared persistent filesystem with appropriate locking/access controls or implement an authenticated object-store adapter before scaling across hosts. A local disk alone is not multi-host storage.
