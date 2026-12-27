from datetime import timedelta

from gi.repository import Gtk


def styled(widget, *classes):
    for css_class in classes:
        widget.add_css_class(css_class)
    return widget


def row(spacing=0):
    return Gtk.Box(spacing=spacing, valign=Gtk.Align.CENTER)


def column(spacing=0):
    return Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing)


def label(text="", *classes):
    return styled(Gtk.Label(label=text, xalign=0), *classes)


def date_label(day):
    return f"{day:%a}, {day.day} {day:%b}"


def week_label(monday):
    sunday = monday + timedelta(days=6)
    if monday.month == sunday.month:
        return f"{monday.day}–{sunday.day} {sunday:%b}"
    return f"{monday.day} {monday:%b} – {sunday.day} {sunday:%b}"


def icon_button(icon, description, *classes):
    button = styled(Gtk.Button(icon_name=icon), "icon-button", *classes)
    button.set_tooltip_text(description)
    button.update_property([Gtk.AccessibleProperty.LABEL], [description])
    return button
