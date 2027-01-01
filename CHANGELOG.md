# 1.4.0

* The log is rotated at midnight: yesterday's `logs/detector.log` becomes
  `detector.log.YYYY-MM-DD`. Logs are deleted after `log_keep_days` days
  (14 if it is not in `config.yaml`, 0 keeps all)
* A new video is started at midnight
* New optional setting `videos_keep_days`: deletes the `output-*.avi` files in
  the videos folder after that many days. Without it, no video is deleted
* A nightly restart (cron job) is no longer needed for any of this

# 1.3.5

* Python and its packages are now managed by [uv](https://docs.astral.sh/uv/),
  which must be installed to use the Makefile (not for Docker)
  * `make test`, `make run` and others failed on systems where `python3` is not
    version 3.12, such as Ubuntu 26.04; uv installs Python 3.12 by itself
  * `pyproject.toml` replaces `requirements.txt` and `requirements-dev.txt`
  * `uv.lock` pins all packages, also the indirect ones; the Docker image is
    built from it, so it has the same versions as the tests
  * Removed `make install`, `install.dev`, `install.venv`, `uninstall`,
    `uninstall.venv` and `package.outdated`; see the README for the uv commands
  * The environment is now in `.venv`; the old `venv` folder can be deleted

# 1.3.4

* Bug: a failed notification was logged as sent and silenced the channel for 2
  minutes; now it is logged as failed and can be retried after 30 seconds
* Bug: requests to Home Assistant and Discord had no timeout, so a hung one
  blocked the notifications of all channels; now it is 15 seconds
* Bug: the speaker volume was set to 50% after speaking, unless its state was
  `on`; now the previous volume is restored
* Bug: red and blue were swapped in the notification pictures and the screener
  (detection and videos are unchanged)
* Security: the Discord webhook URL, which is a secret, is no longer logged,
  except with `log_level: debug`, where urllib3 logs every request.
  Remove it from old logs, or replace the webhook if others can read them

# 1.3.3

* Bug: Fixed the detector staying blind for about 30 minutes when the camera
  stream stopped
  * The 5 second read timeout was set after opening the stream, where it has no
    effect, so each failed read took 30 seconds
  * It now reconnects after 3 failed reads in a row (`MAX_FAILED_READS`)
    instead of 60; in a test, frames came back after about 25 seconds

# 1.3.2

* Removed the Nuitka binary build (`make build`, `make run.bin`): the package
  has too many libraries for a standalone binary to be useful
  * `patchelf` and `ccache` are no longer required by `make install.dev`
* `python3-tk` is no longer required by the Makefile; only the GUI window
  (`headless: false`) needs it
* `make test` and `make coverage.test` run headless; testing the GUI is left
  as future work
* `make test` no longer sends real notifications; use `make test.notify`
* `make github.release` stops if the tag already exists (it used to replace
  it) or if the checkout is not an up-to-date `main`

# 1.3.1

* Bug: Fixed the detector using a full CPU core while waiting for frames
  * `Detector.run()` only slept after analyzing a frame, so it looped without
    pause whenever the queue was empty
  * The adaptive sleep is replaced by two constants:
    `EMPTY_QUEUE_SLEEP_SECONDS` and `POST_ANALYSIS_SLEEP_SECONDS`
* The queue of frames waiting for analysis is limited to 60 (about a minute);
  when full, the oldest frame is dropped and a warning is logged. It had no
  limit, so a slow CPU could run the container out of memory
* Docker: limit PyTorch to 2 threads (`OMP_NUM_THREADS=2`)
* Docker: memory limit raised from 1024M to 1536M

# 1.3.0

* Docker: the container runs as non-root
  * Runs as uid/gid 1000 (`ubuntu` user) with all capabilities dropped and
    `no-new-privileges`; app code and the venv are read-only to it
  * The torch model cache moved from `/root/.cache/torch` to
    `/opt/pycatdetector/models` (`TORCH_HOME`)
* Docker: images are built locally, no longer published to ghcr.io
  * `make docker.start` / `docker.restart` build the image from the checkout
    (`pycatdetector:<VERSION>` and `:latest`) instead of pulling it
* Releases are git tags only: `make github.release` no longer pushes an
  image or creates a GitHub Release
* Development dependencies: black 26.3.1 → 26.10.1
* Upgrade notes
  * `config.yaml`, `logs/`, `videos/` and `models/` must be owned by uid 1000
    (`sudo chown -R 1000:1000 config.yaml logs videos models`)
  * The ghcr.io image is no longer updated: use `make docker.start`

# 1.2.4

* Bug: Fixed graceful shutdown on `docker stop`
  * The signal handler raised `NameError` in headless mode (`screener` was
    never assigned), so the threads kept running until Docker sent SIGKILL
    (nightly at 23:59, and on Ctrl+C)
  * Globals now start as `None` and SIGTERM is handled as well as SIGINT,
    so `docker stop` closes the current video and exits 0
  * Added `stop_grace_period: 30s` to `docker-compose.yaml` so the detector
    has time to close the video

# 1.2.3

* Updated PyTorch from 2.9.1 → 2.13.0 and torchvision 0.24.1 → 0.28.0
* Added `CLAUDE.md` documenting the release process, credential setup and
  the Makefile Docker targets

# 1.2.2

* Updated PyTorch from 2.7.1 → 2.9.1 and torchvision 0.22.1 → 0.24.1
* Development dependencies: black 25.1.0 → 26.3.1, pytest 8.4.1 → 9.0.3
* Makefile
  * `install.base` is now a read-only prerequisite check that fails with an
    install command, instead of running `sudo apt install` on every
    `make test`/`run`/`check-config`
  * `github.push`/`github.release` read the GitHub token from the git
    credential store instead of `GITHUB_USER`/`GITHUB_TOKEN` env vars
  * `github.formatter` uses the venv's black; black runs before every release
* Code: applied black formatting, `DiscordWebhook` enforces `str` for `url`
  and `message`, `Recorder.record()` made private (`_record()`), green is the
  first bounding-box color
* Docs: removed the deprecated GluonCV/MXNet references from the README

# 1.2.1

* Bug: Fixed missing notification window configuration in `config.example.yaml`
* Blinkstick Square Channel: https://github.com/olafrv/pycatdetector/issues/2
* Added black for code formatting

# 1.2.0

* Infrastructure & Dependencies
  * Updated Docker base image from Ubuntu 22.04 → 24.04
  * Updated Python version from 3.10 → 3.12
  * Updated NumPy from 1.23 → 2.2.6 (compatible with OpenCV)
  * Updated OpenCV from 4.10.0.82 → 4.12.0.88 (latest with NumPy 2.x support)
  * Updated PyTorch from 2.2.2+cpu → 2.7.1 and torchvision 0.17.2+cpu → 0.22.1
  * Updated colorlog from 6.9.0 → 6.8.2
  * Added discord-webhook 1.4.1 dependency
* Neural Network Migration
  * Deprecated Apache MXNet support 
    https://github.com/olafrv/pycatdetector/issues/6
  * Switched to PyTorch-only neural network implementation
  * Updated model preloading to only use PyTorch models
  * Added error handling for unsupported MXNet usage
  * Removed Preloader class and MXNet-specific code
* RTSP Stream Improvements
  * Enhanced connection handling with explicit FFmpeg backend usage
  * Added timeout configurations (15s open, 5s read timeouts)
  * Improved stream optimization with H.264 codec preference and buffer management
  * Better error handling for failed frame reads and connection timeouts
  * Enhanced logging of stream properties (resolution, FPS)
* Notification System Enhancements
  * Implemented abstract Channel class for better code organization
  * Enhanced Channel with image attachment using discord-webhook library
  * Updated Home Assistant Google Speak channel with improved API calls
  * Added image data support in notification system with automatic encoding
  * Renamed configuration parameter from "content" → "message" for consistency
  * Added images with boxes, labels and scores to messages for better visibility
* Application Architecture
  * Enhanced Docker configuration with torch models volume mounting
  * Decided for no entrypoint.sh for initialization of model preloading
  * Enhanced screener with TkAgg backend fallback for headless environments
* Configuration & Documentation
  * Enhanced Docker installation documentation
  * Updated example configuration with new parameter names
  * Updated changelog with comprehensive version history (this one)
  * Improved Makefile with better Docker handling and volume mounting
  * Added support for multiple notification windows per channel
  * Removed configuration flattening for easy config reading
* Bug Fixes & Stability
  * A lot of Pylance type checks and prototype fixes
  * Fixed NumPy 2.x compatibility issues with OpenCV
  * Resolved dependency conflicts between packages in requirements.txt
  * Improved detection data structure with proper image and timestamp handling
  * Enhanced error handling for missing TkAgg backend in headless mode
  * Fixed channel loading to skip abstract base classes
  * Resurrected commented code on Recorder for debugging OpenCV issues
  * Refactor Encoder class methods for improved video writer handling
  
# 1.1.12

* Fixed Dockerfile ENV definitions.
* Eliminated credential printing for docker login.
* Switched to custom centralized docker installer.

# 1.1.11

* Reduced maximum corrupted frames counts.
* Added statistics about corrupted frames.

# 1.1.10

* Moved preload to Preloader helper.

# 1.1.9

* Shortener an reduced DEBUG log messages.
* Added test cases for notification channels.
* Decoupled all but screener constructor (with queues).
* Added support for multiple notification time windows.
* Fixed a lot of linting flake and PEP recommendations.
* Added docstrings to all classes and methods.

# 1.1.8

* Added support in Makefile to check for outdated dependencies.
* Improved docker build time to few seconds seconds (with cache).
* Fixed PyTorch download speed with '--find-link' (requirements.txt).
* Updated references, legacy notices and improvement to README.
* Available PyTorch object detections models are heavier (memory).
* Removed log producer full path to shorten DEBUG log messages.
* Added Detector variable sleep time based on analysis speed.
* Create an encoder to be allowed to save video files from boxed images.
* Renamed some variables, classes and methods for better readability.
* Started to create a PoC to migrate from MXNet to PyTorch.
* Bumped serveral dependencies to latest versions.

# 1.1.7

* Switched docker single run to be tty interactive.
* Added suppport for one time window for notifications.

# 1.1.6

* Added missing dependencies for venv installation.
* Improved Makefile regarding docker compose usage.
* Check speed/scores with different RTSP cameras, CPUs and resolutions.
* Started to fix linting issues related to 'flake8', 'pylint' and 'pylance'
* Added PoC for Home Assistant new Google Tranlate / Speak services integration.

# 1.1.5

* Switched from restnet to mobilenet for object detection (faster/smaller).
* Tried but ditched ARM builds for Apache MXNet (too many issues).
* Remove deprecated 'version' key in 'docker-compose.yaml'.
* Added docker installation shell script.

# 1.1.4

* Added METADATA support in Makefile to easy release versioning.
* Added missing binary tk, pil and ffmepeg dependencies (make run).
* Small Makefile improvements related to venv.

# 1.1.3
* Added support for different timezones
* Added IoT optimization (mobile mxnet models)
* Added missing fresh install hints/packages (make, pip3)
* Fix memory leak when screener is not used (headless)
* Fix mxnet 1.9.1 with numpy>=1.24 error [#21165](https://github.com/apache/mxnet/issues/21165)
* Add better logging inside channels/*.py classes.
* Add hints on documentation about Notifiers/Channels configurations.
* Fix missing HomeAssistant service endpoint URL for Google TTS service.
* Fix GUI crash when X11 display forward (python3-pil.imagetk + mathplotlib/TkAgg)
* Ensure container is always restarted even if stopped manually

# 1.1.2
* Added CHANGELOG.md
* Added flake as defaut linter.
* [Linting](https://code.visualstudio.com/docs/python/linting) code fixes.
* Readded .vscode with dev config.
* Fix not honoring 'headless' config.
* Ensure multiple instance of the same channel class in Notifer.py
* Ensure container is auto restarted in docker compose.

# 1.1.1
* First release

