WAYLAND_PROTOCOLS := $(shell pkg-config --variable=pkgdatadir wayland-protocols)
IDLE_PROTOCOL := $(WAYLAND_PROTOCOLS)/staging/ext-idle-notify/ext-idle-notify-v1.xml

build/idle-monitor: idle-monitor.c $(IDLE_PROTOCOL) Makefile
	mkdir -p build
	wayland-scanner client-header "$(IDLE_PROTOCOL)" build/idle-notify.h
	wayland-scanner private-code "$(IDLE_PROTOCOL)" build/idle-notify.c
	$(CC) $(CPPFLAGS) $(CFLAGS) -Ibuild -o $@ idle-monitor.c build/idle-notify.c $(LDFLAGS) $$(pkg-config --cflags --libs wayland-client)
