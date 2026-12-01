"""Select player-facing UE4 text fields and bind each entry to its asset."""

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "Tools/localization"))
from workflow_resource_occurrences import export_occurrences


INTERNAL_TEXT = re.compile(
    r"^(?:awd|Duckyu|Default Quest|Example Quest\b.*|Ver\. 1\.0\.5|"
    r"TITLE ON (?:KEY|UP)\b.*|FPD:.*|STATIC CAM INPUT\b.*|"
    r"(?:PRELOAD|SAVE) DEBUG\b.*|Id_\{a\}\{b\}\{c\})$",
    re.IGNORECASE | re.DOTALL,
)


def text_type(package, row):
    source = row["source"]
    if not re.search(r"[A-Za-z]", re.sub(r"\{[^{}]*\}|<[^>]+>", "", source)):
        return None
    if INTERNAL_TEXT.fullmatch(source.strip()):
        return None
    if row["kind"] == "property":
        field = row["field"].split("_", 1)[0]
        return {
            "Name": "说话人或道具名称",
            "Line": "对话",
            "ResponseText": "对话选项",
            "DisplayNameMap": "界面枚举名称",
        }.get(field, "显示文本")
    if row["kind"] == "bytecode" and row["field"] == "LocalizedSource":
        return "蓝图显示文本"
    if (
        package.endswith("/UI_RewardMenu_3.uasset")
        and row["kind"] == "string"
        and (row["field"] == "TextToInput" or (len(source) >= 100 and "\r\n" in source))
    ):
        return "奖励界面的信件正文"
    return None


def export(scan, source_csv, coverage):
    contexts = {}
    rows = []
    excluded = Counter()
    categories = Counter()
    package_status = Counter()
    failures = []
    opaque = []
    for line in scan.read_text(encoding="utf-8").splitlines():
        package_result = json.loads(line)
        package = package_result["package"]
        package_status[package_result["status"]] += 1
        if package_result["status"] == "failed":
            failures.append(package_result)
        if package_result.get("opaque"):
            opaque.append({"package": package, "exports": package_result["opaque"]})
        chapter = re.search(r"/Dialogue/(Chapter[^/]+)/", package)
        if chapter:
            group = chapter[1]
        elif "/Data/Dialogue/" in package:
            group = "其他对话"
        else:
            group = "界面及玩法"
        speakers = {
            row["pointer"].rsplit("/", 1)[0]: row["source"]
            for row in package_result.get("records", [])
            if (row.get("field") or "").startswith("Name_")
        }
        for row in package_result.get("records", []):
            category = text_type(package, row)
            if category is None:
                excluded[row["kind"]] += 1
                continue
            pointer = row["pointer"]
            resource = f"{package}#{pointer}"
            context = {
                "resource": resource,
                "group": group,
                "scene": Path(package).stem,
                "text_type": category,
            }
            if category == "对话":
                speaker = speakers.get(pointer.rsplit("/", 1)[0])
                if speaker:
                    context["speaker"] = speaker
            rows.append({"resource": resource, "source": row["source"]})
            contexts[str(len(rows))] = context
            categories[category] += 1

    context_path = source_csv.with_suffix(".context.json")
    if context_path.exists() or coverage.exists():
        raise FileExistsError("Existing extraction must be retained")
    count = export_occurrences(rows, source_csv, source_csv.with_suffix(".mapping.json"))
    context_path.write_text(json.dumps(contexts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    summary = {
        "engine": "UE4.22",
        "packages": dict(package_status),
        "failures": failures,
        "opaque_exports": opaque,
        "excluded_candidates": dict(excluded),
        "records": count,
        "unique_source_strings": len({row["source"] for row in rows}),
        "text_types": dict(categories),
    }
    coverage.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scan", type=Path)
    parser.add_argument("source_csv", type=Path)
    parser.add_argument("coverage", type=Path)
    args = parser.parse_args()
    export(args.scan, args.source_csv, args.coverage)
