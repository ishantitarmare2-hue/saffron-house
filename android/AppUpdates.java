package com.saffronhouse.dining;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.pm.Signature;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.IOException;
import java.util.Arrays;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import org.json.JSONArray;
import org.json.JSONObject;

final class AppUpdates {
    static final int INSTALL_PERMISSION = 106;
    private static final long HOUR = 3600000L;
    private static final ExecutorService WORKER = Executors.newSingleThreadExecutor();
    private final Activity activity;
    private final SharedPreferences prefs;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final Runnable scheduled = () -> check(false);
    private final LinearLayout banner;
    private final TextView message;
    private final Button action, later;
    private boolean busy, active, waitingForPermission;
    private long lastCheck;
    private AndroidRelease ready;

    AppUpdates(Activity host, LinearLayout layout) {
        activity = host;
        prefs = host.getSharedPreferences("updates", 0);
        banner = new LinearLayout(host);
        banner.setVisibility(View.GONE);
        banner.setGravity(Gravity.CENTER_VERTICAL);
        banner.setBackgroundColor(Color.rgb(255, 233, 186));
        message = new TextView(host);
        message.setTextColor(Color.rgb(73, 35, 46));
        message.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        message.setPadding(dp(14), dp(8), dp(4), dp(8));
        banner.addView(message, new LinearLayout.LayoutParams(0, -2, 1));
        later = button();
        later.setText("Later");
        action = button();
        layout.addView(banner, new LinearLayout.LayoutParams(-1, -2));
    }

    private int dp(int n) { return Math.round(n * activity.getResources().getDisplayMetrics().density); }
    private Button button() {
        Button b = new Button(activity, null, android.R.attr.borderlessButtonStyle);
        b.setAllCaps(false);
        b.setTextColor(Color.rgb(73, 35, 46));
        b.setMinWidth(dp(56));
        b.setMinimumWidth(dp(56));
        b.setPadding(dp(10), 0, dp(10), 0);
        banner.addView(b);
        return b;
    }

    void resume() {
        active = true;
        check(false);
    }

    void pause() {
        active = false;
        handler.removeCallbacks(scheduled);
    }

    private void schedule() {
        handler.removeCallbacks(scheduled);
        if (active) handler.postDelayed(scheduled, Math.max(1000, lastCheck + HOUR - System.currentTimeMillis()));
    }

    private void toast(String text) { Toast.makeText(activity, text, Toast.LENGTH_LONG).show(); }
    private boolean closed() { return activity.isFinishing() || activity.isDestroyed(); }

    void check(boolean manual) {
        if (busy || waitingForPermission) {
            if (manual) toast("An update check or download is already in progress.");
            return;
        }
        long now = System.currentTimeMillis();
        if (!manual && lastCheck <= now && now - lastCheck < HOUR) {
            schedule();
            return;
        }
        lastCheck = now;
        busy = true;
        if (manual) toast("Checking GitHub for updates…");
        WORKER.execute(() -> {
            try {
                PackageInfo installed = activity.getPackageManager().getPackageInfo(activity.getPackageName(), 0);
                AndroidRelease next = latest(installed.versionCode);
                activity.runOnUiThread(() -> {
                    if (closed()) return;
                    busy = false;
                    schedule();
                    if (next == null) {
                        banner.setVisibility(View.GONE);
                        if (manual) toast("Saffron House " + installed.versionName + " is up to date.");
                    } else if (manual || prefs.getInt("dismissed", -1) != next.code
                            || prefs.getLong("until", 0) <= System.currentTimeMillis()) {
                        show(next, "Saffron House " + next.version + " available", "Update", () -> download(next));
                    }
                });
            } catch (Exception e) {
                activity.runOnUiThread(() -> {
                    if (closed()) return;
                    busy = false;
                    lastCheck -= 50 * 60000L;
                    schedule();
                    if (manual) toast("Could not check for updates. Try again later.");
                });
            }
        });
    }

    private AndroidRelease latest(int installed) throws Exception {
        ByteArrayOutputStream json = new ByteArrayOutputStream();
        AndroidRelease.fetch(AndroidRelease.LATEST, json, 1024 * 1024);
        JSONObject release = new JSONObject(json.toString("UTF-8"));
        String tag = release.getString("tag_name");
        if (release.getBoolean("draft") || release.getBoolean("prerelease")
                || AndroidRelease.versionCode(tag) <= installed) return null;
        JSONArray assets = release.getJSONArray("assets");
        String expected = "SaffronHouse-" + tag.substring(1) + ".apk";
        for (int i = 0; i < assets.length(); i++) {
            JSONObject asset = assets.getJSONObject(i);
            if (expected.equals(asset.getString("name")) && "uploaded".equals(asset.getString("state"))) {
                AndroidRelease next = new AndroidRelease(tag, asset.getString("digest"), asset.getLong("size"));
                if (next.url.equals(asset.getString("browser_download_url"))) return next;
            }
        }
        throw new IOException("No matching APK");
    }

    private void show(AndroidRelease release, String text, String label, Runnable tap) {
        message.setText(text);
        banner.setVisibility(View.VISIBLE);
        later.setVisibility(View.VISIBLE);
        later.setOnClickListener(v -> {
            prefs.edit().putInt("dismissed", release.code).putLong("until", System.currentTimeMillis() + 24 * HOUR).apply();
            banner.setVisibility(View.GONE);
        });
        action.setVisibility(View.VISIBLE);
        action.setText(label);
        action.setOnClickListener(v -> { if (!busy) tap.run(); });
    }

    private void download(AndroidRelease next) {
        busy = true;
        ready = null;
        later.setVisibility(View.GONE);
        action.setVisibility(View.GONE);
        message.setText("Downloading and verifying Saffron House " + next.version + "…");
        WORKER.execute(() -> {
            File temp = new File(activity.getCacheDir(), "pending-update.apk");
            try {
                next.download(temp);
                verifyPackage(temp, next);
                if (!temp.renameTo(UpdateProvider.apk(activity))) throw new IOException();
                activity.runOnUiThread(() -> {
                    if (closed()) return;
                    busy = false;
                    schedule();
                    ready = next;
                    show(next, "Version " + next.version + " verified", "Install", this::install);
                    if (active) install();
                });
            } catch (Exception e) {
                temp.delete();
                activity.runOnUiThread(() -> {
                    if (closed()) return;
                    busy = false;
                    schedule();
                    show(next, "Download or verification failed", "Retry", () -> download(next));
                });
            }
        });
    }

    private void verifyPackage(File file, AndroidRelease next) throws Exception {
        PackageManager pm = activity.getPackageManager();
        int flags = Build.VERSION.SDK_INT >= 28 ? PackageManager.GET_SIGNING_CERTIFICATES : PackageManager.GET_SIGNATURES;
        PackageInfo current = pm.getPackageInfo(activity.getPackageName(), flags);
        PackageInfo candidate = pm.getPackageArchiveInfo(file.getAbsolutePath(), flags);
        if (candidate == null || !current.packageName.equals(candidate.packageName)
                || candidate.versionCode != next.code || next.code <= current.versionCode
                || !next.version.equals(candidate.versionName)) throw new SecurityException();
        Signature[] original = signers(current);
        if (original == null || original.length != 1 || !Arrays.equals(original, signers(candidate)))
            throw new SecurityException("Signing certificate mismatch");
    }

    private static Signature[] signers(PackageInfo info) {
        return Build.VERSION.SDK_INT >= 28 ? info.signingInfo.getApkContentsSigners() : info.signatures;
    }

    private void install() {
        if (ready == null || !UpdateProvider.apk(activity).isFile()) {
            check(true);
            return;
        }
        if (Build.VERSION.SDK_INT >= 26 && !activity.getPackageManager().canRequestPackageInstalls()) {
            new AlertDialog.Builder(activity)
                .setTitle("Allow Saffron House updates")
                .setMessage("Android needs permission to install this verified update. Allow this source in Settings, then return to confirm installation.")
                .setNegativeButton("Cancel", null)
                .setPositiveButton("Settings", (dialog, which) -> {
                    try {
                        waitingForPermission = true;
                        activity.startActivityForResult(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                            Uri.parse("package:" + activity.getPackageName())), INSTALL_PERMISSION);
                    } catch (RuntimeException e) {
                        waitingForPermission = false;
                        toast("Unable to open installation settings on this device.");
                    }
                }).show();
            return;
        }
        try {
            activity.startActivity(new Intent(Intent.ACTION_VIEW)
                .setDataAndType(UpdateProvider.URI, UpdateProvider.MIME)
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION));
        } catch (RuntimeException e) {
            toast("Could not open the Android installer. Check your device settings.");
        }
    }

    void permissionResult() {
        if (!waitingForPermission) return;
        waitingForPermission = false;
        if (Build.VERSION.SDK_INT >= 26 && activity.getPackageManager().canRequestPackageInstalls()) install();
        else toast("Installation permission was not granted. Tap Install to try again.");
    }
}
