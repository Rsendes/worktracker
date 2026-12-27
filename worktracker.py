import sqlite3
import sys
from datetime import timedelta
from pathlib import Path
from time import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Gtk4LayerShell", "1.0")
from gi.repository import Gdk, Gio, GLib, Gtk, Gtk4LayerShell

from desktop import DesktopShortcut, IdleMonitor, IDLE_SECONDS, LOCAL_SHORTCUT
from sessions import SessionHistory
from tracker import WEEKLY_TARGET, Tracker, clock_time, hours_minutes
from ui import column, date_label, icon_button, label, row, styled, week_label


APP_ID = "io.github.Rsendes.WorkTracker"
PROJECT = Path(__file__).resolve().parent
ASSETS = PROJECT / "assets"
PLAY = "media-playback-start-symbolic"
PAUSE = "media-playback-pause-symbolic"
IDLE_NOTICE = "idle-time"


class Dashboard(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="WorkTracker", resizable=False)
        self.add_css_class("dashboard")
        self.set_default_size(420, -1)

        header = styled(Gtk.HeaderBar(), "toolbar")
        brand = row(9)
        mark = Gtk.Image.new_from_file(str(ASSETS / "icon.svg"))
        mark.set_pixel_size(24)
        brand.append(mark)
        brand.append(label("WorkTracker", "brand"))
        header.set_title_widget(brand)
        history = styled(Gtk.Button(label="Sessions"), "utility-button")
        history.connect("clicked", app.open_history)
        header.pack_start(history)
        compact_button = icon_button("view-restore-symbolic", "Open floating timer")
        compact_button.set_action_name("app.show-compact")
        header.pack_end(compact_button)
        self.set_titlebar(header)

        content = styled(column(12), "dashboard-content")
        content.append(self.build_timer(app))
        content.append(self.build_week(app))
        self.set_child(content)
        self.set_focus(None)

    def build_timer(self, app):
        card = styled(column(16), "card", "timer-card")
        heading = row(8)
        today = label("Today", "section-title")
        today.set_hexpand(True)
        heading.append(today)
        self.date = label("", "secondary")
        heading.append(self.date)
        card.append(heading)

        self.timer = label("", "timer-value")
        card.append(self.timer)

        controls = row(12)
        self.toggle = styled(Gtk.Button(), "timer-action")
        self.toggle.connect("clicked", app.toggle)
        button_content = row(8)
        button_content.set_halign(Gtk.Align.CENTER)
        self.action_icon = Gtk.Image()
        self.action_text = label()
        button_content.append(self.action_icon)
        button_content.append(self.action_text)
        self.toggle.set_child(button_content)
        controls.append(self.toggle)

        self.status = styled(row(7), "status")
        self.status.append(styled(Gtk.Box(valign=Gtk.Align.CENTER), "status-dot"))
        self.status_text = label()
        self.status.append(self.status_text)
        controls.append(self.status)
        self.shortcut_hint = label(LOCAL_SHORTCUT, "shortcut-hint")
        self.shortcut_hint.set_xalign(1)
        self.shortcut_hint.set_hexpand(True)
        controls.append(self.shortcut_hint)
        self.review_idle = styled(Gtk.Button(label="Review idle time"), "utility-button", "idle-review")
        self.review_idle.set_visible(False)
        self.review_idle.connect("clicked", app.review_idle)
        controls.append(self.review_idle)
        card.append(controls)
        return card

    def build_week(self, app):
        card = styled(column(12), "card", "week-card")
        heading = row(8)
        title = label("This week", "section-title")
        title.set_hexpand(True)
        heading.append(title)
        self.week_dates = label("", "secondary")
        heading.append(self.week_dates)
        card.append(heading)

        total_line = row(6)
        total_line.set_valign(Gtk.Align.BASELINE_CENTER)
        self.week_total = label("", "week-value")
        self.week_total.set_valign(Gtk.Align.BASELINE_CENTER)
        total_line.append(self.week_total)
        target = label("/ 40h", "target")
        target.set_valign(Gtk.Align.BASELINE_CENTER)
        total_line.append(target)
        card.append(total_line)

        goal = column(7)
        self.progress = styled(Gtk.ProgressBar(), "week-progress")
        self.progress.update_property([Gtk.AccessibleProperty.LABEL], ["Weekly goal"])
        goal.append(self.progress)
        self.remaining = label("", "secondary")
        goal.append(self.remaining)
        card.append(goal)

        pace = row(8)
        self.pace = label("", "pace")
        self.pace.set_hexpand(True)
        pace.append(self.pace)
        self.plan = styled(Gtk.MenuButton(label="Plan days"), "plan-button")
        popover = Gtk.Popover()
        days = styled(column(4), "plan-days")
        self.plan_days = []
        for index in range(7):
            check = Gtk.CheckButton()
            check.connect("toggled", app.set_plan_day, index)
            days.append(check)
            self.plan_days.append(check)
        popover.set_child(days)
        self.plan.set_popover(popover)
        pace.append(self.plan)
        card.append(pace)
        card.append(styled(Gtk.Separator(), "week-divider"))

        chart = Gtk.Box(homogeneous=True)
        self.days = []
        for day in ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"):
            cell = styled(column(5), "day")
            track = styled(Gtk.Overlay(halign=Gtk.Align.CENTER), "day-track")
            track.set_size_request(22, 38)
            fill = styled(Gtk.Box(valign=Gtk.Align.END), "day-fill")
            track.add_overlay(fill)
            cell.append(track)
            name = label(day, "day-name")
            name.set_xalign(0.5)
            cell.append(name)
            value = label("", "day-value")
            value.set_xalign(0.5)
            cell.append(value)
            chart.append(cell)
            self.days.append((cell, fill, value))
        card.append(chart)
        return card

    def update(self, summary):
        running = summary.running
        self.date.set_label(date_label(summary.today))
        self.timer.set_label(clock_time(summary.today_seconds))
        self.action_icon.set_from_icon_name(PAUSE if running else PLAY)
        self.action_text.set_label("Pause" if running else "Start")
        if running:
            self.status_text.set_label("Tracking")
            self.status.add_css_class("running")
            self.toggle.add_css_class("running")
        else:
            self.status_text.set_label("Paused" if summary.today_seconds else "Ready")
            self.status.remove_css_class("running")
            self.toggle.remove_css_class("running")

        total = summary.week_seconds
        self.week_dates.set_label(week_label(summary.monday))
        self.week_total.set_label(hours_minutes(total))
        self.progress.set_fraction(min(total / WEEKLY_TARGET, 1))
        remaining = WEEKLY_TARGET - total
        if remaining <= 0:
            remaining_text = "Weekly goal reached"
        elif remaining < 60:
            remaining_text = "Less than 1m to go"
        else:
            remaining_text = f"{hours_minutes(((remaining + 59) // 60) * 60)} to go"
        self.remaining.set_label(remaining_text)
        days_left = summary.planned_days_left
        if remaining <= 0:
            self.pace.set_label("")
        elif days_left:
            daily_minutes = (remaining + days_left * 60 - 1) // (days_left * 60)
            days_label = "day" if days_left == 1 else "days"
            self.pace.set_label(f"{hours_minutes(daily_minutes * 60)}/day · {days_left} {days_label}")
        else:
            self.pace.set_label("No planned days left")
        for index, check in enumerate(self.plan_days):
            day = summary.monday + timedelta(days=index)
            check.set_label(f"{date_label(day)} (today)" if day == summary.today else date_label(day))
            check.set_sensitive(day >= summary.today)
            check.set_active(bool(summary.plan & (1 << index)))

        scale = max(WEEKLY_TARGET // 5, *summary.daily_seconds)
        for index, ((cell, fill, value), seconds) in enumerate(zip(self.days, summary.daily_seconds)):
            fill.set_visible(seconds > 0)
            fill.set_size_request(-1, max(3, round(38 * seconds / scale)))
            if index == summary.today.weekday():
                cell.add_css_class("current")
            else:
                cell.remove_css_class("current")
            hours, minutes = divmod(seconds // 60, 60)
            value.set_label(f"{hours}:{minutes:02}" if seconds else "–")
            cell.set_tooltip_text(f"{date_label(summary.monday + timedelta(days=index))} · {hours_minutes(seconds)}")


class CompactTimer(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="WorkTracker Timer", resizable=False)
        if Gtk4LayerShell.is_supported():
            Gtk4LayerShell.init_for_window(self)
            Gtk4LayerShell.set_namespace(self, "worktracker")
            Gtk4LayerShell.set_layer(self, Gtk4LayerShell.Layer.OVERLAY)
            Gtk4LayerShell.set_anchor(self, Gtk4LayerShell.Edge.TOP, True)
            Gtk4LayerShell.set_anchor(self, Gtk4LayerShell.Edge.RIGHT, True)
            Gtk4LayerShell.set_margin(self, Gtk4LayerShell.Edge.TOP, 48)
            Gtk4LayerShell.set_margin(self, Gtk4LayerShell.Edge.RIGHT, 18)
            Gtk4LayerShell.set_exclusive_zone(self, -1)
            Gtk4LayerShell.set_keyboard_mode(self, Gtk4LayerShell.KeyboardMode.NONE)
            self.set_decorated(False)
            self.add_css_class("overlay-window")
        self.connect("close-request", app.close_compact)

        content = styled(row(10), "compact")
        readout = column(3)
        readout.set_hexpand(True)
        self.status = styled(row(6), "status")
        self.status.append(styled(Gtk.Box(valign=Gtk.Align.CENTER), "status-dot"))
        self.status.append(label("Today"))
        readout.append(self.status)
        self.timer = label("", "compact-value")
        readout.append(self.timer)
        content.append(readout)
        self.toggle = icon_button(PLAY, "Start", "compact-action")
        self.toggle.connect("clicked", app.toggle)
        content.append(self.toggle)
        self.review_idle = icon_button("dialog-question-symbolic", "Review idle time", "idle-review")
        self.review_idle.set_visible(False)
        self.review_idle.connect("clicked", app.review_idle)
        content.append(self.review_idle)
        expand = icon_button("view-fullscreen-symbolic", "Open dashboard")
        expand.connect("clicked", lambda _button: self.close())
        content.append(expand)
        self.set_child(content)
        self.set_default_size(272, -1)

    def update(self, summary):
        self.timer.set_label(clock_time(summary.today_seconds))
        if summary.running:
            self.status.add_css_class("running")
        else:
            self.status.remove_css_class("running")
        action = "Pause" if summary.running else "Start"
        self.toggle.set_icon_name(PAUSE if summary.running else PLAY)
        self.toggle.set_tooltip_text(action)
        self.toggle.update_property([Gtk.AccessibleProperty.LABEL], [action])


class WorkTracker(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID)
        self.dashboard = None
        self.compact = None
        self.tracker = None
        self.history = None
        self.summary = None
        self.tick = None
        self.shortcut = None
        self.idle_monitor = None
        self.idle_candidate = None
        self.pending_idle = None
        self.idle_dialog_open = False

    def do_startup(self):
        Gtk.Application.do_startup(self)
        actions = {
            "toggle-timer": self.toggle,
            "show-compact": self.open_compact,
            "review-idle": self.review_idle,
            "keep-idle": lambda *_args: self.resolve_idle(False),
            "skip-idle": lambda *_args: self.resolve_idle(True),
        }
        for name, callback in actions.items():
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", callback)
            self.add_action(action)
        self.set_accels_for_action("app.toggle-timer", ["<Control><Shift>t"])

    def do_activate(self):
        if self.compact is not None:
            self.compact.close()
            return
        if self.dashboard is None:
            Gtk.Window.set_default_icon_name(APP_ID)
            provider = Gtk.CssProvider()
            provider.load_from_path(str(ASSETS / "style.css"))
            Gtk.StyleContext.add_provider_for_display(
                Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
            )
            self.dashboard = Dashboard(self)
            try:
                self.tracker = Tracker()
                self.refresh()
            except (OSError, sqlite3.Error) as error:
                self.dashboard.present()
                self.dashboard.toggle.set_sensitive(False)
                self.show_error("Could not open your tracked time", error)
                return
            self.tick = GLib.timeout_add(1000, self.on_tick)
            self.set_shortcut_hint(LOCAL_SHORTCUT)
            self.shortcut = DesktopShortcut(APP_ID, self.set_shortcut_hint)
            program = PROJECT / "build" / "idle-monitor"
            if program.is_file():
                try:
                    self.idle_monitor = IdleMonitor(program, self.idle_event)
                except GLib.Error:
                    pass
        self.dashboard.present()

    def do_shutdown(self):
        if self.pending_idle is not None:
            self.withdraw_notification(IDLE_NOTICE)
        if self.idle_monitor is not None:
            self.idle_monitor.close()
        if self.shortcut is not None:
            self.shortcut.close()
        if self.tick is not None:
            GLib.source_remove(self.tick)
        if self.tracker is not None:
            self.tracker.close()
        Gtk.Application.do_shutdown(self)

    def on_tick(self):
        self.refresh()
        return GLib.SOURCE_CONTINUE

    def refresh(self, *, reload_history=False):
        summary = self.tracker.summary()
        running_changed = self.summary is not None and summary.running != self.summary.running
        if summary != self.summary:
            self.summary = summary
            view = self.compact or self.dashboard
            view.update(summary)
        if self.history is not None and (running_changed or reload_history):
            self.history.reload()

    def toggle(self, *_args):
        if self.tracker is None:
            return
        try:
            self.tracker.toggle()
            self.refresh_sessions()
        except sqlite3.Error as error:
            self.show_error("Could not save your tracked time", error)

    def set_shortcut_hint(self, shortcut):
        self.dashboard.toggle.set_tooltip_text(f"Start or pause · {shortcut}")
        self.dashboard.shortcut_hint.set_label(shortcut)

    def set_plan_day(self, button, index):
        if self.summary is None or button.get_active() == bool(self.summary.plan & (1 << index)):
            return
        try:
            self.tracker.set_planned_day(self.summary.monday, index, button.get_active())
            self.refresh()
        except sqlite3.Error as error:
            button.set_active(bool(self.summary.plan & (1 << index)))
            self.show_error("Could not save your work plan", error)

    def open_history(self, _button):
        if self.summary is None:
            return
        if self.history is None:
            self.history = SessionHistory(self)
            self.history.connect("close-request", self.close_history)
        self.history.present()

    def close_history(self, _window):
        self.history = None
        return False

    def refresh_sessions(self):
        self.refresh(reload_history=True)

    def idle_event(self, event):
        if event == "idle":
            session = self.tracker.active_session()
            if session is not None:
                self.idle_candidate = (session, max(session.started_at, int(time()) - IDLE_SECONDS))
        elif event == "resume":
            candidate, self.idle_candidate = self.idle_candidate, None
            if candidate is None or self.pending_idle is not None:
                return
            session, idle_at = candidate
            if session != self.tracker.active_session():
                return
            resumed_at = int(time())
            if resumed_at <= idle_at:
                return
            self.pending_idle = (session, idle_at, resumed_at)
            self.update_idle_button()
            notice = Gio.Notification.new("Count the idle time?")
            notice.set_body(self.idle_description())
            notice.set_default_action("app.review-idle")
            notice.add_button("Keep time", "app.keep-idle")
            notice.add_button("Skip idle time", "app.skip-idle")
            self.send_notification(IDLE_NOTICE, notice)

    def update_idle_button(self):
        self.dashboard.review_idle.set_visible(self.pending_idle is not None)
        self.dashboard.shortcut_hint.set_visible(self.pending_idle is None)
        if self.compact is not None:
            self.compact.review_idle.set_visible(self.pending_idle is not None)

    def idle_description(self):
        _, start, end = self.pending_idle
        duration = hours_minutes(end - start)
        return f"No input for {duration} while tracking. Should this time count?"

    def review_idle(self, *_args):
        if self.pending_idle is None or self.idle_dialog_open:
            return
        self.activate()
        self.idle_dialog_open = True
        alert = Gtk.AlertDialog(message="Count the idle time?", detail=self.idle_description())
        alert.set_buttons(["Keep time", "Skip idle time"])
        alert.set_default_button(0)
        alert.choose(self.history or self.dashboard, None, self.on_idle_choice)

    def on_idle_choice(self, alert, result):
        self.idle_dialog_open = False
        try:
            choice = alert.choose_finish(result)
        except GLib.Error:
            return
        self.resolve_idle(choice == 1)

    def resolve_idle(self, skip):
        if self.pending_idle is None:
            return
        if skip:
            try:
                self.tracker.skip_idle(*self.pending_idle)
                self.refresh_sessions()
            except sqlite3.Error as error:
                self.show_error("Could not adjust your tracked time", error)
                return
            except ValueError as error:
                self.show_error("Could not adjust your tracked time", error)
        self.pending_idle = None
        self.update_idle_button()
        self.withdraw_notification(IDLE_NOTICE)

    def open_compact(self, *_args):
        if self.summary is None or self.compact is not None:
            return
        self.compact = CompactTimer(self)
        self.compact.update(self.summary)
        self.update_idle_button()
        self.compact.present()
        self.dashboard.set_visible(False)

    def close_compact(self, _window):
        self.compact = None
        self.dashboard.update(self.summary)
        self.dashboard.present()
        return False

    def show_error(self, message, error):
        alert = Gtk.AlertDialog(message=message, detail=str(error))
        alert.show(self.history or self.compact or self.dashboard)


if __name__ == "__main__":
    sys.exit(WorkTracker().run(sys.argv))
