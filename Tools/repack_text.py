"""Prepare the text layer of the local UE4.22 patch."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "Tools/localization"))
from workflow_resource_occurrences import project_resolutions


def plan(project, scan):
    stem = project.name + "_text"
    source = project / f"{stem}.csv"
    translated = project / f"{stem}_translated.csv"
    resolver = project_resolutions(project, source, translated)
    if not resolver.mapping:
        raise ValueError("A resource occurrence map is required")
    asset_edits = defaultdict(list)
    with scan.open(encoding="utf-8") as stream:
        for line in stream:
            item = json.loads(line)
            package = item["package"]
            for entry in item.get("records", []):
                pointer = entry["pointer"]
                resource = f"{package}#{pointer}"
                if resource not in resolver.mapping:
                    continue
                target = resolver.resolve(resource, entry["source"])
                if target != entry["source"]:
                    asset_edits[package].append(
                        {"pointer": pointer, "source": entry["source"], "target": target}
                    )
    resolver.finish()
    return asset_edits


def repack(project, adapter, packages, scan, overlay):
    edits = plan(project, scan)
    plan_path = overlay.with_name(overlay.name + ".text-plan.json")
    with plan_path.open("x", encoding="utf-8") as stream:
        json.dump(edits, stream, ensure_ascii=False)
    subprocess.run([str(adapter), "rebuild", str(packages), str(plan_path), str(overlay)], check=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--project", required=True, type=Path)
    cli.add_argument("--adapter", required=True, type=Path)
    cli.add_argument("--packages", required=True, type=Path)
    cli.add_argument("--scan", required=True, type=Path)
    cli.add_argument("--overlay", required=True, type=Path)
    options = cli.parse_args()
    repack(options.project.resolve(), options.adapter.resolve(), options.packages.resolve(),
           options.scan.resolve(), options.overlay.resolve())
