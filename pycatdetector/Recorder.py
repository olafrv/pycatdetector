import cv2
import threading
import logging
from time import sleep
from queue import Empty, Queue
from urllib.parse import urlparse


class Recorder(threading.Thread):

    RECONNECT_DELAY = 10  # seconds
    OPEN_TIMEOUT_MSEC = 15000
    READ_TIMEOUT_MSEC = 5000
    # Failed reads in a row before reconnecting. When the stream stops, each one
    # takes at least READ_TIMEOUT_MSEC (measured: about 25 seconds in total).
    MAX_FAILED_READS = 3
    CORRUPTED_DELAY = 1
    CORRUPTED_MAX_FRAMES = 60  # max corrupted frames (1 frame <=> 1 sec)
    # About one minute of frames waiting for analysis (each 720p frame is ~2.8 MB);
    # when full, the oldest is dropped. Mind the memory limit in docker-compose.yaml.
    MAX_QUEUED_FRAMES = 60
    must_stop = False

    def __init__(self, rtspUrl):
        threading.Thread.__init__(self)
        self.rtspUrl = rtspUrl
        self.logger = logging.getLogger(__name__)
        self.images = Queue(maxsize=self.MAX_QUEUED_FRAMES)

    def get_images(self):
        return self.images

    def run(self):
        self.logger.info("Starting with Thread ID: %s" % (threading.get_native_id()))
        self._record()
        self.logger.info("Stopped.")

    def stop(self):
        if not self.must_stop:
            self.logger.info("Stopping...")
            self.must_stop = True
        else:
            self.logger.info("Already stopped.")

    def _enqueue(self, frame):
        # Only this thread adds frames, so put() can't block after making room
        if self.images.full():
            try:
                self.images.get_nowait()
                self.logger.warning("Frame queue full, dropped the oldest frame.")
            except Empty:
                pass  # the detector has just emptied it
        self.images.put(frame)

    def _mask_url(self, url) -> str:
        parsed = urlparse(url)
        # 'https://user:???@example.com/path?key=value#hash'
        replaced = parsed._replace(
            netloc="{}:{}@{}".format(parsed.username, "???", parsed.hostname)
        )
        return replaced.geturl()

    def _record(self, greyscale=False, showVisor=False, saveImage=False):

        # Used for debugging OpenCV issues with versions upgrade
        # Uncomment the following lines to enable detailed OpenCV logging
        # https://github.com/opencv/opencv/issues/27091 (Bug)
        #
        # See Dockerfile for activating global OpenCV logging:
        # export OPENCV_LOG_LEVEL=DEBUG
        # export OPENCV_VIDEOIO_DEBUG=1
        #
        # Alternative, here set the OpenCV log level to debug:
        # cv2.setLogLevel(5) # Set OpenCV log level to debug

        while not self.must_stop:
            conn_error = False

            # The timeouts only work if given here: once the stream is open,
            # cap.set() ignores them and the 30 second default applies
            cap = cv2.VideoCapture(
                self.rtspUrl,
                cv2.CAP_FFMPEG,
                [
                    cv2.CAP_PROP_OPEN_TIMEOUT_MSEC,
                    self.OPEN_TIMEOUT_MSEC,
                    cv2.CAP_PROP_READ_TIMEOUT_MSEC,
                    self.READ_TIMEOUT_MSEC,
                ],
            )

            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # Reduce buffer to avoid lag

            # Additional RTSP optimizations
            cap.set(cv2.CAP_PROP_FPS, 30)  # Try to set target FPS

            if not cap.isOpened():
                self.logger.error(
                    "Connection error to: " + self._mask_url(self.rtspUrl)
                )
                conn_error = True
            else:
                # Log connection success and actual stream properties
                fps = cap.get(cv2.CAP_PROP_FPS)
                width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                self.logger.info(
                    "Connected successfully. Resolution: %dx%d, Reported FPS: %.1f"
                    % (width, height, fps)
                )
                reads = 0
                total_reads = 0
                total_writes = 0
                corrupted_count = 0
                failed_reads = 0
                frames_to_skip = fps - 1

                self.logger.info("Connected. FPS: %i, SKIP: %i" % (fps, frames_to_skip))

                while not self.must_stop:
                    try:
                        read_ok, frame = cap.read()  # frame is a numpy.array
                        reads += 1
                        total_reads += 1

                        # Check if read was successful
                        if not read_ok:
                            self.logger.warning("Failed to read frame from stream")
                            failed_reads += 1
                            if failed_reads >= self.MAX_FAILED_READS:
                                self.logger.error(
                                    "Too many failed reads, reconnecting..."
                                )
                                break
                            continue

                        failed_reads = 0
                        corrupted = frame is None or len(frame.shape) != 3
                    except Exception as e:
                        self.logger.error("Error reading frame: %s" % (e))
                        break  # Exit inner loop to reconnect

                    if corrupted:
                        corrupted_count += 1
                        if corrupted_count > self.CORRUPTED_MAX_FRAMES:
                            self.logger.error(
                                "Reached max amount of corrupted frames."
                                + " Shape: "
                                + str(frame.shape if frame is not None else "-")
                            )
                            break  # retry conn
                        else:
                            self.logger.warn(
                                "Bad: %i/%i, R: %i, W: %i, Q: %i"
                                % (
                                    corrupted_count,
                                    self.CORRUPTED_MAX_FRAMES,
                                    total_reads,
                                    total_writes,
                                    self.images.qsize(),
                                )
                            )
                            continue  # skip frame
                    else:
                        corrupted_count = 0  # reset counter

                        if reads % frames_to_skip == 0:
                            if greyscale:
                                frame = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                            if saveImage:
                                cv2.imwrite(
                                    "recording/opencv/imgx-"
                                    + str(total_reads)
                                    + ".jpg",
                                    frame,
                                )
                            if showVisor:
                                cv2.imshow("frame", frame)
                                if cv2.waitKey(1) & 0xFF == ord("q"):
                                    break

                            reads = 0
                            total_writes += 1
                            self._enqueue(frame)
                            self.logger.debug(
                                "Bad: %i/%i, R: %i, W: %i, Q: %i"
                                % (
                                    corrupted_count,
                                    self.CORRUPTED_MAX_FRAMES,
                                    total_reads,
                                    total_writes,
                                    self.images.qsize(),
                                )
                            )

            cap.release()
            if showVisor:
                cv2.destroyAllWindows()

            if conn_error:
                self.logger.info(
                    "Retrying in " + str(self.RECONNECT_DELAY) + " seconds ..."
                )
                sleep(self.RECONNECT_DELAY)
