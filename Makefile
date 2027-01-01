#!/usr/bin/make

# GitHub auth is read from the git credential helper (see `git config
# credential.helper`), populated by a normal `git push` to this repo's
# origin. The token needs the `repo` scope (git push only).
#
# Docker images are built and tagged locally only; nothing is pushed to a
# registry (avoids GitHub package limits on a free account).

NAME=$(shell cat METADATA | grep NAME | cut -d"=" -f2)
VERSION:=$(shell cat METADATA | grep VERSION | cut -d"=" -f2)
REPOSITORY="${NAME}"
IMAGE_NAME=${REPOSITORY}
IMAGE_APP_DIR="/opt/${REPOSITORY}"
CPUS=2
# Creates or updates .venv from uv.lock first. Fails if uv.lock does not match
# pyproject.toml (then run `uv lock`).
UV_RUN=uv run --locked

env:
	@ grep -q '@github.com' ~/.git-credentials 2>/dev/null \
		|| (echo "No GitHub credential cached. Run 'git push' once to cache one." && exit 1)

metadata: 
	@ echo "METADATA: NAME=${NAME}, VERSION=${VERSION}"

# Read-only prerequisite check (no sudo, no apt, no system mutation).
# Fails fast with an actionable message instead of installing anything,
# so `make test`/`make run`/etc. stay fast and don't silently require root.
install.base:
	@ command -v uv >/dev/null || (echo "Missing uv. Install manually: https://docs.astral.sh/uv/getting-started/installation/" && exit 1)
	@ command -v ffmpeg >/dev/null || (echo "Missing ffmpeg. Install manually: sudo apt install ffmpeg" && exit 1)
	@ command -v jq >/dev/null || (echo "Missing jq. Install manually: sudo apt install jq" && exit 1)

# customize!
clean:
	@ rm -rf logs

# customize!
check-config: install.base
	@ ${UV_RUN} python3 main.py --check-config | jq

# customize!
run: install.base
	@ mkdir -p logs \
		&& ${UV_RUN} python3 main.py

test: install.base
	# https://docs.pytest.org/
	# Headless: MPLBACKEND=Agg keeps matplotlib from needing a display or Tk.
	@ MPLBACKEND=Agg ${UV_RUN} pytest -s --disable-warnings ${NAME}/tests/

# Sends REAL notifications through every channel enabled in config.yaml.
test.notify: install.base
	@ TEST_NOTIFY=1 MPLBACKEND=Agg ${UV_RUN} pytest -s --disable-warnings \
		${NAME}/tests/test_channels.py

# customize!
coverage: install.base
	# https://coverage.readthedocs.io
	# The trap 'true' INT command tells the shell to ignore SIGINT (Ctrl+C) 
	# signals, prevents 'make' to stop after the GUI is closed.
	@ trap 'true' INT \
		&& ${UV_RUN} coverage run main.py \
		&& ${UV_RUN} coverage report --show-missing ${NAME}/*.py ${NAME}/channels/*.py

# customize!
coverage.test: install.base
	@ MPLBACKEND=Agg ${UV_RUN} coverage run -m pytest -s --disable-warnings ${NAME}/tests/ \
		&& ${UV_RUN} coverage report --show-missing ${NAME}/*.py ${NAME}/channels/*.py

profile: install.base
	# https://docs.python.org/3/library/profile.html
	@ mkdir -p profile \
		&& ${UV_RUN} python3 -m cProfile -o profile/main.prof main.py

profile.view: install.base
	@ ${UV_RUN} snakeviz profile/main.prof

docker.build:
# Multiple architectures build (too slow for non native architectures)
#	@ if ! docker buildx ls | grep multi-arch-builder; \
#	then \
#		docker buildx create --name multi-arch-builder; \
#	fi
#	@ docker buildx build \
#		--push --platform linux/amd64,linux/arm64 \
#		-t ${IMAGE_NAME}:${VERSION} .
# Single architecture build (faster also the most used by end users)
	@ DOCKER_BUILDKIT=1 docker build -t ${IMAGE_NAME}:${VERSION} .
	@ docker tag ${IMAGE_NAME}:${VERSION} ${IMAGE_NAME}:latest 

docker.clean:
	@ docker images | grep ${IMAGE_NAME} | awk '{print $$1":"$$2}' | sort | xargs --no-run-if-empty -n1 docker image rm

# customize!
docker.run:
	@ docker run --rm -it --cpus ${CPUS} --name ${NAME} \
		-v "${PWD}/config.yaml:${IMAGE_APP_DIR}/config.yaml:ro" \
    	-v "${PWD}/logs:${IMAGE_APP_DIR}/logs" \
		-v "${PWD}/videos:${IMAGE_APP_DIR}/videos" \
		-v "${PWD}/models:${IMAGE_APP_DIR}/models" \
		${IMAGE_NAME}:${VERSION}

docker.start: docker.build
	@ docker compose up -d

docker.sh:
	@ docker exec -it ${NAME} /bin/bash

docker.stop:
	@ docker compose down

docker.restart: docker.stop docker.start

github.formatter: install.base
	@ ${UV_RUN} black .

github.check_commit: github.formatter
	# Fail if uncommited changes
	git diff --exit-code
	git diff --cached --exit-code

github.build: github.check_commit docker.build

github.test: github.build test

# Fail early unless releasing a new version from an up-to-date main.
github.check_release:
	@ test "$$(git rev-parse --abbrev-ref HEAD)" = "main" \
		|| (echo "Not on main. Releases are tagged from main only." && exit 1)
	@ git fetch --quiet origin main
	@ test "$$(git rev-parse HEAD)" = "$$(git rev-parse FETCH_HEAD)" \
		|| (echo "Local main differs from origin/main. Pull or push first." && exit 1)
	@ ! git rev-parse -q --verify "refs/tags/${VERSION}" >/dev/null \
		|| (echo "Tag ${VERSION} already exists. Bump VERSION in METADATA." && exit 1)
	@ tags="$$(git ls-remote --tags origin "refs/tags/${VERSION}")" \
		|| { echo "Cannot list the tags on origin."; exit 1; }; \
		test -z "$$tags" \
		|| (echo "Tag ${VERSION} already exists on origin. Bump VERSION in METADATA." && exit 1)

# A release is just the git tag ${VERSION}: no image push, no GitHub
# release. Images are built locally on each host (`make docker.start`);
# release notes live in CHANGELOG.md.
github.release: github.check_release github.test
	# Create and push the (annotated) tag
	git tag -a ${VERSION} -m "Version ${VERSION}" && git push origin ${VERSION}
