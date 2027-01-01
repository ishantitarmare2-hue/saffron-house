package com.saffronhouse.dining;

import java.io.File;
import java.io.IOException;
import java.io.ByteArrayOutputStream;
import java.nio.file.Files;

/** Run with a desktop JDK. With arguments, exercise the actual public release download. */
public final class UpdateTest {
    private static void require(boolean condition) {
        if (!condition) throw new AssertionError();
    }

    private static void testFallback() throws Exception {
        AndroidRelease release = new AndroidRelease("v1.15",
                "sha256:ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad", 3);
        File target = Files.createTempFile("update-fallback", ".apk").toFile();
        try {
            int[] attempts = {0};
            release.download(target, (address, out, limit) -> {
                require(limit == 3);
                if (++attempts[0] == 1) {
                    require(address.equals(release.url));
                    out.write(0);
                    throw new java.net.SocketTimeoutException();
                }
                require(address.equals("https://raw.githubusercontent.com/" + AndroidRelease.REPO
                        + "/main/static/SaffronHouse-1.15.apk"));
                out.write(new byte[]{97,98,99});
                return 3;
            });
            require(attempts[0] == 2 && target.length() == 3);
            attempts[0] = 0;
            release.download(target, (address, out, limit) -> {
                if (++attempts[0] == 1) return 0;
                if (attempts[0] == 2) throw new IOException("HTTP 404");
                require(address.equals(release.url));
                out.write(new byte[]{97,98,99});
                return 3;
            });
            require(attempts[0] == 3);
            attempts[0] = 0;
            try {
                release.download(target, (address, out, limit) -> {
                    if (++attempts[0] == 1) throw new java.net.SocketTimeoutException();
                    out.write(new byte[]{0,0,0});
                    return 3;
                });
                throw new AssertionError();
            } catch (SecurityException expected) { require(attempts[0] == 2); }
            attempts[0] = 0;
            try {
                release.download(target, (address, out, limit) -> {
                    attempts[0]++;
                    throw new java.net.SocketTimeoutException();
                });
                throw new AssertionError();
            } catch (java.net.SocketTimeoutException expected) { require(attempts[0] == 3); }
            System.out.println("Timeout fallback, partial file reset, delayed sync, digest and retry bounds passed.");
        } finally {
            Files.deleteIfExists(target.toPath());
        }
    }

    public static void main(String[] args) throws Exception {
        require(AndroidRelease.versionCode("v1.5") == 1005000);
        require(AndroidRelease.versionCode("v1.6") == AndroidRelease.versionCode("v1.6.0"));
        require(AndroidRelease.versionCode("v1.6.1") > AndroidRelease.versionCode("v1.6"));
        require(AndroidRelease.versionCode("v1.10") > AndroidRelease.versionCode("v1.9.99"));
        require(AndroidRelease.versionCode("v1.17") == 1017000);
        require(AndroidRelease.versionCode("v1.17") > AndroidRelease.versionCode("v1.16"));
        require(AndroidRelease.versionCode("v1.16") == 1016000);
        require(AndroidRelease.versionCode("v1.16") > AndroidRelease.versionCode("v1.15"));
        require(AndroidRelease.versionCode("v1.15") == 1015000);
        require(AndroidRelease.versionCode("v1.15") > AndroidRelease.versionCode("v1.14"));
        require(AndroidRelease.versionCode("v1.14") == 1014000);
        require(AndroidRelease.versionCode("v1.14") > AndroidRelease.versionCode("v1.13"));
        require(AndroidRelease.versionCode("v1.13") == 1013000);
        require(AndroidRelease.versionCode("v1.13") > AndroidRelease.versionCode("v1.12"));
        for (String bad : new String[]{"v1.6-beta", "1.6", "v1.6/other", "v1.06", "v1.1000", "v9999.0"}) {
            try { AndroidRelease.versionCode(bad); throw new AssertionError(); }
            catch (IOException expected) { }
        }
        for (String bad : new String[]{"http://github.com", "https://github.com.example.com", "https://other@github.com"}) {
            try { AndroidRelease.fetch(bad, new ByteArrayOutputStream(), 10); throw new AssertionError(); }
            catch (IOException expected) { require(expected.getMessage().contains("Unexpected")); }
        }
        System.out.println("Version ordering, invalid tags and blocked URLs passed.");
        testFallback();
        if (args.length == 0) return;
        ByteArrayOutputStream json = new ByteArrayOutputStream();
        AndroidRelease.fetch(AndroidRelease.LATEST, json, 1048576);
        AndroidRelease latest = new AndroidRelease(args[0], args[1], Long.parseLong(args[2]));
        require(json.toString("UTF-8").contains(latest.url));
        File apk = Files.createTempFile("verify-update", ".apk").toFile();
        try {
            latest.download(apk);
            require(apk.length() == latest.size);
            System.out.println("Verified live release " + latest.version + " and SHA-256.");
            if ("v1.16".equals(System.getenv("CLIENT"))) {
                require(latest.code > AndroidRelease.versionCode("v1.16"));
                int[] attempts = {0};
                latest.download(apk, (address, out, limit) -> {
                    if (++attempts[0] == 1) {
                        require(address.equals(latest.url));
                        out.write(0);
                        throw new java.net.SocketTimeoutException("Simulated primary timeout");
                    }
                    require(address.equals("https://raw.githubusercontent.com/" + AndroidRelease.REPO
                            + "/main/static/SaffronHouse-" + latest.version + ".apk"));
                    return AndroidRelease.fetch(address, out, limit);
                });
                require(attempts[0] == 2 && apk.length() == latest.size);
                System.out.println("Verified live backup APK after simulated timeout.");
            }
            AndroidRelease wrong = new AndroidRelease(args[0], "sha256:" + String.format("%064d", 0), latest.size);
            try { wrong.download(apk); throw new AssertionError(); }
            catch (SecurityException expected) { System.out.println("Incorrect checksum rejected."); }
        } finally {
            Files.deleteIfExists(apk.toPath());
        }
    }
}
