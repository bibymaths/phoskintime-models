"""pkt-models: study pack -> (ChronosPTM) -> fetch -> build -> (phoskintime fit) -> register."""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path
from . import build as B, chronos, fetch as F, pack as P, publicexport as X, register as R, weave
from .util import ROOT


def main(argv=None):
    ap = argparse.ArgumentParser(prog="pkt-models"); sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pack", help="curated long CSV -> ChronosPTM study pack")
    for a in ("long_csv", "out_root", "key", "figure", "panel", "series_label"): p.add_argument(a)
    for a in ("uniprot", "gene", "ptm", "doi"): p.add_argument("--" + a, required=True)
    p.add_argument("--disease-doid", default="Unknown"); p.add_argument("--license", default="unknown", dest="license_id")
    p.add_argument("--value-type", help="what the values are (written to metadata.json), such as intensity")
    f = sub.add_parser("fetch", help="ChronosPTM records, or a phoskintime-studies version, -> data.xlsx, long.csv (ptmcurve) and data_ref.json")
    f.add_argument("--api", help="base URL of ChronosPTM; the study is found by the pack's study key"); f.add_argument("--records"); f.add_argument("--pack", help="the study pack (needed for ChronosPTM)")
    f.add_argument("--study", help="a phoskintime-studies version, such as Russier2025@v1, instead of ChronosPTM records")
    f.add_argument("--index", help="with --study: the studies index (a path or an https URL; default $PKTMODELS_STUDY_INDEX, else the studies repository's index.json)")
    f.add_argument("--out", required=True)
    f.add_argument("--emulate", action="store_true", help="offline: run the documented ETL steps on the pack instead of calling the API")
    f.add_argument("--mapping", help="ptmweave identifier mapping table (default: ptmweave's cached UniProt table)"); f.add_argument("--cache", help="ptmweave cache folder"); f.add_argument("--offline", action="store_true")
    b = sub.add_parser("build", help="run spec + fetched data -> study folder (phoskintime.study)"); b.add_argument("spec"); b.add_argument("fetched"); b.add_argument("--out", required=True)
    b.add_argument("--drive", help="fetched folder of the study that holds a measured drive")
    b.add_argument("--mapping"); b.add_argument("--cache"); b.add_argument("--offline", action="store_true")
    b.add_argument("--allow-network-mismatch", action="store_true", help="take KinOpt/TFOpt results not shown to come from the study's network")
    b.add_argument("--legacy", action="store_true", help="the 0.7.1 project builder (one release only; needs phoskintime 0.7.1)")
    g = sub.add_parser("register", help="fitted bundle -> private/models/<study>/<run>/ (or models/ with --public) with RUN_CARD.json")
    g.add_argument("spec"); g.add_argument("bundle"); g.add_argument("fetched"); g.add_argument("study_dir", help="the study folder the run used")
    g.add_argument("--drive", help="fetched folder of a measured drive, as given to build"); g.add_argument("--allow-synthetic", action="store_true")
    g.add_argument("--allow-network-mismatch", action="store_true", help="as for build; written into the run card")
    g.add_argument("--allow-unconverged", action="store_true", help="register a run that used up its budget; the card says so first")
    g.add_argument("--unfitted", action="store_true", help="a run without fitted parameters: kept apart, never listed as a model")
    g.add_argument("--public", action="store_true", help="mark the run public: needs an open licence with attribution, records from the API, a redistributable network and a bundle without local paths")
    e = sub.add_parser("export-public", help="numeric-only CSV + DATA_LICENSE.md, gated by licences/<key>.toml"); e.add_argument("long_csv"); e.add_argument("study_key"); e.add_argument("--out", required=True)
    sub.add_parser("index"); sub.add_parser("verify")
    rm = sub.add_parser("release-model", help="a registered, fitted run -> a model record folder (phoskintime-model/1)")
    rm.add_argument("run_id"); rm.add_argument("--out", required=True)
    vr = sub.add_parser("verify-release", help="compare a run's release register entry, record and card, both ways")
    vr.add_argument("run_id"); vr.add_argument("--record", help="the record folder (release-model's --out)")
    vr.add_argument("--archive", help="the record's zip, as uploaded")
    zn = sub.add_parser("zenodo", help="a run's model record on Zenodo: drafts on zenodo.org, test records on the sandbox")
    zs = zn.add_subparsers(dest="zcmd", required=True)
    zd = zs.add_parser("draft", help="make or update the draft and upload the record (zenodo.org: never published here)")
    zd.add_argument("run_id"); zd.add_argument("--record", help="the record folder (default: work/records/<run id>)")
    zd.add_argument("--sandbox", action="store_true", help="sandbox.zenodo.org ($ZENODO_SANDBOX_TOKEN)")
    zd.add_argument("--community", help="the Zenodo community (default $PKTMODELS_ZENODO_COMMUNITY; there is no other)")
    zd.add_argument("--no-community", action="store_true", help="name no community (add it on Zenodo later)")
    zd.add_argument("--studies-index-skips-models", action="store_true",
                    help="the studies' index skips model records (docs/GAPS.md P-29), so their community may hold one")
    zp = zs.add_parser("publish", help="publish a sandbox test record (zenodo.org records are the owner's)")
    zp.add_argument("run_id"); zp.add_argument("--sandbox", action="store_true")
    zy = zs.add_parser("sync", help="learn from Zenodo whether the draft was published")
    zy.add_argument("run_id"); zy.add_argument("--sandbox", action="store_true")
    rp = sub.add_parser("reproduce", help="simulate a model record again (a Zenodo DOI or a run id) and compare it")
    rp.add_argument("ref", help="a Zenodo DOI (10.5281/zenodo.N; 10.5072/zenodo.N on the sandbox) or a registered run id")
    rg = rp.add_mutually_exclusive_group(required=True)
    rg.add_argument("--simulate", action="store_true", help="a new venv from the record's uv.lock, simulate.py --check")
    rg.add_argument("--refit", action="store_true", help="fetch the study and build it again; print the fit commands")
    rg.add_argument("--compare", metavar="BUNDLE", help="a refit's .pkt.zip against the record")
    rp.add_argument("--here", action="store_true", help="--simulate with this interpreter, not a new venv (tests)")
    rp.add_argument("--offline", action="store_true", help="--simulate: install from uv's cache only")
    rp.add_argument("--fresh-cache", action="store_true", help="--simulate: an empty uv cache (everything downloaded)")
    rp.add_argument("--index", help="--refit: the phoskintime-studies index (default: the published one)")
    rp.add_argument("--out", help="the work folder (default work/reproduce, work/refit/<run id>)")
    dr = sub.add_parser("drift", help="every published record with the latest tools against its pinned curves")
    dr.add_argument("--record", action="append", default=[], help="also a record folder (repeatable)")
    dr.add_argument("--sandbox", action="store_true", help="the sandbox's published test records instead of zenodo.org's")
    dr.add_argument("--here", action="store_true", help="this interpreter instead of a new venv with the latest (tests)")
    dr.add_argument("--json", help="write the rows here (the drift workflow reads them)")
    dr.add_argument("--out", help="the work folder (default work/drift)")
    pg = sub.add_parser("page", help="serve a run's results page again, to save its results (default .run/pktmodels/latest)")
    pg.add_argument("run", nargs="?"); pg.add_argument("--port", type=int, default=0)
    a = ap.parse_args(argv)
    if a.cmd == "pack":
        print(P.pack(a.long_csv, a.out_root, a.key, a.figure, a.panel, a.series_label, uniprot=a.uniprot, gene=a.gene, ptm=a.ptm, doi=a.doi, disease_doid=a.disease_doid, license_id=a.license_id, value_type=a.value_type)); return 0
    if a.cmd == "fetch" and a.study:
        if a.pack or a.api or a.records or a.emulate:
            ap.error("fetch --study takes the data from the study version: give no --pack, --api, --records or --emulate")
        return _fetch_study(a)
    if a.cmd == "fetch":
        if not a.pack:
            ap.error("fetch needs --pack (a ChronosPTM study) or --study ID@VERSION (a phoskintime-studies version)")
        meta = json.loads((Path(a.pack) / "metadata.json").read_text())
        study = {}
        if a.emulate:
            recs = chronos.emulate_etl(a.pack)
        elif a.records:
            recs = json.loads(Path(a.records).read_text())
        elif a.api:
            recs, study = chronos.fetch_study(a.api, a.pack)
        else:
            ap.error("fetch needs --api, --records or --emulate")
        unit = meta.get("time_unit", "hours")
        obs, ref, ids = F.to_study(recs, meta["baseline_time"], mapper=weave.mapper(a.mapping, a.cache, a.offline), time_unit=unit, emulated=a.emulate)
        conditions = study.get("conditions") if a.api else chronos.options_of(meta)["conditions"]
        ref.update({"doi": meta.get("doi"), "data_origin": meta.get("data_origin"), "author_year": meta.get("author_year"), "study_id": study.get("id"), "study_name": study.get("name"), "api_url": a.api,
                    "api_version": study.get("api_version"), "api_mode": study.get("api_mode"), "impute": study.get("impute") if a.api else meta.get("impute", True),
                    "ptmweave_version": weave.version(), "via": "emulated ETL (offline)" if a.emulate else ("records file" if a.records else "api")})
        out = Path(a.out)
        F.write_fetched(out, obs, ref, ids, F.conditions_table(conditions))
        if (errors := F.errors_table(recs, unit)) is not None:
            errors.to_csv(out / "errors.csv", index=False)
        (out / "data_ref.json").write_text(json.dumps(ref, indent=2) + "\n")
        print(f"{out}: {ref['layers']} entities per layer; {ref['n_unmapped_records']} records without a canonical id "
              f"{ref['unmapped_by_status'] or ''} (in ids.csv, left out of the fit); {ref['n_imputed_left_out']} imputed values left out")
        return 0
    if a.cmd == "build":
        spec = B.load_run(a.spec)
        if a.legacy:
            from . import legacy
            print(f"{legacy.build_project(spec, a.fetched, a.out)}\nlegacy 0.7.1 project; `register` does not take it")
            return 0
        folder = B.build_study(spec, a.fetched, a.out, spec_path=a.spec, drive=a.drive, mapping=a.mapping, cache=a.cache,
                               offline=a.offline, allow_network_mismatch=a.allow_network_mismatch)
        print(f"{folder}\nstudy check passed. The fit is yours to run:\n{B.run_command(folder, spec['run']['id'])}")
        return 0
    if a.cmd == "register":
        spec = B.load_run(a.spec)
        print(R.register(a.bundle, spec, a.fetched, a.study_dir, spec_path=a.spec, mechanism_path=B.mechanism_file(spec, ROOT, a.fetched), allow_synthetic=a.allow_synthetic,
                         allow_unconverged=a.allow_unconverged, unfitted=a.unfitted, allow_network_mismatch=a.allow_network_mismatch, visibility="public" if a.public else "private", drive=a.drive))
        return 0
    if a.cmd == "export-public":
        print(X.export(a.long_csv, a.out, a.study_key)); return 0
    if a.cmd == "index":
        print(R.update_index()); return 0
    if a.cmd == "page":
        from . import page
        page.Server(page.Page(page.run_folder(a.run) / "page"), a.port).serve_forever(); return 0
    if a.cmd == "verify":
        from . import release
        e = R.verify() + release.verify_registered_releases(); print("OK" if not e else "\n".join(e)); return 1 if e else 0
    if a.cmd == "release-model":
        from . import release
        model = release.release_model(a.run_id, a.out, root=ROOT)
        m = __import__("tomllib").loads(model.read_text())
        print(f"{model.parent}: record of {a.run_id}, level {m['level']!r} ({m['level_reason']}); checked against "
              f"{release.schema_path().name}. Nothing is published: `pkt-models zenodo draft {a.run_id} --record "
              f"{a.out}` makes a draft.")
        return 0
    if a.cmd == "zenodo":
        from . import licence, release, zenodo as Z
        try:
            z = Z.Zenodo(a.sandbox)
            if a.zcmd == "draft":
                community = Z.community_for(a.community, no_community=a.no_community, sandbox=a.sandbox,
                                            skips_models=a.studies_index_skips_models, root=ROOT)
                entry = Z.draft(a.run_id, z, community=community, record=a.record, root=ROOT)
                print(json.dumps(entry, indent=1))
                if not a.sandbox:
                    place = R.PLACES[release.find_run(a.run_id, ROOT)[2]]
                    print(f"zenodo.org draft {entry['record']['html']}: the owner checks and publishes it there, then runs "
                          f"`pkt-models zenodo sync {a.run_id}` and commits {place}/releases.json")
            elif a.zcmd == "publish":
                print(json.dumps(Z.publish(a.run_id, z, ROOT), indent=1))
            else:
                print(json.dumps(Z.sync(a.run_id, z, ROOT), indent=1))
        except (Z.ZenodoError, licence.LicenceError) as e:
            print(f"refused: {e}", file=sys.stderr)
            return 1
        return 0
    if a.cmd == "reproduce":
        from . import reproduce as RP
        if a.simulate:
            rep_ = RP.reproduce(a.ref, here=a.here, offline=a.offline, fresh_cache=a.fresh_cache, out=a.out, root=ROOT)
            print(json.dumps(rep_, indent=1))
            print(("PASS" if rep_["ok"] else "FAIL") + f": {rep_['run_id']} ({rep_['environment']}; {rep_['times']['total_s']} s)")
            return 0 if rep_["ok"] else 1
        if a.refit:
            print(json.dumps(RP.refit(a.ref, root=ROOT, out=a.out, index=a.index, offline=a.offline), indent=1))
            return 0
        res = RP.compare(a.ref, a.compare, root=ROOT)
        print(json.dumps(res, indent=1))
        return 0 if res["same_structure"] else 1
    if a.cmd == "drift":
        from . import reproduce as RP
        rows = RP.drift(records=a.record, sandbox=a.sandbox, root=ROOT, out=a.out, here=a.here)
        if a.json:
            Path(a.json).write_text(json.dumps(rows, indent=1) + "\n")
        for r in rows:
            print(f"{'MOVED' if r['moved'] else 'same '}  {r['run_id']}  {r['ref']}  pinned {r.get('pinned', '?')}, "
                  f"latest {r.get('latest', '?')}" + (f"  ({r['error']})" if "error" in r else ""))
        if not rows:
            print("no published records (and no --record): nothing to check")
        return 0
    if a.cmd == "verify-release":
        from . import release
        errs, notes = release.verify_release(a.run_id, a.record, a.archive, root=ROOT)
        print("\n".join(notes + (errs or ["OK"])))
        return 1 if errs else 0


def _fetch_study(a) -> int:
    """fetch --study: the fetched folder of a phoskintime-studies version, and a draft of its licence record."""
    from . import studies
    ref_path = studies.to_fetched(a.study, a.out, index=a.index, offline=a.offline)
    ref = json.loads(ref_path.read_text())
    print(f"{a.out}: {a.study} (doi {ref['doi']}, bundle sha256 {ref['bundle_sha256'][:12]}...): {ref['layers']} entities "
          f"per layer, time unit {ref['study_time_unit']}, values {ref['value_types']}")
    draft = ROOT / "licences" / f"{ref['id']}.toml"
    if draft.exists():
        print(f"licence record: {draft.relative_to(ROOT)} exists; left as it is")
    else:
        draft.parent.mkdir(parents=True, exist_ok=True)
        draft.write_text(studies.licence_draft(studies.study_folder(a.out), ref))
        print(f"licence record: drafted {draft.relative_to(ROOT)} from the bundle's study.toml. numeric_values_ok and "
              "redistribute_data are left unset: they are the owner's decision, and until both are set the record does "
              "not load and nothing of this study is registered public")
    return 0


if __name__ == "__main__":
    sys.exit(main())
