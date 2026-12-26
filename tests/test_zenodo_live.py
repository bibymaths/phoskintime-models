"""The Phase 3 and 4 gates on the real sandbox.zenodo.org: a test record of an invented run is drafted, published,
downloaded again by its DOI with the same sha256, and reproduced in a new venv from its uv.lock with empty caches.

Runs only with `-m live` and $ZENODO_SANDBOX_TOKEN (scopes deposit:write, deposit:actions); the community is
$PKTMODELS_SANDBOX_COMMUNITY (a sandbox community of its own, never the studies'), or none. It publishes one TEST RECORD
on the sandbox each time; nothing goes to zenodo.org.

    ZENODO_SANDBOX_TOKEN=... uv run --locked --extra dev pytest -m live tests/test_zenodo_live.py -s
"""
import hashlib, os, time, urllib.error
import pytest
from pktmodels import reproduce as RP, zenodo as Z
from tests.recordkit import reg, run  # noqa: F401 - reg is a fixture

pytestmark = [pytest.mark.live, pytest.mark.skipif(not os.environ.get("ZENODO_SANDBOX_TOKEN"),
                                                    reason="needs $ZENODO_SANDBOX_TOKEN")]


def test_a_sandbox_record_is_published_downloaded_and_reproduced(reg, tmp_path, monkeypatch):
    monkeypatch.setenv("PKTMODELS_CACHE", str(tmp_path / "empty-cache"))           # empty: the download is real
    run(reg)
    z, times = Z.Zenodo(True), {}
    t = time.perf_counter()
    entry = Z.draft("r1", z, community=os.environ.get("PKTMODELS_SANDBOX_COMMUNITY", ""), root=reg.root,
                    work=tmp_path / "work")
    done = Z.publish("r1", z, reg.root)
    times["draft_and_publish_s"] = round(time.perf_counter() - t, 1)
    doi = done["record"]["doi"]
    t = time.perf_counter()
    for wait in (0, 5, 10, 20, 40, 60):                                            # a new record takes a moment
        time.sleep(wait)
        try:
            zip_path, facts = Z.download_record(doi, cache=tmp_path / "download")
            break
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
    times["download_s"] = round(time.perf_counter() - t, 1)
    assert facts["sha256"] == entry["archive"]["sha256"] == hashlib.sha256(zip_path.read_bytes()).hexdigest()
    rep = RP.reproduce(doi, fresh_cache=True, root=reg.root, out=tmp_path / "reproduce")
    print(f"\nsandbox record {doi} ({done['record']['html']}): sha256 {facts['sha256']}; times {times}; "
          f"reproduce {rep['times']} ok={rep['ok']}")
    assert rep["ok"], rep["simulate"]
