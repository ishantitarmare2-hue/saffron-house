package com.saffronhouse.dining;

import android.app.Activity;
import android.app.AlertDialog;
import android.Manifest;
import android.content.pm.PackageManager;
import android.webkit.GeolocationPermissions;
import android.graphics.Color;
import android.os.Bundle;
import android.print.PrintManager;
import android.text.InputType;
import android.view.View;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import java.net.URI;

public class DiningActivity extends Activity {
    private WebView browser;
    private String origin;
    private boolean showingError;
    private AppUpdates updates;
    private static final int LOCATION_REQUEST = 718;
    private static final String RESTAURANT = "https://saffron-house-ishant.vercel.app";
    private GeolocationPermissions.Callback pendingLocation;
    private String locationOrigin;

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
        layout.addView(browser, new LinearLayout.LayoutParams(-1, 0, 1));
        setContentView(layout);
        browser.getSettings().setJavaScriptEnabled(true);
        browser.getSettings().setDomStorageEnabled(true);
        browser.getSettings().setGeolocationEnabled(true);
        browser.getSettings().setAllowFileAccess(false);
        browser.getSettings().setAllowContentAccess(false);
        browser.setWebViewClient(new WebViewClient() {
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
            @Override public void onGeolocationPermissionsShowPrompt(String site,
                    GeolocationPermissions.Callback callback) {
                if (!trustedLocationOrigin(site) || pendingLocation != null) {
                    callback.invoke(site, false, false);
                    return;
                }
                if (checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED) {
                    callback.invoke(site, true, false);
                    return;
                }
                pendingLocation = callback;
                locationOrigin = site;
                requestPermissions(new String[]{Manifest.permission.ACCESS_FINE_LOCATION,
                    Manifest.permission.ACCESS_COARSE_LOCATION}, LOCATION_REQUEST);
            }

            @Override public void onGeolocationPermissionsHidePrompt() {
                pendingLocation = null;
                locationOrigin = null;
            }

            @Override public boolean onJsPrompt(WebView view, String url, String message,
                    String value, android.webkit.JsPromptResult result) {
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

    private boolean trustedLocationOrigin(String site) {
        String page = browser.getUrl();
        return RESTAURANT.equals(origin) && page != null && page.startsWith(RESTAURANT + "/")
            && (RESTAURANT.equals(site) || (RESTAURANT + "/").equals(site));
    }

    @Override public void onRequestPermissionsResult(int request, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(request, permissions, results);
        if (request != LOCATION_REQUEST || pendingLocation == null) return;
        GeolocationPermissions.Callback callback = pendingLocation;
        String site = locationOrigin;
        pendingLocation = null;
        locationOrigin = null;
        boolean granted = results.length > 0 && trustedLocationOrigin(site)
            && checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED;
        callback.invoke(site, granted, false);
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
        updates.pause();
        super.onPause();
    }

    @Override protected void onActivityResult(int request, int result, android.content.Intent data) {
        super.onActivityResult(request, result, data);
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

