"""Synthetic unit tests for scripts/reproduce_ja.py (standard library unittest).
Run: python -m unittest discover -s tests -v"""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import reproduce_ja as R


def rep(sid, cid, tier, dom="thoracic_chestwall", year="2020", design="RCT", eff="favors_cryoanalgesia",
        opioid="reported", persist="NR", modality="m1", la="lidocaine", outcome="pain"):
    return {"study_id": sid, "cohort_id": cid, "evidence_tier": tier, "clinical_domain": dom, "year": year,
            "study_design": design, "effect_direction": eff, "opioid_outcome": opioid,
            "persistent_pain_definition": persist, "cryo_modality": modality, "LA_type": la, "primary_outcome": outcome}


GAPS = {d: "gap " + d for d in R.DOMS}


class Synthetic(unittest.TestCase):
    def setUp(self):
        self.prim = [
            rep("S1", "S1", "B"),
            rep("S2", "S1", "A"),                       # linked secondary, conflicting tier
            rep("S3", "S3", "A", persist="", opioid=""),  # missing outcome fields
            rep("S4", "S4", "A", persist="12-month NRS>3", eff="no_significant_difference", la=""),
            rep("S5", "S5", "C", dom="dental_oral", year="1975"),  # pre-1980
            rep("S6", "S6", "C", dom="dental_oral", year="n.d."),  # undated
        ]
        self.flow = {"records identified from databases": 0, "records screened (title)": 0, "duplicate records removed": 0,
                     "records excluded at title": 0, "reports assessed at abstract/metadata": 0, "reports excluded at abstract": 0,
                     "reports assessed for eligibility": 0, "reports excluded at eligibility": 0, "synthesis reports": 0,
                     "protocols/ongoing": 0, "MEDLINE via PubMed": 0, "CENTRAL": 0, "Scopus": 0, "ClinicalTrials.gov": 0}

    def res(self):
        return {k: v["value"] for k, v in R.results(self.prim, self.flow).items()}

    def test_linked_secondary_not_a_cohort(self):
        r = self.res()
        self.assertEqual(r["primary_study_reports"], 6)
        self.assertEqual(r["unique_cohorts"], 5)
        self.assertEqual(r["linked_secondary_reports"], 1)

    def test_conflicting_tier_uses_cohort_primary(self):
        r = self.res()
        self.assertEqual((r["tier_A"], r["tier_B"], r["tier_C"]), (2, 1, 2))
        self.assertEqual(r["report_level_tier_A_rows"], 3)
        f3 = dict((x[0], x[1:]) for x in R.fig3_data(self.prim))
        self.assertEqual(f3["thoracic_chestwall"], [3, 1, 0])

    def test_missing_outcome_fields_not_counted(self):
        r = self.res()
        self.assertEqual(r["tierA_opioid_reported"], 1)
        self.assertEqual(r["tierA_persistent_pain_defined"], 1)

    def test_zero_cells_and_table2_skip(self):
        t1 = R.table1(self.prim)
        row = {x[0]: x[1:] for x in t1[1:]}
        self.assertEqual(row["vascular access"], [0, 0, 0, 0])
        self.assertEqual(row["Total"], [2, 1, 2, 5])
        t2 = R.table2(self.prim, GAPS)
        self.assertEqual([x[0] for x in t2[1:]], ["thoracic/chest wall"])
        self.assertEqual(t2[1][4], "lidocaine")  # blank LA_type becomes NR only if most common
        self.assertEqual(t2[1][6], "favors cryoanalgesia 1, no significant difference 1")

    def test_pre1980_display_exclusion(self):
        r = self.res()
        self.assertEqual(r["pre1980_reports"], 1)
        self.assertEqual(r["year_min"], 1975)
        self.assertEqual([x[0] for x in R.fig2_data(self.prim)], [2020])
        self.assertIn("1 reports published before 1980", R.captions(R.results(self.prim, self.flow))[1])

    def test_prisma_from_ledgers(self):
        dup = [{"duplicate_group_id": g, "source": s} for g, s in [("g1", "PubMed"), ("g1", "Scopus"), ("g2", "CENTRAL"), ("g3", "ClinicalTrials")]]
        master = [{"record_id": "S1", "title_abstract_status": "advanced", "full_text_status": "eligibility_assessed"},
                  {"record_id": "X", "title_abstract_status": "advanced", "full_text_status": "eligibility_assessed"},
                  {"record_id": "Y", "title_abstract_status": "excluded_title", "full_text_status": "not_assessed"}]
        master = [dict(m, duplicate_group_id=g) for m, g in zip(master, ["g1", "g2", "g3"])]
        prim = [rep("S1", "S1", "A")]
        f = R.prisma_counts(dup, master, prim, [], [])
        self.assertEqual(f["records identified from databases"], 4)
        self.assertEqual(f["duplicate records removed"], 1)
        self.assertEqual(f["reports excluded at eligibility"], 1)
        self.assertEqual(f["Tier A (direct LA comparator)"], 1)
        with self.assertRaises(ValueError):
            R.prisma_counts(dup, master, [rep("Z", "Z", "A")], [], [])

    def test_effect_labels_preserved(self):
        t2 = R.table2(self.prim, GAPS)
        self.assertNotIn("equivalen", t2[1][6])


if __name__ == "__main__":
    unittest.main()
