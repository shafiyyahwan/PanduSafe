
import subprocess
import threading
from pathlib import Path

SSH_HOST = "shafiyyah@pandusafe.local"
SSH_KEY = Path.home() / ".ssh" / "pandusafe_camera"

CONNECT_TIMEOUT = 3
RECONNECT_INTERVAL = 2
POLL_INTERVAL = 0.5

_stop_event = threading.Event()
_thread = None


def _camera_worker():

    while not _stop_event.is_set():

        process = None

        try:
            print("[CAMERA] Connecting to Raspberry Pi...")

            process = subprocess.Popen([
                "ssh",
                "-i", str(SSH_KEY),
                "-o", "BatchMode=yes",
                "-o", "IdentitiesOnly=yes",
                "-o", "StrictHostKeyChecking=yes",
                "-o", f"ConnectTimeout={CONNECT_TIMEOUT}",
                "-o", "ExitOnForwardFailure=yes",
                "-o", "ServerAliveInterval=2",
                "-o", "ServerAliveCountMax=2",
                "-N",
                "-L", "127.0.0.1:8000:127.0.0.1:8000",
                SSH_HOST
            ])

            while (
                process.poll() is None
                and not _stop_event.wait(POLL_INTERVAL)
            ):
                pass

        except Exception as error:
            print("[CAMERA] Connection error:", error)

        finally:
            if process is not None and process.poll() is None:

                process.terminate()

                try:
                    process.wait(timeout=2)

                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()

        if not _stop_event.is_set():
            print(
                f"[CAMERA] Reconnecting in "
                f"{RECONNECT_INTERVAL} seconds..."
            )

            _stop_event.wait(RECONNECT_INTERVAL)


def start_camera_tunnel():

    global _thread

    if _thread is not None and _thread.is_alive():
        return

    _stop_event.clear()

    _thread = threading.Thread(
        target=_camera_worker,
        daemon=True
    )

    _thread.start()


def stop_camera_tunnel():

    _stop_event.set()

    if _thread is not None:
        _thread.join(timeout=5)

        if _thread.is_alive():
            print("[CAMERA] Tunnel shutdown pending")
            return

    print("[CAMERA] Tunnel stopped")
