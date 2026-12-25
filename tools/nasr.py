"""Facts about the FAA 28-day NASR subscription that the build, the catalog
generator and the sync share.

The FAA's Aeronautical Information Services (AIS) publishes the National
Airspace System Resources (NASR) subscription every 28 days, on the AIRAC
cycle. Each cycle has a page under NASR_Subscription/<effective date> that
links the files. This mirror converts four of them:

    class-airspace        class_airspace_shape_files.zip  (ESRI shapefile)
    special-use-airspace  aixm5.0.zip                     (AIXM 5.0 SAA files)
    navaids               <DD_Mon_YYYY>_NAV_CSV.zip        (CSV)
    fixes                 <DD_Mon_YYYY>_FIX_CSV.zip        (CSV)

Airports are left out on purpose: portolan-data#97 covers them, and the
us-federal-data catalog already mirrors FAA airports.
"""
from __future__ import annotations

import datetime as dt
import html
import re
import urllib.request

INDEX = "https://www.faa.gov/air_traffic/flight_info/aeronav/aero_data/NASR_Subscription/"
NFDC = "https://nfdc.faa.gov/webContent/28DaySub/"
USER_AGENT = "portolan-mirrors-faa-nasr (+https://github.com/portolan-mirrors/faa-nasr)"

# A cycle takes effect at 0901 UTC on its effective date (the FAA's ADDS
# item for Class_Airspace: "Current Effective Date: 0901Z 24 Dec 2026").
EFFECTIVE_TIME = dt.time(9, 1, tzinfo=dt.timezone.utc)

COLLECTION_IDS = ["class-airspace", "special-use-airspace", "navaids", "fixes"]

# Per collection: the source key, and the pattern of its link on the cycle page.
# {cycle} is the effective date (YYYY-MM-DD).
SOURCES = {
    "class-airspace": {
        "key": "class_airspace",
        "pattern": r"https://nfdc\.faa\.gov/webContent/28DaySub/{cycle}/class_airspace_shape_files\.zip",
        "title": "Class B, C, D and E airspace shapefile",
    },
    "special-use-airspace": {
        "key": "saa_aixm",
        "pattern": r"https://nfdc\.faa\.gov/webContent/28DaySub/{cycle}/aixm5\.0\.zip",
        "title": "Special Activity Airspace (SAA) subscriber files, AIXM 5.0",
    },
    "navaids": {
        "key": "nav_csv",
        "pattern": r"https://nfdc\.faa\.gov/webContent/28DaySub/extra/{dmy}_NAV_CSV\.zip",
        "title": "Navigation aid (NAV) CSV files",
    },
    "fixes": {
        "key": "fix_csv",
        "pattern": r"https://nfdc\.faa\.gov/webContent/28DaySub/extra/{dmy}_FIX_CSV\.zip",
        "title": "Airspace fix (FIX) CSV files",
    },
}

LICENSE_ID = "other"
LICENSE_URL = "https://www.usa.gov/government-copyright"
LICENSE_TITLE = ("U.S. government works are not subject to copyright in the United States "
                 "(17 U.S.C. 105)")
ATTRIBUTION = "U.S. Federal Aviation Administration, Aeronautical Information Services"
PRODUCER_URL = "https://www.faa.gov/air_traffic/flight_info/aeronav"

# Documentation the build and the docs quote.
CSV_README = "https://nfdc.faa.gov/webContent/28DaySub/extra/{dmy}_CSV.zip"
ADDS_CLASS = "https://adds-faa.opendata.arcgis.com/datasets/faa::class-airspace"
CHART_GUIDE = ("https://www.faa.gov/air_traffic/flight_info/aeronav/digital_products/"
               "aero_guide/")


def dmy(cycle: str) -> str:
    """2026-12-24 -> 24_Dec_2026, the prefix of the CSV group files."""
    return dt.date.fromisoformat(cycle).strftime("%d_%b_%Y")


def cycle_page(cycle: str) -> str:
    return f"{INDEX}{cycle}"


def get(url: str, timeout: int = 60) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def head(url: str, timeout: int = 60) -> dict:
    """Size and Last-Modified of a source file, from a one-byte ranged GET:
    nfdc.faa.gov answers HEAD with 503 and sends no ETag."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Range": "bytes=0-0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        rng = r.headers.get("Content-Range") or ""
        m = re.fullmatch(r"bytes 0-0/(\d+)", rng.strip())
        if r.status != 206 or not m:
            raise SystemExit(f"{url}: expected a 206 with a Content-Range, got {r.status} {rng!r}")
        return {"size": int(m.group(1)), "last_modified": r.headers.get("Last-Modified")}


def listed_cycles(index_html: str) -> list[str]:
    """Every cycle the index page links (current, preview and archived)."""
    found = set(re.findall(r"NASR_Subscription/(\d{4}-\d{2}-\d{2})", index_html))
    found |= set(re.findall(r"28DaySubscription_Effective_(\d{4}-\d{2}-\d{2})\.zip", index_html))
    return sorted(found)


def effective_cycle(cycles: list[str], now: dt.datetime) -> str:
    """The newest cycle in effect at `now`: the FAA lists the next cycle
    (a preview) about a month before it takes effect."""
    live = [c for c in cycles
            if dt.datetime.combine(dt.date.fromisoformat(c), EFFECTIVE_TIME) <= now]
    if not live:
        raise SystemExit("no listed NASR cycle is in effect yet")
    return max(live)


def source_urls(cycle: str, page_html: str) -> dict[str, str]:
    """The four source links on a cycle page, by collection id. Every one
    must be there: a missing link means the FAA changed the page."""
    hrefs = set(html.unescape(h) for h in re.findall(r'href="([^"]+)"', page_html))
    out = {}
    for cid, s in SOURCES.items():
        pat = re.compile(s["pattern"].format(cycle=re.escape(cycle), dmy=re.escape(dmy(cycle))))
        hits = sorted(h for h in hrefs if pat.fullmatch(h))
        if len(hits) != 1:
            raise SystemExit(f"{cid}: the cycle page for {cycle} links {len(hits)} files "
                             f"matching {pat.pattern}; the FAA changed the page")
        out[cid] = hits[0]
    return out
