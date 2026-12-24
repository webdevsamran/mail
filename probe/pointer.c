/*
 * A virtual mouse and a virtual touchpad on /dev/uinput, so what they do goes
 * through the kernel and Android's own input code, as with real ones.
 *
 * Usage: pointer, as root. Prints "ready", then reads one command per line and
 * prints "done N COMMAND" after each. The devices go when its input ends.
 *
 *   rel DX DY        moves the mouse in slow steps
 *   down BUTTON      presses left, right or middle
 *   up BUTTON
 *   click BUTTON N   clicks N times, 100 ms apart
 *   wheel N          turns the wheel N notches
 *   padclick N       clicks the touchpad's button N times, a finger on it
 *   padhold DX       holds that button and moves the finger
 *   padrelease
 *   padtap           taps the touchpad without its button
 *   padscroll DY     moves two fingers
 */
#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
#include <linux/uinput.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <time.h>
#include <unistd.h>

#define PAD_WIDTH 1200
#define PAD_HEIGHT 700

static int mouse, pad, tracking;

static void die(const char *what) {
    perror(what);
    exit(1);
}

static void rest(long ms) {
    struct timespec t = {ms / 1000, (ms % 1000) * 1000000L};
    nanosleep(&t, NULL);
}

static void emit(int fd, int type, int code, int value) {
    struct input_event e;
    memset(&e, 0, sizeof e);
    e.type = type;
    e.code = code;
    e.value = value;
    if (write(fd, &e, sizeof e) != sizeof e) die("write");
}

static void report(int fd) { emit(fd, EV_SYN, SYN_REPORT, 0); }

static void axis(struct uinput_abs_setup *a, int code, int max, int resolution) {
    memset(a, 0, sizeof *a);
    a->code = code;
    a->absinfo.maximum = max;
    a->absinfo.resolution = resolution;
}

/* Kernels before 4.5 lack UI_DEV_SETUP and take the older struct. */
static void create(int fd, const char *name, int product, struct uinput_abs_setup *axes, int n) {
    struct uinput_setup s;
    memset(&s, 0, sizeof s);
    s.id.bustype = BUS_USB;
    s.id.vendor = 0x1d50;
    s.id.product = product;
    s.id.version = 1;
    strncpy(s.name, name, sizeof s.name - 1);
    if (ioctl(fd, UI_DEV_SETUP, &s) == 0) {
        for (int i = 0; i < n; i++)
            if (ioctl(fd, UI_ABS_SETUP, &axes[i]) < 0) die("UI_ABS_SETUP");
    } else {
        struct uinput_user_dev d;
        memset(&d, 0, sizeof d);
        d.id = s.id;
        strncpy(d.name, name, sizeof d.name - 1);
        for (int i = 0; i < n; i++) d.absmax[axes[i].code] = axes[i].absinfo.maximum;
        if (write(fd, &d, sizeof d) != sizeof d) die("uinput_user_dev");
        printf("older uinput for %s\n", name);
    }
    if (ioctl(fd, UI_DEV_CREATE) < 0) die("UI_DEV_CREATE");
}

static int open_uinput(void) {
    int fd = open("/dev/uinput", O_WRONLY | O_NONBLOCK);
    if (fd < 0) die("/dev/uinput");
    return fd;
}

static void set(int fd, unsigned long request, int value) {
    if (ioctl(fd, request, value) < 0) die("ioctl");
}

static void create_mouse(void) {
    mouse = open_uinput();
    set(mouse, UI_SET_EVBIT, EV_KEY);
    set(mouse, UI_SET_EVBIT, EV_REL);
    set(mouse, UI_SET_KEYBIT, BTN_LEFT);
    set(mouse, UI_SET_KEYBIT, BTN_RIGHT);
    set(mouse, UI_SET_KEYBIT, BTN_MIDDLE);
    set(mouse, UI_SET_RELBIT, REL_X);
    set(mouse, UI_SET_RELBIT, REL_Y);
    set(mouse, UI_SET_RELBIT, REL_WHEEL);
    create(mouse, "Probe mouse", 1, NULL, 0);
}

static void create_pad(void) {
    struct uinput_abs_setup axes[7];
    static const int keys[] = {BTN_LEFT, BTN_TOUCH, BTN_TOOL_FINGER, BTN_TOOL_DOUBLETAP};
    static const int codes[] = {ABS_X, ABS_Y, ABS_MT_SLOT, ABS_MT_TRACKING_ID, ABS_MT_POSITION_X,
                                ABS_MT_POSITION_Y, ABS_MT_PRESSURE};
    pad = open_uinput();
    set(pad, UI_SET_EVBIT, EV_KEY);
    set(pad, UI_SET_EVBIT, EV_ABS);
    set(pad, UI_SET_PROPBIT, INPUT_PROP_POINTER);
    set(pad, UI_SET_PROPBIT, INPUT_PROP_BUTTONPAD);
    for (unsigned i = 0; i < sizeof keys / sizeof *keys; i++) set(pad, UI_SET_KEYBIT, keys[i]);
    for (unsigned i = 0; i < sizeof codes / sizeof *codes; i++) set(pad, UI_SET_ABSBIT, codes[i]);
    axis(&axes[0], ABS_X, PAD_WIDTH, 10);
    axis(&axes[1], ABS_Y, PAD_HEIGHT, 10);
    axis(&axes[2], ABS_MT_SLOT, 4, 0);
    axis(&axes[3], ABS_MT_TRACKING_ID, 65535, 0);
    axis(&axes[4], ABS_MT_POSITION_X, PAD_WIDTH, 10);
    axis(&axes[5], ABS_MT_POSITION_Y, PAD_HEIGHT, 10);
    axis(&axes[6], ABS_MT_PRESSURE, 255, 0);
    create(pad, "Probe touchpad", 2, axes, 7);
}

static int button(const char *name) {
    if (!strcmp(name, "right")) return BTN_RIGHT;
    if (!strcmp(name, "middle")) return BTN_MIDDLE;
    return BTN_LEFT;
}

static void key(int fd, int code, int value) {
    emit(fd, EV_KEY, code, value);
    report(fd);
}

/* Slow enough for the pointer to move one pixel per count. */
static void move(int dx, int dy) {
    while (dx || dy) {
        int x = dx > 3 ? 3 : dx < -3 ? -3 : dx;
        int y = dy > 3 ? 3 : dy < -3 ? -3 : dy;
        if (x) emit(mouse, EV_REL, REL_X, x);
        if (y) emit(mouse, EV_REL, REL_Y, y);
        report(mouse);
        dx -= x;
        dy -= y;
        rest(10);
    }
}

static void place(int slot, int x, int y) {
    emit(pad, EV_ABS, ABS_MT_SLOT, slot);
    emit(pad, EV_ABS, ABS_MT_POSITION_X, x);
    emit(pad, EV_ABS, ABS_MT_POSITION_Y, y);
    if (slot == 0) {
        emit(pad, EV_ABS, ABS_X, x);
        emit(pad, EV_ABS, ABS_Y, y);
    }
}

static void land(int slot, int x, int y) {
    emit(pad, EV_ABS, ABS_MT_SLOT, slot);
    emit(pad, EV_ABS, ABS_MT_TRACKING_ID, tracking++);
    emit(pad, EV_ABS, ABS_MT_PRESSURE, 60);
    place(slot, x, y);
}

static void lift(int slot) {
    emit(pad, EV_ABS, ABS_MT_SLOT, slot);
    emit(pad, EV_ABS, ABS_MT_TRACKING_ID, -1);
}

static void fingers(int count) {
    emit(pad, EV_KEY, BTN_TOUCH, count > 0);
    emit(pad, EV_KEY, BTN_TOOL_FINGER, count == 1);
    emit(pad, EV_KEY, BTN_TOOL_DOUBLETAP, count == 2);
    report(pad);
}

static void run(const char *line) {
    char name[32] = "", word[32] = "";
    int a = 0, b = 0;
    if (sscanf(line, "%31s", name) != 1) return;
    if (!strcmp(name, "rel") && sscanf(line, "%*s %d %d", &a, &b) == 2) {
        move(a, b);
    } else if (!strcmp(name, "down") && sscanf(line, "%*s %31s", word) == 1) {
        key(mouse, button(word), 1);
    } else if (!strcmp(name, "up") && sscanf(line, "%*s %31s", word) == 1) {
        key(mouse, button(word), 0);
    } else if (!strcmp(name, "click") && sscanf(line, "%*s %31s %d", word, &a) == 2) {
        while (a-- > 0) {
            key(mouse, button(word), 1);
            rest(60);
            key(mouse, button(word), 0);
            rest(100);
        }
    } else if (!strcmp(name, "wheel") && sscanf(line, "%*s %d", &a) == 1) {
        for (; a; a += a > 0 ? -1 : 1) {
            emit(mouse, EV_REL, REL_WHEEL, a > 0 ? 1 : -1);
            report(mouse);
            rest(60);
        }
    } else if (!strcmp(name, "padclick") && sscanf(line, "%*s %d", &a) == 1) {
        land(0, PAD_WIDTH / 2, PAD_HEIGHT / 2);
        fingers(1);
        rest(300);
        while (a-- > 0) {
            key(pad, BTN_LEFT, 1);
            rest(80);
            key(pad, BTN_LEFT, 0);
            rest(100);
        }
        rest(200);
        lift(0);
        fingers(0);
    } else if (!strcmp(name, "padhold") && sscanf(line, "%*s %d", &a) == 1) {
        int x = PAD_WIDTH / 2 - a / 2, end = x + a, step = a < 0 ? -3 : 3;
        land(0, x, PAD_HEIGHT / 2);
        fingers(1);
        rest(300);
        key(pad, BTN_LEFT, 1);
        rest(200);
        for (; step > 0 ? x < end : x > end; x += step) {
            place(0, x, PAD_HEIGHT / 2);
            report(pad);
            rest(10);
        }
    } else if (!strcmp(name, "padrelease")) {
        key(pad, BTN_LEFT, 0);
        rest(200);
        lift(0);
        fingers(0);
    } else if (!strcmp(name, "padtap")) {
        land(0, PAD_WIDTH / 2, PAD_HEIGHT / 2);
        fingers(1);
        rest(60);
        lift(0);
        fingers(0);
    } else if (!strcmp(name, "padscroll") && sscanf(line, "%*s %d", &a) == 1) {
        int y = PAD_HEIGHT / 2 - a / 2, end = y + a, step = a < 0 ? -4 : 4;
        land(0, PAD_WIDTH / 2 - 100, y);
        land(1, PAD_WIDTH / 2 + 100, y);
        fingers(2);
        rest(60);
        for (; step > 0 ? y < end : y > end; y += step) {
            place(0, PAD_WIDTH / 2 - 100, y);
            place(1, PAD_WIDTH / 2 + 100, y);
            report(pad);
            rest(10);
        }
        rest(200);
        lift(0);
        lift(1);
        fingers(0);
    } else {
        printf("unknown: %s", line);
    }
}

int main(void) {
    char line[128];
    int n = 0;
    setvbuf(stdout, NULL, _IOLBF, 0);
    create_mouse();
    create_pad();
    /* Android takes a moment to open new devices. */
    rest(1500);
    printf("ready\n");
    while (fgets(line, sizeof line, stdin)) {
        run(line);
        printf("done %d %s", ++n, line);
    }
    ioctl(mouse, UI_DEV_DESTROY);
    ioctl(pad, UI_DEV_DESTROY);
    return 0;
}
