"""Import visually approved images into their original UE4.22 texture packages."""

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TOOLS = Path(__file__).resolve().parents[3] / "Tools"
DDS_TOOLS = TOOLS / "UE4-DDS-Tools/src"
sys.path.insert(0, str(DDS_TOOLS))
from directx.dds import DDS


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def export_dds(asset, target):
    subprocess.run([sys.executable, str(DDS_TOOLS / "main.py"), str(asset), "--mode", "export",
                    "--version", "4.22", "--save_folder", str(target)], check=True)
    return DDS.load(str(target / f"{asset.stem}.dds"))


def signature(dds):
    header = dds.header
    return (header.width, header.height, header.dxgi_format, header.mipmap_num, dds.get_texture_type())


def import_texture(package, image, packages, output, texconv):
    asset = packages / package
    destination = output / package
    with tempfile.TemporaryDirectory(dir=output.parent) as folder:
        temporary = Path(folder)
        original = export_dds(asset, temporary / "original")
        if original.get_texture_type() != "2D":
            raise ValueError(f"Expected an ordinary 2D texture: {package}")
        encoded_dir = temporary / "encoded"
        encoded_dir.mkdir()
        header = original.header
        subprocess.run([str(texconv), "-nologo", "-f", header.dxgi_format.name,
                        "-m", str(header.mipmap_num), "-dx10", "-o", str(encoded_dir),
                        "--", str(image)], check=True)
        dds_path = encoded_dir / f"{image.stem}.dds"
        encoded = DDS.load(str(dds_path))
        if signature(encoded) != signature(original):
            raise ValueError(f"Converted image geometry or format changed: {package}")
        rebuilt = temporary / "rebuilt"
        subprocess.run([sys.executable, str(DDS_TOOLS / "main.py"), str(asset), str(dds_path),
                        "--mode", "inject", "--version", "4.22", "--save_folder",
                        str(rebuilt)], check=True)
        updated = export_dds(rebuilt / asset.name, temporary / "verify")
        if signature(updated) != signature(original) or updated.slice_bin_list != encoded.slice_bin_list:
            raise ValueError(f"Texture readback differs: {package}")
        destination.parent.mkdir(parents=True, exist_ok=True)
        for file in rebuilt.glob(f"{asset.stem}.*"):
            target = destination.with_suffix(file.suffix)
            if target.exists():
                raise FileExistsError(f"Existing package in overlay: {target}")
            shutil.copyfile(file, target)


def import_manifest(manifest, packages, output, texconv):
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    if (
        payload.get("status") != "ready_for_engine_adapter"
        or payload.get("stage") != "final"
        or payload.get("mode") != "texture"
        or payload.get("visual_review", {}).get("status") != "static_pass"
    ):
        raise ValueError("A collected, visually approved final texture manifest is required")
    source_packages = defaultdict(set)
    for entry in payload["entries"]:
        for source in entry["sources"]:
            provenance = source["provenance"]
            package = Path(provenance["package"])
            if provenance.get("engine") != "UE4.22" or package.is_absolute() or ".." in package.parts:
                raise ValueError(f"Unexpected texture provenance: {provenance}")
            source_packages[entry["image_id"]].add(package)

    assignments = {}
    for file in payload["files"]:
        image = (manifest.parent / file["path"]).resolve()
        if not image.is_relative_to(manifest.parent) or digest(image) != file["sha256"]:
            raise ValueError(f"Approved texture changed: {image}")
        if not source_packages[file["image_id"]]:
            raise ValueError(f"No UE package mapping for {image}")
        for package in source_packages[file["image_id"]]:
            if package in assignments:
                raise ValueError(f"Conflicting image mappings for {package}")
            assignments[package] = image

    for package, image in sorted(assignments.items()):
        import_texture(package, image, packages, output, texconv)
    print(json.dumps({"verified_texture_packages": len(assignments)}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--packages", required=True, type=Path)
    parser.add_argument("--overlay", required=True, type=Path)
    parser.add_argument("--texconv", required=True, type=Path)
    args = parser.parse_args()
    import_manifest(args.manifest.resolve(), args.packages.resolve(), args.overlay.resolve(),
                    args.texconv.resolve())
