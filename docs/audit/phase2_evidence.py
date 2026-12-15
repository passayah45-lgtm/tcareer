"""Reconcile sanitized pytest observations with the frozen resolver inventory; no DB access."""
import argparse
import json
import re
from collections import defaultdict
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[2]
ROW = re.compile(r"^\| `(/api/[^\x60]+)` \| (\w+) \| ([^|]+) \| [^|]+ \| [^|]+ \| ([^|]+) \|$")


def passed(path):
    return {(case.get("classname"), case.get("name")) for case in ElementTree.parse(path).iter("testcase")
            if all(case.find(tag) is None for tag in ("skipped", "failure", "error"))}


def main():
    parser = argparse.ArgumentParser()
    for arg in ("common", "broad", "focused"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    seen = defaultdict(set)
    for calls in json.loads((args.focused.parent / "test-client-observations.json").read_text()).values():
        for route, method, status in calls:
            seen["/" + route.lstrip("/"), method].add(status)
    baseline = {}
    for line in (ROOT / "docs/platform-role-integrity-surface.md").read_text(encoding="utf-8").splitlines():
        match = ROW.match(line)
        if match and match[3] not in {"AllowAny", "native/custom; inspect"}:
            baseline[match[1], match[2]] = match[4].strip() != "-"
    assert len(baseline) == 468 and sum(baseline.values()) == 129
    observed = set(seen) & set(baseline)
    new = {k for k in observed if not baseline[k]}
    c, b, f = map(passed, (args.common, args.broad, args.focused))
    assert not c & b
    print(json.dumps(dict(common=len(c), broad=len(b), focused=len(f), union=len(c | b | f),
                          focused_only=sorted(f - c - b), observed_current=len(observed),
                          first_observed=len(new), still_unobserved=339-len(new),
                          historical_and_current=129+len(new))))
    lines = ["route\tmethod\tpreviously_observed\tcurrent_statuses"]
    for k, historical in sorted(baseline.items()):
        lines.append("\t".join((*k, str(historical), ",".join(map(str, sorted(seen.get(k, ())))))))
    (args.focused.parent / "phase2-observed-methods.tsv").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
