#!/usr/bin/env bash
# Return the stack to the image tag that ran before the current one, as recorded
# by deploy.sh in .state/. Running it twice switches back again.
#
#   bash deploy/azure-vm/rollback.sh
set -Eeuo pipefail
umask 077

here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
state="$here/.state"

die() {
	echo "rollback: $*" >&2
	exit 1
}

compose() {
	docker compose --project-name investify --project-directory "$here" \
		--file "$here/compose.yaml" --env-file "$here/.env" "$@"
}

[[ $# -eq 0 ]] || die "usage: bash $0"
[[ -f "$here/.env" ]] || die "missing $here/.env"
[[ -f "$state/previous_tag" ]] || die "no earlier deployment is recorded in $state"
previous="$(cat "$state/previous_tag")"
current="$(cat "$state/current_tag" 2>/dev/null || true)"
[[ "$previous" =~ ^git-[0-9a-f]{12}$ ]] || die "unexpected tag in $state/previous_tag"
docker image inspect "investify-service:$previous" >/dev/null 2>&1 ||
	die "investify-service:$previous is no longer on this VM; deploy its commit again with deploy.sh"

echo "rollback: ${current:-unknown} -> $previous"
INVESTIFY_IMAGE_TAG="$previous" compose up --detach --remove-orphans --wait --wait-timeout 180 ||
	die "investify-service:$previous did not become healthy; inspect 'docker compose -p investify logs service'"
printf '%s\n' "$previous" >"$state/current_tag"
if [[ -n "$current" ]]; then
	printf '%s\n' "$current" >"$state/previous_tag"
fi
printf '%s rollback %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$previous" >>"$state/history"
echo "rollback: investify-service:$previous is running and healthy"
