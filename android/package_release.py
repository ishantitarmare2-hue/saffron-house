"""Build an aligned unsigned APK from a stable version tag (JDK 17, SDK 35)."""
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

SOURCE = Path(__file__).resolve().parent


def version(tag):
    if not re.fullmatch(r"v(?:0|[1-9]\d{0,3})\.(?:0|[1-9]\d{0,2})(?:\.(?:0|[1-9]\d{0,2}))?", tag, re.ASCII):
        raise ValueError("Expected vMAJOR.MINOR or vMAJOR.MINOR.PATCH")
    major, minor, patch = (list(map(int, tag[1:].split("."))) + [0])[:3]
    code = major * 1_000_000 + minor * 1_000 + patch
    if not 1_004_000 < code <= 2_100_000_000:
        raise ValueError("Use a version above v1.4 within Android's versionCode limit")
    return tag[1:], code


def build(tag, target):
    name, code = version(tag)
    sdk = Path(os.environ["ANDROID_HOME"])
    tools = sdk / "build-tools/35.0.0"
    jar = sdk / "platforms/android-35/android.jar"
    jdk = Path(os.environ["JAVA_HOME"]) / "bin"
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        classes = tmp / "classes"
        classes.mkdir()
        def run(*args):
            subprocess.run(args, cwd=tmp, check=True)

        run(jdk / "javac", "--release", "8", "-classpath", jar, "-d", classes,
            SOURCE / "DiningActivity.java")
        run(jdk / "java", "-cp", tools / "lib/d8.jar", "com.android.tools.r8.D8",
            "--lib", jar, "--min-api", "23", "--output", tmp, *sorted(classes.rglob("*.class")))
        run(tools / "aapt2", "compile", "--dir", SOURCE / "res", "-o", "res.zip")
        run(tools / "aapt2", "link", "-I", jar, "--manifest", SOURCE / "AndroidManifest.xml",
            "--replace-version", "--version-name", name, "--version-code", str(code),
            "-o", "unsigned.apk", "res.zip")
        with ZipFile(tmp / "unsigned.apk", "a") as archive:
            archive.write(tmp / "classes.dex", "classes.dex")
        run(tools / "zipalign", "-f", "4", "unsigned.apk", target)
        info = subprocess.check_output([tools / "aapt", "dump", "badging", target], text=True)
        expected = f"package: name='com.saffronhouse.dining' versionCode='{code}' versionName='{name}'"
        if not info.startswith(expected):
            raise RuntimeError("Unexpected package or version in the APK")
        print(expected)


if __name__ == "__main__":
    build(sys.argv[1], Path(sys.argv[2]).resolve())
