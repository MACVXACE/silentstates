# SilentStates Makefile — target contract (v1.2.1)
# NETWORK targets: fetch, ablation-live. Everything else runs with the offline guard:
# tools/offline_guard/sitecustomize.py makes socket.connect raise when SILENTSTATES_OFFLINE=1.
# A judge's fresh clone needs only: `make verify-offline` (no network, no raw PDFs).

SHELL := /bin/bash
PY    ?= python3
OFF   := SILENTSTATES_OFFLINE=1 PYTHONPATH=tools/offline_guard:.
RAW   := data/raw
OUT   := outputs

.PHONY: all fetch parse matrix numbers forms ablation ablation-live eval check-schema check-numbers \
        test-unit test-golden demo-offline verify-offline score-holdout clean help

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

ablation-live:   ## NETWORK. Fill the cache once (temp 0, USD 5 hard cap)
	$(PY) -m a.llm_arm --live --budget-usd 5 --cache $(OUT)/llm_cache.jsonl --out $(OUT)/ablation.json

eval:            ## K1-K5 -> eval/RESULTS.md + merges keys into outputs/numbers.json
	$(OFF) $(PY) eval/eval.py --all --out eval/RESULTS.md --numbers $(OUT)/numbers.json

check-schema:    ## validate every output CSV/JSON row against schema.json
	$(OFF) $(PY) scripts/check_schema.py --schema schema.json --outputs $(OUT)

check-numbers:   ## every number in README.md / demo/SCRIPT.md must match outputs/numbers.json
	$(OFF) $(PY) scripts/check_numbers.py --numbers $(OUT)/numbers.json --docs README.md demo/SCRIPT.md

test-unit:       ## pure-function tests (date/UID repair, office-line strip, state resolution); no PDFs needed
	$(OFF) $(PY) -m pytest tests/unit -q

test-golden:     ## needs data/raw; 5 edge-case pages pinned by sha256
	@test -d $(RAW) || (echo "SKIP test-golden: raw PDFs not present (run make fetch)"; exit 0)
	$(OFF) $(PY) -m pytest tests/golden -q

demo-offline:    ## < 10 s, committed outputs only: headline table, 1 row + #page link, opens explorer/matrix.html path
	$(OFF) $(PY) -c 'import subprocess,sys; subprocess.run(sys.argv[1:], timeout=10, check=True)' $(PY) -m a.demo --outputs $(OUT)

verify-offline: check-schema test-unit ablation eval check-numbers demo-offline  ## what a judge runs on a fresh clone

score-holdout:   ## run ONCE at freeze; refuses if HEAD is not tagged v1.0-freeze
	@git describe --exact-match --tags HEAD | grep -q '^v1.0-freeze$$' || (echo "not at v1.0-freeze"; exit 3)
	$(OFF) $(PY) eval/eval.py --k1 --k3 --holdout --record-commit --out eval/RESULTS.md --numbers $(OUT)/numbers.json \
	    --k3-rules $(OUT)/records_717_rules.csv --k3-llm $(OUT)/records_717_llm.csv --ablation $(OUT)/ablation.json

all: fetch parse matrix numbers forms ablation eval check-schema check-numbers demo-offline

clean:
	rm -rf $(RAW) .pytest_cache
