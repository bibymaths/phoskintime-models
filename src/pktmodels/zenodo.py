"""Model records on Zenodo: drafts on zenodo.org, test records on sandbox.zenodo.org (docs/decisions.md, 2026-12-26).

    pkt-models zenodo draft <run id> --community ID [--sandbox]   # make or update the draft, upload the record's zip
    pkt-models zenodo publish <run id> --sandbox                 # sandbox only: zenodo.org records are the owner's
    pkt-models zenodo sync <run id> [--sandbox]                  # learn from Zenodo whether the owner published it

Modelled on phoskintime-studies' tools/zenodo.py (copied, not imported). The REST API is the one documented at
https://developers.zenodo.org: depositions at /api/deposit/depositions, the file PUT to the draft's bucket link, the
action publish, licences at /api/licenses/<id>. The token is $ZENODO_TOKEN (zenodo.org) or $ZENODO_SANDBOX_TOKEN
(sandbox), scopes deposit:write and deposit:actions. It goes in a Bearer header only, to https://<its host> only. A URL
of any other scheme or host is refused before anything is sent, and a redirect is never followed (urllib would copy
the header to the new location). The token is never printed, logged or written.

Downloading a published record (`download_record`, for `pkt-models reproduce`) needs no token and sends none.
The register of records is models/releases.json (zenodo.org; in git) and models/releases.sandbox.json (test records;
not in git), as in release.py.
"""
from __future__ import annotations

import hashlib
import html
import json
import os
import re
import time
import tomllib
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import date
from pathlib import Path

from . import licence as L
from . import register as R
from . import release as REL
from . import studies as SS
from .util import ROOT, sha256_file

HOSTS = {False: "zenodo.org", True: "sandbox.zenodo.org"}
TOKENS = {False: "ZENODO_TOKEN", True: "ZENODO_SANDBOX_TOKEN"}
COMMUNITY_ENV = "PKTMODELS_ZENODO_COMMUNITY"
DOI_PREFIXES = {"10.5281": "zenodo.org", "10.5072": "sandbox.zenodo.org"}
ZENODO_LICENCES = {"CC-BY-4.0": "cc-by-4.0", "CC0": "cc-zero"}
KEYWORDS = ["PhosKinTime", "phoskintime-model", "kinetic model", "ordinary differential equations", "SBML",
            "phosphorylation"]
USER_AGENT = "pkt-models (+https://github.com/bibymaths/phoskintime-models)"
REPO = "https://github.com/bibymaths/phoskintime-models"
TIMEOUT = 600
SHA_IN_DESCRIPTION = re.compile(r"sha256 <code>([0-9a-f]{64})</code>")
RECORD_FILE = re.compile(r"^(?P<run>[A-Za-z0-9][A-Za-z0-9_.-]*)-model-v(?P<n>[1-9][0-9]*)\.zip$")


class ZenodoError(RuntimeError):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never follow a redirect with the token: it becomes an HTTPError (3xx) that names the location."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, f"{msg}; redirect to {newurl} not followed", headers, fp)


class HttpsRedirectOnly(urllib.request.HTTPRedirectHandler):
    """For downloads without a token: follow a redirect only to an https URL."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urllib.parse.urlsplit(newurl).scheme != "https":
            raise urllib.error.HTTPError(req.full_url, code, f"redirect to {newurl} refused: not https", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _send(opener, url: str, *, method="GET", headers=None, data=None, retries=4):
    """opener.open with a neutral User-Agent; GET is retried on connection errors and 429/5xx answers."""
    req = urllib.request.Request(url, data=data, method=method, headers={"User-Agent": USER_AGENT, **(headers or {})})
    tries = retries if method == "GET" else 1
    for i in range(tries):
        try:
            return opener.open(req, timeout=TIMEOUT)
        except urllib.error.HTTPError as e:
            if i + 1 == tries or not (e.code == 429 or e.code >= 500):
                raise
            wait = float((e.headers or {}).get("Retry-After") or 5 * 2 ** i)
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if i + 1 == tries:
                raise
            wait = 5 * 2 ** i
        time.sleep(min(wait, 60))


class Zenodo:
    """The deposit API of one host, with that host's token."""

    def __init__(self, sandbox: bool, opener=None):
        self.sandbox = sandbox
        self.host = HOSTS[sandbox]
        self.base = f"https://{self.host}/api"
        token = os.environ.get(TOKENS[sandbox])
        if not token:
            raise ZenodoError(f"${TOKENS[sandbox]} is not set: a personal access token of {self.host} with the scopes "
                              "deposit:write and deposit:actions")
        self._auth = {"Authorization": f"Bearer {token}"}
        self._opener = opener or urllib.request.build_opener(NoRedirect)

    def __repr__(self):
        return f"Zenodo({self.host})"

    def url(self, url: str) -> str:
        """An API path ("/deposit/...") on this host, or an absolute URL that must be https://<this host>/."""
        u = urllib.parse.urlsplit(url)
        if not u.scheme and not u.netloc and url.startswith("/"):
            return self.base + url
        if u.scheme != "https" or (u.hostname or "").lower() != self.host or u.port not in (None, 443) or u.username:
            raise ZenodoError(f"refused: {url} is not https://{self.host}/ (the token is sent to {self.host} only)")
        return url

    def call(self, method: str, url: str, body=None, *, raw: bytes | None = None):
        url = self.url(url)
        headers, data = dict(self._auth), raw
        if body is not None:
            data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
        elif raw is not None:
            headers["Content-Type"] = "application/octet-stream"
        try:
            with _send(self._opener, url, method=method, headers=headers, data=data) as r:
                text = r.read()
                return json.loads(text) if text else {}
        except urllib.error.HTTPError as e:
            if 300 <= e.code < 400:
                where = e.headers.get("Location") if e.headers else None
                raise ZenodoError(f"{method} {url}: HTTP {e.code}, a redirect to {where}; not followed") from None
            detail = e.read().decode(errors="replace")[:800] if e.fp else ""
            raise ZenodoError(f"{method} {url}: HTTP {e.code}: {detail}") from None


# ---- what may be published -------------------------------------------------------------------------------------------
def studies_communities(host: str, root=ROOT) -> set[str]:
    """The communities phoskintime-studies indexes on this host, as far as the kit knows them without asking anyone: the
    index named by the data of registered runs, and the cached studies index."""
    found = set()
    for place in R.PLACES.values():
        for p in (Path(root) / place).glob("*/*/RUN_CARD.json"):
            ref = json.loads(p.read_text()).get("data_ref") or {}
            if ref.get("index_host") == host and ref.get("index_community"):
                found.add(ref["index_community"])
    cached = SS.cache_root() / f"index.{host}.json"
    if cached.is_file():
        c = (json.loads(cached.read_text()).get("source") or {}).get("community")
        if c:
            found.add(c)
    return found


def community_for(community: str | None, *, no_community: bool, sandbox: bool, skips_models: bool, root=ROOT) -> str:
    """The community a draft names (docs/decisions.md, 2026-12-26, answer 2): given, never a default."""
    host = HOSTS[sandbox]
    if no_community:
        if community:
            raise ZenodoError("--community and --no-community together")
        return ""
    community = community or os.environ.get(COMMUNITY_ENV) or ""
    if not community:
        raise ZenodoError(f"zenodo draft needs --community ID (or ${COMMUNITY_ENV}), or --no-community: there is no "
                          "default (docs/decisions.md)")
    studies = studies_communities(host, root)
    if sandbox:
        if community in studies:
            raise ZenodoError(f"{community} is the studies' sandbox community: a test record goes to a sandbox community "
                              "of its own (phoskintime-studies docs/publishing.md)")
        return community
    if skips_models:
        return community
    if community in studies:
        raise ZenodoError(f"{community} is the studies' community, whose index stops on any record that is not a study "
                          "version (docs/GAPS.md P-29). Pass --studies-index-skips-models once it skips model records, "
                          "or draft with --no-community and add the community on Zenodo later")
    raise ZenodoError(f"cannot tell whether {community} is the studies' community (no studies index names one here). The "
                      "owner chose the studies' community (docs/decisions.md), whose index stops on model records "
                      "(docs/GAPS.md P-29). Pass --studies-index-skips-models once it skips them, or draft with "
                      "--no-community and add the community on Zenodo later")


def publish_gate(run_id: str, *, sandbox: bool, root=ROOT) -> dict:
    """Refuse a record the licence or the data do not allow (docs/decisions.md, Phase 2). Returns the card."""
    _, card, _ = REL.find_run(run_id, root)
    key = card["study_key"]
    lic = L.load(key, root)                                           # LicenceError when there is none
    if not L.may_publish_values(lic):
        raise L.LicenceError(f"licences/{key}.toml: neither redistribute_data nor numeric_values_ok is true; a record "
                             "holds fitted curves derived from the data, so it is not published (the owner decides)")
    network = card.get("network")
    if isinstance(network, dict):                                     # the record holds the network by reference only
        R.check_network_licence({**network, "storage": "reference"}, lic, key, [])
    if not sandbox and REL.synthetic(card):
        raise ZenodoError(f"{run_id}: the run's data are invented or emulated; only a sandbox test record may hold it")
    return card


# ---- the deposit -----------------------------------------------------------------------------------------------------
def creators(model: dict) -> list[dict]:
    out = []
    for a in model["authors"]:
        c = {"name": a["name"]}
        if a.get("orcid"):
            c["orcid"] = a["orcid"].rstrip("/").rsplit("/", 1)[-1]
        out.append(c)
    return out


def related(model: dict) -> list[dict]:
    kinds = {"the study version": "dataset", "the paper": "publication-article", "the kit that made the record": "software"}
    return [{"identifier": r["identifier"], "relation": r["relation"], "scheme": r["scheme"],
             "resource_type": kinds.get(r.get("what", ""), "other")} for r in model["related_identifiers"]]


def description(model: dict, arc: dict, *, sandbox: bool) -> str:
    e = html.escape
    st = model["study"]
    src = (f"phoskintime-studies {e(st['study'])}" + (f" (doi:{e(st['doi'])})" if st["doi"] else "")
           if st["source"] == SS.SOURCE else f"the ChronosPTM study {e(st['study_key'])}"
           + (f" (paper doi:{e(st['doi'])})" if st["doi"] else ""))
    net = model["network"]
    parts = [
        f"<p>A PhosKinTime kinetic model (ordinary differential equations, SBML) fitted to {src}, registered in "
        f"phoskintime-models as run <code>{e(model['id'])}</code>. One record per registered run; it does not change.</p>",
        f"<p>Data: {'this record holds the study data in <code>bundle/</code>, under <code>DATA_LICENSE.md</code>.' if model['level'] == 'data' else 'this record holds no study data (no run bundle, no PEtab measurements, no observed points).'} "
        f"{e(model['level_reason'])}. The fitted parameters and curves are model output derived from the data, not "
        "measured values.</p>",
        "<p><code>simulate.py</code> simulates <code>model/model.xml</code> with phoskintime (pinned in "
        "<code>uv.lock</code>) and compares the result with <code>expected/</code>, within the tolerances in "
        "<code>expected/tolerances.json</code>. <code>pkt-models reproduce &lt;DOI&gt; --simulate</code> does this in a "
        "fresh environment. That the model reproduces does not validate it.</p>",
    ]
    if net["storage"] != "none":
        parts.append(f"<p>Network: by reference ({e(', '.join(net['licences']) or 'licences not recorded')}). Its edges "
                     "are not in this record's files; <code>RUN_CARD.json</code> holds their hashes. The SBML holds the "
                     "kinase-site reactions the fit used.</p>")
    parts.append(f"<p>Record <code>{e(arc['file'])}</code>, sha256 <code>{arc['sha256']}</code>. Format "
                 f"{e(model['format'])}; phoskintime {e(model['tools']['phoskintime'])}, phoskintime-models "
                 f"{e(model['tools']['phoskintime-models'])}. Made with {REPO}.</p>")
    if sandbox:
        parts.insert(0, "<p><b>Test record on sandbox.zenodo.org.</b>"
                     + (" The model is invented (built from priors, not fitted to any data)." if model["synthetic"] else "")
                     + "</p>")
    return "".join(parts)


def metadata(model: dict, arc: dict, community: str, *, sandbox: bool) -> dict:
    m = {
        "upload_type": "dataset",
        "publication_date": date.today().isoformat(),
        "title": model["title"],
        "creators": creators(model),
        "description": description(model, arc, sandbox=sandbox),
        "access_right": "open",
        "license": ZENODO_LICENCES[model["licence"]],
        "keywords": KEYWORDS,
        "related_identifiers": related(model),
        "version": model["version"],
        "language": "eng",
        "notes": f"MODEL.toml format {model['format']}; level {model['level']!r}.",
        "prereserve_doi": True,
    }
    if community:
        m["communities"] = [{"identifier": community}]
    if sandbox:
        m["title"] = "TEST RECORD (sandbox) " + m["title"]
    return m


def _state(dep: dict) -> str:
    return "published" if dep.get("submitted") else "draft"


def sync(run_id: str, z: Zenodo, root=ROOT) -> dict:
    entry = REL.release_entry(run_id, z.host, root)
    if not entry:
        raise ZenodoError(f"{run_id}: no record on {z.host} in the register")
    dep = z.call("GET", f"/deposit/depositions/{entry['record']['id']}")
    if dep.get("state") == "error":
        raise ZenodoError(f"{run_id}: deposition {entry['record']['id']} on {z.host} is in state 'error'")
    rec = dict(entry["record"])
    if dep.get("submitted"):
        rec.update(state="published", doi=dep.get("doi") or rec.get("doi", ""), record_id=dep.get("record_id", rec["id"]))
    if rec != entry["record"]:
        REL.record_release(run_id, {**{k: v for k, v in entry.items() if k not in ("run_id", "study_key")}, "record": rec},
                           root)
        entry = REL.release_entry(run_id, z.host, root)
    return entry


def draft(run_id: str, z: Zenodo, *, community: str, record=None, root=ROOT, work=None) -> dict:
    """Make (or bring up to date) the draft of a run's record. Returns the register entry."""
    root = Path(root)
    publish_gate(run_id, sandbox=z.sandbox, root=root)
    work = Path(work or root / "work" / "records")
    folder = Path(record) if record else work / run_id
    if not (folder / "MODEL.toml").is_file():
        REL.release_model(run_id, folder, root=root)
    errs = REL.verify_record(folder, root)
    if errs:
        raise ZenodoError(f"{folder}: not the registered run's record, or changed: " + "; ".join(errs[:5]))
    model = tomllib.loads((folder / "MODEL.toml").read_text())
    arc = REL.archive(folder, work / REL.archive_name(run_id))
    entry = REL.release_entry(run_id, z.host, root)
    if entry:
        entry = sync(run_id, z, root)
        if entry["record"]["state"] == "published":
            raise ZenodoError(f"{run_id} is published on {z.host} ({entry['record'].get('doi')}): a record does not "
                              "change; a new fit is a new run and a new record")
    dep = z.call("GET", f"/deposit/depositions/{entry['record']['id']}") if entry else z.call("POST", "/deposit/depositions", {})
    z.call("GET", f"/licenses/{ZENODO_LICENCES[model['licence']]}")      # fails loudly when Zenodo has no such id
    meta = metadata(model, arc, community, sandbox=z.sandbox)
    if (dep.get("metadata") or {}).get("prereserve_doi", {}).get("doi"):
        meta.pop("prereserve_doi")
    dep = z.call("PUT", f"/deposit/depositions/{dep['id']}", {"metadata": meta})
    files = {f["filename"]: f for f in z.call("GET", f"/deposit/depositions/{dep['id']}/files")}
    have = files.get(arc["file"])
    if not have or have.get("checksum") != arc["md5"] or len(files) != 1:
        for f in files.values():
            z.call("DELETE", f"/deposit/depositions/{dep['id']}/files/{f['id']}")
        payload = (work / arc["file"]).read_bytes()
        if hashlib.sha256(payload).hexdigest() != arc["sha256"]:
            raise ZenodoError(f"{arc['file']} changed after it was written; run the draft again")
        up = z.call("PUT", f"{dep['links']['bucket']}/{arc['file']}", raw=payload)
        if up.get("checksum") != f"md5:{arc['md5']}":
            raise ZenodoError(f"{arc['file']}: Zenodo has checksum {up.get('checksum')}, the zip has md5 {arc['md5']}")
    doi = ((dep.get("metadata") or {}).get("prereserve_doi") or {}).get("doi", "")
    REL.record_release(run_id, {
        "card_sha256": model["run"]["card_sha256"], "files_sha256": sha256_file(folder / REL.FILES), "archive": arc,
        "level": model["level"], "synthetic": model["synthetic"],
        "record": {"host": z.host, "id": dep["id"], "doi": doi, "state": _state(dep), "html": dep["links"].get("html", ""),
                   "community": community}}, root)
    return REL.release_entry(run_id, z.host, root)


def publish(run_id: str, z: Zenodo, root=ROOT) -> dict:
    if not z.sandbox:
        raise ZenodoError("zenodo.org records are published by the owner on the draft's web page, not by this tool")
    entry = REL.release_entry(run_id, z.host, root)
    if not entry:
        raise ZenodoError(f"{run_id}: no sandbox draft; run `pkt-models zenodo draft {run_id} --sandbox` first")
    r = z.call("POST", f"/deposit/depositions/{entry['record']['id']}/actions/publish")
    rec = {**entry["record"], "state": "published", "doi": r.get("doi") or entry["record"]["doi"],
           "record_id": r.get("record_id", entry["record"]["id"]), "html": (r.get("links") or {}).get("html", entry["record"]["html"])}
    REL.record_release(run_id, {**{k: v for k, v in entry.items() if k not in ("run_id", "study_key")}, "record": rec}, root)
    return REL.release_entry(run_id, z.host, root)


# ---- a published record, without a token ----------------------------------------------------------------------------
def parse_doi(ref: str) -> tuple[str, str] | None:
    """(host, record id) of a Zenodo DOI (10.5281/zenodo.N, 10.5072/zenodo.N for the sandbox), or None."""
    m = re.fullmatch(r"(?:https?://(?:dx\.)?doi\.org/|doi:)?(10\.5281|10\.5072)/zenodo\.([0-9]+)", ref.strip(), re.I)
    return (DOI_PREFIXES[m.group(1)], m.group(2)) if m else None


def _files(rec: dict) -> list[dict]:
    files = rec.get("files") or []
    if isinstance(files, dict):                                        # the newer form: {"entries": {key: {...}}}
        files = list((files.get("entries") or {}).values())
    return [{"key": f.get("key") or f.get("filename"), "checksum": f.get("checksum", ""), "size": f.get("size"),
             "url": (f.get("links") or {}).get("self") or (f.get("links") or {}).get("content")} for f in files]


def download_record(ref: str, *, cache=None, opener=None) -> tuple[Path, dict]:
    """Download a published record's zip (no token) and check it: one `<run>-model-v<n>.zip`, the md5 Zenodo gives,
    and the sha256 the record's description names. Returns (zip, facts)."""
    hit = parse_doi(ref)
    if not hit:
        raise ZenodoError(f"{ref}: not a Zenodo DOI (10.5281/zenodo.N or, for the sandbox, 10.5072/zenodo.N)")
    host, recid = hit
    opener = opener or urllib.request.build_opener(HttpsRedirectOnly)
    with _send(opener, f"https://{host}/api/records/{recid}", headers={"Accept": "application/json"}) as r:
        rec = json.loads(r.read())
    files = [f for f in _files(rec) if f["key"] and RECORD_FILE.match(f["key"])]
    if len(files) != 1:
        raise ZenodoError(f"{ref}: {len(files)} files named <run>-model-v<n>.zip in the record; a model record has one")
    f = files[0]
    shas = SHA_IN_DESCRIPTION.findall((rec.get("metadata") or {}).get("description", ""))
    if len(set(shas)) != 1:
        raise ZenodoError(f"{ref}: the description names {len(set(shas))} sha256 values; a model record names one")
    url = f["url"] or f"https://{host}/api/records/{recid}/files/{f['key']}/content"
    u = urllib.parse.urlsplit(url)
    if u.scheme != "https" or (u.hostname or "").lower() != host:
        raise ZenodoError(f"{ref}: the file link {url} is not on https://{host}/")
    target = Path(cache or SS.cache_root()) / "records" / host / recid / f["key"]
    if not (target.is_file() and sha256_file(target) == shas[0]):
        target.parent.mkdir(parents=True, exist_ok=True)
        part = target.with_name(f".part-{target.name}")
        with _send(opener, url) as r, open(part, "wb") as out:
            while chunk := r.read(1 << 20):
                out.write(chunk)
        md5 = hashlib.md5(part.read_bytes()).hexdigest()
        if f["checksum"] and f["checksum"] != f"md5:{md5}":
            part.unlink()
            raise ZenodoError(f"{ref}: {f['key']} has md5 {md5}; Zenodo gives {f['checksum']}")
        sha = sha256_file(part)
        if sha != shas[0]:
            part.unlink()
            raise ZenodoError(f"{ref}: {f['key']} has sha256 {sha}; the record's description names {shas[0]}")
        part.replace(target)
    return target, {"host": host, "record_id": recid, "doi": rec.get("doi") or ref, "file": f["key"], "sha256": shas[0],
                    "title": (rec.get("metadata") or {}).get("title", "")}


def unpack_record(zip_path, out) -> Path:
    """The record folder from its zip: every entry under one `<run id>/`, no `..`, absolute paths, links or folders."""
    out = Path(out)
    with zipfile.ZipFile(zip_path) as z:
        infos = z.infolist()
        tops = {i.filename.split("/", 1)[0] for i in infos}
        if len(tops) != 1:
            raise ZenodoError(f"{zip_path}: entries under {len(tops)} top folders; a record has one")
        top = tops.pop()
        for i in infos:
            n = i.filename
            mode = (i.external_attr >> 16) & 0o170000
            if (n.startswith("/") or "\\" in n or ".." in n.split("/") or n.endswith("/") or mode not in (0, 0o100000)
                    or not n.startswith(f"{top}/")):
                raise ZenodoError(f"{zip_path}: unsafe entry {n!r}; nothing was unpacked")
        folder = out / top
        if folder.exists() and any(folder.iterdir()):
            raise FileExistsError(f"{folder} is not empty")
        for i in infos:
            target = out / i.filename
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(z.read(i))
    return folder
