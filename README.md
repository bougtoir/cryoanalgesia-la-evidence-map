# cryoanalgesia-la-evidence-map

Frozen data and reproduction code for a scoping review that maps primary comparative evidence on cryoanalgesic
versus local-anesthetic (LA) techniques. Unit of analysis: unique patient cohort. Protocol: OSF DOI
10.17605/OSF.IO/KJ5RS. Sources searched 2026-11-09: MEDLINE via PubMed, CENTRAL, Scopus, ClinicalTrials.gov.

This version of the repository reproduces the numerical results, Tables 1–2 and Figures 1–3 of the Journal of
Anesthesia submission (Review Article; 428 primary study reports / 420 unique cohorts; Tier A/B/C 124/152/144).

## Reproduce

Python 3.10 (tested with 3.10.12). From the repository root:

```
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python scripts/reproduce_ja.py --output-dir reproduced
python scripts/verify_reproduction.py --output-dir reproduced
python -m unittest discover -s tests -v
```

No network access, credentials or external APIs are needed after `pip install`. Input files are read only.

`reproduce_ja.py` writes to `reproduced/`:

| Output | Content | Unit |
|---|---|---|
| `results.json` | every number in the manuscript, with unit, denominator and definition | record / report / cohort |
| `table1_cohorts_by_domain_tier.csv` | Table 1, all domain-by-tier cells and totals | cohort |
| `table2_tierA_by_domain.csv` | Table 2 (computed columns; "Key evidence gap" is an author annotation from `inputs/TABLE2_KEY_GAP_ANNOTATIONS.csv`) | Tier A cohort |
| `figure1_prisma_data.csv`, `Figure1_PRISMA.tiff/.png` | PRISMA-ScR flow, stage counts derived from the record ledgers in `inputs/` | record / report / cohort |
| `figure2_year_tier_data.csv`, `Figure2_year_tier.tiff/.png` | publication year by tier, 1980 onward (5 pre-1980 reports not displayed) | report |
| `figure3_domain_tier_data.csv`, `Figure3_domain_tier.tiff/.png` | clinical domain by tier | report |
| `figure_captions.txt`, `MANIFEST.json` | figure legends; SHA-256 of inputs and outputs | |

`verify_reproduction.py` recomputes everything with separate code, compares each value and table cell with the
values extracted from the submitted manuscript (`reference/JA_SUBMISSION_REFERENCE.json`, a test fixture that the
reproduction never reads), checks PRISMA arithmetic and the frozen aggregate tables, and compares the regenerated
TIFFs with the submitted TIFFs by decoded pixels. Equality is exact; exit status is non-zero on any difference.
Pixel identity was obtained with the pinned packages in `requirements.txt` (matplotlib's bundled DejaVu Sans font);
other versions can change rasterization without changing the plotted data.

## Units and rules

- Cohort-primary row: `study_id == cohort_id` in `PRIMARY_STUDY_MAP.csv`. 428 report rows, 420 cohorts, 8 linked
  secondary reports. Tier counts and Tables 1–2 use cohorts. Figures 2–3 and the 178 randomized reports use reports.
  At report level 125 rows are Tier A, because one linked secondary report is coded Tier A while its cohort-primary
  report is not. `results.json` reports both.
- Tier A = direct LA comparator. Effect directions are the authors' reported directions for the primary outcome,
  tabulated descriptively. "No significant difference" does not mean equivalence or noninferiority.
- `TIER_A_COMPLETE.csv` (124 rows) codes 3 cohorts as `NR` where `PRIMARY_STUDY_MAP.csv` uses `unclear/NR`. Both
  files give 55 cohorts with an unclear or not-reported direction.

## Data files

| File | Role |
|---|---|
| `PRIMARY_STUDY_MAP.csv`, `TIER_A_COMPLETE.csv`, `SYNTHESIS_REPORTS.csv`, `PROTOCOLS_ONGOING.csv` | included reports, Tier A extraction, tracked syntheses and protocols |
| `inputs/RETRIEVAL_LEDGER.csv` | all 43,969 retrieved records: duplicate group, source database, query |
| `inputs/SCREENING_LEDGER.csv` | 23,502 deduplicated records: internal record ID, duplicate group, title/abstract and full-text status |
| `SEARCH_STRATEGIES_FULL.md`, `SEARCH_YIELDS.csv`, `SEARCH_EXPORT_MANIFEST.csv`, `CENTRAL_EXPORT_MANIFEST.csv`, `DATA_ACQUISITION_LEDGER.csv` | executed searches, yields, export manifests and acquisition ledger |
| `PRISMA_FLOW_DATA_FINAL_RECONCILED.csv`, `CANONICAL_COUNTS_FINAL_RECONCILED.*`, `CANONICAL_SEMANTIC_ASSERTIONS.md` | frozen aggregate counts and coding rules (validation only) |
| `provenance/` | classification, cohort-linkage and QC audits from the original review (documentary) |
| `scripts/historical/` | original search, screening and document scripts (documentary; not runnable as-is) |

The six files of Online Resource 3 (`PRIMARY_STUDY_MAP.csv`, `TIER_A_COMPLETE.csv`, `SYNTHESIS_REPORTS.csv`,
`PROTOCOLS_ONGOING.csv`, `SEARCH_YIELDS.csv`, `SEARCH_STRATEGIES_FULL.md`) are byte-identical to the files here.

## Limitations

- What is reproduced: all results, tables and figures from the frozen data. What is not reproduced: the original
  database searches, retrieval and human screening/classification decisions. These are documented in
  `SEARCH_*`, `DATA_ACQUISITION_LEDGER.csv`, `provenance/` and `scripts/historical/`, but those scripts use
  workspace paths and API keys (for example the Scopus API) and the results of a re-run would change over time.
- Database exports and record-level bibliographic metadata (titles, authors, identifiers, abstracts) of the
  retrieved records are not redistributed. The two ledgers in `inputs/` keep only internal record IDs, duplicate
  groups, source database, query and screening status, which is what the PRISMA counts need. Full bibliographic
  data are provided for the included and tracked reports (`PRIMARY_STUDY_MAP.csv`, `TIER_A_COMPLETE.csv`,
  `SYNTHESIS_REPORTS.csv`, `PROTOCOLS_ONGOING.csv`); the audit tables in `provenance/` also contain short citations
  (author, year, journal, with DOI/PMID where available) of records assessed at the eligibility stage.
- Reports excluded at eligibility (662) are the eligibility-assessed records that are not in any of the three
  inclusion files. Reconciled tiers come from `PRIMARY_STUDY_MAP.csv`; the screening ledger carries no tier labels.
- The manuscript DOCX itself is not generated here.
