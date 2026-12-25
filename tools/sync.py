#!/usr/bin/env python3
"""Keep the mirror on the NASR cycle in effect.

The FAA publishes a cycle every 28 days and lists the next one on its index
page about four weeks before it takes effect (0901 UTC on the effective date).
The mirror serves the cycle in effect, so the daily job switches on that day.

probe (every run: the index page, one cycle page, four one-byte GETs)
    1. Read the index page, pick the newest listed cycle already in effect.
    2. Read that cycle's page and find the four source links.
    3. Ask nfdc.faa.gov for each file's size and Last-Modified (a ranged GET:
       nfdc answers HEAD with 503 and sends no ETag).
    Compare with tools/upstream.json.

    same cycle, same files    -> exit 0, changed=false.
    no cycle in effect, or a  -> exit 2: the FAA changed its pages; a person
    link missing                 looks. The report job opens an issue.
    a new cycle, or a file's  -> changed=probe from --probe-only; the rebuild
    size or Last-Modified        runs.
    moved within the cycle

rebuild
    1. tools/build_data.py (in process, under its lock) into <work>/sync, from
       fresh downloads. Its guards stop the run on a new column, a new code
       the styles have no colour for, or a broken key.
    2. A new cycle republishes and archives all four collections: every row
       carries eff_date. Within a cycle (the FAA replaced a file, or --force),
       compare each collection's content hash (rows, with eff_date left out)
       with tools/build_report.json: a collection whose rows are unchanged
       keeps its files in the bucket; only its record of the check changes.
    3. For each changed collection, download the published GeoParquet and
       PMTiles, check each against its file:checksum in collection.json, and
       stage it under <collection>/versions/<previous label>/. Stage the new
       source zip under <collection>/sources/<new label>/ with them. The
       workflow writes this stage create-only, before any new file.
    4. tools/make_catalog.py with the new files and the archives, then
       tools/thumbnail.py if a chiitiler server is up (the previous thumbnails
       stay when it is not), then tools/make_catalog.py again for the
       thumbnail checksums.
    5. Stage the new GeoParquet and PMTiles under <work>/stage-data. The
       workflow uploads the create-only stage, then the data (--force), then
       the metadata.

    Two labels per collection, both in tools/upstream.json. `label` names the
    source zip's folder, sources/<label>/: the cycle date (2027-01-21), or,
    when the FAA replaces a file within a cycle, the cycle and the new
    Last-Modified (2027-01-21r20270102T0645Z). `data_label` names the served
    files, and is the key they are archived under, versions/<data_label>/,
    when they are replaced: the source label, or for files rebuilt from an
    unmoved source (--force after a converter change) the source label and
    the rebuild time (2026-12-24b20261230T1200Z). No upload ever overwrites an
    archived file.

    On a failure the generated catalog files, tools/build_report.json and
    tools/upstream.json are restored, so a retry sees the same change.

    python3 tools/sync.py --probe-only
    python3 tools/sync.py --work ../work [--force] [--dry-run]

In GitHub Actions it writes `changed=` to $GITHUB_OUTPUT: `false`, `probe`
(from --probe-only: run the rebuild), `metadata` (publish and commit metadata
only) or `true` (publish the create-only stage, data and metadata).
"""
from __future__ import annotations

import argparse
import datetime as dt
import email.utils
import hashlib
import json
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import build_data  # noqa: E402
import nasr  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
UPSTREAM = ROOT / "tools" / "upstream.json"
REPORT = ROOT / "tools" / "build_report.json"
CATALOG = ROOT / "catalog"
PUBLIC = "https://data.source.coop/portolan-mirrors/faa-nasr"


def now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0)


def stamp(t: dt.datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def probe(at: dt.datetime) -> dict:
    """What the FAA serves now."""
    cycles = nasr.listed_cycles(nasr.get(nasr.INDEX).decode("utf-8", "replace"))
    cycle = nasr.effective_cycle(cycles, at)
    page = nasr.get(nasr.cycle_page(cycle)).decode("utf-8", "replace")
    urls = nasr.source_urls(cycle, page)
    return {"cycle": cycle, "cycles_listed": cycles,
            "sources": {cid: {"url": u, **nasr.head(u)} for cid, u in urls.items()}}


def label_for(cycle: str, old_source: dict | None, new_source: dict) -> str:
    """The cycle date, or for a file replaced within the cycle the cycle and
    its new Last-Modified."""
    if not old_source or not old_source.get("label", "").startswith(cycle) \
            or old_source["url"] != new_source["url"]:
        return cycle
    lm = email.utils.parsedate_to_datetime(new_source["last_modified"])
    return f"{cycle}r{lm.astimezone(dt.timezone.utc).strftime('%Y%m%dT%H%MZ')}"


def data_label(source: dict) -> str:
    """The label of the files built from `source` (see the docstring)."""
    return source.get("data_label") or source["label"]


def assign_data_labels(old_sources: dict, new_sources: dict, changed: list[str],
                       synced: str) -> None:
    """Files that replace published ones get a data label of their own: the
    source label when the source is new (a new cycle, or a file the FAA
    replaced), or, when the source is the one already served (rebuilt from an
    unmoved source, --force), the source label and the time. A source label
    is used plain at most once, so no data label repeats."""
    for cid in changed:
        src = new_sources[cid]
        src["data_label"] = src["label"]
        if src["label"] == old_sources[cid]["label"]:
            stamp = synced[:16].replace("-", "").replace(":", "")
            src["data_label"] = f"{src['label']}b{stamp}Z"


def compare(old: dict, new: dict) -> list[str]:
    """The collections whose source file moved."""
    out = []
    for cid in nasr.COLLECTION_IDS:
        a, b = old["sources"][cid], new["sources"][cid]
        if (a["url"], a["size"], a["last_modified"]) != (b["url"], b["size"], b["last_modified"]):
            out.append(cid)
    return out


def output(**kv) -> None:
    gh = os.environ.get("GITHUB_OUTPUT")
    for k, v in kv.items():
        print(f"{k}={v}")
        if gh:
            with open(gh, "a") as f:
                f.write(f"{k}={v}\n")


def multihash(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return "1220" + h.hexdigest()


def generated_files() -> list[Path]:
    """The catalog files tools/make_catalog.py and tools/thumbnail.py write.
    The hand-written AGENTS.md guides are never touched by a rollback."""
    out = [CATALOG / "catalog.json", CATALOG / "README.md"]
    for cid in nasr.COLLECTION_IDS:
        d = CATALOG / cid
        out += [d / "collection.json", d / "README.md", d / "thumbnail.png"]
        out += sorted((d / "styles").glob("*.json")) if (d / "styles").exists() else []
    return [p for p in out if p.exists()]


def download(url: str, dest: Path) -> str | None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": nasr.USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=600) as r, dest.open("wb") as f:
            shutil.copyfileobj(r, f, 1 << 20)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            dest.unlink(missing_ok=True)
            return None
        raise
    return multihash(dest)


def archive_current(cid: str, label: str, stage: Path) -> list[str]:
    """Stage the published GeoParquet and PMTiles of `cid` under
    versions/<label>/, each checked against its file:checksum. A live file
    that differs stops the run: something wrote to the bucket that this job
    did not record (a retry of a failed run included, because a PMTiles
    rebuild is not byte-for-byte repeatable). Recover by hand."""
    coll = json.loads((CATALOG / cid / "collection.json").read_text())
    args = []
    for key in ("data", "pmtiles"):
        a = coll["assets"][key]
        rel = a["href"].removeprefix("./")
        dest = stage / cid / "versions" / label / rel
        live = download(f"{PUBLIC}/{cid}/{rel}", dest)
        if live != a["file:checksum"]:
            raise SystemExit(f"{cid}/{rel}: the bucket serves {live}, collection.json records "
                             f"{a['file:checksum']}. Something else wrote to the bucket, or an "
                             "earlier sync published and failed to commit. Stop and recover "
                             "by hand.")
        args += ["--archive", f"{cid}:{label}:{key}:{dest}"]
    return args


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--probe-only", action="store_true")
    ap.add_argument("--work", type=Path, default=ROOT.parent / "work")
    ap.add_argument("--force", action="store_true", help="rebuild even if no file changed")
    ap.add_argument("--dry-run", action="store_true", help="report and stop before building")
    args = ap.parse_args()
    if args.probe_only or args.dry_run:
        return sync_once(args)  # writes nothing
    with build_data.locked(args.work.resolve()):
        return sync_once(args)


def sync_once(args) -> int:
    old = json.loads(UPSTREAM.read_text())
    at = now()
    try:
        new = probe(at)
    except SystemExit as exc:
        print(f"the FAA pages no longer read as expected: {exc}", file=sys.stderr)
        output(changed="false")
        return 2
    moved = compare(old, new)
    print(json.dumps({"recorded_cycle": old["cycle"], "cycle": new["cycle"], "moved": moved},
                     indent=1))
    if new["cycle"] < old["cycle"]:
        print(f"the FAA's newest cycle in effect ({new['cycle']}) is older than the one "
              f"recorded ({old['cycle']}); a person looks", file=sys.stderr)
        output(changed="false")
        return 2
    data = bool(moved or args.force)
    if args.probe_only:
        output(changed="probe" if data else "false")
        return 0
    if not data:
        print("upstream unchanged; nothing to do")
        output(changed="false")
        return 0
    if args.dry_run:
        print(f"dry run: would rebuild {moved or 'every collection (--force)'} "
              f"for cycle {new['cycle']}")
        output(changed="false")
        return 0
    sources = {}
    for cid in nasr.COLLECTION_IDS:
        src = new["sources"][cid]
        same = cid not in moved and new["cycle"] == old["cycle"]
        sources[cid] = {**src, "label": old["sources"][cid]["label"] if same
                        else label_for(new["cycle"], old["sources"][cid], src)}
    t = stamp(at)
    candidate = {"cycle": new["cycle"], "cycles_listed": new["cycles_listed"],
                 "sources": sources, "checked": t, "synced": t}
    saved = {p: p.read_text() for p in (REPORT, UPSTREAM)}
    snapshot = {p: p.read_bytes() for p in generated_files()}
    try:
        return rebuild(args.work.resolve(), old, candidate)
    except BaseException:
        for path, text in saved.items():
            path.write_text(text)
        for path in generated_files():
            if path not in snapshot:
                path.unlink()
        for path, blob in snapshot.items():
            if not path.exists() or path.read_bytes() != blob:
                path.write_bytes(blob)
        print("sync failed: the generated catalog files, tools/build_report.json and "
              "tools/upstream.json restored", file=sys.stderr)
        raise


def rebuild(work: Path, old: dict, candidate: dict) -> int:
    old_report = json.loads(REPORT.read_text())
    # Into a work dir of its own, so a rebuild that changes nothing leaves the
    # files in <work>/publish (which match the catalog's checksums) alone.
    build = work / "sync"
    if (build / "publish").exists():
        shutil.rmtree(build / "publish")
    trial = build / "build_report.json"
    with build_data.locked(build):
        report = build_data.run(build, candidate, fresh=True, report_path=trial)
    if candidate["cycle"] != old["cycle"]:
        # Every row carries eff_date, so a new cycle changes every file.
        changed = list(nasr.COLLECTION_IDS)
    else:
        changed = [c for c in nasr.COLLECTION_IDS
                   if report[c]["row_hash"] != old_report[c]["row_hash"]]
    keep = [c for c in nasr.COLLECTION_IDS if c not in changed]
    # A kept collection goes on serving the files built before, and its
    # report entry (with the source those files came from) stays. Its probe
    # result is recorded, so the next run does not rebuild it again.
    for cid in keep:
        report[cid] = old_report[cid]
        candidate["sources"][cid]["label"] = old["sources"][cid]["label"]
        candidate["sources"][cid]["data_label"] = data_label(old["sources"][cid])
        shutil.rmtree(build / "publish" / cid)
    assign_data_labels(old["sources"], candidate["sources"], changed, candidate["synced"])
    if not changed:
        REPORT.write_text(json.dumps(old_report, indent=1, sort_keys=True) + "\n")
        UPSTREAM.write_text(json.dumps(candidate, indent=1) + "\n")
        print("rebuilt, same rows; recording the check, metadata only")
        subprocess.run([sys.executable, str(ROOT / "tools" / "make_catalog.py")], check=True)
        output(changed="metadata")
        return 0
    if keep:
        print(f"same rows, kept as served: {', '.join(keep)}")
    stage, data_stage = work / "stage-archive", work / "stage-data"
    for d in (stage, data_stage):
        if d.exists():
            shutil.rmtree(d)
    archive_args = []
    for cid in changed:
        archive_args += archive_current(cid, data_label(old["sources"][cid]), stage)
        label = candidate["sources"][cid]["label"]
        for f in sorted((build / "publish" / cid / "sources" / label).glob("*")):
            dest = stage / cid / "sources" / label / f.name
            dest.parent.mkdir(parents=True, exist_ok=True)
            os.link(f, dest)
    REPORT.write_text(json.dumps(report, indent=1, sort_keys=True, default=str) + "\n")
    UPSTREAM.write_text(json.dumps(candidate, indent=1) + "\n")
    # make_catalog reads sizes and checksums from the files it finds, and
    # keeps the recorded ones for the kept collections, which are not there.
    catalog = [sys.executable, str(ROOT / "tools" / "make_catalog.py"),
               "--data-dir", str(build / "publish")]
    subprocess.run(catalog + archive_args, check=True)
    thumb = subprocess.run([sys.executable, str(ROOT / "tools" / "thumbnail.py"),
                            "--data-dir", str(build / "publish"), "--only", ",".join(changed)])
    if thumb.returncode != 0:
        print("thumbnail render failed or no server; the previous thumbnails stay")
    subprocess.run(catalog, check=True)
    for cid in changed:
        for name in (f"{cid}.parquet", f"{cid}.pmtiles"):
            dest = data_stage / cid / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            os.link(build / "publish" / cid / name, dest)
    print(f"staged {', '.join(changed)}: archives and sources in {stage}, new files in "
          f"{data_stage}")
    print("upload them in this order, then commit and merge the metadata:\n"
          f"  python3 tools/upload_data.py --confirm --create-only --data-dir {stage}\n"
          f"  python3 tools/upload_data.py --confirm --force --data-dir {data_stage}")
    output(changed="true", collections=",".join(changed))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
