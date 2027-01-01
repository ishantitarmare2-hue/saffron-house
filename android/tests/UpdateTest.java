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

    public static void main(String[] args) throws Exception {
        require(AndroidRelease.versionCode("v1.5") == 1005000);
        require(AndroidRelease.versionCode("v1.6") == AndroidRelease.versionCode("v1.6.0"));
        require(AndroidRelease.versionCode("v1.6.1") > AndroidRelease.versionCode("v1.6"));
        require(AndroidRelease.versionCode("v1.10") > AndroidRelease.versionCode("v1.9.99"));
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
            AndroidRelease wrong = new AndroidRelease(args[0], "sha256:" + String.format("%064d", 0), latest.size);
            try { wrong.download(apk); throw new AssertionError(); }
            catch (SecurityException expected) { System.out.println("Incorrect checksum rejected."); }
        } finally {
            Files.deleteIfExists(apk.toPath());
        }
    }
}
