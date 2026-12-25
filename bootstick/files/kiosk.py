#!/usr/bin/env python3
"""Boot stick: the full-screen browser (11 Nov 2026).

Shows only this laptop's own pages (http://127.0.0.1/...). No address bar, no other websites.
Ctrl + and Ctrl - make the page bigger or smaller; Ctrl 0 puts it back.
"""
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('WebKit', '6.0')
from gi.repository import Gtk, Gdk, GLib, WebKit  # noqa: E402

HOME = 'http://127.0.0.1/start/'
ALLOWED = ('http://127.0.0.1/', 'http://localhost/', 'about:blank')


def allowed(uri: str) -> bool:
    return any((uri or '').startswith(a) for a in ALLOWED)


class Kiosk(Gtk.Application):
    def __init__(self):
        super().__init__(application_id='org.kj6ttn.bootstick')

    def do_activate(self):
        win = Gtk.ApplicationWindow(application=self)
        win.set_title("Communication Center")
        win.set_decorated(False)
        self.view = WebKit.WebView()
        s = self.view.get_settings()
        s.set_enable_developer_extras(False)
        s.set_javascript_can_open_windows_automatically(False)
        s.set_enable_back_forward_navigation_gestures(True)
        self.view.connect('decide-policy', self.on_policy)
        self.view.connect('load-failed', self.on_failed)
        self.view.connect('context-menu', lambda *a: True)      # no right-click menu
        self.view.get_network_session().connect('download-started', lambda _s, d: d.cancel())
        keys = Gtk.EventControllerKey()
        keys.connect('key-pressed', self.on_key)
        win.add_controller(keys)
        win.set_child(self.view)
        win.present()
        # 12 Nov 2026: say something while the start screen comes up (an old laptop showed a long white page)
        self.view.load_html('<html><body style="font-family:DejaVu Sans,sans-serif;background:#f4f6fa;color:#003080;'
                            'padding:60px;font-size:28px">Getting the message station ready&hellip;<br><span '
                            'style="font-size:18px;color:#444">Older laptops can take a minute.</span></body></html>',
                            'about:blank')
        GLib.timeout_add_seconds(1, lambda: (self.view.load_uri(HOME), False)[1])

    def on_policy(self, view, decision, kind):
        if kind in (WebKit.PolicyDecisionType.NAVIGATION_ACTION, WebKit.PolicyDecisionType.NEW_WINDOW_ACTION):
            uri = decision.get_navigation_action().get_request().get_uri()
            if not allowed(uri):
                decision.ignore()
                return True
            if kind == WebKit.PolicyDecisionType.NEW_WINDOW_ACTION:   # open "new tab" links in the same page
                decision.ignore()
                view.load_uri(uri)
                return True
        return False

    def on_failed(self, view, event, uri, error):
        # the web server may still be starting: try again in 2 seconds
        GLib.timeout_add_seconds(2, lambda: (view.load_uri(uri if allowed(uri) else HOME), False)[1])
        return False

    def on_key(self, ctrl, keyval, code, mods):
        if mods & Gdk.ModifierType.CONTROL_MASK:
            z = self.view.get_zoom_level()
            if keyval in (Gdk.KEY_plus, Gdk.KEY_equal, Gdk.KEY_KP_Add):
                self.view.set_zoom_level(min(z + 0.1, 3.0)); return True
            if keyval in (Gdk.KEY_minus, Gdk.KEY_KP_Subtract):
                self.view.set_zoom_level(max(z - 0.1, 0.5)); return True
            if keyval in (Gdk.KEY_0, Gdk.KEY_KP_0):
                self.view.set_zoom_level(1.0); return True
            if keyval in (Gdk.KEY_r, Gdk.KEY_R):
                self.view.reload(); return True
        if keyval == Gdk.KEY_F5:
            self.view.reload(); return True
        if (mods & Gdk.ModifierType.ALT_MASK) and keyval == Gdk.KEY_Left:
            self.view.go_back(); return True
        return False


if __name__ == '__main__':
    Kiosk().run(None)
