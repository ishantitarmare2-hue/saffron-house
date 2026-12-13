package com.saffronhouse.dining;

import java.io.*;
import java.net.URL;
import java.security.MessageDigest;
import java.util.Locale;
import javax.net.ssl.HttpsURLConnection;

/** Stable releases produced by android/package_release.py. No WebView URLs or cookies. */
final class AndroidRelease {
    static final String REPO = "ishantitarmare2-hue/saffron-house";
    static final String LATEST = "https://api.github.com/repos/" + REPO + "/releases/latest";
    final String version, digest, url;
    final int code, size;

    static int versionCode(String tag) throws IOException {
        if (!tag.matches("v(?:0|[1-9][0-9]{0,3})\\.(?:0|[1-9][0-9]{0,2})(?:\\.(?:0|[1-9][0-9]{0,2}))?"))
            throw new IOException("Invalid version");
        String[] parts = tag.substring(1).split("\\.");
        long code = Long.parseLong(parts[0]) * 1000000 + Integer.parseInt(parts[1]) * 1000
                + (parts.length == 3 ? Integer.parseInt(parts[2]) : 0);
        if (code > 2100000000L) throw new IOException("Version too large");
        return (int) code;
    }

    AndroidRelease(String tag, String hash, long bytes) throws IOException {
        code = versionCode(tag);
        version = tag.substring(1);
        if (!hash.matches("sha256:[a-f0-9]{64}") || bytes < 1 || bytes > 100 * 1024 * 1024)
            throw new IOException("Invalid APK metadata");
        size = (int) bytes;
        digest = hash.substring(7);
        url = "https://github.com/" + REPO + "/releases/download/" + tag + "/SaffronHouse-" + version + ".apk";
    }

    static int fetch(String address, OutputStream out, int limit) throws IOException {
        URL url = new URL(address);
        for (int hops = 0; hops < 5; hops++) {
            String host = url.getHost();
            if (!"https".equals(url.getProtocol()) || url.getUserInfo() != null || url.getPort() != -1
                    || !(host.equals("api.github.com") || host.equals("github.com")
                    || host.equals("release-assets.githubusercontent.com") || host.equals("objects.githubusercontent.com")))
                throw new IOException("Unexpected download host");
            HttpsURLConnection conn = (HttpsURLConnection) url.openConnection();
            try {
                conn.setConnectTimeout(10000);
                conn.setReadTimeout(20000);
                conn.setInstanceFollowRedirects(false);
                conn.setUseCaches(false);
                conn.setRequestProperty("User-Agent", "SaffronHouse-Android");
                int status = conn.getResponseCode();
                if (status >= 300 && status < 400 && conn.getHeaderField("Location") != null) {
                    url = new URL(url, conn.getHeaderField("Location"));
                    continue;
                }
                if (status != 200) throw new IOException("HTTP " + status);
                try (InputStream in = conn.getInputStream()) {
                    byte[] buf = new byte[16384];
                    int total = 0, n;
                    while ((n = in.read(buf)) != -1) {
                        total += n;
                        if (total > limit) throw new IOException("Response too large");
                        out.write(buf, 0, n);
                    }
                    return total;
                }
            } finally {
                conn.disconnect();
            }
        }
        throw new IOException("Too many redirects");
    }

    void download(File file) throws Exception {
        MessageDigest sha = MessageDigest.getInstance("SHA-256");
        try (OutputStream out = new java.security.DigestOutputStream(new FileOutputStream(file), sha)) {
            if (fetch(url, out, size) != size) throw new IOException("Incomplete download");
        }
        StringBuilder actual = new StringBuilder();
        for (byte b : sha.digest()) actual.append(String.format(Locale.ROOT, "%02x", b & 255));
        if (!actual.toString().equals(digest)) throw new SecurityException("APK checksum mismatch");
    }
}
