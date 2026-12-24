import android.os.SystemClock;
import android.view.InputDevice;
import android.view.InputEvent;
import android.view.KeyEvent;
import android.view.MotionEvent;
import java.lang.reflect.Method;

/**
 * Injects pointer events at exact places, in the order each kind of device
 * sends them, and key chords. Runs with app_process as shell or root, like
 * scrcpy's server.
 *
 * Usage: app_process / Pointer KIND ACTION ...
 *   KIND    mouse    DOWN with the button, BUTTON_PRESS, BUTTON_RELEASE, UP
 *           oldpad   a touchpad's click before Android 14: no button events
 *           oldauto  the autoclick before Android 10: no button events, and
 *                    the button is still in the state of UP
 *           finger   a touch
 *   ACTION  tap X Y N           N taps or clicks, 100 ms apart
 *           right X Y           a click of the right button (mouse)
 *           long X Y MS         a press that stays put
 *           drag X0 Y0 X1 Y1 MS a drag that rests for MS before it lifts
 *           cancel X0 Y0 X1 Y1  a drag that the system takes away
 * Usage: app_process / Pointer keys CODE CODE...
 */
public final class Pointer {
    private static Object manager;
    private static Method inject;
    private static Method setActionButton;
    private static String kind;
    private static long downTime;

    private static void send(int action, int buttons, int actionButton, float x, float y)
            throws Exception {
        boolean finger = kind.equals("finger");
        MotionEvent.PointerProperties[] properties = {new MotionEvent.PointerProperties()};
        properties[0].id = 0;
        properties[0].toolType = finger || kind.equals("oldpad")
                ? MotionEvent.TOOL_TYPE_FINGER : MotionEvent.TOOL_TYPE_MOUSE;
        MotionEvent.PointerCoords[] coords = {new MotionEvent.PointerCoords()};
        coords[0].x = x;
        coords[0].y = y;
        coords[0].pressure = finger || buttons != 0 ? 1f : 0f;
        coords[0].size = 1f;
        MotionEvent event = MotionEvent.obtain(downTime, SystemClock.uptimeMillis(), action, 1,
                properties, coords, 0, buttons, 1f, 1f, 0, 0,
                finger ? InputDevice.SOURCE_TOUCHSCREEN : InputDevice.SOURCE_MOUSE, 0);
        if (actionButton != 0) {
            setActionButton.invoke(event, actionButton);
        }
        boolean injected = (Boolean) inject.invoke(manager, event, 0);
        System.out.println(MotionEvent.actionToString(action) + " " + x + " " + y
                + " buttons " + buttons + (injected ? "" : " REFUSED"));
        System.out.flush();
        event.recycle();
    }

    private static void hover(float x, float y) throws Exception {
        if (!kind.equals("finger")) {
            send(MotionEvent.ACTION_HOVER_MOVE, 0, 0, x, y);
        }
    }

    private static int state(int button) {
        return kind.equals("finger") ? 0 : button;
    }

    private static void press(int button, float x, float y) throws Exception {
        downTime = SystemClock.uptimeMillis();
        send(MotionEvent.ACTION_DOWN, state(button), 0, x, y);
        if (kind.equals("mouse")) {
            send(MotionEvent.ACTION_BUTTON_PRESS, button, button, x, y);
        }
    }

    private static void release(int button, float x, float y) throws Exception {
        if (kind.equals("mouse")) {
            send(MotionEvent.ACTION_BUTTON_RELEASE, 0, button, x, y);
        }
        send(MotionEvent.ACTION_UP, kind.equals("oldauto") ? button : 0, 0, x, y);
        hover(x, y);
    }

    private static void slide(float x0, float y0, float x1, float y1) throws Exception {
        for (int i = 1; i <= 10; i++) {
            send(MotionEvent.ACTION_MOVE, state(MotionEvent.BUTTON_PRIMARY), 0,
                    x0 + (x1 - x0) * i / 10, y0 + (y1 - y0) * i / 10);
            Thread.sleep(60);
        }
    }

    private static void key(int action, int code, int meta) throws Exception {
        long now = SystemClock.uptimeMillis();
        KeyEvent event = new KeyEvent(now, now, action, code, 0, meta, -1, 0, 0,
                InputDevice.SOURCE_KEYBOARD);
        inject.invoke(manager, event, 0);
    }

    public static void main(String[] args) throws Exception {
        Class<?> global;
        try {
            global = Class.forName("android.hardware.input.InputManagerGlobal");
        } catch (ClassNotFoundException e) {
            global = Class.forName("android.hardware.input.InputManager");
        }
        manager = global.getMethod("getInstance").invoke(null);
        inject = global.getMethod("injectInputEvent", InputEvent.class, int.class);
        setActionButton = MotionEvent.class.getMethod("setActionButton", int.class);

        kind = args[0];
        if (kind.equals("keys")) {
            int meta = 0;
            for (int i = 1; i < args.length; i++) {
                int code = Integer.parseInt(args[i]);
                meta |= code == KeyEvent.KEYCODE_CTRL_LEFT
                        ? KeyEvent.META_CTRL_ON | KeyEvent.META_CTRL_LEFT_ON : 0;
                key(KeyEvent.ACTION_DOWN, code, meta);
            }
            for (int i = args.length - 1; i > 0; i--) {
                key(KeyEvent.ACTION_UP, Integer.parseInt(args[i]), meta);
            }
            Thread.sleep(200);
            return;
        }
        float[] at = new float[args.length - 2];
        for (int i = 0; i < at.length; i++) {
            at[i] = Float.parseFloat(args[i + 2]);
        }
        int left = MotionEvent.BUTTON_PRIMARY;
        hover(at[0], at[1]);
        Thread.sleep(200);
        switch (args[1]) {
            case "tap":
                for (int i = 0; i < (int) at[2]; i++) {
                    press(left, at[0], at[1]);
                    Thread.sleep(60);
                    release(left, at[0], at[1]);
                    Thread.sleep(100);
                }
                break;
            case "right":
                press(MotionEvent.BUTTON_SECONDARY, at[0], at[1]);
                Thread.sleep(60);
                release(MotionEvent.BUTTON_SECONDARY, at[0], at[1]);
                break;
            case "long":
                press(left, at[0], at[1]);
                Thread.sleep((long) at[2]);
                release(left, at[0], at[1]);
                break;
            case "drag":
                press(left, at[0], at[1]);
                Thread.sleep(150);
                slide(at[0], at[1], at[2], at[3]);
                System.out.println("held");
                System.out.flush();
                Thread.sleep((long) at[4]);
                release(left, at[2], at[3]);
                break;
            case "cancel":
                press(left, at[0], at[1]);
                Thread.sleep(150);
                slide(at[0], at[1], at[2], at[3]);
                send(MotionEvent.ACTION_CANCEL, 0, 0, at[2], at[3]);
                break;
            default:
                throw new IllegalArgumentException(args[1]);
        }
        // The last event is on its way when the process ends.
        Thread.sleep(200);
    }
}
