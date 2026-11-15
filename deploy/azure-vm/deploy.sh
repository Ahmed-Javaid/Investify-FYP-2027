#!/usr/bin/env bash
# Build the Investify service image for one Git commit or tag on this VM and
# restart the stack with it. If the new service does not become healthy, the
# stack returns to the tag that was running. Images are built here from the
# repository and never pushed anywhere.
#
#   bash deploy/azure-vm/deploy.sh <commit-or-tag>     for example: 3f2c1ab0 or mid1-v1.3
set -Eeuo pipefail
umask 077

here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
state="$here/.state"

die() {
	echo "deploy: $*" >&2
	exit 1
}

compose() {
	docker compose --project-name investify --project-directory "$here" \
		--file "$here/compose.yaml" --env-file "$here/.env" "$@"
}

[[ $# -eq 1 ]] || die "usage: bash $0 <commit-or-tag>"
ref="$1"
[[ "$ref" =~ ^[A-Za-z0-9][A-Za-z0-9._/-]{0,127}$ ]] || die "refusing an unusual ref name"
[[ -f "$here/.env" ]] || die "create $here/.env from .env.example first"
grep -Eq '^INVESTIFY_DOMAIN=.+' "$here/.env" || die ".env needs INVESTIFY_DOMAIN"
grep -Eq '^(INVESTIFY_BASIC_AUTH_USERS|INVESTIFY_API_KEYS)=.+' "$here/.env" ||
	die ".env needs INVESTIFY_BASIC_AUTH_USERS or INVESTIFY_API_KEYS; the service refuses to start without one"

repo="$(git -C "$here" rev-parse --show-toplevel)"
git -C "$repo" fetch --quiet --tags origin || echo "deploy: could not fetch origin; using local refs" >&2
commit=""
for candidate in "refs/tags/$ref" "refs/remotes/origin/$ref" "$ref"; do
	if commit="$(git -C "$repo" rev-parse --verify --quiet --end-of-options "${candidate}^{commit}")"; then
		break
	fi
	commit=""
done
[[ -n "$commit" ]] || die "no commit, tag or origin branch named $ref"
tag="git-${commit:0:12}"
image="investify-service:$tag"

if docker image inspect "$image" >/dev/null 2>&1; then
	echo "deploy: $image is already built"
else
	echo "deploy: building $image from $commit"
	# Only tracked files of code/ at that commit form the build context, so the
	# ignored code/.env and raw data can never enter it.
	git -C "$repo" archive --format=tar "$commit:code" |
		docker build --pull --build-arg "INVESTIFY_REVISION=$commit" --tag "$image" -
fi

previous="$(cat "$state/current_tag" 2>/dev/null || true)"
echo "deploy: starting $tag (running before: ${previous:-none})"
if INVESTIFY_IMAGE_TAG="$tag" compose up --detach --remove-orphans --wait --wait-timeout 180; then
	mkdir -p "$state"
	if [[ -n "$previous" && "$previous" != "$tag" ]]; then
		printf '%s\n' "$previous" >"$state/previous_tag"
	fi
	printf '%s\n' "$tag" >"$state/current_tag"
	printf '%s deploy %s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$tag" "$commit" >>"$state/history"
	echo "deploy: $tag is running and healthy"
else
	echo "deploy: $tag did not become healthy; last service log lines:" >&2
	INVESTIFY_IMAGE_TAG="$tag" compose logs --tail 40 service >&2 || true
	if [[ -n "$previous" ]]; then
		echo "deploy: returning to $previous" >&2
		INVESTIFY_IMAGE_TAG="$previous" compose up --detach --remove-orphans --wait --wait-timeout 180 ||
			echo "deploy: $previous did not become healthy either" >&2
	fi
	exit 1
fi

domain="$(sed -n 's/^INVESTIFY_DOMAIN=//p' "$here/.env" | tail -n 1 | tr -d "\"' \r")"
for _ in $(seq 1 30); do
	if curl --silent --show-error --fail --max-time 10 --output /dev/null "https://$domain/health"; then
		echo "deploy: https://$domain/health answers through Caddy"
		exit 0
	fi
	sleep 5
done
echo "deploy: the service is healthy, but https://$domain/health has not answered yet." >&2
echo "deploy: check 'docker compose -p investify logs caddy' and the inbound rules for ports 80 and 443." >&2
exit 3
