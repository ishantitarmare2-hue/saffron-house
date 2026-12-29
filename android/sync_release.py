"""Verify the latest stable GitHub release before staging its APK and README together."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from package_release import version

CERT = "47feb68d2c20e4f61e4c3bdf06b62cffe349371c0f32ade849922cdf18ce6b1d"


def latest(repo):
    return json.loads(subprocess.check_output(["gh", "api", f"repos/{repo}/releases/latest"]))


def verify(apk, tools, label, code):
    certs = subprocess.check_output(
        [tools / "apksigner", "verify", "--print-certs", apk], text=True)
    if re.findall(r"^Signer #\d+ certificate SHA-256 digest: (.+)$", certs, re.M) != [CERT]:
        raise ValueError("Unexpected signing certificate")
    info = subprocess.check_output([tools / "aapt", "dump", "badging", apk], text=True)
    if not info.startswith(f"package: name='com.saffronhouse.dining' versionCode='{code}' versionName='{label}'"):
        raise ValueError("Unexpected package or version")


def sync(repo, release, tools):
    tag = release["tag_name"]
    label, code = version(tag)
    name = f"SaffronHouse-{label}.apk"
    assets = [a for a in release["assets"] if a["name"].lower().endswith(".apk")]
    if release["draft"] or release["prerelease"] or len(assets) != 1:
        raise ValueError("Expected one stable release APK")
    asset = assets[0]
    digest = asset.get("digest") or ""
    if (asset["name"] != name or asset["state"] != "uploaded"
            or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest)):
        raise ValueError("Invalid APK metadata")
    base = f"https://github.com/{repo}/releases"
    url = f"{base}/download/{tag}/{name}"
    notes = f"{base}/tag/{tag}"
    badge = f"https://img.shields.io/github/downloads/{repo}/{tag}/{name}"
    readme = Path("README.md")
    original = readme.read_text(encoding="utf8")
    text = original

    def replace(pattern, value, expected=1):
        nonlocal text
        text, count = re.subn(pattern, lambda m: value, text)
        if count != expected:
            raise SystemExit("Unexpected README layout. No changes written.")

    replace(r'(?i)' + re.escape(base) + r'/download/[^"\s)]+\.apk', url, 2)
    replace(re.escape(base) + r'/tag/[^"\s)]+', notes, 2)
    replace(re.escape(f"https://img.shields.io/github/downloads/{repo}/") + r'[^?"]+', badge)
    replace(r'APK downloads for [^"]+', f"APK downloads for {tag}")
    replace(r'Download Saffron House \S+ for Android',
            f"Download Saffron House {tag.removeprefix('v')} for Android")
    replace(r'(?m)^[0-9a-f]{64}$', digest[7:].lower())

    with tempfile.TemporaryDirectory() as folder:
        apk = Path(folder) / name
        with apk.open("wb") as output:
            subprocess.run(["gh", "api", "-H", "Accept: application/octet-stream",
                            f"repos/{repo}/releases/assets/{int(asset['id'])}"],
                           stdout=output, check=True)
        data = apk.read_bytes()
        if len(data) != asset["size"] or hashlib.sha256(data).hexdigest() != digest[7:]:
            raise ValueError("Release checksum or size mismatch")
        verify(apk, tools, label, code)

    target = Path("static") / name
    tracked = subprocess.check_output(["git", "ls-files", "static/*.apk"], text=True)
    old = [Path(f) for f in tracked.splitlines() if Path(f) != target
           and re.fullmatch(r"static/SaffronHouse-[0-9]+\.[0-9]+(?:\.[0-9]+)?\.apk", f)]
    if latest(repo)["id"] != release["id"]:
        raise ValueError("Latest release changed while verifying")
    if target.is_symlink() or target.parent.is_symlink():
        raise ValueError("Unexpected static path")
    target.write_bytes(data)
    if text != original:
        readme.write_text(text, encoding="utf8")
    subprocess.run(["git", "add", "-f", "--", target, readme], check=True)
    if old:
        subprocess.run(["git", "rm", "--", *old], check=True)
    print(f"Verified {name} and staged release files")


if __name__ == "__main__":
    repo = os.environ["GITHUB_REPOSITORY"]
    sync(repo, latest(repo), Path(os.environ["ANDROID_HOME"]) / "build-tools/35.0.0")
