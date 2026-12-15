#!/usr/bin/env python3
"""Make a Chromium window present itself as Windows to web pages.

The 3DEXPERIENCE platform hides the SOLIDWORKS install/Launcher download on
Linux. A plain --user-agent flag is not enough: pages also read
navigator.platform and the Sec-CH-UA-Platform client hints. DevTools'
"Chrome - Windows" preset changes all three; this does the same through the
DevTools protocol, for every tab and frame, for as long as the window is open.

Nothing here touches cookies, passwords or the page's content; it only changes
what the browser reports about its OS. Stdlib only (no websocket package).

Usage: win-browser.py <devtools-port>
"""
import base64, http.client, json, os, socket, struct, sys, time

MAJOR = "159"

def ua_params(full_version):
    major = full_version.split(".")[0] or MAJOR
    brands = [{"brand": "Chromium", "version": major}, {"brand": "Not.A/Brand", "version": "99"}]
    full = [{"brand": "Chromium", "version": full_version}, {"brand": "Not.A/Brand", "version": "99.0.0.0"}]
    return {
        "userAgent": f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                     f"(KHTML, like Gecko) Chrome/{major}.0.0.0 Safari/537.36",
        "acceptLanguage": "en-US,en",
        "platform": "Win32",
        "userAgentMetadata": {
            "brands": brands, "fullVersionList": full, "fullVersion": full_version,
            "platform": "Windows", "platformVersion": "15.0.0", "architecture": "x86",
            "model": "", "mobile": False, "bitness": "64", "wow64": False,
        },
    }

class WS:
    """Minimal RFC 6455 client: text frames, masking, fragmentation, ping."""
    def __init__(self, host, port, path):
        self.s = socket.create_connection((host, port))
        key = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall((f"GET {path} HTTP/1.1\r\nHost: {host}:{port}\r\nUpgrade: websocket\r\n"
                        f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
                        f"Sec-WebSocket-Version: 13\r\n\r\n").encode())
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = self.s.recv(4096)
            if not chunk:
                raise ConnectionError("handshake closed")
            head += chunk
        if b" 101 " not in head.split(b"\r\n", 1)[0]:
            raise ConnectionError(head.split(b"\r\n", 1)[0].decode(errors="replace"))
        self.buf = head.split(b"\r\n\r\n", 1)[1]

    def _read(self, n):
        while len(self.buf) < n:
            chunk = self.s.recv(65536)
            if not chunk:
                raise ConnectionError("closed")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def _send_frame(self, opcode, data):
        mask = os.urandom(4)
        n = len(data)
        hdr = bytes([0x80 | opcode])
        if n < 126:
            hdr += bytes([0x80 | n])
        elif n < 65536:
            hdr += bytes([0x80 | 126]) + struct.pack(">H", n)
        else:
            hdr += bytes([0x80 | 127]) + struct.pack(">Q", n)
        self.s.sendall(hdr + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def send(self, obj):
        self._send_frame(0x1, json.dumps(obj).encode())

    def recv(self):
        msg = b""
        while True:
            b1, b2 = self._read(2)
            fin, opcode, n = b1 & 0x80, b1 & 0x0F, b2 & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._read(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._read(8))[0]
            mask = self._read(4) if b2 & 0x80 else None
            data = self._read(n)
            if mask:
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
            if opcode == 0x8:
                raise ConnectionError("closed by browser")
            if opcode == 0x9:
                self._send_frame(0xA, data)
                continue
            if opcode in (0x0, 0x1, 0x2):
                msg += data
                if fin:
                    return json.loads(msg)

def main():
    PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 9333
    for _ in range(100):
        try:
            c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=2)
            c.request("GET", "/json/version")
            info = json.loads(c.getresponse().read())
            break
        except OSError:
            time.sleep(0.2)
    else:
        sys.exit(f"no Chromium DevTools on 127.0.0.1:{PORT}")
    full_version = info.get("Browser", "Chrome/159.0.0.0").split("/")[-1]
    params = ua_params(full_version)
    url = info["webSocketDebuggerUrl"]
    ws = WS("127.0.0.1", PORT, url.split(str(PORT), 1)[1])
    seq = [0]
    pending = []          # events that arrived while waiting for a reply

    def call(method, p=None, session=None):
        """Send a command and wait for its reply, so steps happen in order."""
        seq[0] += 1
        my = seq[0]
        m = {"id": my, "method": method, "params": p or {}}
        if session:
            m["sessionId"] = session
        ws.send(m)
        while True:
            r = ws.recv()
            if r.get("id") == my:
                return r
            if "method" in r:
                pending.append(r)

    debug = bool(os.environ.get("WB_DEBUG"))

    def next_event():
        e = pending.pop(0) if pending else ws.recv()
        if debug and e.get("method", "").startswith("Target."):
            ti = e.get("params", {}).get("targetInfo", {})
            print("event", e["method"], ti.get("type"), ti.get("url", "")[:60], e.get("sessionId"), e.get("params", {}).get("waitingForDebugger"), flush=True)
        return e

    auto = {"autoAttach": True, "waitForDebuggerOnStart": True, "flatten": True}
    sessions = set()
    pages = set()

    def setup(sid, t):
        if t["type"] in ("page", "iframe"):
            call("Page.enable", None, sid)
            # Bypass caches (like DevTools' "Disable cache"): Dassault's CDN has been
            # seen serving cached HTTP 416 errors for 3DPassport's login scripts,
            # leaving a white page; a no-cache request makes it fetch them fresh.
            call("Network.enable", None, sid)
            call("Network.setCacheDisabled", {"cacheDisabled": True}, sid)
            call("Emulation.setUserAgentOverride", params, sid)
            call("Network.setUserAgentOverride", params, sid)
            # No auto-attach to the page's frames: pausing cross-site frames kept the
            # Launcher's http://127.0.0.1:20250/iframe from ever loading. The platform's
            # OS check runs in the main page, which is covered here.
        elif t["type"] in ("worker", "shared_worker", "service_worker"):
            call("Network.setUserAgentOverride", params, sid)
        call("Runtime.runIfWaitingForDebugger", None, sid)

    def take_page(t):
        # A tab is attached after it has started loading, so after setting the
        # override it is navigated again: a reload keeps the old navigator.platform,
        # a navigation does not. Later navigations in the tab keep the override.
        if t["targetId"] in pages:
            return
        pages.add(t["targetId"])
        sid = call("Target.attachToTarget", {"targetId": t["targetId"], "flatten": True})["result"]["sessionId"]
        sessions.add(sid)
        setup(sid, t)
        if t.get("url", "").startswith("http"):
            call("Page.navigate", {"url": t["url"]}, sid)

    call("Target.setDiscoverTargets", {"discover": True})
    for t in call("Target.getTargets")["result"]["targetInfos"]:
        if t["type"] == "page":
            take_page(t)
    print(f"win-browser: Chromium {full_version} now reports Windows (close the window to stop)", flush=True)
    while True:
        m = next_event()
        meth = m.get("method")
        if meth == "Target.targetCreated" and m["params"]["targetInfo"]["type"] == "page":
            take_page(m["params"]["targetInfo"])
        elif meth == "Target.targetDestroyed":
            pages.discard(m["params"]["targetId"])
        elif meth == "Target.attachedToTarget":        # frames/workers inside a page
            sid = m["params"]["sessionId"]
            if sid not in sessions:
                sessions.add(sid)
                setup(sid, m["params"]["targetInfo"])

if __name__ == "__main__":
    try:
        main()
    except (ConnectionError, KeyboardInterrupt) as e:
        print(f"win-browser: stopped ({e})" if str(e) else "win-browser: stopped")
