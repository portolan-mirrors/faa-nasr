#!/usr/bin/env python3
"""Offline gates for the sync's decisions: which cycle is in effect, which
links a cycle page must have, how a file's size is read, how labels are made
and what counts as a change. No network: pages and responses are stubs.

    python3 tests/test_sync.py
"""
from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import nasr  # noqa: E402

failures: list[str] = []


def expect(cond: bool, msg: str) -> None:
    if not cond:
        failures.append(msg)
        print(f"FAIL  {msg}")


def raises(fn, *a) -> bool:
    try:
        fn(*a)
    except SystemExit:
        return True
    return False


UTC = dt.timezone.utc
expect(nasr.dmy("2026-12-24") == "24_Dec_2026", "dmy")
expect(nasr.dmy("2027-02-18") == "18_Feb_2027", "dmy pads nothing it should not")

# The index lists past cycles, the current one and the next (a preview).
index = """<a href="/air_traffic/flight_info/aeronav/aero_data/NASR_Subscription/2026-11-26">x</a>
<a href="/air_traffic/flight_info/aeronav/aero_data/NASR_Subscription/2026-12-24">x</a>
<a href="/air_traffic/flight_info/aeronav/aero_data/NASR_Subscription/2027-01-21">x</a>
<a href="https://nfdc.faa.gov/webContent/28DaySub/28DaySubscription_Effective_2026-10-29.zip">"""
cycles = nasr.listed_cycles(index)
expect(cycles == ["2026-10-29", "2026-11-26", "2026-12-24", "2027-01-21"], f"listed {cycles}")
at = lambda s: dt.datetime.fromisoformat(s).replace(tzinfo=UTC)  # noqa: E731
expect(nasr.effective_cycle(cycles, at("2026-12-25T00:00:00")) == "2026-12-24",
       "the newest cycle in effect, not the preview")
expect(nasr.effective_cycle(cycles, at("2027-01-21T09:00:59")) == "2026-12-24",
       "a cycle is not in effect before 0901 UTC")
expect(nasr.effective_cycle(cycles, at("2027-01-21T09:01:00")) == "2027-01-21",
       "a cycle takes effect at 0901 UTC on its date")
expect(raises(nasr.effective_cycle, ["2030-01-01"], at("2026-12-25T00:00:00")),
       "no cycle in effect must stop the run")

C = "2026-12-24"
links = {
    "class-airspace": f"https://nfdc.faa.gov/webContent/28DaySub/{C}/class_airspace_shape_files.zip",
    "special-use-airspace": f"https://nfdc.faa.gov/webContent/28DaySub/{C}/aixm5.0.zip",
    "navaids": "https://nfdc.faa.gov/webContent/28DaySub/extra/24_Dec_2026_NAV_CSV.zip",
    "fixes": "https://nfdc.faa.gov/webContent/28DaySub/extra/24_Dec_2026_FIX_CSV.zip",
}
other = '<a href="https://nfdc.faa.gov/webContent/28DaySub/extra/24_Dec_2026_APT_CSV.zip">'
page = other + "".join(f'<a href="{u}">' for u in links.values())
expect(nasr.source_urls(C, page) == links, "the four source links are found")
expect(raises(nasr.source_urls, C, page.replace(links["navaids"], "")),
       "a missing link must stop the run")
expect(raises(nasr.source_urls, "2027-01-21", page),
       "links of another cycle must not match")

# head(): a 206 with a Content-Range gives the size; anything else stops.
import urllib.request  # noqa: E402


class Resp:
    def __init__(self, status, headers):
        self.status, self.headers = status, headers

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


saved = urllib.request.urlopen
try:
    urllib.request.urlopen = lambda req, timeout: Resp(206, {
        "Content-Range": "bytes 0-0/150804131", "Last-Modified": "Wed, 25 Nov 2026 06:42:38 GMT"})
    h = nasr.head(links["class-airspace"])
    expect(h == {"size": 150804131, "last_modified": "Wed, 25 Nov 2026 06:42:38 GMT"}, f"head {h}")
    urllib.request.urlopen = lambda req, timeout: Resp(200, {})
    expect(raises(nasr.head, links["fixes"]), "a server that ignores Range must stop the run")
finally:
    urllib.request.urlopen = saved

try:
    import sync  # noqa: E402  (imports build_data, which needs no third-party module at import)
except ImportError as exc:
    print(f"skip  sync label gates: {exc}")
else:
    src = {"url": links["fixes"], "size": 1, "last_modified": "Fri, 02 Jan 2027 06:45:10 GMT"}
    expect(sync.label_for("2027-01-21", {"url": links["fixes"], "label": "2026-12-24"}, src)
           == "2027-01-21", "a new cycle is labelled with its date")
    expect(sync.label_for("2026-12-24", {"url": links["fixes"], "label": "2026-12-24"}, src)
           == "2026-12-24r20270102T0645Z", "a file replaced within the cycle gets its own label")
    # A forced rebuild that changes rows within a cycle, then the next cycle:
    # each outgoing set of files is archived under a label of its own.
    s0 = {"fixes": {"label": "2026-12-24"}}
    s1 = {"fixes": {"label": "2026-12-24"}}
    sync.assign_data_labels(s0, s1, ["fixes"], "2026-12-30T12:00:00Z")
    expect(s1["fixes"]["data_label"] == "2026-12-24b20261230T1200Z",
           f"a forced same-cycle change gets a new data label, got {s1['fixes']}")
    s1b = {"fixes": {"label": "2026-12-24"}}
    sync.assign_data_labels(s1, s1b, ["fixes"], "2027-01-02T08:00:00Z")
    s2 = {"fixes": {"label": "2027-01-21"}}
    sync.assign_data_labels(s1b, s2, ["fixes"], "2027-01-21T10:30:00Z")
    archived = [sync.data_label(s["fixes"]) for s in (s0, s1, s1b)]
    expect(len(set(archived)) == 3 and s2["fixes"]["data_label"] == "2027-01-21",
           f"archive labels must all differ: {archived}, new {s2['fixes']}")
    # A file the FAA replaced within the cycle has a new source label: plain.
    s3 = {"fixes": {"label": "2027-01-21r20270125T0600Z"}}
    sync.assign_data_labels(s2, s3, ["fixes"], "2027-01-25T10:30:00Z")
    expect(s3["fixes"]["data_label"] == "2027-01-21r20270125T0600Z", f"replaced file {s3}")
    old = {"sources": {c: {"url": u, "size": 1, "last_modified": "a"} for c, u in links.items()}}
    new = {"sources": {c: dict(s) for c, s in old["sources"].items()}}
    expect(sync.compare(old, new) == [], "same files, no change")
    new["sources"]["navaids"]["last_modified"] = "b"
    expect(sync.compare(old, new) == ["navaids"], "a new Last-Modified is a change")

if failures:
    raise SystemExit(1)
print("sync gates passed")
