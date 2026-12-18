"""Extract OSM turn restrictions that touch the valley road network (S5b).

Usage:
  python scripts/extract_turn_restrictions.py [--pbf PATH] [--osm PATH] [--output PATH]

The M11 extraction kept ways and nodes only, so no turn restriction reached the
SUMO net. This reads the relations from the same pinned PBF and keeps those whose
way members are all in the policy OSM XML. OSM data (c) OpenStreetMap
contributors, ODbL 1.0.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def way_ids(osm_xml: Path) -> set[int]:
    ids: set[int] = set()
    root = None
    for event, elem in ET.iterparse(osm_xml, events=("start", "end")):
        if root is None:
            root = elem
        elif event == "end" and elem.tag in {"node", "way"}:
            if elem.tag == "way":
                ids.add(int(elem.get("id", "0")))
            root.clear()
    return ids


def extract(pbf: Path, known_ways: set[int]) -> tuple[list[dict], dict[str, int]]:
    import osmium

    counts = {"restriction_relations_in_pbf": 0, "touching_network": 0, "partly_outside": 0}
    kept = []
    for relation in osmium.FileProcessor(str(pbf), osmium.osm.RELATION):
        tags = dict(relation.tags)
        if not tags.get("type", "").startswith("restriction"):
            continue
        counts["restriction_relations_in_pbf"] += 1
        members = [{"type": m.type, "ref": m.ref, "role": m.role} for m in relation.members]
        ways = [m["ref"] for m in members if m["type"] == "w"]
        inside = [w for w in ways if w in known_ways]
        if not inside:
            continue
        counts["touching_network"] += 1
        if len(inside) != len(ways):
            counts["partly_outside"] += 1
            continue
        kept.append({"id": relation.id, "tags": tags, "members": members})
    kept.sort(key=lambda r: r["id"])
    return kept, counts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--pbf",
        default="datasets/external/osm/kathmandu-metropolitan-pilot/nepal-latest.osm.pbf",
    )
    parser.add_argument("--osm", default="data/derived/valley_network/pilot.policy.osm.xml")
    parser.add_argument("--output", default="data/derived/valley_sumonet_v2/turn_restrictions.json")
    args = parser.parse_args(argv)
    pbf, osm, output = (ROOT / args.pbf, ROOT / args.osm, ROOT / args.output)
    for path in (pbf, osm):
        if not path.is_file():
            print(f"input not found: {path}", file=sys.stderr)
            return 2
    kept, counts = extract(pbf, way_ids(osm))
    document = {
        "generator": "scripts/extract_turn_restrictions.py",
        "source": "OpenStreetMap contributors, ODbL 1.0",
        "pbf_sha256": _sha256(pbf),
        "osm_xml_sha256": _sha256(osm),
        "counts": {**counts, "kept": len(kept)},
        "restrictions": kept,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(document, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    print(f"{output}: {document['counts']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
