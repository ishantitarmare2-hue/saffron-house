package com.saffronhouse.dining;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.util.Base64;
import android.widget.Toast;
import java.io.IOException;
import java.io.OutputStream;

/** Let the user choose one destination without granting broad storage access. */
final class StaffDownloads {
    static final int SAVE = 1414;
    private byte[] pending;

    static boolean allowed(String origin, String url) {
        if (url == null || !origin.startsWith("https://") || !url.startsWith(origin + "/ops/")) return false;
        String path = Uri.parse(url).getPath();
        return "/ops/analytics".equals(path) || "/ops/tables".equals(path);
    }

    boolean begin(Activity activity, String url, String name, String encoded) {
        if (pending != null || encoded == null || encoded.length() > 700000) return false;
        boolean png = "/ops/tables".equals(Uri.parse(url).getPath());
        String pattern = png ? "Saffron-House-Table-[0-9]{2,10}[.]png"
                : "Saffron-House-Sales-(All-dates|[0-9-]{10}_to_[0-9-]{10})[.]xlsx";
        if (!name.matches(pattern)) return false;
        try {
            byte[] bytes = Base64.decode(encoded, Base64.DEFAULT);
            if (bytes.length < 8 || bytes.length > 524288 ||
                    (png ? bytes[0] != (byte)137 || bytes[1] != 'P' : bytes[0] != 'P' || bytes[1] != 'K')) return false;
            pending = bytes;
            activity.startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT)
                .addCategory(Intent.CATEGORY_OPENABLE)
                .setType(png ? "image/png" : "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
                .putExtra(Intent.EXTRA_TITLE, name), SAVE);
            return true;
        } catch (RuntimeException failure) {
            pending = null;
            return false;
        }
    }

    void finish(Activity activity, int result, Intent data) {
        byte[] bytes = pending;
        pending = null;
        if (result != Activity.RESULT_OK) return;
        Uri target = data == null ? null : data.getData();
        if (bytes == null || target == null || !"content".equals(target.getScheme())
                || (activity.getPackageName() + ".updates").equals(target.getAuthority())) {
            Toast.makeText(activity, "Select the download again.", Toast.LENGTH_SHORT).show();
            return;
        }
        new Thread(() -> {
            try (OutputStream out = activity.getContentResolver().openOutputStream(target, "wt")) {
                if (out == null) throw new IOException();
                out.write(bytes);
            } catch (IOException | RuntimeException failure) {
                activity.runOnUiThread(() -> Toast.makeText(activity, "Could not save file.", Toast.LENGTH_LONG).show());
                return;
            }
            activity.runOnUiThread(() -> Toast.makeText(activity, "File saved.", Toast.LENGTH_SHORT).show());
        }).start();
    }

    // Use the signed-in page's form and CSRF token. No native cookie extraction.
    static final String SCRIPT =
        "(() => {"
        + "  if (window.saffronSaveInstalled) return;"
        + "  window.saffronSaveInstalled = true;"
        + "  async function save(url, options, name) {"
        + "    try {"
        + "      const response = await fetch(url, options);"
        + "      const blob = await response.blob();"
        + "      const type = name.endsWith('.png') ? 'image/png' : 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';"
        + "      if (!response.ok || response.redirected || blob.type !== type || blob.size > 524288) throw Error();"
        + "      const reader = new FileReader();"
        + "      reader.onload = () => {"
        + "        if (prompt('saffron-save:' + name, reader.result.split(',')[1]) !== 'ok') alert('Could not open the save dialog.');"
        + "      };"
        + "      reader.onerror = () => alert('Could not read this file.');"
        + "      reader.readAsDataURL(blob);"
        + "    } catch { alert('Download failed. Check your connection and sign-in, then retry.'); }"
        + "  }"
        + "  document.addEventListener('submit', event => {"
        + "    const form = event.target;"
        + "    if (form.action !== location.origin + '/ops/analytics/export.xlsx') return;"
        + "    event.preventDefault();"
        + "    event.stopImmediatePropagation();"
        + "    const body = new URLSearchParams(new FormData(form));"
        + "    const dates = body.get('period') === 'all' ? 'All-dates' : body.get('start') + '_to_' + body.get('end');"
        + "    save(form.action, {method:'POST', body}, 'Saffron-House-Sales-' + dates + '.xlsx');"
        + "  }, true);"
        + "  document.addEventListener('click', event => {"
        + "    const a = event.target.closest('a[download]');"
        + "    if (!a || a.origin !== location.origin) return;"
        + "    const match = a.pathname.match(/^[/]ops[/]tables[/]([0-9]+)[.]png$/);"
        + "    if (!match) return;"
        + "    event.preventDefault();"
        + "    save(a.href, {}, 'Saffron-House-Table-' + match[1].padStart(2,'0') + '.png');"
        + "  }, true);"
        + "})();";
}
