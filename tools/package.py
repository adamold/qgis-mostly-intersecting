"""Build the QGIS install ZIP from the release files."""
import configparser
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
MODULE = "select_by_coverage"
SOURCE = ROOT / MODULE
config = configparser.ConfigParser(interpolation=None)
config.read(SOURCE / "metadata.txt", encoding="utf-8")
metadata = config["general"]
for key in ("name", "version", "description", "about", "author", "email",
            "qgisMinimumVersion", "homepage", "repository", "tracker"):
    if not metadata.get(key, "").strip():
        raise ValueError(f"Missing metadata field {key}")

files = sorted([*SOURCE.glob("*.py"), SOURCE / "metadata.txt",
                SOURCE / metadata["icon"], ROOT / "LICENSE", ROOT / "README.md"])
out = ROOT / "dist" / f"Mostly_Intersecting-{metadata['version']}.zip"
out.parent.mkdir(exist_ok=True)
with ZipFile(out, "w") as archive:
    for path in files:
        data = path.read_bytes()
        if path.suffix == ".py":
            compile(data, path.name, "exec")
        info = ZipInfo(f"{MODULE}/{path.name}", date_time=(2026, 1, 1, 0, 0, 0))
        info.create_system = 3
        info.external_attr = 0o100644 << 16
        archive.writestr(info, data, compress_type=ZIP_DEFLATED)
with ZipFile(out) as archive:
    if archive.testzip() or out.stat().st_size > 25_000_000:
        raise ValueError("Invalid QGIS package")
    for path in files:
        if archive.read(f"{MODULE}/{path.name}") != path.read_bytes():
            raise ValueError(f"Archive mismatch: {path.name}")
print(out)
