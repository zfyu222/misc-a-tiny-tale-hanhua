"""Add Simplified Chinese glyphs to the game's cooked external font faces."""

import argparse
import copy
import csv
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._c_m_a_p import CmapSubtable
from fontTools.varLib.instancer import instantiateVariableFont


FONT_PATH = Path("MiscATinyTale/Content/PlatformerToolkit/UI/MainHUD/Font")


def translated_codepoints(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return {ord(character) for row in csv.reader(stream) for character in row[0]
                if character.isprintable() and not character.isspace()}


def supplement(source, fallback, codepoints, destination, weight):
    original = TTFont(source)
    original_cmap = original.getBestCmap()
    original_metrics = {cp: original["hmtx"][name] for cp, name in original_cmap.items()}
    missing = codepoints - original_cmap.keys()
    base = TTFont(fallback)
    absent = missing - base.getBestCmap().keys()
    if absent:
        raise ValueError("Chinese font missing " + ", ".join(f"U+{code:04X}" for code in sorted(absent)))
    if original["head"].unitsPerEm != base["head"].unitsPerEm:
        raise ValueError("Original and supplemental outlines use different units")

    options = subset.Options()
    options.hinting = False
    selected = subset.Subsetter(options=options)
    selected.populate(unicodes=missing)
    selected.subset(base)
    instantiateVariableFont(base, {"wght": weight}, inplace=True, static=True)

    original_order = list(original.getGlyphOrder())
    donor_order = base.getGlyphOrder()
    names = {name: f"locCJK{index:05d}" for index, name in enumerate(donor_order) if name != ".notdef"}
    names[".notdef"] = ".notdef"
    inserted = [names[name] for name in donor_order if name != ".notdef"]
    if set(inserted).intersection(original_order):
        raise ValueError("Supplemental glyph names collide")
    for name in donor_order:
        if name == ".notdef":
            continue
        char = copy.deepcopy(base["glyf"][name])
        if char.isComposite():
            for component in char.components:
                component.glyphName = names[component.glyphName]
        original["glyf"][names[name]] = char
        original["hmtx"][names[name]] = base["hmtx"][name]
        if "vmtx" in original:
            original["vmtx"][names[name]] = (original["head"].unitsPerEm, 0)
    original.setGlyphOrder(original_order + inserted)

    extra_cmap = {cp: names[name] for cp, name in base.getBestCmap().items() if cp in missing}
    if any(cp > 0xFFFF for cp in extra_cmap):
        full = CmapSubtable.newSubtable(12)
        full.platformID, full.platEncID, full.language = 3, 10, 0
        full.cmap = dict(original_cmap)
        original["cmap"].tables = [table for table in original["cmap"].tables
                                   if (table.platformID, table.platEncID) != (3, 10)] + [full]
    for table in original["cmap"].tables:
        if table.isUnicode() and table.format in (4, 12):
            table.cmap.update({cp: name for cp, name in extra_cmap.items()
                               if cp <= 0xFFFF or table.format == 12})
    if "DSIG" in original:
        del original["DSIG"]

    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("xb") as stream:
        original.save(stream)
    reopened = TTFont(destination)
    cmap = reopened.getBestCmap()
    if codepoints - cmap.keys() or any(reopened["hmtx"][cmap[cp]] != advance
                                     for cp, advance in original_metrics.items()):
        raise ValueError(f"Glyph coverage or original metrics changed: {destination}")
    print(f"{source.name}: {len(extra_cmap)} supplemental Unicode codepoints")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--packages", required=True, type=Path)
    cli.add_argument("--overlay", required=True, type=Path)
    cli.add_argument("--font", required=True, type=Path)
    cli.add_argument("--translated", required=True, type=Path)
    args = cli.parse_args()
    required = translated_codepoints(args.translated)
    for stem, weight in (("Misc_normal-Regular__1_", 450), ("Misc_fuzz-Regular__9_", 600),
                         ("Misc_Handwritten", 450)):
        path = FONT_PATH / f"{stem}.ufont"
        supplement(args.packages / path, args.font, required, args.overlay / path, weight)
