"""Minimal Hue API v2 (CLIP) client, standard library only."""
import colorsys, hashlib, http.client, json, os, socket, ssl, time, urllib.request
from pathlib import Path

CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "luminance/config.json"

class HueError(Exception):
    pass

def discover():
    """Bridge IPs from Signify's discovery service (rate limited)."""
    try:
        with urllib.request.urlopen("https://discovery.meethue.com/", timeout=8) as r:
            return [b["internalipaddress"] for b in json.load(r)]
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise HueError(f"Discovery failed ({e}). Enter the bridge IP by hand.") from e

class Bridge:
    def __init__(self, host, key=None, fingerprint=None):
        self.host, self.key, self.fingerprint = host, key, fingerprint

    def request(self, method, path, body=None):
        # The bridge's certificate isn't in the system store, so pin it at pairing
        # and check it BEFORE the key is sent.
        ctx = ssl.create_default_context()
        ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
        for attempt in range(3):
            conn = http.client.HTTPSConnection(self.host, context=ctx, timeout=8)
            try:
                conn.connect()
                seen = hashlib.sha256(conn.sock.getpeercert(binary_form=True)).hexdigest()
                if self.fingerprint and seen != self.fingerprint:
                    raise HueError("Bridge certificate changed. If expected, run setup again.")
                self.fingerprint = seen
                headers = {"hue-application-key": self.key} if self.key else {}
                conn.request(method, path, json.dumps(body) if body else None, headers)
                response = conn.getresponse()
                data = response.read()
                if response.status in (429, 503) and attempt < 2:
                    time.sleep(1 + attempt)
                    continue
                if response.status >= 400:
                    raise HueError(f"Bridge returned HTTP {response.status} {response.reason}")
                return json.loads(data)
            except (OSError, http.client.HTTPException, ValueError) as e:
                if method != "GET" or attempt == 2:
                    raise HueError(f"Cannot talk to {self.host}: {e}") from e
                time.sleep(1)
            finally:
                conn.close()

    def pair(self):
        """Press the bridge's link button first."""
        name = f"luminance#{socket.gethostname()}"[:40]
        reply = self.request("POST", "/api", {"devicetype": name, "generateclientkey": True})
        try:
            self.key = reply[0]["success"]["username"]
        except (KeyError, IndexError, TypeError):
            raise HueError("Pairing refused. Press the link button, then retry within 30 s.")
        self.save()

    def save(self):
        CONFIG.parent.mkdir(parents=True, exist_ok=True)
        tmp = CONFIG.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(vars(self), f)
        tmp.replace(CONFIG)

    @classmethod
    def load(cls):
        try:
            return cls(**json.loads(CONFIG.read_text()))
        except FileNotFoundError:
            raise HueError("Not set up yet. Run: luminance setup")
        except (OSError, ValueError, TypeError) as e:
            raise HueError(f"Bad config {CONFIG}: {e}")

    def get(self, kind):
        return self.request("GET", f"/clip/v2/resource/{kind}")["data"]

    def put(self, kind, rid, body):
        errors = self.request("PUT", f"/clip/v2/resource/{kind}/{rid}", body).get("errors")
        if errors:
            raise HueError("; ".join(e.get("description", "unknown error") for e in errors))

    def targets(self):
        """Everything controllable: all lights, rooms, zones, single lights."""
        groups = {g["id"]: g for g in self.get("grouped_light")}
        out = []
        for kind, label in (("bridge_home", "all"), ("room", "room"), ("zone", "zone")):
            for item in self.get(kind):
                for s in item["services"]:
                    if s["rtype"] == "grouped_light" and s["rid"] in groups:
                        name = "All lights" if label == "all" else item["metadata"]["name"]
                        out.append(dict(groups[s["rid"]], name=name, label=label,
                                        kind="grouped_light", owner_id=item["id"]))
        out += [dict(l, name=l["metadata"]["name"], label="light", kind="light")
                for l in self.get("light")]
        return out

def rgb_to_xy(r, g, b):
    r, g, b = (((c + 0.055) / 1.055) ** 2.4 if c > 0.04045 else c / 12.92 for c in (r, g, b))
    x = r * 0.4124 + g * 0.3576 + b * 0.1805
    y = r * 0.2126 + g * 0.7152 + b * 0.0722
    total = x + y + b * 0.9505 + r * 0.0193 + g * 0.1192
    return {"x": round(x / total, 4), "y": round(y / total, 4)} if total else {"x": 0.3127, "y": 0.329}

def hex_to_xy(text):
    text = text.lstrip("#")
    if len(text) != 6:
        raise HueError("Colour must look like #ff8800")
    try:
        return rgb_to_xy(*(int(text[i:i + 2], 16) / 255 for i in (0, 2, 4)))
    except ValueError:
        raise HueError("Colour must look like #ff8800")

def state(on=None, brightness=None, xy=None, kelvin=None, effect=None, blink=False):
    body = {}
    if on is not None:
        body["on"] = {"on": on}
    if brightness is not None:
        body["dimming"] = {"brightness": max(1, min(100, brightness))}
    if xy:
        body["color"] = {"xy": xy}
    if kelvin:
        body["color_temperature"] = {"mirek": max(153, min(500, round(1_000_000 / kelvin)))}
    if effect:
        body["effects"] = {"effect": effect}
    if blink:
        body["alert"] = {"action": "breathe"}
    return body
