"""Minimal HTTP/1.1 client over a TCP/TLS socket.

Avoids http.client so the connection can be pinned to a checked IP while TLS still
verifies the hostname. Never executes response content."""
import socket
import ssl


class RawResponse:
    def __init__(self, status, headers, body):
        self.status = status
        self.headers = headers
        self.body = body


def _read_headers(sock):
    data = b""
    while b"\r\n\r\n" not in data:
        chunk = sock.recv(4096)
        if not chunk:
            break
        data += chunk
        if len(data) > 65536:
            raise RuntimeError("Response headers exceeded the safe size limit.")
    head, _, rest = data.partition(b"\r\n\r\n")
    return head, rest


def _parse_headers(head):
    lines = head.decode("iso-8859-1", "replace").split("\r\n")
    if not lines or not lines[0].startswith("HTTP/"):
        raise RuntimeError("Invalid HTTP response.")
    parts = lines[0].split(" ", 2)
    status = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
    headers = {}
    for line in lines[1:]:
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        headers[k.strip().lower()] = v.strip()
    return status, headers


def _read_body(sock, rest, headers, method, max_bytes):
    if method == "HEAD" or max_bytes <= 0:
        return b""
    body = rest
    limit = max_bytes + 1
    if headers.get("transfer-encoding", "").lower() == "chunked":
        return _read_chunked(sock, body, max_bytes)
    length = headers.get("content-length")
    if length and length.isdigit():
        need = min(int(length), limit)
        while len(body) < need:
            chunk = sock.recv(min(8192, need - len(body)))
            if not chunk:
                break
            body += chunk
    else:
        while len(body) < limit:
            chunk = sock.recv(8192)
            if not chunk:
                break
            body += chunk
    if len(body) > max_bytes:
        raise RuntimeError("Response exceeded the safe size limit.")
    return body


def _read_chunked(sock, buf, max_bytes):
    out = b""
    while True:
        while b"\r\n" not in buf:
            chunk = sock.recv(4096)
            if not chunk:
                return out
            buf += chunk
        line, _, buf = buf.partition(b"\r\n")
        size_text = line.split(b";", 1)[0].strip()
        size = int(size_text, 16)
        if size == 0:
            return out
        while len(buf) < size + 2:
            chunk = sock.recv(8192)
            if not chunk:
                break
            buf += chunk
        out += buf[:size]
        buf = buf[size + 2:]
        if len(out) > max_bytes:
            raise RuntimeError("Response exceeded the safe size limit.")


def request(connect_ip, port, server_hostname, host_header, path, method, timeout, tls, max_bytes=0, headers=None):
    raw = socket.create_connection((connect_ip, port), timeout)
    sock = raw
    try:
        if tls:
            ctx = ssl.create_default_context()
            sock = ctx.wrap_socket(raw, server_hostname=server_hostname)
        sock.settimeout(timeout)
        lines = ["%s %s HTTP/1.1" % (method, path or "/"), "Host: %s" % host_header, "Connection: close"]
        for k, v in (headers or {}).items():
            if k.lower() == "host":
                continue
            lines.append("%s: %s" % (k, v))
        sock.sendall(("\r\n".join(lines) + "\r\n\r\n").encode("ascii", "strict"))
        head, rest = _read_headers(sock)
        status, hdrs = _parse_headers(head)
        body = _read_body(sock, rest, hdrs, method, max_bytes)
        return RawResponse(status, hdrs, body)
    finally:
        try:
            sock.close()
        except OSError:
            sock = None
