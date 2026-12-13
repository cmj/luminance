from concurrent.futures import ThreadPoolExecutor
import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GLib, Gtk
from .hue import Bridge, HueError, discover, rgb_to_xy, state

class Window(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Luminance", default_width=620, default_height=700)
        self.pool = ThreadPoolExecutor(1)  # one request at a time, off the UI thread
        self.bridge, self.rows, self.shape = None, {}, None
        self.syncing, self.busy, self.pending = False, False, {}
        view = Adw.ToolbarView()
        view.add_top_bar(Adw.HeaderBar())
        self.toasts = Adw.ToastOverlay()
        view.set_content(self.toasts)
        self.set_content(view)
        try:
            self.bridge = Bridge.load()
            self.refresh()
        except HueError:
            self.show_setup()
        GLib.timeout_add_seconds(5, self.refresh)  # picks up wall switches and phone apps

    def work(self, job, done=None):
        def finished(future):
            def deliver():
                try:
                    result = future.result()
                    if done:
                        done(result)
                except Exception as e:  # keep the window alive, show what happened
                    self.busy = False
                    self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(str(e))))
            GLib.idle_add(deliver)
        self.pool.submit(job).add_done_callback(finished)

    def show_setup(self):
        page = Adw.PreferencesPage()
        group = Adw.PreferencesGroup(title="Connect your bridge",
                                     description="Press the link button, then Pair.")
        host = Adw.EntryRow(title="Bridge IP address")
        button = Gtk.Button(label="Pair", halign=Gtk.Align.CENTER, margin_top=12)

        def pair(_):
            bridge = Bridge(host.get_text().strip())
            def done(_):
                self.bridge = bridge
                self.refresh()
            self.work(bridge.pair, done)

        button.connect("clicked", pair)
        group.add(host)
        group.add(button)
        page.add(group)
        self.toasts.set_child(page)
        self.work(discover, lambda found: found and host.set_text(found[0]))

    def refresh(self):
        if self.bridge and not self.busy and not self.pending:
            self.busy = True
            self.work(lambda: (self.bridge.targets(), self.bridge.get("scene")), self.show)
        return True

    def send(self, item, **changes):
        """Debounce, so dragging a slider doesn't flood the bridge."""
        if self.syncing:
            return
        key = (item["id"], *changes)
        if key in self.pending:
            GLib.source_remove(self.pending[key])
        def fire():
            del self.pending[key]
            self.work(lambda: self.bridge.put(item["kind"], item["id"], state(**changes)))
            return False
        self.pending[key] = GLib.timeout_add(300, fire)

    def show(self, data):
        self.busy = False
        if self.pending:
            return
        items, scenes = data
        shape = [(i["id"], i["name"]) for i in items + [dict(s, name=s["metadata"]["name"]) for s in scenes]]
        if shape != self.shape:
            self.build(items, scenes)
            self.shape = shape
        self.syncing = True
        for item in items:
            switch, scale = self.rows[item["id"]]
            switch.set_active(item["on"]["on"])
            if scale:
                scale.set_value(item["dimming"]["brightness"])
        self.syncing = False

    def build(self, items, scenes):
        page = Adw.PreferencesPage()
        groups = {}
        def group(title):
            if title not in groups:
                groups[title] = Adw.PreferencesGroup(title=title)
                page.add(groups[title])
            return groups[title]
        self.rows = {}
        for item in items:
            row = Adw.ActionRow(title=GLib.markup_escape_text(item["name"]))
            scale = None
            if "dimming" in item:
                scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 1, 100, 1)
                scale.set_size_request(180, -1)
                scale.connect("value-changed", lambda w, i=item: self.send(i, on=True, brightness=w.get_value()))
                row.add_suffix(scale)
            if "color" in item:
                picker = Gtk.ColorDialogButton(dialog=Gtk.ColorDialog(with_alpha=False),
                                               valign=Gtk.Align.CENTER)
                warm = Gdk.RGBA()
                warm.parse("#ffcc80")
                picker.set_rgba(warm)
                def picked(w, _, i=item):
                    c = w.get_rgba()
                    self.send(i, on=True, xy=rgb_to_xy(c.red, c.green, c.blue))
                picker.connect("notify::rgba", picked)
                row.add_suffix(picker)
            switch = Gtk.Switch(valign=Gtk.Align.CENTER)
            switch.connect("notify::active", lambda w, _, i=item: self.send(i, on=w.get_active()))
            row.add_suffix(switch)
            self.rows[item["id"]] = (switch, scale)
            group("Lights" if item["label"] == "light" else "Rooms and zones").add(row)
        names = {i["owner_id"]: i["name"] for i in items if "owner_id" in i}
        for scene in scenes:
            row = Adw.ActionRow(title=GLib.markup_escape_text(scene["metadata"]["name"]),
                                subtitle=GLib.markup_escape_text(names.get(scene["group"]["rid"], "")),
                                activatable=True)
            row.connect("activated", lambda _, s=scene: self.work(
                lambda: self.bridge.put("scene", s["id"], {"recall": {"action": "active"}})))
            group("Scenes").add(row)
        self.toasts.set_child(page)

def main():
    app = Adw.Application(application_id="com.craigcabrey.luminance")
    app.connect("activate", lambda a: (a.get_active_window() or Window(a)).present())
    app.run([])
