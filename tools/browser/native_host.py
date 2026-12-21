"""Chrome launches this process; stdout is reserved for native-message frames."""
import json
import os
from pathlib import Path
import queue
import struct
import sys
import threading
import uuid

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from multiprocessing.connection import Listener
from multiprocessing import AuthenticationError
from tools.browser.bridge import MAX_MESSAGE, address, state_dir, validate_request


def read_exact(stream, count):
    pieces = bytearray()
    while len(pieces) < count:
        part = stream.read(count - len(pieces))
        if not part:
            if not pieces:
                return None
            raise EOFError("Incomplete native message.")
        pieces.extend(part)
    return bytes(pieces)


def read_message(stream):
    header = read_exact(stream, 4)
    if header is None:
        return None
    length = struct.unpack("<I", header)[0]
    if not 0 < length <= MAX_MESSAGE:
        raise ValueError("Invalid native message length.")
    body = read_exact(stream, length)
    if body is None:
        raise EOFError("Missing native message body.")
    return json.loads(body.decode("utf-8"))


def write_message(stream, message):
    data = json.dumps(message, ensure_ascii=False).encode("utf-8")
    if len(data) > MAX_MESSAGE:
        raise ValueError("Native message is too large.")
    stream.write(struct.pack("<I", len(data)) + data)
    stream.flush()


def main():
    if os.name == "nt":
        import msvcrt
        msvcrt.setmode(sys.stdin.fileno(), os.O_BINARY)
        msvcrt.setmode(sys.stdout.fileno(), os.O_BINARY)
    key = (state_dir() / "bridge.key").read_bytes()
    config = json.loads((state_dir() / "native_host.json").read_text(encoding="utf-8"))
    origins = config["allowed_origins"]
    if not any(arg in origins for arg in sys.argv[1:]):
        raise PermissionError("This Chrome extension is not registered with Jarvis.")
    target, family = address()
    if family == "AF_UNIX" and Path(target).exists():
        # Do not remove another active process's socket.
        raise RuntimeError("Jarvis Browser already has a native host.")
    listener = Listener(target, family=family, authkey=key)
    pending = {}
    lock = threading.Lock()

    def serve():
        while True:
            try:
                connection = listener.accept()
            except (AuthenticationError, EOFError):
                continue
            except OSError:
                return
            with connection:
                request_id = uuid.uuid4().hex
                response = queue.Queue(maxsize=1)
                try:
                    request = validate_request(json.loads(connection.recv_bytes(MAX_MESSAGE).decode("utf-8")))
                    with lock:
                        pending[request_id] = response
                    write_message(sys.stdout.buffer, {"id": request_id, **request})
                    result = response.get(timeout=40)
                    connection.send_bytes(json.dumps(result).encode("utf-8"))
                except Exception as exc:
                    try:
                        connection.send_bytes(json.dumps({"success": False, "message": str(exc), "verified": False}).encode("utf-8"))
                    except (OSError, EOFError):
                        pass
                finally:
                    with lock:
                        pending.pop(request_id, None)

    threading.Thread(target=serve, daemon=True).start()
    write_message(sys.stdout.buffer, {"event": "ready"})
    try:
        while True:
            message = read_message(sys.stdin.buffer)
            if message is None:
                break
            if not isinstance(message, dict):
                continue
            with lock:
                destination = pending.get(message.get("id"))
            if destination is not None:
                try:
                    destination.put_nowait(message)
                except queue.Full:
                    pass
    finally:
        listener.close()
        if family == "AF_UNIX":
            Path(target).unlink(missing_ok=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"Jarvis Browser host: {exc}", file=sys.stderr)
        sys.exit(1)
