"""Print a free port. The usual one comes first, so that a bookmark keeps working."""
import socket

for p in [*range(8765, 8785), 0]:
    s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        s.bind(("127.0.0.1", p)); s.listen(); print(s.getsockname()[1]); break
    except OSError:
        s.close()
