"""Assemble an allowlisted Vercel upload. Run from the checkout root."""
import argparse
from pathlib import Path
from zipfile import ZipFile
from shutil import copyfile

parser = argparse.ArgumentParser()
parser.add_argument("--production", action="store_true")
production = parser.parse_args().production
out = Path(".production-build" if production else ".preview-build")
out.mkdir(exist_ok=True)
copyfile("app.py", out / "restaurant.py")
copyfile("production_entry.py" if production else "preview_entry.py", out / "app.py")
for name in ("adjustments.py", "business_report.py", "staff_security.py", "catalog.py", "postgres_store.py", "table_codes.py", "vercel_settings.py", "requirements.txt"):
    copyfile(name, out / name)
(out / ".python-version").write_text("3.13\n")
(out / "vercel.json").write_text('{"framework":"flask","regions":["sin1"]}\n')
with ZipFile("web.zip") as archive:
    for name in set(archive.namelist()) | {
        f.as_posix() for root in ("templates", "static") for f in Path(root).rglob("*") if f.is_file()
    }:
        f = Path(name)
        if ".." in f.parts or f.parts[0] not in {"static", "templates"}:
            raise ValueError("Unexpected archive entry")
        if f.suffix not in {".css", ".js", ".webp", ".svg", ".html"}:
            continue
        target = out / "public" / f if f.parts[0] == "static" else out / f
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(f.read_bytes() if f.is_file() else archive.read(name))
