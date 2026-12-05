"""Reproducible OSM extraction contracts and pipeline stages.

This package holds the authoritative implementations used by the extraction
launcher in ``scripts/extract_osm_pilot.py``. Modules are deliberately small and
single-purpose so that each stage can be tested without touching the source
PBF.
"""

from traffic_twin.extraction.manifest import (
    DerivedOutput,
    ExtractionManifest,
    ExtractionPolicy,
    GraphDimensions,
    ManifestError,
    MetricValue,
    PublicationRecord,
    SourceFileIdentity,
    build_manifest,
    utc_now,
)

__all__ = [
    "DerivedOutput",
    "ExtractionManifest",
    "ExtractionPolicy",
    "GraphDimensions",
    "ManifestError",
    "MetricValue",
    "PublicationRecord",
    "SourceFileIdentity",
    "build_manifest",
    "utc_now",
]
