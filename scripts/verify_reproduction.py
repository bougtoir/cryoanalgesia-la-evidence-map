#!/usr/bin/env python3
"""Independently verify the outputs of scripts/reproduce_ja.py.

Usage: python scripts/verify_reproduction.py --output-dir reproduced

Does not import reproduce_ja.py. It (1) recomputes every result, table cell and plot-data value from the frozen
data with separate code, (2) compares the reproduced outputs with that recomputation, (3) compares them with the
values extracted from the submitted manuscript (reference/JA_SUBMISSION_REFERENCE.json), (4) compares the
regenerated TIFFs with the submitted TIFFs by decoded-pixel SHA-256, and (5) checks the frozen aggregate tables.
Exit status 0 only if every check passes. Exact equality; no numeric tolerance.
"""
import argparse, csv, hashlib, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
csv.field_size_limit(2 ** 31 - 1)
DOMAIN_ORDER = ("thoracic_chestwall vascular_access dental_oral orthopedic_msk chronic_pain_neurolysis "
                "derm_office obstetric_periop periop_other other_procedural").split()
LOCKED = {"records_identified": 43969, "records_after_dedup": 23502, "eligibility_assessed": 1231,
          "eligibility_excluded": 662, "primary_study_reports": 428, "unique_cohorts": 420,
          "linked_secondary_reports": 8, "tier_A": 124, "tier_B": 152, "tier_C": 144, "synthesis_reports": 101,
          "protocols_ongoing": 40, "randomized_reports": 178, "tierA_randomized": 77,
          "tierA_effect.favors_cryoanalgesia": 28, "tierA_effect.no_significant_difference": 35,
          "tierA_effect.favors_comparator": 6, "tierA_effect.unclear/NR": 55, "tierA_opioid_reported": 41,
          "tierA_persistent_pain_defined": 10}
checks = []


def check(name, observed, expected):
    checks.append((name, observed == expected, observed, expected))


def rows(path, base=ROOT):
    with open(os.path.join(base, path), encoding="utf-8", newline="") as f:
        return list(csv.reader(f))


def dicts(path, base=ROOT):
    r = rows(path, base)
    return [dict(zip(r[0], x)) for x in r[1:]]


def tally(items):
    t = {}
    for i in items:
        t[i] = t.get(i, 0) + 1
    return t


def independent():
    v = {}
    dup = dicts("inputs/RETRIEVAL_LEDGER.csv")
    v["records_identified"] = len(dup)
    src = tally(r["source"] for r in dup)
    for s in ("PubMed", "CENTRAL", "Scopus", "ClinicalTrials"):
        v["records_" + s] = src.get(s, 0)
    groups = set(r["duplicate_group_id"] for r in dup)
    v["records_after_dedup"] = len(groups)
    v["duplicates_removed"] = len(dup) - len(groups)
    master = dicts("inputs/SCREENING_LEDGER.csv")
    check("screening ledger: one record per duplicate group", sorted(r["duplicate_group_id"] for r in master), sorted(groups))
    status = {}
    for r in master:
        status[r["record_id"]] = (r["title_abstract_status"], r["full_text_status"])
    v["title_excluded"] = sum(1 for a, b in status.values() if a == "excluded_title")
    v["abstract_assessed"] = sum(1 for a, b in status.values() if a == "advanced")
    v["abstract_excluded"] = sum(1 for a, b in status.values() if b == "abstract_screened")
    elig = set(k for k, (a, b) in status.items() if b == "eligibility_assessed")
    v["eligibility_assessed"] = len(elig)
    prim = dicts("PRIMARY_STUDY_MAP.csv")
    syn = dicts("SYNTHESIS_REPORTS.csv")
    prot = dicts("PROTOCOLS_ONGOING.csv")
    kept = set(r["study_id"] for r in prim) | set(r["record_id"] for r in syn) | set(r["record_id"] for r in prot)
    v["eligibility_excluded"] = len(elig) - len(kept & elig)
    check("all included/tracked records are eligibility-assessed", len(kept - elig), 0)
    v["primary_study_reports"] = len(prim)
    v["synthesis_reports"] = len(syn)
    v["protocols_ongoing"] = len(prot)
    by_cohort = {}
    for r in prim:
        by_cohort.setdefault(r["cohort_id"], []).append(r)
    cohorts = []
    for cid, members in by_cohort.items():
        own = [m for m in members if m["study_id"] == cid]
        check(f"cohort {cid} has exactly one primary report", len(own), 1)
        cohorts.append(own[0])
    v["unique_cohorts"] = len(cohorts)
    v["linked_secondary_reports"] = len(prim) - len(by_cohort)
    for t in "ABC":
        v["tier_" + t] = len([c for c in cohorts if c["evidence_tier"] == t])
    v["report_level_tier_A_rows"] = len([r for r in prim if r["evidence_tier"] == "A"])
    yrs = sorted(int(r["year"]) for r in prim if r["year"].strip().isdigit())
    v["year_min"], v["year_max"] = yrs[0], yrs[-1]
    v["pre1980_reports"] = len([y for y in yrs if y < 1980])
    v["randomized_reports"] = len([r for r in prim if r["study_design"] == "RCT"])
    A = [c for c in cohorts if c["evidence_tier"] == "A"]
    for d in DOMAIN_ORDER:
        v["reports_by_domain." + d] = len([r for r in prim if r["clinical_domain"] == d])
        v["tierA_by_domain." + d] = len([c for c in A if c["clinical_domain"] == d])
    v["tierA_top3_domains_sum"] = sum(v["tierA_by_domain." + d] for d in DOMAIN_ORDER[:3])
    v["tierA_randomized"] = len([c for c in A if c["study_design"] == "RCT"])
    v["tierA_cohort_observational"] = len([c for c in A if c["study_design"] == "cohort/observational"])
    for lab in ("favors_cryoanalgesia", "no_significant_difference", "favors_comparator", "unclear/NR"):
        v["tierA_effect." + lab] = len([c for c in A if c["effect_direction"] == lab])
    v["tierA_opioid_reported"] = len([c for c in A if c["opioid_outcome"] == "reported"])
    v["tierA_persistent_pain_defined"] = len([c for c in A if c["persistent_pain_definition"].strip() not in ("", "NR")])
    check("Tier A effect directions sum to Tier A cohorts",
          sum(v["tierA_effect." + k] for k in ("favors_cryoanalgesia", "no_significant_difference", "favors_comparator", "unclear/NR")), v["tier_A"])
    t1 = {}
    for c in cohorts:
        t1[(c["clinical_domain"], c["evidence_tier"])] = t1.get((c["clinical_domain"], c["evidence_tier"]), 0) + 1
    rep = {}
    for r in prim:
        rep[(r["clinical_domain"], r["evidence_tier"])] = rep.get((r["clinical_domain"], r["evidence_tier"]), 0) + 1
    f2 = {}
    for r in prim:
        if r["year"].strip().isdigit() and int(r["year"]) >= 1980:
            f2[(int(r["year"]), r["evidence_tier"])] = f2.get((int(r["year"]), r["evidence_tier"]), 0) + 1
    return v, t1, rep, f2, A


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--output-dir", default="reproduced")
    ap.add_argument("--report", default=None, help="optional path for a Markdown report")
    a = ap.parse_args()
    out = os.path.abspath(a.output_dir)
    ref = json.load(open(os.path.join(ROOT, "reference", "JA_SUBMISSION_REFERENCE.json"), encoding="utf-8"))
    res = {k: x["value"] for k, x in json.load(open(os.path.join(out, "results.json"), encoding="utf-8")).items()}
    v, t1, rep, f2, A = independent()
    check("results.json has exactly the independently computed keys", sorted(res), sorted(v))
    for k in sorted(v):
        check(f"result {k}: reproduced vs independent", res.get(k), v[k])
    for k, vals in sorted(ref["manuscript_text_values"].items()):
        for i, x in enumerate(vals):
            check(f"manuscript text value {k} (occurrence {i + 1}) vs reproduced", res.get(k), x)
    for k, x in LOCKED.items():
        check(f"locked headline {k}", res.get(k), x)
    T1 = rows("table1_cohorts_by_domain_tier.csv", out)
    check("Table 1 reproduced vs submitted (all cells)", T1, ref["table1"])
    for i, d in enumerate(DOMAIN_ORDER, 1):
        check(f"Table 1 {d} A/B/C vs independent", [int(x) for x in T1[i][1:4]], [t1.get((d, t), 0) for t in "ABC"])
        check(f"Table 1 {d} row total", int(T1[i][4]), sum(t1.get((d, t), 0) for t in "ABC"))
    check("Table 1 column totals", [int(x) for x in T1[-1][1:]], [v["tier_A"], v["tier_B"], v["tier_C"], v["unique_cohorts"]])
    T2 = rows("table2_tierA_by_domain.csv", out)
    check("Table 2 reproduced vs submitted (all cells)", T2, ref["table2"])
    shown = [d for d in DOMAIN_ORDER if v["tierA_by_domain." + d] > 0]
    for row, d in zip(T2[1:], shown):
        sub = [c for c in A if c["clinical_domain"] == d]
        check(f"Table 2 {d} cohorts", int(row[1]), len(sub))
        check(f"Table 2 {d} RCTs", int(row[2]), len([c for c in sub if c["study_design"] == "RCT"]))
        parts = {}
        for p in row[6].split(", "):
            lab, n = p.rsplit(" ", 1)
            parts[lab] = int(n)
        indep = tally(c["effect_direction"].replace("_", " ") for c in sub)
        check(f"Table 2 {d} effect directions", parts, indep)
    check("Table 2 cohort column sums to Tier A", sum(int(r[1]) for r in T2[1:]), v["tier_A"])
    F1 = {r[0]: int(r[1]) for r in rows("figure1_prisma_data.csv", out)[1:]}
    frozen = {r["quantity"]: int(r["n"]) for r in dicts("PRISMA_FLOW_DATA_FINAL_RECONCILED.csv")}
    check("Figure 1 plot data vs frozen aggregate PRISMA table", F1, frozen)
    check("PRISMA arithmetic: assessed = excluded + primary + synthesis + protocols", F1["reports assessed for eligibility"],
          F1["reports excluded at eligibility"] + F1["primary study reports included"] + F1["synthesis reports"] + F1["protocols/ongoing"])
    check("PRISMA arithmetic: identified - duplicates = screened", F1["records identified from databases"] - F1["duplicate records removed"], F1["records screened (title)"])
    check("PRISMA arithmetic: screened - title excluded = abstract assessed", F1["records screened (title)"] - F1["records excluded at title"], F1["reports assessed at abstract/metadata"])
    check("PRISMA arithmetic: abstract assessed - excluded = eligibility assessed", F1["reports assessed at abstract/metadata"] - F1["reports excluded at abstract"], F1["reports assessed for eligibility"])
    check("PRISMA arithmetic: cohorts = A + B + C", F1["unique cohorts"], F1["Tier A (direct LA comparator)"] + F1["Tier B (indirect comparator)"] + F1["Tier C (noncomparative)"])
    canon = json.load(open(os.path.join(ROOT, "CANONICAL_COUNTS_FINAL_RECONCILED.json"), encoding="utf-8"))
    for k in ("records_identified_total", "records_after_dedup", "primary_study_reports", "unique_cohorts", "tier_A", "tier_B", "tier_C", "synthesis_reports", "protocols_ongoing", "randomized_primary"):
        rk = {"records_identified_total": "records_identified", "randomized_primary": "randomized_reports"}.get(k, k)
        check(f"canonical JSON {k} vs reproduced", res[rk], canon[k])
    F2 = rows("figure2_year_tier_data.csv", out)[1:]
    check("Figure 2 plot data vs independent (years >= 1980, report unit)", [[int(x) for x in r] for r in F2],
          [[y, f2.get((y, "A"), 0), f2.get((y, "B"), 0), f2.get((y, "C"), 0)] for y in sorted({y for y, _ in f2})])
    check("Figure 2 displayed + pre-1980 = primary reports (no undated reports)", sum(sum(int(x) for x in r[1:]) for r in F2) + v["pre1980_reports"], v["primary_study_reports"])
    F3 = rows("figure3_domain_tier_data.csv", out)[1:]
    check("Figure 3 plot data vs independent (report unit)", [[r[0]] + [int(x) for x in r[1:]] for r in F3],
          [[d, rep.get((d, "A"), 0), rep.get((d, "B"), 0), rep.get((d, "C"), 0)] for d in DOMAIN_ORDER])
    check("Figure 3 totals = primary reports", sum(sum(int(x) for x in r[1:]) for r in F3), v["primary_study_reports"])
    caps = open(os.path.join(out, "figure_captions.txt"), encoding="utf-8").read().splitlines()
    check("figure captions vs submitted legends", caps, ref["figure_legends"])
    try:
        from PIL import Image
        for f, exp in ref["figures"].items():
            p = os.path.join(out, f + ".tiff")
            im = Image.open(p)
            check(f"{f}.tiff dpi", [round(x) for x in im.info.get("dpi", (0, 0))], exp["dpi"])
            im = im.convert("RGB")
            check(f"{f}.tiff size (px)", list(im.size), exp["size"])
            check(f"{f}.tiff decoded pixels identical to submitted", hashlib.sha256(im.tobytes()).hexdigest(), exp["rgb_sha256"])
    except FileNotFoundError as e:
        check("figures present", str(e), "")
    bad = [c for c in checks if not c[1]]
    lines = ["| Check | Result | Observed | Expected |", "|---|---|---|---|"]
    for n, ok, o, e in checks:
        lines.append(f"| {n} | {'PASS' if ok else 'FAIL'} | {str(o)[:80]} | {str(e)[:80]} |")
    lines.append(f"\nOverall: {'PASS' if not bad else 'FAIL'} ({len(checks) - len(bad)}/{len(checks)})")
    if a.report:
        open(a.report, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    for n, ok, o, e in bad:
        print(f"FAIL {n}: observed {str(o)[:200]} expected {str(e)[:200]}")
    print(lines[-1].strip())
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
