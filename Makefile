# SilentStates Makefile — target contract (v1.2.1)
# NETWORK targets: fetch, ablation-live. Everything else runs with the offline guard:
# tools/offline_guard/sitecustomize.py makes socket.connect raise when SILENTSTATES_OFFLINE=1.
# A judge's fresh clone needs only: `make verify-offline` (no network, no raw PDFs).

SHELL := /bin/bash
PY    ?= python3
OFF   := SILENTSTATES_OFFLINE=1 PYTHONPATH=tools/offline_guard:.
RAW   := data/raw
OUT   := outputs

.PHONY: all fetch parse matrix numbers forms ablation ablation-check ablation-live eval check-schema check-numbers \
        check-numbers-prefreeze docs docs-check timeline test-unit test-exploratory test-golden demo-offline \
        verify-offline score-holdout clean help

help:            ## list targets
	@grep -E '^[a-z-]+:.*##' Makefile | sed 's/:.*##/ —/'

fetch:           ## NETWORK. Download PDFs in data/manifest.csv + 717_assessment_tool_v2.docx to data/raw (gitignored); fail on any sha256 mismatch
	$(PY) -m a.fetch --manifest data/manifest.csv --out $(RAW) --verify

parse:           ## needs data/raw. -> outputs/outbreaks.csv + outputs/week_headers.csv
	@test -d $(RAW) || (echo "run 'make fetch' first (raw PDFs are not redistributed)"; exit 2)
	$(OFF) $(PY) -m a.parse --raw $(RAW) --manifest data/manifest.csv --out $(OUT)

matrix: parse    ## -> outputs/filing_matrix.csv + outputs/errata.csv + outputs/interval_outliers.csv (rows > 60 d or < 0 d, with page_anchor)
	$(OFF) $(PY) -m a.matrix --in $(OUT) --out $(OUT)

numbers:         ## from committed outputs/ -> outputs/numbers.json (Lane A corpus keys; other keys kept, required keys stubbed null)
	$(OFF) $(PY) -m a.numbers --outputs $(OUT)

forms:           ## -> outputs/records_717.csv + outputs/records_717/*.docx. Uses data/raw/717_assessment_tool_v2.docx; if missing or its structure fails validation,
                 ## a/fill_717.py falls back to a replica whose page 1 is labelled 'SilentStates replica of 7-1-7 Assessment Tool v.2 — not the official file'
	$(OFF) $(PY) -m a.fill_717 --in $(OUT)/outbreaks.csv --template $(RAW)/717_assessment_tool_v2.docx --out $(OUT)

ablation:        ## OFFLINE replay of outputs/llm_cache.jsonl; fails if any decision is uncached. -> ablation.json + records_717_{rules,llm}.csv (25 SPLIT rows)
	$(OFF) $(PY) -m a.llm_arm --replay-only --cache $(OUT)/llm_cache.jsonl --out $(OUT)/ablation.json

ablation-check:  ## replay the cache into a temp dir and require identical predictions to the committed files (writes nothing in outputs/)
	@rm -rf .ablation_check && mkdir -p .ablation_check
	$(OFF) $(PY) -m a.llm_arm --replay-only --cache $(OUT)/llm_cache.jsonl --out .ablation_check/ablation.json
	@$(OFF) $(PY) -c 'import json,filecmp,sys; d=".ablation_check/"; o="$(OUT)/"; strip=lambda a: {k:({kk:{x:y for x,y in vv.items() if x!="seconds"} if isinstance(vv,dict) else vv for kk,vv in v.items()} if k=="arms" else v) for k,v in a.items()}; same=strip(json.load(open(d+"ablation.json")))==strip(json.load(open(o+"ablation.json"))) and all(filecmp.cmp(d+f,o+f,shallow=False) for f in ("records_717_rules.csv","records_717_llm.csv")); print("ablation-check:", "identical to committed outputs (timing ignored)" if same else "DIFFERS from committed outputs"); sys.exit(0 if same else 1)'
	@rm -rf .ablation_check

ablation-live:   ## NETWORK. Fill the cache once (temp 0, USD 5 hard cap)
	$(PY) -m a.llm_arm --live --budget-usd 5 --cache $(OUT)/llm_cache.jsonl --out $(OUT)/ablation.json

eval:            ## K1-K5 -> eval/RESULTS.md + merges keys into outputs/numbers.json
	$(OFF) $(PY) eval/eval.py --all --out eval/RESULTS.md --numbers $(OUT)/numbers.json

check-schema:    ## validate every output CSV/JSON row against schema.json
	$(OFF) $(PY) scripts/check_schema.py --schema schema.json --outputs $(OUT)

check-numbers:   ## STRICT (post-freeze): every {{key}} in the doc sources exists in numbers.json and none is pending
	$(OFF) $(PY) scripts/check_numbers.py --numbers $(OUT)/numbers.json --docs docs/README.src.md docs/SCRIPT.src.md

check-numbers-prefreeze: ## same, but K1/K3 keys may still be null; the rendered docs then say "pending" in words
	$(OFF) $(PY) scripts/check_numbers.py --numbers $(OUT)/numbers.json --docs docs/README.src.md docs/SCRIPT.src.md --allow-pending

docs:            ## render README.md + demo/SCRIPT.md from docs/*.src.md and numbers.json (no raw placeholders on GitHub)
	$(OFF) $(PY) scripts/render_docs.py

docs-check:      ## fail if README.md / demo/SCRIPT.md are stale vs their sources
	$(OFF) $(PY) scripts/render_docs.py --check

timeline:        ## EXPLORATORY: dated evidence from notes -> outputs/timeline_evidence.csv + tl_* keys (eval/ADDENDUM_TIMELINE.md)
	$(OFF) $(PY) -m exploratory.timeline --in $(OUT)/outbreaks.csv --out $(OUT)/timeline_evidence.csv --numbers $(OUT)/numbers.json

test-unit:       ## pure-function tests (date/UID repair, office-line strip, state resolution); no PDFs needed
	$(OFF) $(PY) -m pytest tests/unit -q

test-exploratory: ## timeline extractor unit tests + verbatim-quote invariant on the committed evidence
	$(OFF) $(PY) -m pytest tests/exploratory -q

test-app:        ## local app server tests (loopback only; the guard allows loopback)
	$(OFF) $(PY) -m pytest explorer/tests -q

test-golden:     ## needs data/raw; 5 edge-case pages pinned by sha256
	@test -d $(RAW) || (echo "SKIP test-exploratory: ## timeline extractor unit tests + verbatim-quote invariant on the committed evidence
	$(OFF) $(PY) -m pytest tests/exploratory -q

test-app:        ## local app server tests (loopback only; the guard allows loopback)
	$(OFF) $(PY) -m pytest explorer/tests -q

test-golden: raw PDFs not present (run make fetch)"; exit 0)
	$(OFF) $(PY) -m pytest tests/golden -q

demo-offline:    ## < 10 s, committed outputs only: headline table, 1 row + #page link, opens explorer/matrix.html path
	$(OFF) $(PY) -c 'import subprocess,sys; subprocess.run(sys.argv[1:], timeout=10, check=True)' $(PY) -m a.demo --outputs $(OUT)

verify-offline: check-schema test-unit test-exploratory test-app ablation-check eval check-numbers-prefreeze docs-check demo-offline  ## what a judge runs on a fresh clone

score-holdout:   ## run ONCE at freeze; refuses if HEAD is not tagged v1.0-freeze
	@git describe --exact-match --tags HEAD | grep -q '^v1.0-freeze$$' || (echo "not at v1.0-freeze"; exit 3)
	$(OFF) $(PY) eval/eval.py --k1 --k3 --holdout --record-commit --out eval/RESULTS.md --numbers $(OUT)/numbers.json \
	    --k3-rules $(OUT)/records_717_rules.csv --k3-llm $(OUT)/records_717_llm.csv --ablation $(OUT)/ablation.json

all: fetch parse matrix numbers forms ablation timeline eval docs check-schema check-numbers-prefreeze demo-offline

clean:
	rm -rf $(RAW) .pytest_cache
