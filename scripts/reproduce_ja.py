#!/usr/bin/env python3
"""Reproduce the numerical results, Tables 1-2 and Figures 1-3 of the Journal of Anesthesia submission
from the frozen data files in this repository.

Usage: python scripts/reproduce_ja.py --output-dir reproduced

Inputs (read-only): inputs/RETRIEVAL_LEDGER.csv, inputs/SCREENING_LEDGER.csv, PRIMARY_STUDY_MAP.csv,
SYNTHESIS_REPORTS.csv, PROTOCOLS_ONGOING.csv, inputs/TABLE2_KEY_GAP_ANNOTATIONS.csv. No network access, no credentials, no absolute paths.
"""
import argparse, csv, hashlib, json, os, sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
csv.field_size_limit(2 ** 31 - 1)

DOMS = ["thoracic_chestwall", "vascular_access", "dental_oral", "orthopedic_msk", "chronic_pain_neurolysis",
        "derm_office", "obstetric_periop", "periop_other", "other_procedural"]
DOMLBL = {"thoracic_chestwall": "thoracic/chest wall", "vascular_access": "vascular access",
          "dental_oral": "dental/oral", "orthopedic_msk": "orthopedic/musculoskeletal",
          "chronic_pain_neurolysis": "chronic pain neurolysis", "derm_office": "dermatologic/office",
          "obstetric_periop": "obstetric/perioperative", "periop_other": "other perioperative",
          "other_procedural": "other procedural"}
SOURCES = [("PubMed", "MEDLINE via PubMed"), ("CENTRAL", "CENTRAL"), ("Scopus", "Scopus"),
           ("ClinicalTrials", "ClinicalTrials.gov")]
FIG2_MIN_YEAR = 1980


def read_csv(path, root=ROOT):
    with open(os.path.join(root, path), encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def cohort_primary(prim):
    """One row per unique cohort: the report whose study_id equals its cohort_id."""
    return [r for r in prim if r["study_id"] == r["cohort_id"]]


def prisma_counts(dup, master, prim, syn, prot):
    """Stage counts derived from the record-level ledgers (not from the frozen aggregate PRISMA table)."""
    groups = {r["duplicate_group_id"] for r in dup}
    retained = master
    if len(retained) != len(groups) or {r["duplicate_group_id"] for r in retained} != groups:
        raise ValueError("screening ledger does not have exactly one record per duplicate group")
    tstat = Counter(r["title_abstract_status"] for r in retained)
    fstat = Counter(r["full_text_status"] for r in retained)
    elig_ids = {r["record_id"] for r in retained if r["full_text_status"] == "eligibility_assessed"}
    included = {"primary": {r["study_id"] for r in prim}, "synthesis": {r["record_id"] for r in syn},
                "protocol": {r["record_id"] for r in prot}}
    for k, ids in included.items():
        if not ids <= elig_ids:
            raise ValueError(f"{k} records not all eligibility-assessed")
    if (included["primary"] & included["synthesis"]) or (included["primary"] & included["protocol"]) or \
            (included["synthesis"] & included["protocol"]):
        raise ValueError("record in more than one inclusion category")
    cp = cohort_primary(prim)
    tier = Counter(r["evidence_tier"] for r in cp)
    src = Counter(r["source"] for r in dup)
    d = {"records identified from databases": len(dup)}
    for key, label in SOURCES:
        d[label] = src[key]
    d.update({
        "duplicate records removed": len(dup) - len(groups),
        "records screened (title)": len(groups),
        "records excluded at title": tstat["excluded_title"],
        "reports assessed at abstract/metadata": tstat["advanced"],
        "reports excluded at abstract": fstat["abstract_screened"],
        "reports assessed for eligibility": len(elig_ids),
        "reports excluded at eligibility": len(elig_ids - set().union(*included.values())),
        "primary study reports included": len(prim),
        "unique cohorts": len(cp),
        "linked secondary reports": len(prim) - len(cp),
        "Tier A (direct LA comparator)": tier["A"],
        "Tier B (indirect comparator)": tier["B"],
        "Tier C (noncomparative)": tier["C"],
        "synthesis reports": len(syn),
        "protocols/ongoing": len(prot),
    })
    return d


def results(prim, flow):
    cp = cohort_primary(prim)
    ta = [r for r in cp if r["evidence_tier"] == "A"]
    years = [int(r["year"]) for r in prim if r["year"].isdigit()]
    res = {}

    def put(k, v, unit, denom, definition):
        res[k] = {"value": v, "unit": unit, "denominator": denom, "definition": definition}
    put("records_identified", flow["records identified from databases"], "record", None, "rows of inputs/RETRIEVAL_LEDGER.csv")
    for key, label in SOURCES:
        put("records_" + key, flow[label], "record", "records_identified", f"RETRIEVAL_LEDGER source == {key}")
    put("duplicates_removed", flow["duplicate records removed"], "record", "records_identified", "records - duplicate groups")
    put("records_after_dedup", flow["records screened (title)"], "record", None, "distinct duplicate_group_id")
    put("title_excluded", flow["records excluded at title"], "record", "records_after_dedup", "title_abstract_status == excluded_title")
    put("abstract_assessed", flow["reports assessed at abstract/metadata"], "record", "records_after_dedup", "title_abstract_status == advanced")
    put("abstract_excluded", flow["reports excluded at abstract"], "record", "abstract_assessed", "full_text_status == abstract_screened")
    put("eligibility_assessed", flow["reports assessed for eligibility"], "record", "abstract_assessed", "full_text_status == eligibility_assessed")
    put("eligibility_excluded", flow["reports excluded at eligibility"], "record", "eligibility_assessed", "eligibility-assessed records not in primary/synthesis/protocol files")
    put("primary_study_reports", len(prim), "report", None, "rows of PRIMARY_STUDY_MAP.csv")
    put("unique_cohorts", len(cp), "cohort", None, "rows with study_id == cohort_id")
    put("linked_secondary_reports", len(prim) - len(cp), "report", "primary_study_reports", "rows with study_id != cohort_id")
    for t in "ABC":
        put("tier_" + t, sum(r["evidence_tier"] == t for r in cp), "cohort", "unique_cohorts", f"cohort-primary evidence_tier == {t}")
    put("report_level_tier_A_rows", sum(r["evidence_tier"] == "A" for r in prim), "report", "primary_study_reports",
        "all report rows with evidence_tier == A (Figs. 2-3 unit; differs from cohort count via linked secondary reports)")
    put("synthesis_reports", flow["synthesis reports"], "report", None, "rows of SYNTHESIS_REPORTS.csv")
    put("protocols_ongoing", flow["protocols/ongoing"], "record", None, "rows of PROTOCOLS_ONGOING.csv")
    put("year_min", min(years), "year", None, "earliest report year")
    put("year_max", max(years), "year", None, "latest report year")
    put("randomized_reports", sum(r["study_design"] == "RCT" for r in prim), "report", "primary_study_reports", "study_design == RCT")
    put("pre1980_reports", sum(y < FIG2_MIN_YEAR for y in years), "report", "primary_study_reports", "year < 1980 (not displayed in Fig. 2)")
    for d in DOMS:
        put("reports_by_domain." + d, sum(r["clinical_domain"] == d for r in prim), "report", "primary_study_reports", "clinical_domain")
        put("tierA_by_domain." + d, sum(r["clinical_domain"] == d for r in ta), "cohort", "tier_A", "Tier A cohort clinical_domain")
    put("tierA_top3_domains_sum", sum(sum(r["clinical_domain"] == d for r in ta) for d in DOMS[:3]), "cohort", "tier_A",
        "thoracic/chest wall + vascular access + dental/oral")
    put("tierA_randomized", sum(r["study_design"] == "RCT" for r in ta), "cohort", "tier_A", "study_design == RCT")
    put("tierA_cohort_observational", sum(r["study_design"] == "cohort/observational" for r in ta), "cohort", "tier_A", "study_design == cohort/observational")
    for lab in ["favors_cryoanalgesia", "no_significant_difference", "favors_comparator", "unclear/NR"]:
        put("tierA_effect." + lab, sum(r["effect_direction"] == lab for r in ta), "cohort", "tier_A",
            "reported direction for the primary outcome (descriptive; not equivalence or noninferiority)")
    put("tierA_opioid_reported", sum(r["opioid_outcome"] == "reported" for r in ta), "cohort", "tier_A", "opioid_outcome == reported")
    put("tierA_persistent_pain_defined", sum(r["persistent_pain_definition"] not in ("", "NR") for r in ta), "cohort", "tier_A",
        "persistent_pain_definition not blank/NR")
    return res


def table1(prim):
    cp = cohort_primary(prim)
    rows = []
    for d in DOMS:
        n = [sum(1 for r in cp if r["clinical_domain"] == d and r["evidence_tier"] == t) for t in "ABC"]
        rows.append([DOMLBL[d]] + n + [sum(n)])
    tot = [sum(r[i] for r in rows) for i in (1, 2, 3)]
    rows.append(["Total"] + tot + [sum(tot)])
    return [["Domain", "Tier A", "Tier B", "Tier C", "Total"]] + rows


def table2(prim, gaps):
    ta = [r for r in cohort_primary(prim) if r["evidence_tier"] == "A"]
    out = [["Domain", "Tier A cohorts", "RCTs", "Dominant cryo modality", "Main LA comparator",
            "Principal outcomes", "Effect directions", "Key evidence gap"]]
    for d in DOMS:
        rows = [r for r in ta if r["clinical_domain"] == d]
        if not rows:
            continue
        mod = Counter(r["cryo_modality"] for r in rows).most_common(1)
        comp = Counter((r["LA_type"] or "NR") for r in rows).most_common(1)
        outc = Counter(r["primary_outcome"] for r in rows).most_common(2)
        dirs = Counter(r["effect_direction"] for r in rows)
        out.append([DOMLBL[d], len(rows), sum(r["study_design"] == "RCT" for r in rows), mod[0][0], comp[0][0],
                    "; ".join(o[0] for o in outc),
                    ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in dirs.most_common()), gaps[d]])
    return out


def fig2_data(prim):
    years = {}
    for r in prim:
        if not r["year"].isdigit():
            continue
        years.setdefault(int(r["year"]), Counter())[r["evidence_tier"]] += 1
    return [[y, years[y]["A"], years[y]["B"], years[y]["C"]] for y in sorted(years) if y >= FIG2_MIN_YEAR]


def fig3_data(prim):
    c = Counter((r["clinical_domain"], r["evidence_tier"]) for r in prim)
    return [[d, c[(d, "A")], c[(d, "B")], c[(d, "C")]] for d in DOMS]


def captions(res):
    return ["Fig. 1 PRISMA-ScR flow diagram of record identification, screening, eligibility, and inclusion",
            f"Fig. 2 Publication year of primary study reports by evidence tier, 1980 onward "
            f"({res['pre1980_reports']['value']} reports published before 1980 are not shown)",
            "Fig. 3 Primary study reports by clinical domain and evidence tier"]


def make_figures(flow, f2, f3, out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
    from PIL import Image
    matplotlib.rcdefaults()  # ignore any user matplotlibrc / style so output matches the submitted figures
    plt.rcParams["font.family"] = "DejaVu Sans"
    plt.rcParams["hatch.linewidth"] = 0.6
    plt.rcParams["xtick.labelsize"] = 7

    def save(name):
        plt.savefig(os.path.join(out, name + ".png"), dpi=600, facecolor="white")
        tif = os.path.join(out, name + ".tiff")
        plt.savefig(tif, dpi=600, facecolor="white", pil_kwargs={"compression": "tiff_lzw"})
        Image.open(tif).convert("RGB").save(tif, dpi=(600, 600), compression="tiff_lzw")
        plt.close()
    d = flow
    fig, ax = plt.subplots(figsize=(6.85, 6.4)); ax.axis("off")

    def box(x, y, w, h, txt, fs=7):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02", fc="#eef3f8", ec="#335", lw=1))
        ax.text(x + w / 2, y + h / 2, txt, ha="center", va="center", fontsize=fs)

    def arrow(x1, y1, x2, y2):
        ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="->", mutation_scale=14, color="#335"))
    box(0.05, 0.88, 0.5, 0.09, f'Records identified (n = {d["records identified from databases"]:,})\nPubMed n={d["MEDLINE via PubMed"]:,}; CENTRAL n={d["CENTRAL"]:,}\nScopus n={d["Scopus"]:,}; CT.gov n={d["ClinicalTrials.gov"]:,}')
    box(0.62, 0.88, 0.33, 0.09, f'Duplicate records removed\n(n = {d["duplicate records removed"]:,})')
    box(0.05, 0.70, 0.5, 0.09, f'Records screened at title level\n(n = {d["records screened (title)"]:,})')
    box(0.62, 0.70, 0.33, 0.09, f'Records excluded at title level\n(n = {d["records excluded at title"]:,})')
    box(0.05, 0.52, 0.5, 0.09, f'Records assessed at abstract/metadata level\n(n = {d["reports assessed at abstract/metadata"]:,})')
    box(0.62, 0.52, 0.33, 0.09, f'Records excluded at abstract level\n(n = {d["reports excluded at abstract"]:,})')
    box(0.05, 0.34, 0.5, 0.09, f'Reports assessed for eligibility\n(n = {d["reports assessed for eligibility"]:,})')
    box(0.62, 0.34, 0.33, 0.09, f'Reports excluded at eligibility\n(n = {d["reports excluded at eligibility"]:,})')
    box(0.05, 0.14, 0.5, 0.12, f'Primary study reports included (n = {d["primary study reports included"]:,})\nUnique cohorts n = {d["unique cohorts"]}; linked secondary n = {d["linked secondary reports"]}\nTier A n = {d["Tier A (direct LA comparator)"]}; Tier B n = {d["Tier B (indirect comparator)"]}; Tier C n = {d["Tier C (noncomparative)"]}')
    box(0.62, 0.14, 0.33, 0.12, f'Tracked separately\nSynthesis reports n = {d["synthesis reports"]}\nProtocols/ongoing n = {d["protocols/ongoing"]}')
    for y1, y2 in [(0.88, 0.79), (0.70, 0.61), (0.52, 0.43), (0.34, 0.26)]:
        arrow(0.30, y1, 0.30, y2)
    for y in [0.925, 0.745, 0.565, 0.385, 0.20]:
        arrow(0.55, y, 0.62, y)
    ax.set_xlim(0, 1); ax.set_ylim(0.1, 1)
    plt.tight_layout(); save("Figure1_PRISMA")

    def stacked(xs, A, B, C, labels):
        ax.bar(xs, A, label=labels[0], color="#2b6cb0")
        ax.bar(xs, B, bottom=A, label=labels[1], color="#90cdf4", hatch="////", edgecolor="#1a365d", linewidth=0.4)
        ax.bar(xs, C, bottom=[a + b for a, b in zip(A, B)], label=labels[2], color="#ffffff", edgecolor="#4a5568", linewidth=0.4)
    fig, ax = plt.subplots(figsize=(6.85, 4.2))
    x = range(len(f3))
    stacked(x, [r[1] for r in f3], [r[2] for r in f3], [r[3] for r in f3],
            ["Tier A (direct LA comparator)", "Tier B (indirect comparator)", "Tier C (noncomparative)"])
    ax.set_xticks(list(x)); ax.set_xticklabels(["Thoracic/\nchest wall", "Vascular\naccess", "Dental/\noral", "Orthopedic/\nMSK", "Chronic\npain\nneurolysis", "Derm/\noffice", "Obstetric\nperiop", "Periop\nother", "Other\nprocedural"], fontsize=9)
    ax.set_ylabel("Primary study reports (n)"); ax.legend(fontsize=8)
    ax.spines[["top", "right"]].set_visible(False)
    plt.tight_layout(); save("Figure3_domain_tier")
    fig, ax = plt.subplots(figsize=(6.85, 4.2))
    stacked([r[0] for r in f2], [r[1] for r in f2], [r[2] for r in f2], [r[3] for r in f2], ["Tier A", "Tier B", "Tier C"])
    ax.set_xlabel("Publication year"); ax.set_ylabel("Primary study reports (n)"); ax.legend(fontsize=8)
    ax.spines[["top", "right"]].set_visible(False)
    plt.tight_layout(); save("Figure2_year_tier")


def write_csv(path, rows):
    with open(path, "w", encoding="utf-8", newline="") as f:
        csv.writer(f).writerows(rows)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


INPUTS = ["inputs/RETRIEVAL_LEDGER.csv", "inputs/SCREENING_LEDGER.csv", "PRIMARY_STUDY_MAP.csv", "SYNTHESIS_REPORTS.csv",
          "PROTOCOLS_ONGOING.csv", "inputs/TABLE2_KEY_GAP_ANNOTATIONS.csv"]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--output-dir", default="reproduced")
    ap.add_argument("--no-figures", action="store_true")
    a = ap.parse_args(argv)
    out = os.path.abspath(a.output_dir)
    o, root = os.path.normcase(os.path.realpath(out)), os.path.normcase(os.path.realpath(ROOT))
    try:
        inside = os.path.commonpath([o, root]) == root
    except ValueError:  # different drives on Windows
        inside = False
    if inside and os.path.relpath(o, root).split(os.sep)[0] in (".", "inputs", "scripts", "reference", "tests", "provenance"):
        sys.exit("refusing to write outputs into the repository root or source folders")
    os.makedirs(out, exist_ok=True)
    dup, master = read_csv("inputs/RETRIEVAL_LEDGER.csv"), read_csv("inputs/SCREENING_LEDGER.csv")
    prim = read_csv("PRIMARY_STUDY_MAP.csv")
    syn, prot = read_csv("SYNTHESIS_REPORTS.csv"), read_csv("PROTOCOLS_ONGOING.csv")
    gaps = {r["clinical_domain"]: r["key_evidence_gap"] for r in read_csv("inputs/TABLE2_KEY_GAP_ANNOTATIONS.csv")}
    flow = prisma_counts(dup, master, prim, syn, prot)
    res = results(prim, flow)
    f2, f3 = fig2_data(prim), fig3_data(prim)
    with open(os.path.join(out, "results.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1)
    written = ["results.json", "table1_cohorts_by_domain_tier.csv", "table2_tierA_by_domain.csv", "figure1_prisma_data.csv",
               "figure2_year_tier_data.csv", "figure3_domain_tier_data.csv", "figure_captions.txt"]
    write_csv(os.path.join(out, "table1_cohorts_by_domain_tier.csv"), table1(prim))
    write_csv(os.path.join(out, "table2_tierA_by_domain.csv"), table2(prim, gaps))
    write_csv(os.path.join(out, "figure1_prisma_data.csv"), [["quantity", "n"]] + [[k, v] for k, v in flow.items()])
    write_csv(os.path.join(out, "figure2_year_tier_data.csv"), [["year", "tier_A_reports", "tier_B_reports", "tier_C_reports"]] + f2)
    write_csv(os.path.join(out, "figure3_domain_tier_data.csv"), [["clinical_domain", "tier_A_reports", "tier_B_reports", "tier_C_reports"]] + f3)
    with open(os.path.join(out, "figure_captions.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(captions(res)) + "\n")
    if not a.no_figures:
        make_figures(flow, f2, f3, out)
        written += [f"{n}.{e}" for n in ("Figure1_PRISMA", "Figure2_year_tier", "Figure3_domain_tier") for e in ("png", "tiff")]
    man = {"inputs": {p: sha256(os.path.join(ROOT, p)) for p in INPUTS},
           "outputs": {n: sha256(os.path.join(out, n)) for n in sorted(written)}}
    with open(os.path.join(out, "MANIFEST.json"), "w", encoding="utf-8") as f:
        json.dump(man, f, indent=1)
    print(f"wrote {len(man['outputs'])} files to {out}")


if __name__ == "__main__":
    main()
