"""sona_windows_mode: what Windows desktop mode shows. In this mode, which
is off until somebody switches it on in Sona Manager, Desktops, the Sona
desktop looks and works like Windows XP's.

    Style      the colors of Luna, the look of Windows XP, for the parts
               below. Only while the Windows XP look is chosen: with another
               one (High contrast, say) they have that look's colors.
    Icons      the icons on the Desktop, in columns from the top left
    TaskBar    the Start button, a button for each open window, and the
               notification area with the time
    VolumeWindow  the small window that the speaker in the notification
               area opens
    Computer   My Computer: the folders and the drives (Super+E)

sona-desktop has the rest: the files, their menu and the keys are the same
as on the Desktop without the mode (WindowsDesktop there). The Start menu is
sona-menu's (start_menu), the keys are in sona_keys.py (WINDOWS_KEYS).

Everything can be done with the keyboard and with the mouse, and every
control has a name for the screen reader:

    the Desktop   the arrow keys go from icon to icon, a letter to a name,
                  Enter or a double click opens, the Menu key or a right
                  click shows what can be done
    Tab           goes on to the Start button, then the window buttons, then
                  the notification area, then back to the Desktop; Shift+Tab
                  the other way
    the taskbar   Left and Right Arrow go from button to button, Enter,
                  Space or a click presses it, the Menu key or a right click
                  opens its menu, and Escape goes back to the Desktop

Sona draws the background itself; it is not the picture of Windows.
checks/windows-mode-test.py tests all of it with Marco on a hidden display.
"""

import os
import socket
import subprocess
import sys
import threading

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Atk", "1.0")
from gi.repository import Atk, Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

LUNA = "Windows XP Luna"
# White on each of these is easy to read: 4.5 to 1 or better (only the thin
# light line along the top of the taskbar, which has no words on it, is not).
CSS = b"""
.xp-desktop {
  background-image:
    radial-gradient(ellipse 75% 42% at 78% 108%, #3f7f1f 0%, #37741b 99%, transparent 100%),
    radial-gradient(ellipse 80% 34% at 12% 110%, #4a7f24 0%, #437820 99%, transparent 100%),
    linear-gradient(to bottom, #1d55b4, #3474c8);
}
.xp-desktop scrolledwindow, .xp-desktop viewport { background: none; }
.xp-said { color: #ffffff; text-shadow: 1px 1px 2px #000000; padding: 2px 8px; }

.xp-icon { all: unset; padding: 4px; color: #ffffff; }
.xp-icon label { color: #ffffff; text-shadow: 1px 1px 2px #000000; padding: 1px 3px; }
.xp-icon.xp-picked label { background-color: #316ac5; text-shadow: none; }
.xp-icon:focus label {
  background-color: #316ac5; text-shadow: none; outline: 1px solid #ffffff; outline-offset: 0;
}
.xp-icon:focus image, .xp-icon.xp-picked image { -gtk-icon-effect: dim; }

.xp-taskbar {
  background-image: linear-gradient(to bottom, #3168d5 0%, #4580e4 4%, #245edb 14%, #245edb 88%, #1941a5 100%);
}
.xp-taskbar button { all: unset; color: #ffffff; padding: 3px 8px; }
.xp-taskbar label.xp-words { color: #ffffff; }
/* A menu has the style of what it belongs to, unless it is told otherwise. */
.xp-taskbar menu { color: #000000; }
.xp-taskbar button:focus { outline: 2px solid #ffffff; outline-offset: -4px; }
.xp-taskbar button.xp-start {
  padding: 3px 20px 3px 10px; border-radius: 0 10px 10px 0;
  background-image: linear-gradient(to bottom, #357f35 0%, #2f7a2f 50%, #276a27 100%);
}
.xp-taskbar button.xp-start label.xp-words {
  font-weight: bold; font-style: italic; font-size: 130%; text-shadow: 1px 1px 2px #103010;
}
.xp-taskbar button.xp-start:hover { background-image: linear-gradient(to bottom, #3a833a, #2f7a2f); }
.xp-taskbar button.xp-start:active { background-image: linear-gradient(to bottom, #1f5a1f, #276a27); }
.xp-taskbar button.xp-window {
  margin: 2px 1px; border-radius: 3px; background-image: linear-gradient(to bottom, #3670dc, #2c66d8 40%);
}
.xp-taskbar button.xp-window:hover { background-image: linear-gradient(to bottom, #3a72dc, #3670dc); }
.xp-taskbar button.xp-window.xp-front, .xp-taskbar button.xp-window:active {
  background-image: none; background-color: #1e52b7; box-shadow: inset 1px 1px 2px #0d2f74;
}
.xp-taskbar .xp-tray {
  padding: 0 6px; border-left: 1px solid #103e90;
  background-image: linear-gradient(to bottom, #0f6cc4, #0c67bd);
}
.xp-taskbar .xp-tray button { padding: 3px 4px; }
.xp-taskbar .xp-tray button:hover { background-color: #0a579f; }
.xp-volume scale value { color: #000000; }
"""


# ----- pictures and places -----

def picture(*names):
    """An icon by name; without that one, a more general one of its kind."""
    return Gio.ThemedIcon.new_from_names([more for name in names for more in
                                          Gio.ThemedIcon.new_with_default_fallbacks(name).get_names()])


def picture_of_file(path, slow):
    """A file's icon; a program's own for a shortcut to it. slow: the file is
    in a cloud account, and only its name is looked at."""
    if path.endswith(".desktop"):
        try:
            app = Gio.DesktopAppInfo.new_from_filename(path)
        except TypeError:
            app = None
        if app is not None and app.get_icon():
            return app.get_icon()
        return picture("text-html" if app is None else "application-x-executable")
    if not slow:
        try:
            return Gio.File.new_for_path(path).query_info(
                "standard::icon", Gio.FileQueryInfoFlags.NONE, None).get_icon() or picture("text-x-generic")
        except GLib.Error:
            pass
    return Gio.content_type_get_icon(Gio.content_type_guess(path, None)[0] or "application/octet-stream")


def special_folder(kind, default):
    """Documents, Music and so on, where the person has them; the home folder
    if that one isn't there."""
    home = os.path.expanduser("~")
    path = GLib.get_user_special_dir(getattr(GLib.UserDirectory, "DIRECTORY_" + kind)) or os.path.join(home, default)
    return path if os.path.isdir(path) else home


def documents():
    return special_folder("DOCUMENTS", "Documents")


def bin_is_full():
    """Whether something is in the home folder's trash (only the picture of
    the Recycle Bin says so; its properties say how much)."""
    try:
        with os.scandir(os.path.join(GLib.get_user_data_dir(), "Trash", "files")) as found:
            return next(found, None) is not None
    except OSError:
        return False


class Style:
    """The colors above, as long as the Windows XP look is the chosen one.
    Somebody who needs High contrast has it here too."""

    def __init__(self):
        self.provider = Gtk.CssProvider()
        self.provider.load_from_data(CSS)
        self.worn = False
        self.looks = Gtk.Settings.get_default()
        self.looks.connect("notify::gtk-theme-name", lambda *_: self.wear())
        self.wear()

    def wear(self):
        want = self.looks.get_property("gtk-theme-name") == LUNA
        screen = Gdk.Screen.get_default()
        if want and not self.worn:
            Gtk.StyleContext.add_provider_for_screen(screen, self.provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        elif self.worn and not want:
            Gtk.StyleContext.remove_provider_for_screen(screen, self.provider)
        self.worn = want


def on_hover(widget, words):
    """words() is shown when the mouse rests on it. (Not GTK's own tooltip
    text: a screen reader would say that after the name, and it says the
    same.)"""
    def ask(_w, _x, _y, _keyboard, tip):
        text = words()
        tip.set_text(text or "")
        return bool(text)
    widget.set_has_tooltip(True)
    widget.connect("query-tooltip", ask)


# ----- the icons on the Desktop -----

class Icon(Gtk.Button):
    """An icon and its name. For a screen reader it is an item of the list
    "Desktop"."""

    def __init__(self, desktop, what):
        super().__init__(relief=Gtk.ReliefStyle.NONE)
        self.what, self.spot = what, None
        self.get_style_context().add_class("xp-icon")
        self.get_accessible().set_role(Atk.Role.LIST_ITEM)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.image = Gtk.Image(pixel_size=36)
        self.words = Gtk.Label(wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, justify=Gtk.Justification.CENTER,
                               ellipsize=Pango.EllipsizeMode.END, lines=2, width_chars=13, max_width_chars=13,
                               valign=Gtk.Align.START)
        box.pack_start(self.image, False, False, 0)
        box.pack_start(self.words, False, False, 0)
        self.add(box)
        on_hover(self, lambda: self.words.get_text() if self.words.get_layout().is_ellipsized() else "")
        self.connect("key-press-event", desktop.key)
        self.connect("button-press-event", lambda _b, event: desktop.click_on(self, event) or True)
        # Pressed by a screen reader's own command; keys and clicks are above.
        self.connect("clicked", lambda _b: desktop.open())

    def draw_face(self, plain, spoken, icon, picked):
        self.words.set_text(plain)
        self.image.set_from_gicon(icon, Gtk.IconSize.DND)
        self.get_accessible().set_name(spoken)
        style = self.get_style_context()
        (style.add_class if picked else style.remove_class)("xp-picked")


class Icons(Gtk.Fixed):
    """The icons, in columns from the top left. Each one can have the
    keyboard itself, so that every screen reader sees where it is."""

    EDGE = 8

    def __init__(self, desktop):
        super().__init__()
        # With a window of its own: the files on the clipboard are handed out
        # by it, and clicks between the icons come to it.
        self.set_has_window(True)
        self.desktop = desktop
        self.icons, self.tall, self.rows, self.now = [], 0, 1, 0
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.get_accessible().set_role(Atk.Role.LIST)
        self.connect("button-press-event", desktop.click)
        self.connect("hierarchy-changed", self.find_height)
        self.heights = None

    def grab_focus(self):
        """The list itself has no keyboard: one of its icons has."""
        if self.icons:
            self.put_keyboard_on(max(self.current(), 0))

    def find_height(self, *_):
        """As high as the part of the window that shows the icons."""
        scroll = self.get_ancestor(Gtk.ScrolledWindow)
        if scroll is not None and self.heights is None:
            scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
            self.heights = scroll.connect("size-allocate", lambda _s, area: self.grown(area.height))

    def grown(self, height):
        if height != self.tall:
            self.tall = height
            # (Not while GTK is giving out the places: that would begin again.)
            GLib.idle_add(self.arrange)

    def fill_with(self, whats):
        """An icon for each of these, in this order. Those that stay keep
        their own, and the keyboard."""
        known = {icon.what: icon for icon in self.icons}
        new = [known.get(what) or Icon(self.desktop, what) for what in whats]
        for icon in self.icons:
            if icon not in new:
                self.remove(icon)
        left = [icon for icon in self.icons if icon in new]
        if left != new[:len(left)]:
            # Another order: GTK, and so the screen reader, has them in the
            # order in which they were put there.
            for icon in left:
                self.remove(icon)
            left = []
        for icon in new[len(left):]:
            icon.spot = None
            self.put(icon, 0, 0)
            icon.show_all()
        self.icons = new

    def arrange(self):
        if not self.icons or not self.tall:
            return False
        sizes = [icon.get_preferred_size()[1] for icon in self.icons]
        wide, high = max(s.width for s in sizes) + 4, max(s.height for s in sizes) + 6
        self.rows = max(1, (self.tall - 2 * self.EDGE) // high)
        for n, icon in enumerate(self.icons):
            column, row = divmod(n, self.rows)
            spot = (self.EDGE + column * wide, self.EDGE + row * high)
            if spot != icon.spot:
                icon.spot = spot
                self.move(icon, *spot)
        return False

    def current(self):
        """The number of the icon that has the keyboard, or had it last; -1
        without any."""
        for n, icon in enumerate(self.icons):
            if icon.is_focus():
                self.now = n
        return min(self.now, len(self.icons) - 1)

    def put_keyboard_on(self, n):
        self.now = n
        icon = self.icons[n]
        icon.grab_focus()
        # Seen as well, when there are more than fit on the screen.
        scroll = self.get_ancestor(Gtk.ScrolledWindow)
        if scroll is not None and icon.spot:
            scroll.get_hadjustment().clamp_page(icon.spot[0], icon.spot[0] + icon.get_allocated_width())

    def beside(self, name):
        """The number of the icon that an arrow key goes to, or None for
        another key. Down goes on at the top of the next column, so that Down
        alone goes through all of them."""
        at, last = self.current(), len(self.icons) - 1
        to = {"Up": at - 1, "Down": at + 1, "Left": at - self.rows, "Right": at + self.rows,
              "Page_Up": at - at % self.rows, "Page_Down": at - at % self.rows + self.rows - 1,
              "Home": 0, "End": last}.get(name)
        if to is None:
            return None
        if name == "Left" and to < 0:
            return at
        if name == "Right" and to > last:
            # The next column is shorter: its last icon. There is none: stay.
            return last if last // self.rows > at // self.rows else at
        return min(max(to, 0), last)

    def icon_at(self, x, y):
        for icon in self.icons:
            a = icon.get_allocation()
            if icon.spot and 0 <= x - icon.spot[0] < a.width and 0 <= y - icon.spot[1] < a.height:
                return icon
        return None


# ----- the taskbar -----

def taskbar_socket():
    """Where sona-switch sends Super+Tab (sona-switch, to_taskbar)."""
    folder = os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/sona-switch-{os.getuid()}"
    return os.path.join(folder, f"sona-taskbar{os.environ.get('DISPLAY', ':0').replace('/', '_')}.sock")


def tray_program():
    """sona-tray, whose lines about the network, the volume, the battery and
    the time are the notification area's too. None if it isn't here."""
    import importlib.machinery
    import importlib.util
    here = os.path.dirname(os.path.realpath(__file__))
    for path in (os.path.join(here, "sona_tray.py"), os.path.join(here, "sona-tray")):
        if os.path.exists(path):
            loader = importlib.machinery.SourceFileLoader("sona_tray", path)
            module = importlib.util.module_from_spec(importlib.util.spec_from_loader("sona_tray", loader))
            loader.exec_module(module)
            return module
    return None


def start(*command):
    try:
        subprocess.Popen(command, stdin=subprocess.DEVNULL, start_new_session=True)
        return None
    except OSError as e:
        return f"Couldn't start {command[0]}: {e.strerror}"


class BarButton(Gtk.Button):
    """A button of the taskbar: a picture, words or both, and the name that a
    screen reader says."""

    def __init__(self, style, name="", icon=None, words=None):
        super().__init__(relief=Gtk.ReliefStyle.NONE)
        self.get_style_context().add_class(style)
        box = Gtk.Box(spacing=5)
        self.image = Gtk.Image(pixel_size=20)
        self.words = Gtk.Label(xalign=0)
        self.words.get_style_context().add_class("xp-words")
        if icon:
            self.image.set_from_gicon(icon, Gtk.IconSize.LARGE_TOOLBAR)
        box.pack_start(self.image, False, False, 0)
        if words is not None:
            self.words.set_text(words)
            box.pack_start(self.words, True, True, 0)
        self.add(box)
        self.rename(name)

    def rename(self, name):
        accessible = self.get_accessible()
        if accessible.get_name() != name:
            accessible.set_name(name)


class TaskBar(Gtk.Window):
    """Along the bottom of the screen. sona-desktop makes it, and its fit()
    gives it its place."""

    # The lines of sona-tray that are here, and their pictures.
    TRAY = ("network", "volume", "battery", "bluetooth")

    def __init__(self, desktop, keep_room, desk):
        super().__init__(title="Taskbar")
        self.desktop, self.keep_room, self.desk = desktop, keep_room, desk
        # In front of all windows, not in the Alt+Tab list, and given the
        # keyboard only when it is asked for (as the Start button's bar).
        self.set_type_hint(Gdk.WindowTypeHint.DOCK)
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.stick()
        self.get_style_context().add_class("xp-taskbar")

        self.start_button = BarButton("xp-start", "Start", picture("start-here"), "start")
        self.start_button.connect("clicked", lambda *_: desktop.main_menu())
        self.start_button.get_accessible().set_description("Opens the Start menu, as the Windows key does")
        self.window_box = Gtk.Box(homogeneous=True)
        self.window_box.get_accessible().set_role(Atk.Role.TOOL_BAR)
        self.window_box.get_accessible().set_name("Open windows")
        # More buttons than fit: the one with the keyboard is brought into
        # view, and the wheel of the mouse moves them.
        self.window_view = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.EXTERNAL,
                                              vscrollbar_policy=Gtk.PolicyType.NEVER)
        inner = Gtk.Box()
        inner.pack_start(self.window_box, False, True, 0)
        self.window_view.add(inner)
        self.window_view.connect("scroll-event", self.wheel)
        self.tray_box = Gtk.Box()
        self.tray_box.get_style_context().add_class("xp-tray")
        self.tray_box.get_accessible().set_role(Atk.Role.TOOL_BAR)
        self.tray_box.get_accessible().set_name("Notification area")
        row = Gtk.Box()
        row.pack_start(self.start_button, False, False, 0)
        row.pack_start(self.window_view, True, True, 4)
        row.pack_start(self.tray_box, False, False, 0)
        self.add(row)

        self.connect("key-press-event", self.key_pressed)
        self.connect("button-press-event", self.clicked_beside)
        self.connect("delete-event", lambda *_: True)
        self.connect("destroy", lambda *_: self.stop_listening())
        for button in (self.start_button,):
            self.with_menu(button, self.bar_menu)

        self.lines, self.buttons = {}, {}        # the notification area; the windows, by number
        self.make_tray()
        self.watch_windows()
        self.listen()
        row.show_all()

    def fit(self, area):
        """Along the bottom of area; says how high the bar is."""
        self.set_size_request(area.width, -1)
        height = self.get_preferred_height()[1]
        self.move(area.x, area.y + area.height - height)
        self.keep_room(self, area, height)
        return height

    # ----- the keyboard -----

    def parts(self):
        """The Start button, the windows and the notification area: what Tab
        goes through. [[button]]"""
        return [part for part in ([self.start_button], self.window_box.get_children(),
                                  self.tray_box.get_children()) if part]

    def take_keyboard(self, last=False):
        """From the Desktop, with Tab; last: with Shift+Tab."""
        self.parts()[-1 if last else 0][0].grab_focus()
        self.present_with_time(self.desk.server_time())

    def give_back(self):
        self.desktop.present_with_time(self.desk.server_time())
        self.desktop.view.put_keyboard_on(self.desktop.at())

    def key_pressed(self, _bar, event):
        if event.state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK | Gdk.ModifierType.SUPER_MASK):
            return False
        name, shift = Gdk.keyval_name(event.keyval) or "", event.state & Gdk.ModifierType.SHIFT_MASK
        name = name.removeprefix("KP_")
        parts, on = self.parts(), self.get_focus()
        part = next((n for n, buttons in enumerate(parts) if on in buttons), 0)
        at = parts[part].index(on) if on in parts[part] else 0
        if name in ("Tab", "ISO_Left_Tab"):
            to = part + (-1 if shift or name == "ISO_Left_Tab" else 1)
            if 0 <= to < len(parts):
                parts[to][0].grab_focus()
            else:
                self.give_back()
        elif name == "Escape":
            self.give_back()
        elif name in ("Left", "Up", "Right", "Down"):
            to = at + (-1 if name in ("Left", "Up") else 1)
            parts[part][min(max(to, 0), len(parts[part]) - 1)].grab_focus()
        elif name in ("Home", "End"):
            parts[part][0 if name == "Home" else -1].grab_focus()
        elif (name == "Menu" or name == "F10" and shift) and hasattr(on, "menu_lines"):
            self.open_menu(on, None)
        else:
            return False
        return True

    # ----- menus -----

    def with_menu(self, button, lines):
        """A right click, or a finger that is held on it, opens this menu, as
        the Menu key does. lines() gives [(text, action)]; a line whose action
        is None can't be chosen now."""
        button.menu_lines = lines
        button.connect("button-press-event", lambda b, event:
                       event.button == 3 and (self.open_menu(b, event) or True))
        button.hold = Gtk.GestureLongPress.new(button)
        button.hold.set_touch_only(True)
        button.hold.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)

        def held(gesture, _x, _y):
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)
            self.open_menu(button, gesture.get_last_event(gesture.get_current_sequence()))
        button.hold.connect("pressed", held)

    def open_menu(self, button, event):
        menu = Gtk.Menu()
        for line in button.menu_lines():
            if line is None:
                menu.append(Gtk.SeparatorMenuItem())
                continue
            item = Gtk.MenuItem(label=line[0], use_underline=True, sensitive=line[1] is not None)
            item.connect("activate", lambda _i, do=line[1]: do and do())
            menu.append(item)
        menu.show_all()
        # (To what is around the button: GTK tells screen readers of no menu
        # inside a button.)
        menu.attach_to_widget(button.get_parent())
        if event is not None:
            menu.popup_at_pointer(event)
        else:
            menu.popup_at_widget(button, Gdk.Gravity.NORTH_WEST, Gdk.Gravity.SOUTH_WEST, None)
            # The first line is chosen at once, so that it is said.
            menu.select_first(True)

    def bar_menu(self):
        """The menu of the taskbar itself, and of the Start button."""
        away = self.screen is not None and self.screen.get_showing_desktop()
        return [("Open the _Start menu", self.desktop.main_menu),
                ("Show the Open _Windows" if away else "_Show the Desktop",
                 (lambda: self.screen.toggle_showing_desktop(not away)) if self.screen is not None else None),
                ("Task _Manager", lambda: self.run("sona-task-manager")), None,
                ("P_roperties", lambda: self.run("sona", "gui", "--tab", "desktops"))]

    def clicked_beside(self, _bar, event):
        """A right click where there is no button."""
        if event.button != 3:
            return False
        self.open_menu(self.start_button, event)
        return True

    def run(self, *command):
        trouble = start(*command)
        if trouble:
            self.desk.notify(trouble + ".")

    # ----- the windows -----

    def watch_windows(self):
        self.screen = None
        try:
            gi.require_version("Wnck", "3.0")
            from gi.repository import Wnck
        except (ValueError, ImportError) as e:
            print(f"sona-desktop: no buttons for the windows: {e}", file=sys.stderr)
            return
        # What the taskbar asks for is taken as the person's own choice.
        Wnck.set_client_type(Wnck.ClientType.PAGER)
        self.kinds = (Wnck.WindowType.NORMAL, Wnck.WindowType.DIALOG, Wnck.WindowType.UTILITY)
        self.screen = Wnck.Screen.get_default()
        if self.screen is None:
            return
        self.screen.force_update()
        self.screen.connect("window-opened", lambda _s, w: self.came(w))
        self.screen.connect("window-closed", lambda _s, w: self.went(w))
        self.screen.connect("active-window-changed", lambda *_: self.draw_windows())
        self.screen.connect("active-workspace-changed", lambda *_: self.draw_windows())
        for window in self.screen.get_windows():
            self.came(window)

    def came(self, window):
        number = window.get_xid()
        if number in self.buttons:
            return
        button = BarButton("xp-window", words="")
        button.opens = window
        button.words.set_ellipsize(Pango.EllipsizeMode.END)
        button.words.set_width_chars(4)
        button.words.set_max_width_chars(20)
        on_hover(button, lambda: button.words.get_text() if button.words.get_layout().is_ellipsized() else "")
        button.connect("clicked", lambda _b: self.choose(window))
        self.with_menu(button, lambda: self.window_menu(window))
        self.buttons[number] = button
        for signal in ("name-changed", "icon-changed"):
            window.connect(signal, lambda w: self.draw_window(w))
        window.connect("state-changed", lambda w, *_: self.draw_windows())
        window.connect("workspace-changed", lambda w: self.draw_windows())
        self.draw_windows()

    def went(self, window):
        button = self.buttons.pop(window.get_xid(), None)
        if button is not None:
            self.take_out(button)
            button.destroy()

    def take_out(self, button):
        """Its window is gone: the keyboard goes to the button beside it."""
        there = self.window_box.get_children()
        if button not in there:
            return
        had, at = button.is_focus(), there.index(button)
        self.window_box.remove(button)
        if had:
            left = self.window_box.get_children()
            (left[min(at, len(left) - 1)] if left else self.start_button).grab_focus()

    def listed(self, window):
        here = self.screen.get_active_workspace()
        return not window.is_skip_tasklist() and window.get_window_type() in self.kinds and \
            (here is None or window.get_workspace() is None or window.is_on_workspace(here))

    def draw_windows(self):
        """A button for each window that Alt+Tab would show too, in the order
        in which they were opened."""
        for button in self.buttons.values():
            shown, want = button.get_parent() is not None, self.listed(button.opens)
            if want and not shown:
                self.window_box.pack_start(button, False, True, 0)
                button.show_all()
            elif shown and not want:
                self.take_out(button)
            if want:
                self.draw_window(button.opens)

    def draw_window(self, window):
        button = self.buttons.get(window.get_xid())
        if button is None:
            return
        title = " ".join((window.get_name() or "").split()) or "A window with no name"
        if button.words.get_text() != title:
            button.words.set_text(title)
        button.rename(title + (", minimized" if window.is_minimized() else ""))
        button.image.set_from_pixbuf(window.get_mini_icon())
        front = self.screen.get_active_window()
        style = button.get_style_context()
        on_top = front is not None and front.get_xid() == window.get_xid() and not window.is_minimized()
        (style.add_class if on_top else style.remove_class)("xp-front")

    def now(self):
        """The time of the key or click that is being handled."""
        return Gtk.get_current_event_time() or self.desk.server_time()

    def choose(self, window):
        """Its button was pressed: to the front, or, with the mouse on the one
        that is in front already, out of the way. (From the keyboard the
        taskbar itself is in front.)"""
        front = self.screen.get_active_window()
        if not self.is_active() and front is not None and front.get_xid() == window.get_xid() \
                and not window.is_minimized():
            window.minimize()
        else:
            window.activate_transient(self.now())

    def window_menu(self, window):
        small, large = window.is_minimized(), window.is_maximized()

        def back():
            if large and not small:
                window.unmaximize()
            window.activate_transient(self.now())

        def fill():
            window.maximize()
            window.activate_transient(self.now())
        return [("_Restore", back if small or large else None),
                ("Mi_nimize", None if small else window.minimize),
                ("Ma_ximize", None if large and not small else fill), None,
                ("_Close", lambda: window.close(self.now()))]

    def wheel(self, _view, event):
        up = event.direction in (Gdk.ScrollDirection.UP, Gdk.ScrollDirection.LEFT) or event.delta_y < 0
        place = self.window_view.get_hadjustment()
        place.set_value(place.get_value() + (-80 if up else 80))
        return True

    # ----- Super+Tab -----

    def listen(self):
        """sona-switch sends "next" or "previous" for Super+Tab."""
        self.ear = None
        path = taskbar_socket()
        try:
            os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
            if os.path.exists(path):
                os.unlink(path)
            self.ear = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM | socket.SOCK_NONBLOCK)
            self.ear.bind(path)
            self.ear_source = GLib.io_add_watch(self.ear.fileno(), GLib.PRIORITY_DEFAULT, GLib.IOCondition.IN, self.told)
        except OSError as e:
            print(f"sona-desktop: Super+Tab can't reach the taskbar: {e}", file=sys.stderr)

    def stop_listening(self):
        if self.ear is not None:
            GLib.source_remove(self.ear_source)
            self.ear.close()
            self.ear = None
            try:
                os.unlink(taskbar_socket())
            except OSError:
                pass

    def told(self, *_):
        try:
            way = self.ear.recv(32).decode("utf-8", "replace")
        except OSError:
            return True
        there = self.window_box.get_children()
        if not there:
            self.desk.say("No windows are open.")
            return True
        on = self.get_focus()
        if self.is_active() and on in there:
            there[(there.index(on) + (-1 if way == "previous" else 1)) % len(there)].grab_focus()
        else:
            there[-1 if way == "previous" else 0].grab_focus()
            self.present_with_time(self.desk.server_time())
        return True

    # ----- the notification area -----

    def make_tray(self):
        """The programs in the System Tray, then the computer's own state and
        the time. sona-tray knows all of it."""
        self.tray = tray_program()
        self.reading = False
        programs = BarButton("xp-status", "System Tray", picture("go-previous"))
        programs.get_accessible().set_description("The programs that keep running in the background")
        programs.connect("clicked", lambda _b: self.run("sona-tray"))
        on_hover(programs, lambda: "System Tray")
        self.with_menu(programs, lambda: [("_Open the System Tray", lambda: self.run("sona-tray"))])
        self.tray_box.pack_start(programs, False, False, 0)
        if self.tray is None:
            return
        for kind in (*self.TRAY, "clock"):
            button = BarButton("xp-status", words="" if kind == "clock" else None)
            button.line, button.missed = None, 0
            button.set_no_show_all(True)
            button.connect("clicked", lambda _b, k=kind: self.open_status(k))
            self.with_menu(button, lambda k=kind: self.status_menu(k))
            on_hover(button, lambda b=button: b.line.text if b.line else "")
            self.lines[kind] = button
        for kind, button in self.lines.items():
            button.get_child().show_all()
            if kind == "clock":
                button.image.hide()
        self.tick()
        # Read again when the keyboard comes to the taskbar: what it says of
        # the volume is right then, also when a volume key was just pressed.
        self.connect("notify::is-active", lambda *_: self.is_active() and self.read_lines())

    def volume_now(self):
        """The volume as it is at this moment: its keys may have changed it."""
        for line in self.tray.read_status(("sound",), wait=1.0):
            if line.kind == "volume":
                self.draw_line(line)
        return self.lines["volume"].line

    def tick(self):
        """The time, at each full minute, and with it how the rest is."""
        import time
        self.draw_line(self.tray.read_clock())
        GLib.timeout_add(int((60 - time.time() % 60) * 1000) + 50, self.tick)
        self.read_lines()
        return False

    def read_lines(self):
        """Asked in the background: none of them holds the Desktop up."""
        if self.reading or self.tray is None:
            return
        self.reading = True

        def ask():
            lines = []
            try:
                lines = self.tray.read_status(("network", "sound", "battery", "bluetooth"))
            finally:
                GLib.idle_add(got, lines)

        def got(lines):
            self.reading = False
            for line in lines:
                self.draw_line(line)
            for kind in set(self.TRAY) - {line.kind for line in lines}:
                # No answer may only be a slow one. Twice none: it is gone (a
                # Bluetooth stick that was pulled out).
                button = self.lines[kind]
                button.missed += 1
                if button.missed > 1 and button.get_parent() is not None and not button.is_focus():
                    self.tray_box.remove(button)
            return False
        threading.Thread(target=ask, daemon=True).start()

    def draw_line(self, line):
        button = self.lines.get(line.kind)
        if button is None:
            return
        button.line, button.missed = line, 0
        button.rename(line.text)
        if line.kind == "clock":
            button.words.set_text(line.text.split(",")[0])
        else:
            button.image.set_from_gicon(self.status_picture(line), Gtk.IconSize.LARGE_TOOLBAR)
        if button.get_parent() is None:
            order = [k for k in self.lines if self.lines[k].get_parent() is not None or k == line.kind]
            self.tray_box.pack_start(button, False, False, 0)
            self.tray_box.reorder_child(button, 1 + order.index(line.kind))
            button.show()

    @staticmethod
    def status_picture(line):
        facts, text = line.facts, line.text.lower()
        level = facts.get("level")
        if line.kind == "volume":
            return picture("audio-volume-" + ("muted" if facts.get("muted") else "high" if level is None or level > 66
                                              else "medium" if level > 33 else "low"))
        if line.kind == "network":
            return picture("network-offline" if "not connected" in text or text.endswith(": off") else
                           "network-wireless" if text.startswith("wi-fi") else "network-idle")
        if line.kind == "battery":
            return picture("battery-low" if text.endswith(("low", "empty")) or " low," in text else
                           "battery-full" if "fully charged" in text else "battery-good")
        return picture("bluetooth")

    def open_status(self, kind):
        """The speaker opens the volume; the others their page in Sona Manager."""
        line = self.volume_now() if kind == "volume" else None
        if line and line.facts.get("level") is not None:
            VolumeWindow(self, line)
        else:
            self.run("sona", "gui", "--tab", self.tray.SETTINGS[kind][0])

    def status_menu(self, kind):
        line, page = self.volume_now() if kind == "volume" else None, self.tray.SETTINGS[kind]
        out = []
        if line:
            out.append(("_Open the volume", lambda: self.open_status(kind)))
            out.append(("_Mute" if not line.facts.get("muted") else "_Unmute",
                        lambda: self.mute(line, not line.facts.get("muted"))))
        out += [(f"_{page[1]}", lambda: self.run("sona", "gui", "--tab", page[0])), None,
                ("System _Tray: all of it in one list", lambda: self.run("sona-tray"))]
        return out

    def mute(self, line, want):
        if not self.tray.set_mute("volume", line.facts["device"], want):
            self.desk.notify("The sound couldn't be switched " + ("off." if want else "on."))
            return
        self.desk.say("Muted." if want else "Not muted.")
        self.read_lines()


class VolumeWindow(Gtk.Window):
    """How loud it is, and whether it is muted, in a small window above the
    notification area. Escape or a click elsewhere closes it."""

    def __init__(self, bar, line):
        super().__init__(title="Volume", resizable=False, skip_taskbar_hint=True, border_width=10)
        self.bar, self.line, self.wanted, self.busy = bar, line, None, False
        self.from_bar = bar.is_active()           # opened with the keyboard: it goes back there
        self.set_type_hint(Gdk.WindowTypeHint.DIALOG)
        self.set_keep_above(True)
        label = Gtk.Label(label="_Volume", use_underline=True)
        self.slider = Gtk.Scale.new_with_range(Gtk.Orientation.VERTICAL, 0, 100, 5)
        self.slider.set_inverted(True)            # louder is up
        self.slider.set_digits(0)
        self.slider.set_size_request(130, 130)        # (as wide as the title needs)
        self.get_style_context().add_class("xp-volume")
        self.slider.set_value(min(line.facts["level"], 100))
        self.slider.get_accessible().set_name("Volume")
        label.set_mnemonic_widget(self.slider)
        self.check = Gtk.CheckButton(label="_Mute", use_underline=True, active=bool(line.facts.get("muted")))
        self.status = Gtk.Label(no_show_all=True, wrap=True, max_width_chars=24)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        for widget in (label, self.slider, self.check, self.status):
            box.pack_start(widget, False, False, 0)
        self.add(box)
        self.slider.connect("value-changed", lambda s: self.ask_for(int(s.get_value())))
        self.check.connect("toggled", self.toggled)
        self.connect("key-press-event", self.key_pressed)
        self.connect("focus-out-event", lambda *_: self.destroy())
        self.late = 0
        self.connect("destroy", self.gone)
        box.show_all()
        self.slider.grab_focus()
        self.realize()
        wide, high = self.get_preferred_width()[1], self.get_preferred_height()[1]
        x, y = bar.get_position()
        self.move(x + bar.get_allocated_width() - wide - 24, y - high - 44)
        bar.desk.to_front(self)

    def key_pressed(self, _window, event):
        if event.keyval != Gdk.KEY_Escape:
            return False
        if self.from_bar:
            # The taskbar takes the keyboard first, and then this window goes
            # (focus-out-event). The other way round, the window manager gives
            # the keyboard to the newest window meanwhile.
            self.bar.present_with_time(self.bar.desk.server_time())
            self.late = GLib.timeout_add(700, self.destroy)
        else:
            self.destroy()
        return True

    def gone(self, *_):
        if self.late:
            GLib.source_remove(self.late)
            self.late = 0
        self.bar.read_lines()

    def toggled(self, check):
        want = check.get_active()
        if not self.bar.tray.set_mute("volume", self.line.facts["device"], want):
            words = "The sound couldn't be switched " + ("off." if want else "on.")
            self.status.set_text(words)
            self.status.show()
            self.get_accessible().emit("announcement", words)

    def ask_for(self, level):
        """The newest level, one at a time: a slider that is pulled gives many."""
        self.wanted = level
        if self.busy:
            return
        self.busy = True

        def work():
            while self.wanted is not None:
                want, self.wanted = self.wanted, None
                self.bar.tray.set_level("volume", self.line.facts["device"], want, unmute=False)
            self.busy = False
        threading.Thread(target=work, daemon=True).start()


# ----- My Computer -----

class Computer(Gtk.Window):
    """My Computer, as a plain list: the person's folders, the drives with
    their free space, the network and the Control Panel. What is opened comes
    in Sona Files, or the file manager that was chosen, and this window goes,
    as on Windows, where the folder takes its place."""

    def __init__(self, app, desk):
        super().__init__(title="My Computer", application=app, default_width=560, default_height=440, border_width=8)
        self.desk = desk
        # A list whose lines have names of their own. With the plain role
        # "list", Linda leaves the letters to this window (own_letter_keys in
        # Sona Manager): one goes to the next line that begins with it.
        self.view = Gtk.ListBox(activate_on_single_click=False)
        self.view.set_selection_mode(Gtk.SelectionMode.BROWSE)
        self.view.get_accessible().set_role(Atk.Role.LIST)
        self.view.get_accessible().set_name("My Computer")
        self.view.connect("row-activated", lambda *_: self.open())
        scroll = Gtk.ScrolledWindow(vexpand=True)
        scroll.add(self.view)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.pack_start(scroll, True, True, 0)
        buttons = Gtk.Box(spacing=6)
        for label, do in (("_Open", self.open),
                          ("View _system information", lambda: self.manager("system")),
                          ("Add or _remove programs", lambda: self.manager("installed")),
                          ("_Close", self.close)):
            button = Gtk.Button(label=label, use_underline=True)
            button.connect("clicked", lambda _b, d=do: d())
            buttons.pack_start(button, False, False, 0)
        box.pack_start(buttons, False, False, 0)
        self.status = Gtk.Label(xalign=0, wrap=True)
        box.pack_start(self.status, False, False, 0)
        self.add(box)
        self.connect("key-press-event", self.key_pressed)
        self.volumes = Gio.VolumeMonitor.get()
        for signal in ("mount-added", "mount-removed"):
            self.volumes.connect(signal, lambda *_: self.fill())
        self.fill()
        desk.to_front(self)
        self.put_on(0)

    @staticmethod
    def space(path):
        try:
            import shutil
            got = shutil.disk_usage(path)
            return f", {GLib.format_size(got.free)} free of {GLib.format_size(got.total)}"
        except OSError:
            return ""

    def found(self):
        """[(picture, name, what it opens: an address, or "manager")]"""
        home, out, seen = os.path.expanduser("~"), [], set()
        for name, icon, path in (
                ("Home folder", "user-home", home),
                ("My Documents", "folder-documents", special_folder("DOCUMENTS", "Documents")),
                ("My Pictures", "folder-pictures", special_folder("PICTURES", "Pictures")),
                ("My Music", "folder-music", special_folder("MUSIC", "Music")),
                ("My Videos", "folder-videos", special_folder("VIDEOS", "Videos")),
                ("Downloads", "folder-download", special_folder("DOWNLOAD", "Downloads"))):
            # (A folder that isn't there is the home folder, which is listed.)
            if path not in seen:
                seen.add(path)
                out.append((picture(icon, "folder"), name, Gio.File.new_for_path(path).get_uri()))
        out.append((picture("drive-harddisk"), "Local Disk, the whole computer" + self.space("/"), "file:///"))
        for mount in self.volumes.get_mounts():
            if mount.is_shadowed() or mount.get_volume() is None:
                continue
            path = mount.get_root().get_path()
            out.append((mount.get_icon(), f"{mount.get_name()}, drive" + (self.space(path) if path else ""),
                        mount.get_root().get_uri()))
        return out + [(picture("network-workgroup"), "My Network Places", "network:///"),
                      (picture("preferences-system"), "Control Panel", "manager")]

    def fill(self):
        """Read again when a drive comes or goes; the keyboard stays on its line."""
        keep, had = self.chosen(), self.get_focus() in self.view.get_children()
        for row in self.view.get_children():
            row.destroy()
        place = 0
        for n, (icon, name, opens) in enumerate(self.found()):
            row = Gtk.ListBoxRow()
            row.said, row.opens = name, opens
            box = Gtk.Box(spacing=8, border_width=3)
            box.pack_start(Gtk.Image(gicon=icon, pixel_size=32), False, False, 0)
            box.pack_start(Gtk.Label(label=name, xalign=0), True, True, 0)
            row.add(box)
            row.get_accessible().set_name(name)
            self.view.add(row)
            if opens == keep:
                place = n
        self.view.show_all()
        if had:
            self.put_on(place)
        else:
            self.view.select_row(self.view.get_row_at_index(place))

    def put_on(self, n):
        row = self.view.get_row_at_index(n)
        self.view.select_row(row)
        row.grab_focus()

    def chosen(self):
        row = self.view.get_selected_row()
        return row.opens if row else None

    def open(self):
        what = self.chosen()
        if what == "manager":
            self.manager()
        elif what:
            self.gone(self.desk.open_uri(what))

    def manager(self, page=None):
        self.gone(start("sona", "gui", *(("--tab", page) if page else ())))

    def gone(self, trouble):
        """It was opened: this window goes. Or it couldn't be: that is said."""
        if trouble:
            words = f"That didn't work: {trouble}."
            self.status.set_text(words)
            self.get_accessible().emit("announcement", words)
        else:
            self.destroy()

    def key_pressed(self, _window, event):
        if event.keyval == Gdk.KEY_Escape:
            self.destroy()
            return True
        if event.keyval == Gdk.KEY_F5:
            self.fill()
            return True
        letter = chr(Gdk.keyval_to_unicode(event.keyval) or 0).lower()
        held = event.state & Gtk.accelerator_get_default_mod_mask() & ~Gdk.ModifierType.SHIFT_MASK
        rows = self.view.get_children()
        if held or not letter.isalnum() or self.get_focus() not in rows:
            return False
        names, at = [row.said.lower() for row in rows], rows.index(self.get_focus())
        for n in range(1, len(names) + 1):
            if names[(at + n) % len(names)].startswith(letter):
                self.put_on((at + n) % len(names))
                break
        return True
