package com.wandor.app.plugins;

import android.app.Activity;

import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

/**
 * Screen-pinning for locked tests (Tier 1: Activity.startLockTask()).
 *
 * Works with no device setup. A student can still force-exit with the Back+Overview
 * long-press; MainActivity forwards onUserLeaveHint() here and we emit it to JS as a
 * "leaveAttempt" event, which TakeTest turns into a flag on the attempt. So this
 * FLAGS cheating attempts, it does not physically prevent them (Tier 2, device-owner/MDM,
 * would). Same behaviour as the original Kotlin version, ported to Java because the
 * generated Capacitor project is Java-only (no Kotlin Gradle plugin to configure).
 */
@CapacitorPlugin(name = "LockTask")
public class LockTaskPlugin extends Plugin {

    private volatile boolean locked = false;

    @PluginMethod
    public void startLock(final PluginCall call) {
        final Activity activity = getActivity();
        if (activity == null) {
            call.reject("No activity");
            return;
        }
        // Lock Task APIs must run on the UI thread; plugin methods do not.
        activity.runOnUiThread(() -> {
            try {
                activity.startLockTask();
                locked = true;
                JSObject result = new JSObject();
                result.put("started", true);
                call.resolve(result);
            } catch (Exception e) {
                call.reject("Could not start lock: " + e.getMessage());
            }
        });
    }

    @PluginMethod
    public void stopLock(final PluginCall call) {
        final Activity activity = getActivity();
        if (activity == null) {
            call.reject("No activity");
            return;
        }
        activity.runOnUiThread(() -> {
            try {
                activity.stopLockTask();
            } catch (Exception ignored) {
                // Not pinned (already unpinned by the student): nothing to stop.
            }
            locked = false;
            JSObject result = new JSObject();
            result.put("stopped", true);
            call.resolve(result);
        });
    }

    /** Called by MainActivity.onUserLeaveHint(). Only reports while a test lock is active. */
    public void notifyLeaveAttempt(String eventType) {
        if (!locked) return;
        JSObject data = new JSObject();
        data.put("eventType", eventType);
        notifyListeners("leaveAttempt", data);
    }
}
