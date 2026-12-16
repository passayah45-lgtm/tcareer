"""Regenerate the dashboard picker after updating Python's IANA tzdata package."""
import csv
import json
from importlib.resources import files
from pathlib import Path

from tzdata import IANA_VERSION


def main():
    # zone.tab retains country-specific city names (e.g. Conakry rather than Abidjan).
    source = files("tzdata.zoneinfo").joinpath("zone.tab").read_text(encoding="utf-8")
    groups = {}
    for country, _, zone, *_ in csv.reader(
        (line for line in source.splitlines() if line and not line.startswith("#")), delimiter="\t"
    ):
        groups.setdefault(country, []).append(zone)
    target = Path(__file__).resolve().parents[1] / "frontend/src/lib/learner-timezones.json"
    payload = {"ianaVersion": IANA_VERSION, "countries": groups}
    target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
