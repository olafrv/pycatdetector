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

env:
	@ grep -q '@github.com' ~/.git-credentials 2>/dev/null \
		|| (echo "No GitHub credential cached. Run 'git push' once to cache one." && exit 1)

metadata: 
	@ echo "METADATA: NAME=${NAME}, VERSION=${VERSION}"

install: install.venv
	@ . venv/bin/activate \
		&& pip3 install -Ur requirements.txt

# customize!
install.dev: install.venv
	@ . venv/bin/activate \
		&& pip3 install -Ur requirements-dev.txt

# customize!
install.venv: install.base
	@ true \
		&& test -d venv || python3 -m venv venv \
		&& . venv/bin/activate \
		&& pip3 install -Ur requirements.txt \
		&& pip3 install --upgrade pip

# Read-only prerequisite check (no sudo, no apt, no system mutation).
# Fails fast with an actionable message instead of installing anything,
# so `make test`/`make run`/etc. stay fast and don't silently require root.
install.base:
	@ command -v python3 >/dev/null || (echo "Missing python3. Install manually: sudo apt install python3" && exit 1)
	@ python3 -m venv --help >/dev/null 2>&1 || (echo "Missing python3-venv. Install manually: sudo apt install python3.12-venv" && exit 1)
	@ python3 -c "import ensurepip" 2>/dev/null || (echo "Missing python3-pip/ensurepip. Install manually: sudo apt install python3-pip" && exit 1)
	@ command -v gcc >/dev/null || (echo "Missing build-essential/gcc. Install manually: sudo apt install build-essential gcc" && exit 1)
	@ command -v ffmpeg >/dev/null || (echo "Missing ffmpeg. Install manually: sudo apt install ffmpeg" && exit 1)
	@ command -v jq >/dev/null || (echo "Missing jq. Install manually: sudo apt install jq" && exit 1)

uninstall: uninstall.venv clean

uninstall.venv: 
	#pip3 list --user --format=freeze | sed 's/=.*$//' | xargs pip3 uninstall --yes
	#@ test ! -d env \
	#	|| . venv/bin/activate \
	#	&& pip3 uninstall --yes -r requirements.txt \
	#	&& pip3 uninstall --yes -r requirements-dev.txt
	rm -rf venv

# customize!
clean:
	@ rm -rf logs

# customize!
check-config: install.venv
	@ . venv/bin/activate \
		&& python3 main.py --check-config | jq

package.outdated: install.dev
	@ . venv/bin/activate \
		&& pip3 list --outdated > requirements.new && deactivate
	@ grep -f requirements.txt requirements.new > requirements.outdated || true
	@ grep -f requirements-dev.txt requirements.new > requirements-dev.outdated || true
	@ rm -f requirements.new && ls -ls *.outdated || true

# customize!
run: install.venv
	@ mkdir -p logs \
		&& . venv/bin/activate \
		&& python3 main.py

test: install.dev
	# https://docs.pytest.org/
	# Headless: MPLBACKEND=Agg keeps matplotlib from needing a display or Tk.
	@ . venv/bin/activate \
		&& MPLBACKEND=Agg pytest -s --disable-warnings ${NAME}/tests/

# Sends REAL notifications through every channel enabled in config.yaml.
test.notify: install.dev
	@ . venv/bin/activate \
		&& TEST_NOTIFY=1 MPLBACKEND=Agg pytest -s --disable-warnings \
			${NAME}/tests/test_channels.py

# customize!
coverage: install.dev
	# https://coverage.readthedocs.io
	# The trap 'true' INT command tells the shell to ignore SIGINT (Ctrl+C) 
	# signals, prevents 'make' to stop after the GUI is closed.
	@ . venv/bin/activate \
	 	&& trap 'true' INT \
		&& coverage run main.py \
		&& coverage report --show-missing ${NAME}/*.py ${NAME}/channels/*.py

# customize!
coverage.test: install.dev
	@ . venv/bin/activate \
		&& MPLBACKEND=Agg coverage run -m pytest -s --disable-warnings ${NAME}/tests/ \
		&& coverage report --show-missing ${NAME}/*.py ${NAME}/channels/*.py

profile: install.dev
	# https://docs.python.org/3/library/profile.html
	@ mkdir -p profile \
		&& . venv/bin/activate \
		&& python3 -m cProfile -o profile/main.prof main.py

profile.view: install.dev
	@ . venv/bin/activate && snakeviz profile/main.prof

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

github.formatter: install.dev
	@ . venv/bin/activate && black .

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
