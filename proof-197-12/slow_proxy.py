"""An HTTP proxy (CONNECT and plain) on 127.0.0.1:3128 that holds everything it brings in to one
shared rate, like a home line. Standard library only. Task 197, step 197-12 (proof).
Usage: slow_proxy.py MBIT LOG"""
import socket, sys, threading, time

RATE = float(sys.argv[1]) * 1e6 / 8          # bytes a second, down, shared by every connection
LOG = open(sys.argv[2], "a", buffering=1)
lock, state = threading.Lock(), {"t": time.monotonic(), "tokens": 0.0, "down": 0}


def take(n):
    while True:
        with lock:
            now = time.monotonic()
            state["tokens"] = min(RATE * 0.25, state["tokens"] + (now - state["t"]) * RATE)
            state["t"] = now
            if state["tokens"] >= n:
                state["tokens"] -= n
                state["down"] += n
                return
            need = (n - state["tokens"]) / RATE
        time.sleep(need)


def pipe(src, dst, slow):
    try:
        while True:
            b = src.recv(16384)
            if not b:
                break
            if slow:
                take(len(b))
            dst.sendall(b)
    except OSError:
        pass
    finally:
        for s in (src, dst):
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


def handle(c):
    try:
        head = b""
        while b"\r\n\r\n" not in head:
            b = c.recv(4096)
            if not b:
                return c.close()
            head += b
        line = head.split(b"\r\n", 1)[0].decode()
        method, target, _ = line.split(" ", 2)
        if method == "CONNECT":
            host, port = target.rsplit(":", 1)
            u = socket.create_connection((host, int(port)), timeout=30)
            c.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
            rest = head.split(b"\r\n\r\n", 1)[1]
            if rest:
                u.sendall(rest)
        else:
            from urllib.parse import urlsplit
            p = urlsplit(target)
            u = socket.create_connection((p.hostname, p.port or 80), timeout=30)
            path = (p.path or "/") + (("?" + p.query) if p.query else "")
            u.sendall(head.replace(target.encode(), path.encode(), 1))
        u.settimeout(None)
        LOG.write(f"{time.strftime('%H:%M:%S')} {method} {target}\n")
        threading.Thread(target=pipe, args=(c, u, False), daemon=True).start()
        pipe(u, c, True)
    except Exception as e:  # noqa: BLE001
        LOG.write(f"error {e!r}\n")
        c.close()


def report():
    while True:
        time.sleep(30)
        LOG.write(f"{time.strftime('%H:%M:%S')} through the proxy so far: {state['down'] / 1e6:.0f} MB\n")


threading.Thread(target=report, daemon=True).start()
srv = socket.socket(); srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind(("0.0.0.0", 3128)); srv.listen(256)
while True:
    conn, _ = srv.accept()
    threading.Thread(target=handle, args=(conn,), daemon=True).start()
