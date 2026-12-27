#include <errno.h>
#include <poll.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <wayland-client.h>

#include "idle-notify.h"

struct globals {
    struct wl_seat *seat;
    struct ext_idle_notifier_v1 *notifier;
};

static void add_global(void *data, struct wl_registry *registry, uint32_t name,
                       const char *interface, uint32_t version)
{
    struct globals *globals = data;
    if (!globals->seat && strcmp(interface, "wl_seat") == 0) {
        globals->seat = wl_registry_bind(registry, name, &wl_seat_interface, 1);
    } else if (!globals->notifier && strcmp(interface, "ext_idle_notifier_v1") == 0) {
        globals->notifier = wl_registry_bind(registry, name, &ext_idle_notifier_v1_interface,
                                             version > 2 ? 2 : version);
    }
}

static void remove_global(void *data, struct wl_registry *registry, uint32_t name)
{
    (void)data;
    (void)registry;
    (void)name;
}

static void idled(void *data, struct ext_idle_notification_v1 *notification)
{
    (void)data;
    (void)notification;
    puts("idle");
}

static void resumed(void *data, struct ext_idle_notification_v1 *notification)
{
    (void)data;
    (void)notification;
    puts("resume");
}

static const struct wl_registry_listener registry_listener = { add_global, remove_global };
static const struct ext_idle_notification_v1_listener idle_listener = { idled, resumed };

int main(int argc, char **argv)
{
    char *end;
    if (argc != 2)
        return EXIT_FAILURE;
    errno = 0;
    unsigned long timeout = strtoul(argv[1], &end, 10);
    if (errno || *end || timeout == 0 || timeout > UINT32_MAX)
        return EXIT_FAILURE;

    struct wl_display *display = wl_display_connect(NULL);
    if (!display)
        return EXIT_FAILURE;

    struct globals globals = {0};
    struct wl_registry *registry = wl_display_get_registry(display);
    wl_registry_add_listener(registry, &registry_listener, &globals);
    if (wl_display_roundtrip(display) < 0 || !globals.seat || !globals.notifier) {
        wl_display_disconnect(display);
        return EXIT_FAILURE;
    }

    struct ext_idle_notification_v1 *notification;
    if (ext_idle_notifier_v1_get_version(globals.notifier) >= 2)
        notification = ext_idle_notifier_v1_get_input_idle_notification(globals.notifier, timeout, globals.seat);
    else
        notification = ext_idle_notifier_v1_get_idle_notification(globals.notifier, timeout, globals.seat);
    ext_idle_notification_v1_add_listener(notification, &idle_listener, NULL);
    setvbuf(stdout, NULL, _IOLBF, 0);
    puts("ready");
    wl_display_flush(display);

    struct pollfd watches[] = {
        { .fd = wl_display_get_fd(display), .events = POLLIN },
        { .fd = STDIN_FILENO },
    };
    /* The stdin pipe closes if WorkTracker exits unexpectedly. */
    while (poll(watches, 2, -1) > 0) {
        if (watches[1].revents || (watches[0].revents & (POLLERR | POLLHUP | POLLNVAL)))
            break;
        if (wl_display_dispatch(display) < 0)
            break;
    }
    wl_display_disconnect(display);
    return EXIT_SUCCESS;
}
