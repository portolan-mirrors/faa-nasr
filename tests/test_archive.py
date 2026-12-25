#!/usr/bin/env python3
"""Gates for the two steps that protect earlier versions: the create-only
upload (tools/upload_data.py create_only_all) never replaces an object, and
the sync's archive step (tools/sync.py archive_current) refuses a live file
that is not the one collection.json records. Offline: S3 and HTTP are stubs.

    python3 tests/test_archive.py
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import sys
import tempfile
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

failures: list[str] = []


def expect(cond: bool, msg: str) -> None:
    if not cond:
        failures.append(msg)
        print(f"FAIL  {msg}")


try:
    from botocore.exceptions import ClientError
except ImportError:
    print("skip  botocore is not installed")
    raise SystemExit(0)

import upload_data  # noqa: E402
import sync  # noqa: E402


class Body:
    def __init__(self, data: bytes):
        self.data = data

    def iter_chunks(self, n: int):
        yield self.data


class S3:
    """put_object honours IfNoneMatch='*' like S3; `error` forces another code."""

    def __init__(self, objects: dict, error: str | None = None):
        self.objects, self.error, self.puts = objects, error, []

    def put_object(self, Bucket, Key, Body, ContentType, IfNoneMatch=None):
        self.puts.append((Key, IfNoneMatch))
        if self.error:
            raise ClientError({"Error": {"Code": self.error}}, "PutObject")
        if IfNoneMatch == "*" and Key in self.objects:
            raise ClientError({"Error": {"Code": "PreconditionFailed"}}, "PutObject")
        self.objects[Key] = Body.read()

    def get_object(self, Bucket, Key):
        return {"Body": Body(self.objects[Key])}


def session(s3: S3):
    return types.SimpleNamespace(client=lambda name: s3)


with tempfile.TemporaryDirectory() as tmp:
    f = Path(tmp) / "a.parquet"
    f.write_bytes(b"version one")
    up = types.SimpleNamespace(local=f, key="c/versions/x/a.parquet",
                               content_type="application/vnd.apache.parquet")
    quiet = contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO())

    def run(s3: S3) -> list[str]:
        with quiet[0], quiet[1]:
            return upload_data.create_only_all(session(s3), "bucket", [up])

    s3 = S3({})
    expect(run(s3) == [] and s3.objects[up.key] == b"version one", "a new key must be written")
    expect(s3.puts == [(up.key, "*")], "the write must carry IfNoneMatch='*'")
    expect(run(S3({up.key: b"version one"})) == [], "an existing key with the same bytes passes")
    other = S3({up.key: b"something else"})
    expect(run(other) == [up.key] and other.objects[up.key] == b"something else",
           "an existing key with other bytes must fail and stay unchanged")
    expect(run(S3({}, error="AccessDenied")) == [up.key], "another client error must fail")

    # archive_current: the live file must match collection.json.
    cat = Path(tmp) / "catalog"
    (cat / "c").mkdir(parents=True)
    data, tiles = b"parquet bytes", b"pmtiles bytes"
    mh = {k: "1220" + hashlib.sha256(v).hexdigest() for k, v in (("d", data), ("t", tiles))}
    (cat / "c" / "collection.json").write_text(json.dumps({"assets": {
        "data": {"href": "./c.parquet", "file:checksum": mh["d"]},
        "pmtiles": {"href": "./c.pmtiles", "file:checksum": mh["t"]}}}))
    served = {"c/c.parquet": data, "c/c.pmtiles": tiles}

    def fake_download(url: str, dest: Path):
        body = served.get(url.removeprefix(sync.PUBLIC + "/"))
        if body is None:
            return None
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(body)
        return "1220" + hashlib.sha256(body).hexdigest()

    saved = sync.CATALOG, sync.download
    sync.CATALOG, sync.download = cat, fake_download
    try:
        stage = Path(tmp) / "stage"
        args = sync.archive_current("c", "2026-11-26", stage)
        expect(args == ["--archive", f"c:2026-11-26:data:{stage}/c/versions/2026-11-26/c.parquet",
                        "--archive", f"c:2026-11-26:pmtiles:{stage}/c/versions/2026-11-26/c.pmtiles"],
               f"archive_current arguments {args}")
        expect((stage / "c/versions/2026-11-26/c.parquet").read_bytes() == data,
               "the archive must hold the served bytes")
        for key, bad in (("c/c.parquet", b"changed"), ("c/c.pmtiles", None)):
            served_bad = dict(served)
            if bad is None:
                served_bad.pop(key)
            else:
                served_bad[key] = bad
            served, keep = served_bad, served
            try:
                with quiet[0], quiet[1]:
                    sync.archive_current("c", "L", Path(tmp) / "stage2")
                expect(False, f"archive_current accepted {key} that differs from the record")
            except SystemExit:
                pass
            served = keep
    finally:
        sync.CATALOG, sync.download = saved

if failures:
    raise SystemExit(1)
print("archive gates passed")
