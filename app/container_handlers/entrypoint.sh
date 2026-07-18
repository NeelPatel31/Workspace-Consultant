#!/bin/sh
set -e

# /sandbox_data is a bind mount: its ownership and permissions come from the
# host and CANNOT be set at image-build time (the mount masks the image layer).
# Fix the shared top-level tree here so the agent user can traverse and read it.
# Per-session rwx directories are provisioned separately at runtime by the app
# (see docker_client.provision_session).

mkdir -p /sandbox_data/sessions

# r-x for the agent on the shared tree. The agent is the only non-root user in
# this image, so the "others" bits (5 = r-x) effectively grant it access even
# when the host owns the mounted files.
chmod 755 /sandbox_data /sandbox_data/sessions 2>/dev/null || true

if [ -d /sandbox_data/default_skills ]; then
    # a+rX  -> read for all; execute/traverse on directories (and already-exec
    #          files) so the agent can descend into the skills tree.
    # go-w  -> strip write from group/others so it is r-x (not rwx). a+rX alone
    #          is additive and would leave a world-writable (777) host dir as-is.
    chmod -R a+rX,go-w /sandbox_data/default_skills 2>/dev/null || true
fi

# The chmods above require root, so this entrypoint starts as root. Drop to the
# unprivileged agent user for the actual process (net effect == USER agent).
exec gosu "${AGENT_USER:-agent}" "$@"
