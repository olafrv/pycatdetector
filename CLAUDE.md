# CLAUDE.md

## Release Process

A release is just a git tag. `make github.release` chains: release check (on
`main`, in sync with origin, tag `<VERSION>` not used yet) → black format
check → git-clean check → docker build → full test suite → create and push the
annotated tag `<VERSION>`. No GitHub Release is created and no Docker image is
pushed to any registry (ghcr.io was dropped to stay within free-account package
limits); each host builds locally. Release notes live in `CHANGELOG.md`.

To cut a release:
1. Bump `VERSION` in `METADATA` and add its section to `CHANGELOG.md`.
2. Commit and push to `main`.
3. Run `make github.release`.

### Authentication

No env vars or API tokens are used by the Makefile; the only GitHub access
is `git push` (of `main` and the tag), authenticated by the git credential
helper. The token needs the `repo` scope.

If a push fails with a 403, the stored credential is likely
stale/rotated:
```
printf 'protocol=https\nhost=github.com\n\n' | git credential reject
```
Then run `git push` once — it'll prompt for a fresh username/token and
cache it.

## Local Dev Setup

`install.base` is a **read-only prerequisite check**, not an installer — it
verifies uv/ffmpeg/jq are present and fails with install instructions if not,
rather than silently running `sudo apt install`. The tests run headless (the
GUI has no tests yet).

Python 3.12 and all packages are managed by uv: `pyproject.toml` lists the
direct dependencies and `uv.lock` pins every package. The targets that need
Python use `uv run --locked`, which creates or updates `.venv` automatically.
After editing the dependencies run `uv lock` and commit `uv.lock`; otherwise
these targets and the Docker build fail. Don't use `pip` or `python3 -m venv`.

`make test` sends no notifications. `make test.notify` sends REAL ones through
every channel enabled in `config.yaml`.

## Docker

`docker-compose.yaml` runs the `pycatdetector` service from the local image
`pycatdetector:latest`. Use the Makefile targets rather than raw
`docker compose` commands:

- `make docker.start` / `make docker.restart` — builds the image from the
  current checkout (`docker.build` tags `:<VERSION>` and `:latest`), then
  recreates the container. Nothing is pulled or pushed.
- No cron job or nightly restart is needed: at midnight the app itself starts a
  new log and a new video. Old ones are deleted after `log_keep_days` and
  `videos_keep_days` (`config.yaml`).
- The image installs the packages from `uv.lock` with Ubuntu 24.04's Python 3.12.
- The container runs as uid/gid 1000 (`user:` in compose and `USER` in the
  Dockerfile) with all capabilities dropped; the mounted `config.yaml`,
  `logs/`, `videos/` and `models/` must be owned by uid 1000.

## Credential Hygiene

Never embed credentials in a git remote URL
(`https://user:pass@host/...`) — it's exposed in plaintext by `git remote -v`
and anything that echoes it back. Use the git credential store
(`credential.helper=store`) instead.
