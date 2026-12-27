<img src="assets/icon.svg" width="56" height="56" alt="">

# WorkTracker

A small Linux desktop timer for a flexible 40-hour workweek. Track time as you
work, see how much you’ve done today, and plan the rest of the week around the
days you expect to work.

<img src="assets/dashboard.png" width="420" alt="WorkTracker dashboard with today's timer, 27 of 40 weekly hours logged, and 6 hours 30 minutes per day planned for two more days">

## Get started

WorkTracker uses Python 3.10 or later, PyGObject, GTK 4.12 or later, and
gtk4-layer-shell. On Arch Linux:

```sh
sudo pacman -S python python-gobject gtk4 gtk4-layer-shell
git clone https://github.com/Rsendes/worktracker.git
cd worktracker
./worktracker
```

For idle-time prompts on Wayland, install the optional build dependencies.
The launcher builds the idle monitor when these are available.

```sh
sudo pacman -S gcc make pkgconf wayland wayland-protocols
```

### Add it to your app menu

Save the following as `~/.local/share/applications/io.github.Rsendes.WorkTracker.desktop`
(under `$XDG_DATA_HOME/applications` if you use a custom data directory).
Replace both paths with the absolute path to your checkout.

```ini
[Desktop Entry]
Type=Application
Name=WorkTracker
Comment=Track your work time and 40-hour week
Exec="/absolute/path/to/worktracker/worktracker"
Icon=/absolute/path/to/worktracker/assets/icon.svg
Terminal=false
Categories=Utility;
```

## Track and plan your week

- **Start / Pause** records work in sessions. The dashboard counts from Monday
  through Sunday, and splits sessions that cross midnight between local days.
- **Sessions** lets you review previous weeks, correct a start or end time, or
  add a missed session.
- **Plan days** divides the hours you still need by your selected workdays.
  Monday through Friday are selected by default, and you can include weekends.
- **Open floating timer** in the title bar puts today’s timer and a pause
  button in a small window. It stays above your other windows on Hyprland and
  other Wayland compositors with layer-shell support.
- **Super+Alt+T** starts or pauses tracking from any window on current
  Hyprland versions while WorkTracker is open and the key is available.
  **Ctrl+Shift+T** works when the dashboard has focus.
- **Review idle time** appears after you return from 15 minutes without input
  while the app is open and tracking. Choose **Keep time** or **Skip idle time**.
  Skipping preserves the work tracked before and after the idle period.

## Waybar

Add `"custom/worktracker"` after the existing entries in `modules-left` in
your Waybar configuration. Add the module definition below alongside your other
modules, and replace the paths with your checkout location.

```jsonc
"custom/worktracker": {
    "exec": "python3 \"/absolute/path/to/worktracker/waybar.py\"",
    "return-type": "json",
    "restart-interval": 2,
    "exec-on-event": false,
    "on-click": "gtk-launch io.github.Rsendes.WorkTracker",
    "on-click-right": "python3 \"/absolute/path/to/worktracker/waybar.py\" --toggle"
}
```

The bar shows today’s tracked time. Hover for the weekly total, right-click to
start or pause even with WorkTracker closed, and left-click to open the
dashboard using the desktop launcher above.

For an amber timer while tracking, add this to your Waybar stylesheet:

```css
#custom-worktracker.tracking {
    color: #f9bd77;
}
```

## Local data

WorkTracker saves sessions and weekly plans in
`~/.local/share/worktracker/sessions.sqlite3`, or in
`$XDG_DATA_HOME/worktracker/sessions.sqlite3` if set.
Closing the app during a session keeps the timer running until you pause it.
