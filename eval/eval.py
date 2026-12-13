"""SilentStates evaluation (Lane B, PLAYBOOK B3). Contract: eval/PREREG.md (frozen). Standard library only.

    python eval/eval.py --selftest                      # synthetic fixtures; no PDFs, no labels needed
    python eval/eval.py --all --out eval/RESULTS.md --numbers outputs/numbers.json
        Pre-freeze, holdout-safe: ground-truth integrity, IRR agreement (K1 fields + K3 kappa), K2 hand check,
        K5 external dates, and a re-statement of Lane A's K2/K4 keys. It NEVER reads held-out label values and
        never writes k1_*/k3_*_f1 keys. Previously recorded holdout scores are re-rendered, never recomputed.
    python eval/eval.py --k1 --k3 --holdout --record-commit --out eval/RESULTS.md --numbers outputs/numbers.json
        The single pre-registered holdout score. Refuses unless HEAD is exactly tagged v1.0-freeze. Appends to
        eval/holdout_scores.jsonl; the FIRST record is the one numbers.json reports, later ones are labelled
        "post-freeze re-score" (PREREG §0: the first score is never overwritten).

numbers.json is merged: only the Lane B keys below are written; every other key is preserved.
"""
import argparse
import json
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402
import audit_outputs  # noqa: E402
import check_gt  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
FREEZE_TAG = "v1.0-freeze"
LANE_B_KEYS = ["k1_ours", "k1_ours_ci", "k1_naive_default", "k1_naive_tuned", "k1_baseline",
               "k3_rules_f1", "k3_llm_f1", "k3_llm_cost", "k3_kappa", "freeze_commit",
               "k2_handcheck_match", "k2_handcheck_n", "k5_n_events"]
ARMS_BASE = ["naive_default", "naive_tuned"]


# --- loading -------------------------------------------------------------------------------------------------

def load_ours(path):
    """outputs/outbreaks.csv -> list of dicts with pdf_sha256/page pulled out of the JSON provenance cell."""
    _, rows = C.read_csv(path)
    out = []
    for r in rows:
        prov = json.loads(r["provenance"])
        d = dict(r)
        d["pdf_sha256"] = prov["pdf_sha256"]
        d["page"] = int(prov["page"])
        d["page_anchor"] = prov.get("page_anchor", "")
        out.append(d)
    return out


def load_baseline(path):
    """outputs/naive_<arm>.csv (eval/baseline_naive.py) -> list of dicts (pdf_sha256, page, uid_raw, K1 fields)."""
    _, rows = C.read_csv(path)
    for r in rows:
        r["page"] = int(r["page"])
    return rows


def align(label, preds):
    """PREREG K1 alignment: match on the uid string within the label's PDF. Same rule for every arm.

    A prediction's uid is its `uid` cell, falling back to `uid_raw` (both whitespace-insensitive).
    If several predictions share the uid (the source prints duplicates), the one on the label's page wins.
    Returns (pred or None, n_candidates).
    """
    want = C.norm_uid(label["uid"])
    if not want:
        return None, 0
    cands = [p for p in preds if p["pdf_sha256"] == label["pdf_sha256"].strip()
             and want in {C.norm_uid(p.get("uid")), C.norm_uid(p.get("uid_raw"))} - {""}]
    if not cands:
        return None, 0
    same_page = [p for p in cands if int(p["page"]) == int(label["page"])]
    return (same_page or cands)[0], len(cands)


# --- K1 --------------------------------------------------------------------------------------------------------

def pred_value(pred, field):
    """The value an arm offers for a K1 field.

    uid: the arm's `uid`, else its `uid_raw`. Our parser writes uid = null (+ flag uid_unparsed) when the printed UID
    has no valid shape (e.g. `0R/...`) but keeps the printed text in uid_raw; the baselines write the raw cell in both.
    Scoring the printed string for every arm keeps the comparison symmetric (labels copy the UID as printed).
    """
    if field == "uid":
        return pred.get("uid") or pred.get("uid_raw")
    return pred.get(field)


def score_k1(labels, preds):
    """-> dict(acc, ci, n, correct, per_field{f: [correct, n, acc, ci]}, unmatched, ambiguous, rows[])."""
    per = {f: [0, 0] for f in C.K1_FIELDS}
    unmatched = ambiguous = 0
    rows = []
    for lab in labels:
        pred, n_c = align(lab, preds)
        unmatched += pred is None
        ambiguous += n_c > 1
        hits = {}
        for f in C.K1_FIELDS:
            ok = pred is not None and C.field_match(f, lab[f], pred_value(pred, f))
            per[f][0] += ok
            per[f][1] += 1
            hits[f] = ok
        rows.append({"coord": C.coord_key(lab), "matched": pred is not None, "hits": hits})
    correct = sum(v[0] for v in per.values())
    n = sum(v[1] for v in per.values())
    return {
        "acc": round(correct / n, 4) if n else None, "ci": C.wilson(correct, n), "n": n, "correct": correct,
        "per_field": {f: [c, m, round(c / m, 4) if m else None, C.wilson(c, m)] for f, (c, m) in per.items()},
        "unmatched": unmatched, "ambiguous": ambiguous, "rows": rows,
    }


def k1_verdict(ours, baselines):
    """PREREG K1 pass bar + demotion rules -> (best_arm, best_acc, verdict text)."""
    best_arm = max(baselines, key=lambda a: (baselines[a]["acc"] or 0))
    best = baselines[best_arm]
    if ours["acc"] is None:
        return best_arm, best["acc"], "not scored"
    if ours["acc"] < 0.90:
        return best_arm, best["acc"], "DEMOTED: ours < 0.90 -> report K1 only in LIMITATIONS with the error taxonomy"
    overlap = ours["ci"][0] <= best["ci"][1]
    delta = ours["acc"] - best["acc"]
    if delta < 0.10 or overlap:
        return best_arm, best["acc"], ("DEMOTED: delta < 10 pp or CIs overlap -> 'comparable to a tuned baseline'; "
                                       "headline switches to the World delta")
    if ours["acc"] >= 0.95:
        return best_arm, best["acc"], "PASS: ours >= 0.95 and Wilson lower bound above best baseline upper bound"
    return best_arm, best["acc"], "NOT PASSED: 0.90 <= ours < 0.95 (no demotion rule triggered; report as measured)"


# --- K3 --------------------------------------------------------------------------------------------------------

def load_form_predictions(path, method=None):
    """records_717.csv-shaped file -> {row_id: {action_id: 0/1}} (optionally only rows with this `method`)."""
    _, rows = C.read_csv(path)
    out = {}
    for r in rows:
        if method and r.get("method") != method:
            continue
        acts = json.loads(r["early_response_actions"])
        out[r["row_id"]] = {a["action_id"]: int(a["status"] == "evidenced_in_text") for a in acts}
    return out


def score_k3(gold_rows, ours_rows, preds_by_row):
    """gold_rows: k3_actions.csv rows (uid + ERA 0/1). Predictions are keyed by our row_id, so each gold row is
    aligned to our parsed row with the K1 rule. A missing prediction counts as wrong (never imputed).
    -> dict(macro_f1, per_action, n_defined, acc, ci, n, missing)."""
    gold = {a: [] for a in C.ERA_IDS}
    pred = {a: [] for a in C.ERA_IDS}
    missing = 0
    for g in gold_rows:
        ours, _ = align(g, ours_rows)
        p = preds_by_row.get(ours["row_id"]) if ours else None
        missing += p is None
        for a in C.ERA_IDS:
            gold[a].append(int(g[a]))
            pred[a].append(None if p is None else p.get(a))
    macro, per, n_def = C.macro_f1(gold, pred)
    flat = [(x, y) for a in C.ERA_IDS for x, y in zip(gold[a], pred[a])]
    correct = sum(x == y for x, y in flat)
    return {"macro_f1": None if macro is None else round(macro, 4),
            "per_action": {a: None if v is None else round(v, 4) for a, v in per.items()}, "n_defined": n_def,
            "acc": round(correct / len(flat), 4) if flat else None, "ci": C.wilson(correct, len(flat)),
            "n": len(flat), "missing_rows": missing}


# --- IRR -------------------------------------------------------------------------------------------------------

def score_irr(a_rows, b_rows):
    """Agreement between two annotators on the same IRR coordinates.
    -> dict(kappa over the 70 ERA decisions, observed agreement, per-action agreement, K1 field agreement)."""
    b_by = {C.coord_key(r): r for r in b_rows}
    pairs = [(r, b_by[C.coord_key(r)]) for r in a_rows if C.coord_key(r) in b_by]
    xa = [int(r[a]) for r, _ in pairs for a in C.ERA_IDS]
    xb = [int(s[a]) for _, s in pairs for a in C.ERA_IDS]
    kappa = C.cohen_kappa(xa, xb)
    k1 = {f: sum(C.field_match(f, r[f], s[f]) for r, s in pairs) for f in C.K1_FIELDS}
    return {"n_rows": len(pairs), "n_decisions": len(xa),
            "kappa": None if kappa is None else round(kappa, 4),
            "observed_agreement": round(sum(x == y for x, y in zip(xa, xb)) / len(xa), 4) if xa else None,
            "per_action_agreement": {a: sum(int(r[a]) == int(s[a]) for r, s in pairs) for a in C.ERA_IDS},
            "k1_field_agreement": k1}


# --- K2 hand check, K5 -----------------------------------------------------------------------------------------

def score_k2_handcheck(gt_path, headers_path):
    """ground_truth/k2_headers.csv (human-read page-1 header values) vs outputs/week_headers.csv."""
    if not Path(gt_path).exists():
        return None
    _, gt = C.read_csv(gt_path)
    _, hd = C.read_csv(headers_path)
    by = {r["pdf_sha256"]: r for r in hd}
    done = [g for g in gt if g["header_submitted_incl_nil"].strip() and g["header_nil"].strip()]
    match = 0
    for g in done:
        h = by.get(g["pdf_sha256"])
        match += bool(h) and all(C.norm_int(g[f]) == C.norm_int(h[f]) for f in ("header_submitted_incl_nil", "header_nil"))
    return {"n_sampled": len(gt), "n_checked": len(done), "n_match": match}


def score_k5(gt_path, ours_rows):
    """ground_truth/k5_external.csv: bulletin row (pdf_sha256 + uid) vs an independently dated public source."""
    if not Path(gt_path).exists():
        return []
    _, rows = C.read_csv(gt_path)
    out = []
    for r in rows:
        ours, _ = align({"uid": r["uid"], "pdf_sha256": r["pdf_sha256"], "page": r.get("page") or 0}, ours_rows)
        bfield = r["bulletin_field"]
        bval = ours.get(bfield) if ours else None
        diff = None
        if bval and r["source_date"]:
            diff = (datetime.fromisoformat(bval) - datetime.fromisoformat(r["source_date"])).days
        out.append({**r, "bulletin_value": bval or "", "page_anchor": ours["page_anchor"] if ours else "",
                    "diff_days": diff})
    return out


# --- numbers.json + RESULTS.md ---------------------------------------------------------------------------------

def merge_numbers(path, updates):
    """Write only `updates` (Lane B keys) into numbers.json; every other key is preserved byte-for-value."""
    p = Path(path)
    data = json.loads(p.read_text()) if p.exists() else {}
    bad = set(updates) - set(LANE_B_KEYS)
    if bad:
        raise ValueError(f"eval: refusing to write non-Lane-B keys {sorted(bad)}")
    data.update(updates)
    p.write_text(json.dumps(data, indent=2) + "\n")
    return data


def _pct(x):
    return "—" if x is None else f"{100 * x:.1f}%"


def _ci(ci):
    return "—" if not ci else f"[{100 * ci[0]:.1f}%, {100 * ci[1]:.1f}%]"


def render(sections):
    return "\n".join(sections).rstrip() + "\n"


def holdout_section(records):
    if not records:
        return ["## Held-out scores (K1, K3)", "",
                f"**NOT STARTED.** Scored exactly once via `make score-holdout` at tag `{FREEZE_TAG}` (PREREG §0). "
                "`--all` never scores or prints a holdout label; `check_gt.py` opens those files only to count blank cells.", ""]
    lines = ["## Held-out scores (K1, K3)", ""]
    for i, rec in enumerate(records):
        title = "First (pre-registered) score" if i == 0 else f"Post-freeze re-score #{i} (NOT the headline)"
        lines += [f"### {title} — commit `{rec['commit']}`, {rec['scored_at']}", ""]
        k1 = rec.get("k1")
        if k1:
            lines += ["| Arm | Accuracy | Wilson 95% CI | Correct / decisions | Unmatched rows |", "|---|---|---|---|---|"]
            for arm, s in k1["arms"].items():
                lines.append(f"| {arm} | {_pct(s['acc'])} | {_ci(s['ci'])} | {s['correct']}/{s['n']} | {s['unmatched']} |")
            lines += ["", f"Verdict: {k1['verdict']}", "", "Per field (ours): " + ", ".join(
                f"{f} {v[0]}/{v[1]}" for f, v in k1["arms"]["ours"]["per_field"].items()), ""]
        k3 = rec.get("k3")
        if k3:
            lines += ["| K3 arm | Macro-F1 | Accuracy | Wilson 95% CI | Missing rows |", "|---|---|---|---|---|"]
            for arm, s in k3["arms"].items():
                mf = "—" if s["macro_f1"] is None else f"{s['macro_f1']:.3f}"
                lines.append(f"| {arm} | {mf} ({s['n_defined']}/7 actions defined) | {_pct(s['acc'])} | "
                             f"{_ci(s['ci'])} | {s['missing_rows']} |")
            lines += ["", f"K3 verdict: {k3['verdict']}", ""]
    return lines


def run_all(root, out_path, numbers_path, outputs, gt_dir, write=True):
    """Pre-freeze evaluation. Never opens k1_rows.csv/k3_actions.csv values beyond check_gt's structural pass."""
    root = Path(root)
    sec = ["# eval/RESULTS.md — generated by `eval/eval.py` (do not edit by hand)", "",
           f"Generated {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}. Protocol: `eval/PREREG.md` (frozen). "
           "Every value below is computed from committed files; a section with no input says so.", ""]
    log = []
    rc = check_gt.run(gt_dir, Path(gt_dir) / "SPLIT.md", root / "schema.json", root / "data" / "manifest.csv",
                      want_k3=True, allow_pending=True, out=log.append)
    sec += ["## Ground-truth integrity (`eval/check_gt.py --k3 --allow-pending`)", "", "```", *log, "```", ""]
    updates = {}
    # IRR
    va, za = Path(gt_dir) / "varun_irr.csv", Path(gt_dir) / "zainab_irr.csv"
    sec += ["## Inter-rater reliability (IRR set, 10 rows; PREREG §1 K3)", ""]
    irr_ready = False
    if va.exists() and za.exists():
        _, a_rows = C.read_csv(va)
        _, b_rows = C.read_csv(za)
        split = C.load_split(Path(gt_dir) / "SPLIT.md")
        juris = check_gt.jurisdictions(root / "schema.json")
        man = check_gt.manifest_index(root / "data" / "manifest.csv")
        ok_files = [check_gt.check_file(n, gt_dir, split, juris, man) for n in ("varun_irr", "zainab_irr")]
        complete = all(not r["errors"] and r["complete"] == 10 for r in ok_files)
        if complete:
            irr = score_irr(a_rows, b_rows)
            irr_ready = True
            updates["k3_kappa"] = irr["kappa"]
            gate = ("κ < 0.6 → 'action labels are not reliable enough to score'; forms ship with every action marked for human review"
                    if irr["kappa"] is None or irr["kappa"] < 0.6 else "κ ≥ 0.6 → K3 may be scored")
            sec += [f"Cohen's κ = **{irr['kappa']}** over {irr['n_decisions']} decisions ({irr['n_rows']} rows); "
                    f"observed agreement {_pct(irr['observed_agreement'])}. Gate: {gate}.", "",
                    "K1 field agreement (descriptive, out of " + str(irr["n_rows"]) + "): " +
                    ", ".join(f"{f} {v}" for f, v in irr["k1_field_agreement"].items()), ""]
    if not irr_ready:
        sec += ["**BLOCKED:** `ground_truth/zainab_irr.csv` is missing or not fully labelled. κ is not computed "
                "(k3_kappa stays null). The second annotator must label the 10 IRR rows blind to `varun_irr.csv`.", ""]
    # K2 hand check
    k2 = score_k2_handcheck(Path(gt_dir) / "k2_headers.csv", Path(outputs) / "week_headers.csv")
    sec += ["## K2 — header reconciliation", "",
            "From Lane A (`outputs/numbers.json`, computed by `a/numbers.py`): see `k2_header_present_pct`, "
            "`k2_consistent_pct`, `k2_errata_n`.", ""]
    if k2 and k2["n_checked"] == k2["n_sampled"] and k2["n_sampled"] > 0:
        updates["k2_handcheck_match"] = k2["n_match"]
        updates["k2_handcheck_n"] = k2["n_checked"]
        ok = k2["n_match"] == k2["n_checked"]
        sec += [f"Hand check: {k2['n_match']}/{k2['n_checked']} seeded bulletins match. "
                + ("PASS (PREREG bar 10/10)." if ok and k2["n_checked"] == 10 else
                   "PREREG bar not met → K2 demoted to 'header extraction unverified'."), ""]
    else:
        n = 0 if not k2 else k2["n_checked"]
        sec += [f"Hand check: **BLOCKED** — {n} of 10 seeded bulletins verified by a human "
                "(`ground_truth/k2_headers.csv`). Until 10/10 are checked, K2 is 'header extraction unverified'.", ""]
    # K5
    ours_rows = load_ours(Path(outputs) / "outbreaks.csv")
    k5 = score_k5(Path(gt_dir) / "k5_external.csv", ours_rows)
    updates["k5_n_events"] = len(k5)
    sec += ["## K5 — external date check (descriptive only, no statistics)", ""]
    if k5:
        sec += ["| Event | Bulletin row | Bulletin field = value | Source date (kind) | Bulletin − source (days) | Source |",
                "|---|---|---|---|---|---|"]
        for r in k5:
            sec.append(f"| {r['event']} | [{r['uid']}]({r['page_anchor']}) | {r['bulletin_field']} = {r['bulletin_value'] or '—'} | "
                       f"{r['source_date']} ({r['source_date_kind']}) | {r['diff_days'] if r['diff_days'] is not None else '—'} | "
                       f"[{r['source_title']}]({r['source_url']}), accessed {r['accessed']} |")
        sec += ["", "Source dates and bulletin dates measure different things (see `source_date_kind`). "
                "A difference is not a delay estimate.", ""]
    else:
        sec += ["NOT STARTED: `ground_truth/k5_external.csv` is absent.", ""]
    # Output audit (counts only)
    if (Path(outputs) / "filing_matrix.csv").exists() and (root / "data" / "manifest.csv").exists():
        inv, obs = audit_outputs.audit(outputs, root / "data" / "manifest.csv")
        bad = {k: v for k, v in inv.items() if v}
        sec += ["## Output audit (`eval/audit_outputs.py`; counts only)", "",
                f"Invariants checked: {len(inv)}; violated: {len(bad)}" + (f" ({bad})" if bad else "") + ".", "",
                "Observations: " + ", ".join(f"{k} {v}" for k, v in sorted(obs.items())) + ".", ""]
    # Holdout (re-render only)
    recs = read_holdout_records(root / "eval" / "holdout_scores.jsonl")
    sec += holdout_section(recs)
    if write:
        new = render(sec)
        old_p = Path(out_path)
        drop_ts = lambda t: "\n".join(l for l in t.splitlines() if not l.startswith("Generated "))  # noqa: E731
        if not (old_p.exists() and drop_ts(old_p.read_text()) == drop_ts(new)):
            old_p.write_text(new)  # unchanged apart from the timestamp -> leave the committed file alone
        merge_numbers(numbers_path, updates)
    return rc, updates, sec


def read_holdout_records(path):
    p = Path(path)
    if not p.exists():
        return []
    return [json.loads(line) for line in p.read_text().splitlines() if line.strip()]


def git_head_and_tag(root):
    head = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    tag = subprocess.run(["git", "-C", str(root), "describe", "--exact-match", "--tags", "HEAD"],
                         capture_output=True, text=True).stdout.strip()
    return head, tag


SCORED_PATHS = ["a", "scripts", "eval", "outputs/outbreaks.csv", "outputs/naive_default.csv", "outputs/naive_tuned.csv",
                "outputs/records_717.csv", "outputs/records_717_rules.csv", "outputs/records_717_llm.csv", "outputs/ablation.json", "ground_truth"]


def scored_inputs_dirty(root):
    """Tracked or untracked changes under the paths that determine a holdout score (eval/RESULTS.md and
    eval/holdout_scores.jsonl, which this script writes, are ignored)."""
    out = subprocess.run(["git", "-C", str(root), "status", "--porcelain", "--", *SCORED_PATHS],
                         capture_output=True, text=True).stdout.splitlines()
    return [ln for ln in out if not ln.rstrip().endswith(("eval/RESULTS.md", "eval/holdout_scores.jsonl"))]


def score_holdout(root, outputs, gt_dir, do_k1, do_k3, commit, k3_rules_path=None, k3_llm_path=None, ablation_path=None):
    """The pre-registered holdout score. Inputs must all exist; nothing is imputed. -> record dict."""
    split = C.load_split(Path(gt_dir) / "SPLIT.md")
    holdout = {C.coord_key(r) for r in split if r["set"] == "holdout"}
    ours_rows = load_ours(Path(outputs) / "outbreaks.csv")
    rec = {"commit": commit, "scored_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")}
    if do_k1:
        _, labels = C.read_csv(Path(gt_dir) / "k1_rows.csv")
        assert {C.coord_key(r) for r in labels} == holdout, "k1_rows.csv coordinates != SPLIT holdout set"
        arms = {"ours": score_k1(labels, ours_rows)}
        for arm in ARMS_BASE:
            arms[arm] = score_k1(labels, load_baseline(Path(outputs) / f"{arm}.csv"))
        best_arm, best_acc, verdict = k1_verdict(arms["ours"], {a: arms[a] for a in ARMS_BASE})
        for s in arms.values():
            s.pop("rows")
        rec["k1"] = {"arms": arms, "best_baseline": best_arm, "verdict": verdict}
    if do_k3:
        _, gold = C.read_csv(Path(gt_dir) / "k3_actions.csv")
        assert {C.coord_key(r) for r in gold} == holdout, "k3_actions.csv coordinates != SPLIT holdout set"
        arms = {"rules": score_k3(gold, ours_rows, load_form_predictions(k3_rules_path, "rules")),
                "llm": score_k3(gold, ours_rows, load_form_predictions(k3_llm_path, "llm"))}
        r, l = arms["rules"]["macro_f1"], arms["llm"]["macro_f1"]
        verdict = ("not scored" if r is None or l is None else
                   "no meaningful difference; we ship rules (free, deterministic)" if abs(l - r) < 0.05 else
                   f"|ΔF1| = {abs(l - r):.3f} ≥ 0.05")
        cost = None
        if ablation_path and Path(ablation_path).exists():
            cost = json.loads(Path(ablation_path).read_text()).get("cost_usd")
        rec["k3"] = {"arms": arms, "verdict": verdict, "llm_cost_usd": cost}
    return rec


def numbers_from_first_record(rec):
    up = {"freeze_commit": rec["commit"]}
    if "k1" in rec:
        a = rec["k1"]["arms"]
        up.update(k1_ours=a["ours"]["acc"], k1_ours_ci=a["ours"]["ci"], k1_naive_default=a["naive_default"]["acc"],
                  k1_naive_tuned=a["naive_tuned"]["acc"], k1_baseline=max(a["naive_default"]["acc"], a["naive_tuned"]["acc"]))
    if "k3" in rec:
        up.update(k3_rules_f1=rec["k3"]["arms"]["rules"]["macro_f1"], k3_llm_f1=rec["k3"]["arms"]["llm"]["macro_f1"],
                  k3_llm_cost=rec["k3"]["llm_cost_usd"])
    return up


# --- selftest --------------------------------------------------------------------------------------------------

def selftest():
    """End-to-end on synthetic fixtures with hand-computed expectations. Writes only to a temp dir."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("fixtures", Path(__file__).parent / "tests" / "fixtures.py")
    fx = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fx)
    with tempfile.TemporaryDirectory() as td:
        d = fx.build(Path(td))
        rec = score_holdout(d["root"], d["outputs"], d["gt"], True, True, "selftest",
                            d["outputs"] / "records_717.csv", d["outputs"] / "llm_717.csv", d["outputs"] / "ablation.json")
        exp = fx.EXPECTED
        got = {"k1_ours": rec["k1"]["arms"]["ours"]["acc"], "k1_naive_default": rec["k1"]["arms"]["naive_default"]["acc"],
               "k1_naive_tuned": rec["k1"]["arms"]["naive_tuned"]["acc"],
               "k3_rules_acc": rec["k3"]["arms"]["rules"]["acc"], "k3_llm_missing": rec["k3"]["arms"]["llm"]["missing_rows"]}
        bad = {k: (got[k], exp[k]) for k in exp if got[k] != exp[k]}
        print(f"selftest: K1 ours {got['k1_ours']}, naive_default {got['k1_naive_default']}, naive_tuned "
              f"{got['k1_naive_tuned']}; K3 rules acc {got['k3_rules_acc']}; verdict: {rec['k1']['verdict']}")
        if bad:
            print(f"selftest: FAIL {bad}")
            return 1
        print("selftest: OK")
        return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="SilentStates evaluation (PREREG)")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--holdout", action="store_true")
    ap.add_argument("--k1", action="store_true")
    ap.add_argument("--k3", action="store_true")
    ap.add_argument("--record-commit", action="store_true")
    ap.add_argument("--out", default=str(ROOT / "eval" / "RESULTS.md"))
    ap.add_argument("--numbers", default=str(ROOT / "outputs" / "numbers.json"))
    ap.add_argument("--outputs", default=str(ROOT / "outputs"))
    ap.add_argument("--gt", default=str(ROOT / "ground_truth"))
    ap.add_argument("--k3-rules", default=str(ROOT / "outputs" / "records_717_rules.csv"))
    ap.add_argument("--k3-llm", default=str(ROOT / "outputs" / "records_717_llm.csv"))
    ap.add_argument("--ablation", default=str(ROOT / "outputs" / "ablation.json"))
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if a.holdout:
        if not a.record_commit:
            print("eval: --holdout requires --record-commit")
            return 2
        head, tag = git_head_and_tag(ROOT)
        if tag != FREEZE_TAG:
            print(f"eval: refusing holdout scoring; HEAD is not tagged {FREEZE_TAG} (PREREG §0)")
            return 3
        dirty = scored_inputs_dirty(ROOT)
        if dirty:
            print(f"eval: refusing holdout scoring; {len(dirty)} scored input(s) differ from the tagged commit "
                  "(the score must describe the frozen code and outputs)")
            return 4
        rec = score_holdout(ROOT, Path(a.outputs), Path(a.gt), a.k1, a.k3, head, a.k3_rules, a.k3_llm, a.ablation)
        log = ROOT / "eval" / "holdout_scores.jsonl"
        prior = read_holdout_records(log)
        with open(log, "a") as fh:
            fh.write(json.dumps(rec) + "\n")
        first = prior[0] if prior else rec
        merge_numbers(a.numbers, numbers_from_first_record(first))
        run_all(ROOT, a.out, a.numbers, Path(a.outputs), Path(a.gt))
        print(f"eval: holdout score recorded ({'first' if not prior else 're-score #' + str(len(prior))}) at {head}")
        return 0
    if a.all:
        rc, updates, _ = run_all(ROOT, a.out, a.numbers, Path(a.outputs), Path(a.gt))
        print(f"eval --all: wrote {a.out}; merged keys into {a.numbers}: {', '.join(sorted(updates)) or 'none'}; "
              f"ground truth {'OK' if rc == 0 else 'has problems'}")
        return rc
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
