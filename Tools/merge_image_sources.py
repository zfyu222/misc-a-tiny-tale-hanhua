"""Combine official image extracts whose assets share the original UE manifest."""

import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_extract(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.reader(stream))
    if not rows or any(len(row) != 1 or not row[0].strip() for row in rows):
        raise ValueError(f"Expected one nonempty text field per row in {path}")
    mapping = read_json(path.with_suffix(".mapping.json"))
    if (mapping["schema"] != 2 or mapping["records"] != len(rows)
            or mapping["csv_sha256"] != sha256(path.read_bytes()).hexdigest()):
        raise ValueError(f"Source mapping does not match {path}")
    return [row[0] for row in rows], mapping


def merge(project, output, workspaces, extracts):
    if len(workspaces) != len(extracts):
        raise ValueError("Each extract needs its image evidence workspace")
    mapping_path = output.with_suffix(".mapping.json")
    if output.exists() or mapping_path.exists():
        raise FileExistsError(f"Existing image extraction at {output}")

    manifest = read_json(workspaces[0] / "manifest.json")
    assets = {image["image_id"]: image["sources"] for image in manifest["images"]}
    texts, regions, reports = {}, {}, []
    unresolved = set()
    for work, extract in zip(workspaces, extracts, strict=True):
        rows, mapping = read_extract(extract)
        workspace = work.relative_to(project).as_posix()
        plan = read_json(work / "tiered/plan.json")
        if (plan["plan_hash"] != mapping["plan_hash"]
                or plan["scan_hash"] != mapping["scan_hash"]):
            raise ValueError(f"Image extraction does not match the evidence plan in {work}")
        unresolved.update(mapping["unresolved_image_ids"])
        reports.append(dict(workspace=workspace, plan_hash=mapping["plan_hash"],
                            scan_hash=mapping["scan_hash"], csv_sha256=mapping["csv_sha256"],
                            unresolved_count=len(mapping["unresolved_image_ids"])))
        for region in mapping["regions"]:
            image_id = region["image_id"]
            if region["sources"] != assets.get(image_id):
                raise ValueError(f"Asset provenance differs from the original inventory: {image_id}")
            confirmation = region["confirmation"]
            evidence = work / confirmation["evidence"]
            if not evidence.is_file():
                raise FileNotFoundError(evidence)
            if not 1 <= region["csv_row"] <= len(rows):
                raise ValueError("Image region references a missing source row")
            key = region["region_id"]
            if key in regions:
                raise ValueError(f"Region occurs in more than one extract: {key}")
            text = rows[region["csv_row"] - 1]
            target_row = texts.setdefault(text, len(texts) + 1)
            regions[key] = dict(region, csv_row=target_row,
                                confirmation=dict(confirmation, evidence_workspace=workspace))

    with output.open("x", encoding="utf-8-sig", newline="") as stream:
        csv.writer(stream).writerows([text] for text in texts)
    merged = dict(schema=2, records=len(texts), regions=list(regions.values()),
                  csv_sha256=sha256(output.read_bytes()).hexdigest(),
                  scan_hash=reports[0]["scan_hash"], plan_hash=reports[0]["plan_hash"],
                  unresolved_image_ids=sorted(unresolved), scope="visually_confirmed_subset",
                  human_approval=False, extraction_reports=reports)
    with mapping_path.open("x", encoding="utf-8") as stream:
        json.dump(merged, stream, ensure_ascii=False, indent=2)
    print(f"Merged {len(texts)} texts and {len(regions)} positions. Unresolved images: {len(unresolved)}")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--project", required=True, type=Path)
    cli.add_argument("--output", required=True, type=Path)
    cli.add_argument("--workspaces", required=True, nargs="+", type=Path)
    cli.add_argument("--extracts", required=True, nargs="+", type=Path)
    args = cli.parse_args()
    merge(args.project.resolve(), args.output.resolve(),
          [path.resolve() for path in args.workspaces], [path.resolve() for path in args.extracts])
