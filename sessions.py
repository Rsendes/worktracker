import re
import sqlite3
from datetime import datetime, time, timedelta

from gi.repository import Gtk

from tracker import hours_minutes
from ui import column, date_label, icon_button, label, row, styled, week_label


def parse_local_time(text, field):
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}(:[0-9]{2})?", text):
        raise ValueError(f"{field} must use YYYY-MM-DD HH:MM.")
    try:
        local = datetime.fromisoformat(text)
        stamp = int(local.timestamp())
        if datetime.fromtimestamp(stamp) == local:
            return stamp
    except (ValueError, OverflowError, OSError):
        raise ValueError(f"Enter a valid {field.lower()} date and time.") from None
    raise ValueError(f"That {field.lower()} time does not exist on this date.")


def make_time_field(title):
    content = column(5)
    field_label = label(title, "section-title")
    entry = Gtk.Entry(placeholder_text="YYYY-MM-DD HH:MM", activates_default=True)
    entry.update_property([Gtk.AccessibleProperty.LABEL], [title])
    content.append(field_label)
    content.append(entry)
    return content, entry


class SessionEditor(Gtk.Window):
    def __init__(self, history, session):
        super().__init__(
            title="Edit session" if session else "Add session", transient_for=history,
            modal=True, destroy_with_parent=True, resizable=False,
        )
        self.add_css_class("dashboard")
        self.set_default_size(360, -1)
        self.history = history
        self.session = session

        content = styled(column(12), "dashboard-content")
        start_field, self.start = make_time_field("Start")
        end_field, self.end = make_time_field("End")
        content.append(start_field)
        content.append(end_field)
        help_text = "Use local time in YYYY-MM-DD HH:MM format. Seconds are optional."
        if session is not None and session.ended_at is None:
            help_text = "Leave the end blank to keep tracking."
        help_label = label(help_text, "secondary")
        help_label.set_wrap(True)
        help_label.set_max_width_chars(40)
        content.append(help_label)

        self.error = label("", "field-error")
        self.error.set_wrap(True)
        self.error.set_visible(False)
        content.append(self.error)

        actions = row(8)
        actions.set_halign(Gtk.Align.END)
        cancel = styled(Gtk.Button(label="Cancel"), "utility-button")
        cancel.connect("clicked", lambda _button: self.close())
        actions.append(cancel)
        save = styled(Gtk.Button(label="Save"), "timer-action")
        save.connect("clicked", self.save)
        actions.append(save)
        content.append(actions)
        self.set_child(content)
        self.set_default_widget(save)

        if session is None:
            end = datetime.now().replace(second=0, microsecond=0)
            if end.date() >= history.monday + timedelta(days=7):
                end = datetime.combine(history.monday + timedelta(days=6), time(10))
            self.start.set_text((end - timedelta(hours=1)).isoformat(" ", timespec="minutes"))
            self.end.set_text(end.isoformat(" ", timespec="minutes"))
        else:
            self.start.set_text(datetime.fromtimestamp(session.started_at).isoformat(" "))
            if session.ended_at is not None:
                self.end.set_text(datetime.fromtimestamp(session.ended_at).isoformat(" "))

    def read_time(self, entry, field, original):
        text = entry.get_text().strip()
        if original is not None and text == datetime.fromtimestamp(original).isoformat(" "):
            return original
        return parse_local_time(text, field)

    def save(self, _button):
        try:
            original_start = self.session.started_at if self.session else None
            original_end = self.session.ended_at if self.session else None
            start = self.read_time(self.start, "Start", original_start)
            end = self.read_time(self.end, "End", original_end) if self.end.get_text().strip() else None
            self.history.app.tracker.save_session(start, end, self.session)
        except (ValueError, sqlite3.Error) as error:
            self.error.set_label(str(error))
            self.error.set_visible(True)
            return
        day = datetime.fromtimestamp(start).date()
        self.history.monday = day - timedelta(days=day.weekday())
        self.history.app.refresh_sessions()
        self.close()


class SessionHistory(Gtk.Window):
    def __init__(self, app):
        super().__init__(
            title="Sessions", transient_for=app.dashboard, modal=True, destroy_with_parent=True,
        )
        self.add_css_class("dashboard")
        self.set_default_size(420, 400)
        self.app = app
        self.monday = app.summary.monday

        header = styled(Gtk.HeaderBar(), "toolbar")
        header.set_title_widget(label("Sessions", "brand"))
        self.add = styled(Gtk.Button(label="Add session"), "utility-button")
        self.add.connect("clicked", lambda _button: self.edit(None))
        header.pack_start(self.add)
        self.set_titlebar(header)

        content = styled(column(12), "dashboard-content")
        controls = row(10)
        previous = icon_button("go-previous-symbolic", "Previous week")
        previous.connect("clicked", lambda _button: self.change_week(-7))
        controls.append(previous)
        self.period = label("", "section-title")
        self.period.set_xalign(0.5)
        self.period.set_hexpand(True)
        controls.append(self.period)
        self.next = icon_button("go-next-symbolic", "Next week")
        self.next.connect("clicked", lambda _button: self.change_week(7))
        controls.append(self.next)
        content.append(controls)

        self.list = column(6)
        scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)
        scroller.set_child(self.list)
        content.append(scroller)
        self.set_child(content)
        self.reload()

    def change_week(self, offset):
        self.monday += timedelta(days=offset)
        self.reload()

    def reload(self):
        sunday = self.monday + timedelta(days=6)
        period = week_label(self.monday)
        year = str(sunday.year) if self.monday.year == sunday.year else f"{self.monday.year}–{sunday.year}"
        self.period.set_label(f"{period} {year}")
        self.next.set_sensitive(self.monday < self.app.summary.monday)
        while (child := self.list.get_first_child()) is not None:
            self.list.remove(child)
        sessions = self.app.tracker.sessions(self.monday)
        if not sessions:
            empty = styled(label("No sessions this week", "secondary"), "card")
            empty.set_xalign(0.5)
            self.list.append(empty)
        for session in sessions:
            self.list.append(self.session_row(session))

    def session_row(self, session):
        start = datetime.fromtimestamp(session.started_at)
        end = datetime.fromtimestamp(session.ended_at) if session.ended_at is not None else None
        title = date_label(start)
        if end is None:
            time_range = f"Started at {start:%H:%M}"
            duration = "Tracking"
        else:
            end_label = f"{end:%H:%M}" if start.date() == end.date() else f"{date_label(end)} {end:%H:%M}"
            time_range = f"{start:%H:%M} – {end_label}"
            seconds = session.ended_at - session.started_at
            duration = hours_minutes(seconds) if seconds >= 60 else f"{seconds}s"

        content = row(10)
        interval = column(4)
        interval.set_hexpand(True)
        interval.append(label(title, "session-date"))
        interval.append(label(time_range, "secondary"))
        content.append(interval)
        content.append(label(duration, "secondary"))
        content.append(Gtk.Image.new_from_icon_name("document-edit-symbolic"))
        button = styled(Gtk.Button(child=content), "session-row")
        button.set_tooltip_text("Edit session")
        button.connect("clicked", lambda _button: self.edit(session))
        return button

    def edit(self, session):
        editor = SessionEditor(self, session)
        editor.present()
        return editor
