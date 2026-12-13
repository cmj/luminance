import argparse, sys, time
from .hue import Bridge, HueError, discover, hex_to_xy, state

def find(items, name):
    wanted = name.casefold()
    hits = [i for i in items if i["name"].casefold() == wanted] or \
           [i for i in items if wanted in i["name"].casefold()]
    if len(hits) != 1:
        found = ", ".join(f"{i['name']} ({i.get('label', 'scene')})" for i in hits) or "nothing"
        raise HueError(f"'{name}' matches {found}. Try 'luminance list'.")
    return hits[0]

def run(args):
    if args.cmd == "setup":
        hosts = [args.host] if args.host else discover()
        if len(hosts) != 1:
            raise HueError(f"Found {hosts or 'no bridges'}. Use: luminance setup --host IP")
        input(f"Press the link button on {hosts[0]}, then Enter: ")
        Bridge(hosts[0]).pair()
        print("Paired.")
    elif args.cmd in (None, "gui"):
        try:
            from .gui import main as gui
        except (ImportError, ValueError) as e:
            raise HueError(f"GUI needs PyGObject, GTK 4 and libadwaita ({e}). The CLI still works.")
        gui()
    else:
        bridge = Bridge.load()
        if args.cmd == "list":
            for t in bridge.targets():
                print(f"{'on ' if t['on']['on'] else 'off'} {t['label']:6}{t['name']}")
            for s in bridge.get("scene"):
                print(f"    scene {s['metadata']['name']}")
        elif args.cmd == "scene":
            scenes = [dict(s, name=s["metadata"]["name"]) for s in bridge.get("scene")]
            if args.room:
                room = find([t for t in bridge.targets() if "owner_id" in t], args.room)
                scenes = [s for s in scenes if s["group"]["rid"] == room["owner_id"]]
            bridge.put("scene", find(scenes, args.name)["id"], {"recall": {"action": "active"}})
        else:
            t = find(bridge.targets(), args.name)
            on = {"on": True, "off": False, "toggle": not t["on"]["on"], "set": None}[args.cmd]
            extra = {}
            if args.cmd == "set":
                extra = dict(brightness=args.brightness, kelvin=args.kelvin, effect=args.effect,
                             xy=hex_to_xy(args.color) if args.color else None, blink=args.blink)
                on = True
            bridge.put(t["kind"], t["id"], state(on=on, **extra))

def main():
    p = argparse.ArgumentParser(prog="luminance", description="Control Philips Hue lights.")
    sub = p.add_subparsers(dest="cmd")
    sub.add_parser("gui")
    sub.add_parser("list")
    sub.add_parser("setup").add_argument("--host")
    for cmd in ("on", "off", "toggle", "set"):
        c = sub.add_parser(cmd)
        c.add_argument("name", help="light, room, zone or 'all lights'")
    c.add_argument("-b", "--brightness", type=int, help="1-100")
    colour = c.add_mutually_exclusive_group()
    colour.add_argument("-c", "--color", help="#rrggbb")
    colour.add_argument("-k", "--kelvin", type=int, help="2000-6500")
    c.add_argument("--effect", help="e.g. candle, fire, no_effect (single lights)")
    c.add_argument("--blink", action="store_true")
    s = sub.add_parser("scene")
    s.add_argument("name")
    s.add_argument("--room")
    try:
        run(p.parse_args())
    except HueError as e:
        sys.exit(f"luminance: {e}")
    except (KeyboardInterrupt, EOFError):
        sys.exit(130)
