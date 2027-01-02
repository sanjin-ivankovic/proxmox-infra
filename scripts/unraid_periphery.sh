#!/bin/bash
# Install or update the Komodo Periphery agent on Unraid, as a container.
#
# Unraid is not a managed LXC: it boots from flash, so the komodo_periphery
# role (binary and systemd unit) does not fit, and it has no docker compose.
# The agent's image brings its own compose for the stacks Komodo deploys.
#
# Run from the repo root on the laptop, and again after every version bump
# (Renovate raises the tag below together with Komodo Core) or a changed secret:
#   make -C ansible unraid-periphery
# which reads the secrets from Vault and sends them ahead of this script.
#
# The Docker socket makes the agent root on Unraid. What limits it: the
# firewall lets only Komodo Core reach 8120, the agent accepts only Core's
# address and key, and shell access through Komodo is off.
set -euo pipefail

IMAGE=ghcr.io/moghtech/komodo-periphery:2.4.0
ADDRESS=10.130.0.30
CORE_IP=10.140.0.14
# Public key, the same as komodo_core_public_key in group_vars/all/vars.yml.
CORE_PUBLIC_KEY='MCowBQYDK2VuAyEA9Ue2CwwP/J6d7vppBYoS9386qq5TNlaaXkPyFF9/BlY='
# The agent hands paths under its root to the Docker daemon, so the path must
# be the same inside and outside the container.
ROOT=/mnt/user/appdata/komodo-periphery

# What stacks on this server reference as [[NAME]]. Periphery reads secrets
# from a config file only, never from its environment.
SECRETS="WEB_PASSWORD GATUS_NTFY_TOKEN NTFY_AUTH_USERS"

for name in $SECRETS; do
  [ -n "${!name:-}" ] || { echo "$name is empty: run make -C ansible unraid-periphery" >&2; exit 1; }
done
[ -d /mnt/user/appdata ] || { echo "no /mnt/user/appdata: is this Unraid, with the array started?" >&2; exit 1; }

# Pull first: a failed download leaves the running agent alone.
docker pull "$IMAGE"
install -d -m 0700 "$ROOT" "$ROOT/keys"
(
  umask 077
  echo "[secrets]"
  for name in $SECRETS; do
    value=${!name//\\/\\\\}
    printf '%s = "%s"\n' "$name" "${value//\"/\\\"}"
  done
) > "$ROOT/secrets.config.toml"
chmod 0600 "$ROOT/secrets.config.toml"

# always, not unless-stopped: Unraid runs docker stop on every container when it
# shuts down, and unless-stopped would leave the agent down after the reboot.
docker rm -f komodo-periphery >/dev/null 2>&1 || true
docker run -d --name komodo-periphery --init --restart always \
  --label net.unraid.docker.icon=https://cdn.jsdelivr.net/gh/homarr-labs/dashboard-icons/png/komodo.png \
  --label net.unraid.docker.webui=https://komodo.example.com \
  -p "$ADDRESS:8120:8120" \
  -e TZ=Europe/Berlin \
  -e PERIPHERY_ROOT_DIRECTORY="$ROOT" \
  -e PERIPHERY_ALLOWED_IPS="$CORE_IP" \
  -e PERIPHERY_CORE_PUBLIC_KEYS="$CORE_PUBLIC_KEY" \
  -e PERIPHERY_DISABLE_TERMINALS=true \
  -e PERIPHERY_DISABLE_CONTAINER_TERMINALS=true \
  -v /var/run/docker.sock:/var/run/docker.sock \
  -v "$ROOT:$ROOT" \
  -v "$ROOT/keys:/config/keys" \
  -v "$ROOT/secrets.config.toml:/config/secrets.config.toml:ro" \
  "$IMAGE" >/dev/null

sleep 5
if [ "$(docker inspect -f '{{.State.Running}} {{.RestartCount}}' komodo-periphery)" != "true 0" ]; then
  echo "the agent does not stay up:" >&2
  docker logs --tail 20 komodo-periphery >&2
  exit 1
fi
docker logs --tail 10 komodo-periphery
echo "komodo-periphery is running; it turns healthy once Komodo Core connects"
