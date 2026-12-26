"""`pkt-models zenodo`: drafts, sandbox publishing and downloads, against an in-memory Zenodo (no network).

FakeZenodo answers the deposit and records API the way https://developers.zenodo.org documents it, through urllib's own
Request objects, so the URLs, methods, headers and bodies the client sends are the real ones. The runs are invented
(tests/recordkit.py). The real sandbox is exercised only by tests/test_zenodo_live.py (`pytest -m live`)."""
import hashlib, io, json, re, urllib.error, urllib.parse, urllib.request, zipfile
from pathlib import Path
import pytest
from pktmodels import cli, licence, release as REL, zenodo as Z
from tests.recordkit import reg, released, run  # noqa: F401 - reg is a fixture

TOKEN = "tok-NOT-A-REAL-TOKEN-7f3c"


class Answer(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


class FakeZenodo:
    """One Zenodo host in memory. `requests`: (method, url, the Authorization header) of every request it got."""

    def __init__(self, host="sandbox.zenodo.org", bucket_host=None):
        self.host, self.bucket_host = host, bucket_host or host
        self.requests, self.deps, self.buckets, self.records, self.n = [], {}, {}, {}, 100
        self.prefix = "10.5072" if host.startswith("sandbox") else "10.5281"

    def _err(self, url, code, text=""):
        raise urllib.error.HTTPError(url, code, text, {}, io.BytesIO(text.encode()))

    def open(self, req, timeout=None):
        url, method = req.full_url, req.get_method()
        auth = req.get_header("Authorization")
        self.requests.append((method, url, auth))
        u = urllib.parse.urlsplit(url)
        assert u.scheme == "https"
        if u.hostname != self.host:
            self._err(url, 404, f"not this host ({self.host})")
        path = u.path
        if path.startswith("/api/records/"):                     # the public records API: no token
            parts = path.split("/")
            rec = self.records.get(parts[3]) or self._err(url, 404)
            if len(parts) == 4:
                return Answer(json.dumps(rec["json"]).encode())
            return Answer(rec["bytes"][parts[5]])
        if auth != f"Bearer {TOKEN}":
            self._err(url, 401, "no token")
        body = json.loads(req.data) if req.data and req.get_header("Content-type") == "application/json" else req.data
        if method == "POST" and path == "/api/deposit/depositions":
            self.n += 1
            i = self.n
            self.deps[i] = {"id": i, "metadata": {}, "submitted": False, "state": "unsubmitted",
                            "links": {"bucket": f"https://{self.bucket_host}/api/files/b{i}",
                                      "html": f"https://{self.host}/deposit/{i}"}}
            self.buckets[f"b{i}"] = {}
            return Answer(json.dumps(self.deps[i]).encode())
        if path.startswith("/api/licenses/"):
            return Answer(b'{"id": "cc-by-4.0"}')
        m = re.fullmatch(r"/api/deposit/depositions/(\d+)(/files(?:/(\w+))?|/actions/publish)?", path)
        if m:
            dep = self.deps[int(m.group(1))]
            bucket = self.buckets[f"b{dep['id']}"]
            if m.group(2) is None and method == "GET":
                return Answer(json.dumps(dep).encode())
            if m.group(2) is None and method == "PUT":
                if dep["submitted"]:
                    self._err(url, 400, "published")
                meta = body["metadata"]
                old = dep["metadata"].get("prereserve_doi")
                if meta.get("prereserve_doi") is True or old:
                    meta["prereserve_doi"] = old or {"doi": f"{self.prefix}/zenodo.{dep['id']}", "recid": dep["id"]}
                dep["metadata"] = meta
                return Answer(json.dumps(dep).encode())
            if m.group(2) == "/files" and method == "GET":
                return Answer(json.dumps([{"id": f"f{k}", "filename": k, "checksum": hashlib.md5(v).hexdigest()}
                                          for k, v in bucket.items()]).encode())
            if m.group(3) and method == "DELETE":
                bucket.pop(m.group(3)[1:])
                return Answer(b"")
            if m.group(2) == "/actions/publish":
                dep.update(submitted=True, state="done", doi=dep["metadata"]["prereserve_doi"]["doi"], record_id=dep["id"])
                self.records[str(dep["id"])] = {"bytes": dict(bucket), "json": {
                    "id": dep["id"], "doi": dep["doi"], "metadata": {k: dep["metadata"][k] for k in ("title", "description")},
                    "files": [{"key": k, "size": len(v), "checksum": f"md5:{hashlib.md5(v).hexdigest()}",
                               "links": {"self": f"https://{self.host}/api/records/{dep['id']}/files/{k}/content"}}
                              for k, v in bucket.items()]}}
                return Answer(json.dumps({"doi": dep["doi"], "record_id": dep["id"],
                                          "links": {"html": f"https://{self.host}/records/{dep['id']}"}}).encode())
        m = re.fullmatch(r"/api/files/(b\d+)/(.+)", path)
        if m and method == "PUT":
            self.buckets[m.group(1)][m.group(2)] = req.data
            return Answer(json.dumps({"key": m.group(2), "checksum": f"md5:{hashlib.md5(req.data).hexdigest()}"}).encode())
        self._err(url, 404, f"{method} {path}")


@pytest.fixture
def token(monkeypatch):
    monkeypatch.setenv("ZENODO_SANDBOX_TOKEN", TOKEN)
    monkeypatch.setenv("ZENODO_TOKEN", TOKEN)
    monkeypatch.delenv("PKTMODELS_ZENODO_COMMUNITY", raising=False)


def sandbox_draft(reg, tmp_path, fake=None, run_id="r1"):
    fake = fake or FakeZenodo()
    z = Z.Zenodo(True, opener=fake)
    return Z.draft(run_id, z, community="pkt-models-tests", root=reg.root, work=tmp_path / "work"), fake, z


def _no_token_anywhere(*folders):
    for folder in folders:
        for p in Path(folder).rglob("*"):
            if p.is_file():
                assert TOKEN.encode() not in p.read_bytes(), p


# ---- drafts ---------------------------------------------------------------------------------------------------------
def test_a_sandbox_draft_uploads_the_record_and_registers_it(reg, tmp_path, token, capsys):
    run(reg)
    entry, fake, _ = sandbox_draft(reg, tmp_path)
    rec = entry["record"]
    assert rec["host"] == "sandbox.zenodo.org" and rec["state"] == "draft" and rec["doi"] == "10.5072/zenodo.101"
    dep = fake.deps[101]
    meta = dep["metadata"]
    assert meta["title"].startswith("TEST RECORD (sandbox) PhosKinTime model r1") and "phoskintime-model" in meta["keywords"]
    assert meta["communities"] == [{"identifier": "pkt-models-tests"}] and meta["license"] == "cc-by-4.0"
    assert f"sha256 <code>{entry['archive']['sha256']}</code>" in meta["description"]
    assert "invented" in meta["description"] and "no study data" in meta["description"]
    (name, payload), = fake.buckets["b101"].items()
    assert name == "r1-model-v1.zip" and hashlib.sha256(payload).hexdigest() == entry["archive"]["sha256"]
    assert all(auth == f"Bearer {TOKEN}" and url.startswith("https://sandbox.zenodo.org/") for _, url, auth in fake.requests)
    place = reg.root / "private" / "models"                                     # the run is registered private
    assert (place / "releases.sandbox.json").is_file() and not (place / "releases.json").exists()
    record, arc = tmp_path / "work" / "r1", tmp_path / "work" / "r1-model-v1.zip"
    assert REL.verify_release("r1", record, arc, reg.root) == ([], [])
    out = capsys.readouterr()
    assert TOKEN not in out.out + out.err
    _no_token_anywhere(reg.root, tmp_path / "work")


def test_a_second_draft_keeps_the_deposition_and_the_upload(reg, tmp_path, token):
    run(reg)
    first, fake, z = sandbox_draft(reg, tmp_path)
    n = len(fake.requests)
    again = Z.draft("r1", z, community="pkt-models-tests", root=reg.root, work=tmp_path / "work")
    assert again["record"]["id"] == first["record"]["id"] and again["record"]["doi"] == first["record"]["doi"]
    later = fake.requests[n:]
    assert not any(m == "POST" for m, _, _ in later) and not any("/api/files/" in u for _, u, _ in later)


def test_publishing_is_for_the_sandbox_and_a_published_record_does_not_change(reg, tmp_path, token):
    run(reg)
    _, fake, z = sandbox_draft(reg, tmp_path)
    with pytest.raises(Z.ZenodoError, match="published by the owner"):
        Z.publish("r1", Z.Zenodo(False, opener=FakeZenodo("zenodo.org")), reg.root)
    done = Z.publish("r1", z, reg.root)
    assert done["record"]["state"] == "published" and done["record"]["doi"] == "10.5072/zenodo.101"
    with pytest.raises(Z.ZenodoError, match="a record does not change"):
        Z.draft("r1", z, community="pkt-models-tests", root=reg.root, work=tmp_path / "work")


def test_sync_learns_that_the_owner_published_the_draft(reg, tmp_path, token):
    run(reg, ref={"data_origin": "paper"})
    fake = FakeZenodo("zenodo.org")
    z = Z.Zenodo(False, opener=fake)
    entry = Z.draft("r1", z, community="the-studies", root=reg.root, work=tmp_path / "work")
    assert entry["record"]["doi"] == "10.5281/zenodo.101" and not fake.deps[101]["metadata"]["title"].startswith("TEST")
    assert (reg.root / "private" / "models" / "releases.json").is_file()
    fake.deps[101].update(submitted=True, doi="10.5281/zenodo.101", record_id=101)    # the owner, on the web page
    assert Z.sync("r1", z, reg.root)["record"]["state"] == "published"
    assert REL.verify_registered_releases(reg.root) == []


# ---- downloads ------------------------------------------------------------------------------------------------------
def test_a_published_record_downloads_with_the_same_sha256_and_without_a_token(reg, tmp_path, token):
    run(reg)
    entry, fake, z = sandbox_draft(reg, tmp_path)
    Z.publish("r1", z, reg.root)
    n = len(fake.requests)
    zip_path, facts = Z.download_record("https://doi.org/10.5072/zenodo.101", cache=tmp_path / "cache", opener=fake)
    assert facts["sha256"] == entry["archive"]["sha256"] == hashlib.sha256(zip_path.read_bytes()).hexdigest()
    assert all(auth is None for _, _, auth in fake.requests[n:])                  # no token to a download
    folder = Z.unpack_record(zip_path, tmp_path / "got")
    assert folder.name == "r1" and REL.verify_record(folder, reg.root, registry=False) == []


def test_a_download_whose_bytes_are_not_the_described_ones_is_refused(reg, tmp_path, token):
    run(reg)
    _, fake, z = sandbox_draft(reg, tmp_path)
    Z.publish("r1", z, reg.root)
    rec = fake.records["101"]
    good = rec["json"]["metadata"]["description"]
    rec["json"]["metadata"]["description"] = re.sub(r"sha256 <code>[0-9a-f]{64}</code>", "sha256 <code>" + "0" * 64 + "</code>", good)
    with pytest.raises(Z.ZenodoError, match="the record's description names"):
        Z.download_record("10.5072/zenodo.101", cache=tmp_path / "c1", opener=fake)
    rec["json"]["metadata"]["description"] = good
    rec["json"]["files"][0]["checksum"] = "md5:" + "0" * 32
    with pytest.raises(Z.ZenodoError, match="Zenodo gives md5:0000"):
        Z.download_record("10.5072/zenodo.101", cache=tmp_path / "c2", opener=fake)
    assert not list((tmp_path / "c2").rglob("*.zip"))
    with pytest.raises(Z.ZenodoError, match="not a Zenodo DOI"):
        Z.download_record("10.1234/other.5", cache=tmp_path / "c3", opener=fake)


def test_an_unsafe_record_zip_is_not_unpacked(tmp_path):
    for name in ("r1/../evil.txt", "/abs.txt", "r1\\x.txt", "other/x.txt"):
        z = tmp_path / f"{abs(hash(name))}.zip"
        with zipfile.ZipFile(z, "w") as w:
            w.writestr("r1/MODEL.toml", "x")
            w.writestr(name, "x")
        with pytest.raises(Z.ZenodoError):
            Z.unpack_record(z, tmp_path / f"out{abs(hash(name))}")
        assert not (tmp_path / f"out{abs(hash(name))}").exists()


# ---- the token ------------------------------------------------------------------------------------------------------
def test_the_token_goes_to_its_own_host_only(reg, tmp_path, token):
    z = Z.Zenodo(True, opener=FakeZenodo())
    for bad in ("https://evil.example/api/x", "http://sandbox.zenodo.org/api/x", "https://sandbox.zenodo.org.evil.example/",
                "https://user@sandbox.zenodo.org/api/x", "https://sandbox.zenodo.org:8443/api/x", "https://zenodo.org/api/x"):
        with pytest.raises(Z.ZenodoError, match="the token is sent to sandbox.zenodo.org only"):
            z.url(bad)
    assert TOKEN not in repr(z)
    run(reg)
    fake = FakeZenodo(bucket_host="files.evil.example")                          # a bucket link on another host
    with pytest.raises(Z.ZenodoError, match="refused"):
        sandbox_draft(reg, tmp_path, fake)
    assert not any("evil" in url for _, url, _ in fake.requests)


def test_a_redirect_is_not_followed_with_the_token(token):
    handlers = Z.Zenodo(True)._opener.handlers
    assert any(isinstance(h, Z.NoRedirect) for h in handlers)
    assert not any(type(h) is urllib.request.HTTPRedirectHandler for h in handlers)
    req = urllib.request.Request("https://sandbox.zenodo.org/api/deposit/depositions")
    with pytest.raises(urllib.error.HTTPError, match="not followed"):
        Z.NoRedirect().redirect_request(req, None, 302, "Found", {}, "https://elsewhere.example/")
    with pytest.raises(urllib.error.HTTPError, match="not https"):
        Z.HttpsRedirectOnly().redirect_request(req, None, 302, "Found", {}, "http://zenodo.org/x")


def test_without_a_token_nothing_is_sent(monkeypatch):
    monkeypatch.delenv("ZENODO_SANDBOX_TOKEN", raising=False)
    fake = FakeZenodo()
    with pytest.raises(Z.ZenodoError, match=r"\$ZENODO_SANDBOX_TOKEN is not set"):
        Z.Zenodo(True, opener=fake)
    assert fake.requests == []


# ---- what may be published ------------------------------------------------------------------------------------------
def test_zenodo_org_takes_no_invented_run_and_the_licence_decides_on_both_hosts(reg, tmp_path, token):
    run(reg)
    with pytest.raises(Z.ZenodoError, match="invented or emulated"):
        Z.draft("r1", Z.Zenodo(False, opener=FakeZenodo("zenodo.org")), community="c", root=reg.root, work=tmp_path / "w")
    reg.record(ok="false")
    with pytest.raises(licence.LicenceError, match="neither redistribute_data nor numeric_values_ok"):
        sandbox_draft(reg, tmp_path)


def test_a_non_commercial_network_needs_the_owners_key(reg, tmp_path, token):
    run(reg, terms={"licences": ["CC BY-NC-SA 3.0"], "non_commercial": True, "no_redistribution": False})
    with pytest.raises(licence.LicenceError, match="accepts_non_commercial_network"):
        sandbox_draft(reg, tmp_path)
    reg.record(more="accepts_non_commercial_network = true\n")
    entry, _, _ = sandbox_draft(reg, tmp_path)
    assert entry["record"]["state"] == "draft"


def test_the_community_has_no_default_and_the_studies_one_waits_for_their_index(reg, tmp_path, monkeypatch):
    monkeypatch.delenv("PKTMODELS_ZENODO_COMMUNITY", raising=False)
    monkeypatch.setenv("PKTMODELS_CACHE", str(tmp_path / "cache"))
    with pytest.raises(Z.ZenodoError, match="there is no default"):
        Z.community_for(None, no_community=False, sandbox=True, skips_models=False, root=reg.root)
    assert Z.community_for(None, no_community=True, sandbox=False, skips_models=False, root=reg.root) == ""
    monkeypatch.setenv("PKTMODELS_ZENODO_COMMUNITY", "from-env")
    assert Z.community_for(None, no_community=False, sandbox=True, skips_models=False, root=reg.root) == "from-env"
    with pytest.raises(Z.ZenodoError, match="cannot tell whether c1 is the studies' community"):
        Z.community_for("c1", no_community=False, sandbox=False, skips_models=False, root=reg.root)
    (tmp_path / "cache").mkdir()
    (tmp_path / "cache" / "index.zenodo.org.json").write_text(json.dumps({"source": {"community": "studies"}}))
    (tmp_path / "cache" / "index.sandbox.zenodo.org.json").write_text(json.dumps({"source": {"community": "studies-test"}}))
    with pytest.raises(Z.ZenodoError, match="is the studies' community, whose index stops on any record"):
        Z.community_for("studies", no_community=False, sandbox=False, skips_models=False, root=reg.root)
    assert Z.community_for("studies", no_community=False, sandbox=False, skips_models=True, root=reg.root) == "studies"
    with pytest.raises(Z.ZenodoError, match="a sandbox community of its own"):
        Z.community_for("studies-test", no_community=False, sandbox=True, skips_models=True, root=reg.root)


def test_the_cli_refuses_to_publish_on_zenodo_org_and_needs_a_token(reg, tmp_path, monkeypatch, capsys, token):
    run(reg)
    monkeypatch.setattr(cli, "ROOT", reg.root)
    assert cli.main(["zenodo", "publish", "r1"]) == 1
    assert "published by the owner" in capsys.readouterr().err
    monkeypatch.delenv("ZENODO_SANDBOX_TOKEN")
    assert cli.main(["zenodo", "draft", "r1", "--sandbox", "--community", "x"]) == 1
    err = capsys.readouterr().err
    assert "ZENODO_SANDBOX_TOKEN is not set" in err and TOKEN not in err
