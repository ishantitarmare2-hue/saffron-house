package com.saffronhouse.dining;

import android.app.Activity;
import android.app.AlertDialog;
import android.graphics.Color;
import android.os.Bundle;
import android.print.PrintManager;
import android.text.InputType;
import android.view.View;
import android.webkit.CookieManager;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import java.net.URI;
import java.util.concurrent.Executor;
import java.util.concurrent.Executors;

public class DiningActivity extends Activity {
    // CookieManager owns the HttpOnly credential. Never copy it into preferences
    // or extend the server's deadline. Disk writes run off the UI thread.
    private static final Executor COOKIE_WRITES = Executors.newSingleThreadExecutor();

    private static void persistCookies() {
        CookieManager cookies = CookieManager.getInstance();
        COOKIE_WRITES.execute(cookies::flush);
    }

    private static final int PICK_DISH_PHOTO = 1313;
    private android.webkit.ValueCallback<android.net.Uri[]> pendingPhoto;
    private final StaffDownloads downloads = new StaffDownloads();
    private WebView browser;
    private String origin;
    private boolean showingError;
    private AppUpdates updates;
    private static final String RESTAURANT = "https://saffron-house-ishant.vercel.app";

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        origin = getPreferences(MODE_PRIVATE).getString("renderAddress", RESTAURANT);
        if ("https://saffron-house-2kro.onrender.com".equalsIgnoreCase(origin)) {
            origin = RESTAURANT;
            getPreferences(MODE_PRIVATE).edit().putString("renderAddress", origin).apply();
        }
        LinearLayout layout = new LinearLayout(this);
        layout.setOrientation(LinearLayout.VERTICAL);
        layout.setBackgroundColor(Color.rgb(73, 35, 46));
        layout.setOnApplyWindowInsetsListener((view, insets) -> {
            view.setPadding(insets.getSystemWindowInsetLeft(), insets.getSystemWindowInsetTop(),
                    insets.getSystemWindowInsetRight(), insets.getSystemWindowInsetBottom());
            return insets.consumeSystemWindowInsets();
        });
        LinearLayout bar = new LinearLayout(this);
        addAction(bar, "Home", v -> browser.loadUrl(origin + "/"));
        addAction(bar, "Reload", v -> browser.reload());
        addAction(bar, "Server", v -> editServer());
        layout.addView(bar);
        updates = new AppUpdates(this, layout);
        addAction(bar, "Updates", v -> updates.check(true));
        browser = new WebView(this);
        CookieManager.getInstance().setAcceptCookie(true);
        CookieManager.getInstance().setAcceptThirdPartyCookies(browser, false);
        layout.addView(browser, new LinearLayout.LayoutParams(-1, 0, 1));
        setContentView(layout);
        browser.getSettings().setJavaScriptEnabled(true);
        browser.getSettings().setDomStorageEnabled(true);
        browser.getSettings().setGeolocationEnabled(false);
        browser.getSettings().setAllowFileAccess(false);
        browser.getSettings().setAllowContentAccess(false);
        browser.setWebViewClient(new WebViewClient() {
            @Override public void onPageFinished(WebView view, String url) {
                if (StaffDownloads.allowed(origin, url) && url.equals(view.getUrl())) {
                    view.evaluateJavascript(StaffDownloads.SCRIPT, null);
                }
            }

            @Override public void onPageCommitVisible(WebView view, String url) {
                // Includes the dashboard after verification and login after sign-out.
                if (url != null && url.startsWith(origin + "/ops/")) persistCookies();
            }

            @Override public boolean shouldOverrideUrlLoading(WebView view, String url) {
                return !url.startsWith(origin + "/");
            }
            @Override public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame() && !showingError && !isFinishing()) {
                    showingError = true;
                    new AlertDialog.Builder(DiningActivity.this)
                        .setTitle("Cannot reach Saffron House")
                        .setMessage("Check your connection and the restaurant server address: " + origin)
                        .setPositiveButton("Retry", (dialog, id) -> view.loadUrl(request.getUrl().toString()))
                        .setNegativeButton("Change server", (dialog, id) -> editServer())
                        .setOnDismissListener(dialog -> showingError = false).show();
                }
            }
        });
        browser.setWebChromeClient(new android.webkit.WebChromeClient() {
            @Override public boolean onShowFileChooser(WebView view,
                    android.webkit.ValueCallback<android.net.Uri[]> callback, FileChooserParams params) {
                if (!(origin + "/ops/menu").equals(view.getUrl()) || !origin.startsWith("https://")
                        || pendingPhoto != null) return false;
                android.content.Intent pick = new android.content.Intent(android.content.Intent.ACTION_OPEN_DOCUMENT)
                        .addCategory(android.content.Intent.CATEGORY_OPENABLE).setType("image/*")
                        .putExtra(android.content.Intent.EXTRA_MIME_TYPES,
                                new String[]{"image/jpeg", "image/png", "image/webp"});
                pendingPhoto = callback;
                try {
                    startActivityForResult(pick, PICK_DISH_PHOTO);
                } catch (android.content.ActivityNotFoundException e) {
                    pendingPhoto = null;
                    callback.onReceiveValue(null);
                }
                return true;
            }

            @Override public boolean onJsPrompt(WebView view, String url, String message,
                    String value, android.webkit.JsPromptResult result) {
                if (message != null && message.startsWith("saffron-save:")) {
                    boolean saved = StaffDownloads.allowed(origin, url) && url.equals(view.getUrl())
                        && downloads.begin(DiningActivity.this, url, message.substring(13), value);
                    result.confirm(saved ? "ok" : "");
                    return true;
                }
                if (!url.startsWith(origin + "/ops/") || !"saffron-print".equals(message)) return false;
                result.confirm("");
                PrintManager printer = (PrintManager) getSystemService(PRINT_SERVICE);
                printer.print("Saffron House", view.createPrintDocumentAdapter("Saffron House"), null);
                return true;
            }
        });
        browser.getSettings().setUserAgentString(browser.getSettings().getUserAgentString() + " SaffronHouse/1");
        if (state == null || !origin.equals(state.getString("savedOrigin")) || browser.restoreState(state) == null) browser.loadUrl(origin + "/");
    }

    private void addAction(LinearLayout bar, String label, View.OnClickListener action) {
        Button button = new Button(this, null, android.R.attr.borderlessButtonStyle);
        button.setText(label);
        button.setAllCaps(false);
        button.setMinWidth(0);
        button.setMinimumWidth(0);
        button.setPadding(0, 0, 0, 0);
        button.setTextColor(Color.WHITE);
        button.setOnClickListener(action);
        bar.addView(button, new LinearLayout.LayoutParams(0, -2, 1));
    }

    @Override protected void onResume() {
        super.onResume();
        updates.resume();
    }

    @Override protected void onPause() {
        persistCookies();
        updates.pause();
        super.onPause();
    }

    @Override protected void onActivityResult(int request, int result, android.content.Intent data) {
        super.onActivityResult(request, result, data);
        if (request == StaffDownloads.SAVE) {
            downloads.finish(this, result, data);
            return;
        }
        if (request == PICK_DISH_PHOTO && pendingPhoto != null) {
            android.net.Uri uri = result == RESULT_OK && data != null ? data.getData() : null;
            boolean allowed = uri != null && "content".equals(uri.getScheme())
                    && (origin + "/ops/menu").equals(browser.getUrl())
                    && !(getPackageName() + ".updates").equals(uri.getAuthority());
            pendingPhoto.onReceiveValue(allowed ? new android.net.Uri[]{uri} : null);
            pendingPhoto = null;
        }
        if (request == AppUpdates.INSTALL_PERMISSION) updates.permissionResult();
    }

    private void editServer() {
        EditText input = new EditText(this);
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        input.setText(origin);
        input.setSelectAllOnFocus(true);
        AlertDialog dialog = new AlertDialog.Builder(this).setTitle("Restaurant server")
            .setMessage("Enter the restaurant’s HTTPS address for mobile data or its local address for Wi-Fi.")
            .setView(input).setPositiveButton("Connect", null).setNegativeButton("Cancel", null).show();
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
            String address = input.getText().toString().trim();
            if (!address.contains("://")) address = "http://" + address;
            try {
                URI uri = URI.create(address);
                if (!("http".equals(uri.getScheme()) || "https".equals(uri.getScheme()))
                        || uri.getHost() == null || uri.getUserInfo() != null || uri.getPort() > 65535
                        || uri.getQuery() != null || uri.getFragment() != null
                        || !uri.getPath().matches("/?")) throw new IllegalArgumentException();
                origin = uri.getScheme() + "://" + uri.getAuthority();
                getPreferences(MODE_PRIVATE).edit().putString("renderAddress", origin).apply();
                dialog.dismiss();
                browser.loadUrl(origin + "/");
            } catch (IllegalArgumentException error) {
                input.setError("Use an address such as http://192.168.1.100:8000");
            }
        });
    }

    @Override protected void onSaveInstanceState(Bundle state) {
        super.onSaveInstanceState(state);
        state.putString("savedOrigin", origin);
        browser.saveState(state);
    }

    @Override public void onBackPressed() {
        if (browser.canGoBack()) browser.goBack();
        else super.onBackPressed();
    }
}

