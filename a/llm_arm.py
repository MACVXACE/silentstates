"""K3 ablation: rules vs one cheap LLM on the 25 SPLIT coordinates (A10). PREREG §1 K3.

    python -m a.llm_arm --replay-only --cache outputs/llm_cache.jsonl --out outputs/ablation.json   # offline (make ablation)
    python -m a.llm_arm --live --budget-usd 5 --cache outputs/llm_cache.jsonl --out outputs/ablation.json   # NETWORK

Coordinates: the canonical draw list in ground_truth/SPLIT.md, (pdf_sha256, page, k) -> the k-th row of
outputs/outbreaks.csv on that page in file order (the parser emits rows top-down), with the SPLIT wrap rule
k' = ((k - 1) mod n) + 1 when the page has fewer than k rows. No ground-truth label file is read; only Lane A's own
varun_irr.csv `uid` column is used, as a count-only check of the mapping on the 10 IRR rows. stdout prints counts
only, never action_text.

Arms (7 decisions per row):
- rules: a/era_rules.py, deterministic, $0.
- llm: Gemini generateContent, temperature 0, fixed prompt (PROMPT_SHA256). The API key is read from GEMINI_API_KEY
  (or GOOGLE_API_KEY) and sent ONLY in the x-goog-api-key header: never in a URL, a log line or a file. 4 s between
  calls; exponential backoff (4, 8, 16, 32, 64 s) on HTTP 429. Every HTTP 200 response is cached in --cache, keyed
  by sha256(model, prompt hash, action_text), so `--replay-only` reproduces the run offline and fails if any row is
  uncached. Substring guard: an evidence_span that is not a case-insensitive substring of action_text is dropped
  (set to null, status kept) and counted as `spans_rejected`; a kept span is re-cut from action_text so it is
  verbatim.
- Cost: actual USD 0.00 (Gemini API free tier), plus a list-price estimate from the token counts. Budget cap: the
  list-price estimate may not exceed --budget-usd (at most USD 5, PREREG); the run stops before the next call.

Writes --out (ablation.json: summary + per-row statuses, no text), and next to it records_717_rules.csv and
records_717_llm.csv (schema form_717 shape, one row per mapped coordinate) for eval/eval.py K3.
"""
import argparse
import csv
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

import requests

from a.era_rules import ERA_IDS, classify_rules

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MODEL = "gemini-3.5-flash-lite"
ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
HARD_CAP_USD = 5.0
CALL_DELAY_S = 4.0
BACKOFF_BASE_S = 4.0
MAX_RETRIES = 5
SPAN_MAX = 200
# [VERIFY] list price for the default model is not confirmed; placeholder = Gemini 2.5 Flash-Lite paid-tier list price.
PRICE_IN_PER_MTOK = 0.10
PRICE_OUT_PER_MTOK = 0.40
PRICE_SOURCE = ("[VERIFY] placeholder: Gemini 2.5 Flash-Lite paid-tier list price (USD per 1M tokens), "
                "https://ai.google.dev/gemini-api/docs/pricing; override with --price-in/--price-out")

PROMPT = """You label early response actions in one outbreak entry from India's IDSP weekly bulletin.
Read ONLY the action text given. For each of the 7 actions decide:
- "evidenced_in_text": the text states the action was taken or is under way.
- "not_evidenced": the text does not state it, or only recommends or plans it. Do not infer an action from the
  disease or the outbreak status.

Actions and the evidence that counts:
ERA1_investigate_or_deploy: RRT or team visited, investigated, house-to-house survey, active case search.
ERA2_epi_analysis_risk_assessment: line list analysed, epi curve, risk assessment, source identified by analysis.
ERA3_lab_confirmation: samples collected, sent or tested; lab result reported.
ERA4_case_mgmt_ipc: patients treated, admitted or referred; isolation; infection prevention measures.
ERA5_community_countermeasures: chlorination, vector control, fogging, vaccination, prophylaxis, water or food source closed.
ERA6_risk_comm_engagement: health education, awareness, IEC, community meetings.
ERA7_coordination_mechanism: coordination with other departments or agencies, meetings of a committee, joint team.

For every "evidenced_in_text" action, copy the shortest exact phrase from the action text that shows it into
"evidence_span" (verbatim, at most 200 characters). For "not_evidenced" set "evidence_span" to null.
Return JSON only, exactly:
{"actions": [{"action_id": "ERA1_investigate_or_deploy", "status": "...", "evidence_span": "..."}, ... all 7 in order]}"""
USER_PREFIX = "ACTION TEXT:\n"
PROMPT_SHA256 = hashlib.sha256((PROMPT + "\n" + USER_PREFIX).encode()).hexdigest()
STATUSES = {"evidenced_in_text", "not_evidenced"}


# ---------------- coordinates ----------------

def parse_split(split_text):
    """Canonical draw-list lines of SPLIT.md -> [{set, pdf_sha256, bulletin_year, epi_week, page, k}]."""
    out = []
    for m in re.finditer(r"^(irr|holdout),([a-f0-9]{64}),(\d{4}),(\d+),(\d+),(\d+)$", split_text, re.M):
        out.append({"set": m[1], "pdf_sha256": m[2], "bulletin_year": int(m[3]), "epi_week": int(m[4]),
                    "page": int(m[5]), "k": int(m[6])})
    return out


def map_coords(coords, rows):
    """-> (mapped [{set, row, wrapped, n_on_page}], unmapped coords). Rows on a page keep file (top-down) order."""
    by_page = {}
    for r in rows:
        p = r["provenance"]
        by_page.setdefault((p["pdf_sha256"], p["page"]), []).append(r)
    mapped, unmapped = [], []
    for c in coords:
        page_rows = by_page.get((c["pdf_sha256"], c["page"]), [])
        if not page_rows:
            unmapped.append(c)
            continue
        n = len(page_rows)
        k = ((c["k"] - 1) % n) + 1
        mapped.append({"set": c["set"], "row": page_rows[k - 1], "wrapped": k != c["k"], "n_on_page": n})
    return mapped, unmapped


def irr_uid_check(mapped, irr_csv):
    """Count-only check: our uid_raw vs Varun's hand-labelled uid on the IRR coordinates (whitespace ignored)."""
    p = Path(irr_csv)
    if not p.exists():
        return None
    with open(p, newline="") as f:
        labels = {(r["pdf_sha256"], int(r["page"])): r["uid"] for r in csv.DictReader(f)}
    irr = [m for m in mapped if m["set"] == "irr"]
    ok = sum("".join(labels.get((m["row"]["provenance"]["pdf_sha256"], m["row"]["provenance"]["page"]), "").split())
             == "".join(m["row"]["uid_raw"].split()) for m in irr)
    return f"{ok}/{len(irr)}"


# ---------------- arms ----------------

def rules_arm(action_text):
    return classify_rules(action_text)


def guard_llm(raw_text, action_text):
    """Model JSON -> (7 decisions, n_spans_rejected), or (None, 0) if the output is malformed."""
    try:
        acts = json.loads(raw_text)["actions"]
        assert [a["action_id"] for a in acts] == ERA_IDS and all(a["status"] in STATUSES for a in acts)
    except (ValueError, KeyError, TypeError, AssertionError):
        return None, 0
    out, rejected = [], 0
    for a in acts:
        span = a.get("evidence_span") if a["status"] == "evidenced_in_text" else None
        if isinstance(span, str) and span.strip():
            m = re.search(re.escape(span.strip()), action_text, re.I)
            if m:
                span = action_text[m.start():m.end()][:SPAN_MAX]
            else:
                span, rejected = None, rejected + 1
        else:
            span = None
        out.append({"action_id": a["action_id"], "status": a["status"], "evidence_span": span})
    return out, rejected


def build_request(model, api_key, action_text):
    url = ENDPOINT.format(model=model)
    headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}
    body = {"systemInstruction": {"parts": [{"text": PROMPT}]},
            "contents": [{"role": "user", "parts": [{"text": USER_PREFIX + action_text}]}],
            "generationConfig": {"temperature": 0, "responseMimeType": "application/json"}}
    return url, headers, body


def post_with_backoff(post, url, headers, body, sleep):
    for attempt in range(MAX_RETRIES + 1):
        resp = post(url, headers=headers, json=body, timeout=60)
        if resp.status_code != 429 or attempt == MAX_RETRIES:
            return resp
        sleep(BACKOFF_BASE_S * 2 ** attempt)


def response_text(data):
    cands = data.get("candidates") or [{}]
    parts = (cands[0].get("content") or {}).get("parts") or []
    return "".join(p.get("text", "") for p in parts if not p.get("thought"))


def tokens(usage):
    return (usage.get("promptTokenCount", 0),
            usage.get("candidatesTokenCount", 0) + usage.get("thoughtsTokenCount", 0))


def cache_key(model, action_text):
    return hashlib.sha256(json.dumps([model, PROMPT_SHA256, action_text]).encode()).hexdigest()


def load_cache(path):
    cache = {}
    if Path(path).exists():
        for line in Path(path).read_text().splitlines():
            if line.strip():
                e = json.loads(line)
                cache[e["key"]] = e
    return cache


def redact(s, secret):
    return s.replace(secret, "[REDACTED]") if secret else s


# ---------------- CLI ----------------

def main(argv=None, post=None, sleep=None):
    post = post or requests.post
    sleep = sleep or time.sleep
    ap = argparse.ArgumentParser(description="K3 ablation: rules vs LLM on the SPLIT coordinates")
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--live", action="store_true", help="NETWORK: call the model for uncached rows")
    mode.add_argument("--replay-only", action="store_true", help="offline: cache only; fail if any row is uncached")
    ap.add_argument("--budget-usd", type=float, default=HARD_CAP_USD)
    ap.add_argument("--cache", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--price-in", type=float, default=PRICE_IN_PER_MTOK, help="USD per 1M input tokens (estimate)")
    ap.add_argument("--price-out", type=float, default=PRICE_OUT_PER_MTOK, help="USD per 1M output tokens (estimate)")
    ap.add_argument("--rows", default=str(ROOT / "outputs" / "outbreaks.csv"))
    ap.add_argument("--split", default=str(ROOT / "ground_truth" / "SPLIT.md"))
    ap.add_argument("--irr", default=str(ROOT / "ground_truth" / "varun_irr.csv"))
    args = ap.parse_args(argv)

    from a.fill_717 import FORM_FIELDS, record
    from a.matrix import load_rows
    from a.parse import write_csv

    budget = min(args.budget_usd, HARD_CAP_USD)
    api_key = ""
    if args.live:
        api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
        if not api_key:
            sys.exit("ablation-live: set GEMINI_API_KEY in the environment (it is sent only as the x-goog-api-key header)")

    coords = parse_split(Path(args.split).read_text())
    mapped, unmapped = map_coords(coords, load_rows(args.rows))
    print(f"coordinates: {len(coords)} in SPLIT.md; mapped {len(mapped)} (irr {sum(m['set'] == 'irr' for m in mapped)}, "
          f"holdout {sum(m['set'] == 'holdout' for m in mapped)}), wrapped {sum(m['wrapped'] for m in mapped)}, "
          f"unmapped {len(unmapped)}")

    # rules arm
    t0 = time.perf_counter()
    rules = [rules_arm(m["row"]["action_text"]) for m in mapped]
    rules_s = time.perf_counter() - t0

    # llm arm: cache first, then (live only) the network
    cache = load_cache(args.cache)
    keys = [cache_key(args.model, m["row"]["action_text"]) for m in mapped]
    calls, spent, t_run, status = 0, 0.0, time.perf_counter(), 0
    for e in (cache[k] for k in set(keys) if k in cache):
        ti, to = tokens(e["usage"])
        spent += (ti * args.price_in + to * args.price_out) / 1e6
    if args.live:
        for i, (m, k) in enumerate(zip(mapped, keys), 1):
            if k in cache:
                continue
            if spent >= budget:
                print(f"llm: budget reached (list-price estimate USD {spent:.4f} >= {budget:.2f}); stopping")
                status = 1
                break
            if calls:
                sleep(CALL_DELAY_S)
            url, headers, body = build_request(args.model, api_key, m["row"]["action_text"])
            t1 = time.perf_counter()
            resp = post_with_backoff(post, url, headers, body, sleep)
            latency = time.perf_counter() - t1
            calls += 1
            if resp.status_code != 200:
                try:
                    err = resp.json().get("error", {})
                except ValueError:
                    err = {}
                print(redact(f"llm: row {i}/{len(mapped)} HTTP {resp.status_code} {err.get('status', '')}: "
                             f"{str(err.get('message', ''))[:200]}; stopping (cached rows are kept)", api_key))
                status = 1
                break
            data = resp.json()
            usage = {k2: v for k2, v in (data.get("usageMetadata") or {}).items() if k2.endswith("TokenCount")}
            entry = {"key": k, "row_id": m["row"]["row_id"], "model": args.model, "prompt_sha256": PROMPT_SHA256,
                     "response_text": response_text(data), "usage": usage, "http_status": 200,
                     "latency_s": round(latency, 3)}
            line = redact(json.dumps(entry, ensure_ascii=False), api_key)
            with open(args.cache, "a") as f:
                f.write(line + "\n")
            cache[k] = json.loads(line)
            ti, to = tokens(usage)
            spent += (ti * args.price_in + to * args.price_out) / 1e6
            print(f"llm: row {i}/{len(mapped)} [{m['set']}] ok ({ti} in / {to} out tokens)")

    missing = sum(k not in cache for k in keys)
    if args.replay_only and missing:
        print(f"ablation: {missing} of {len(mapped)} rows ({7 * missing} decisions) uncached in {args.cache}; "
              "run `make ablation-live` first")
        return 1

    llm, rejected, kept, failures, tin, tout, secs = [], 0, 0, 0, 0, 0, 0.0
    for m, k in zip(mapped, keys):
        e = cache.get(k)
        acts, rej = guard_llm(e["response_text"], m["row"]["action_text"]) if e else (None, 0)
        if e:
            ti, to = tokens(e["usage"])
            tin, tout, secs = tin + ti, tout + to, secs + e["latency_s"]
            failures += acts is None
        llm.append(acts)
        rejected += rej
        kept += sum(a["evidence_span"] is not None for a in acts or [])

    est = round((tin * args.price_in + tout * args.price_out) / 1e6, 6)
    ev = lambda arm: sum(a["status"] == "evidenced_in_text" for acts in arm if acts for a in acts)  # noqa: E731
    summary = {
        "model": args.model, "endpoint": ENDPOINT.format(model=args.model), "temperature": 0,
        "prompt_sha256": PROMPT_SHA256, "mode": "live" if args.live else "replay",
        "coordinates": {"total": len(coords), "mapped": len(mapped), "unmapped": len(unmapped),
                        "wrapped": sum(m["wrapped"] for m in mapped),
                        "by_set": {s: sum(m["set"] == s for m in mapped) for s in ("irr", "holdout")},
                        "irr_uid_match": irr_uid_check(mapped, args.irr)},
        "decisions_per_arm": 7 * len(mapped),
        "arms": {
            "rules": {"seconds": round(rules_s, 4), "cost_usd": 0.0, "evidenced": ev(rules)},
            "llm": {"seconds": round(secs, 3), "cost_usd": 0.0, "cost_basis": "Gemini API free tier: no charge",
                    "tokens_in": tin, "tokens_out": tout, "cost_usd_list_price_estimate": est,
                    "calls_live": calls, "rows_cached": len(mapped) - missing, "rows_uncached": missing,
                    "parse_failures": failures, "spans_kept": kept, "spans_rejected": rejected,
                    "evidenced": ev(llm)},
        },
        "cost_usd": 0.0,
        "list_price_usd_per_mtok": {"input": args.price_in, "output": args.price_out, "source": PRICE_SOURCE},
        "budget_usd": budget,
        "predictions": [{"set": m["set"], "row_id": m["row"]["row_id"],
                         "rules": [a["status"] for a in r], "llm": [a["status"] for a in acts] if acts else None}
                        for m, r, acts in zip(mapped, rules, llm)],
    }
    out = Path(args.out)
    out.write_text(redact(json.dumps(summary, indent=2), api_key) + "\n")
    rec_rules = [dict(record(m["row"]), early_response_actions=r) for m, r in zip(mapped, rules)]
    rec_llm = [dict(record(m["row"]), early_response_actions=acts, method="llm")
               for m, acts in zip(mapped, llm) if acts is not None]
    write_csv(out.parent / "records_717_rules.csv", rec_rules, FORM_FIELDS)
    write_csv(out.parent / "records_717_llm.csv", rec_llm, FORM_FIELDS)

    print(f"rules: {7 * len(mapped)} decisions, {ev(rules)} evidenced, {rules_s:.3f} s, USD 0")
    print(f"llm: {args.model}, prompt {PROMPT_SHA256[:12]}, {len(mapped) - missing}/{len(mapped)} rows cached, "
          f"{calls} live calls this run, {failures} parse failures, spans kept {kept} / rejected {rejected}, "
          f"tokens {tin} in / {tout} out, USD 0.00 actual (free tier), list-price estimate USD {est:.4f}")
    print(f"wrote {out}, {out.parent / 'records_717_rules.csv'}, {out.parent / 'records_717_llm.csv'} "
          f"({time.perf_counter() - t_run:.1f} s)")
    return status


if __name__ == "__main__":
    sys.exit(main())
