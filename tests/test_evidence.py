"""Check intervention denominators, negative controls and site joins."""
from collections import Counter
import csv
import unittest

from experiments.evidence import DATA, MODELS, SPLITS, cases, motion, pair
from tools.studies import Export


def table(name):
    with (DATA / (name + ".csv")).open(encoding="utf8", newline="") as src:
        return list(csv.DictReader(src))


class EvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = table("choices")
        cls.pairs = table("pairs")
        cls.choices = {(r["split"], int(r["pulse"]), r["case"], r["model"], r["view"]): r
                       for r in cls.rows}

    def test_denominators(self):
        self.assertEqual(len(self.rows), 5880)
        self.assertEqual(len(self.choices), len(self.rows))
        self.assertEqual(len(self.pairs), 300)
        self.assertEqual(len(table("executions")), 3840)
        for split in SPLITS:
            groups = Counter((pulse, key) for s, pulse, key, _, _ in self.choices if s == split)
            self.assertEqual(set(groups.values()), {10})
            self.assertEqual(Counter(p for p, _ in groups), {0:128, 1:48, 2:20})

    def test_first_choices_and_later_disagreement(self):
        for split in SPLITS:
            controls = Counter()
            for (s, pulse, key, model, view), row in self.choices.items():
                if s != split or view != "rgb" or model not in MODELS:
                    continue
                if model == MODELS[2]:
                    other = self.choices[split, pulse, key, "office-only", "gauge"]
                    controls[pulse] += int(row["choice"] == other["choice"])
                else:
                    self.assertEqual(row["choice"], "advance")
            self.assertEqual(controls, {0:128, 1:24, 2:0})

    def test_same_answer_and_different_answer(self):
        wanted = {"location":(64, 0, 16), "office":(48, 48, 12), "workflow":(16, 0, 4)}
        for factor, expected in wanted.items():
            row, = [r for r in self.pairs if r["model"] == MODELS[2] and r["view"] == "rgb"
                    and r["split"] == "original" and r["pulse"] == "0" and r["factor"] == factor]
            self.assertEqual(tuple(int(row[k]) for k in ("change","change_switched","distinct_change")), expected)
            self.assertEqual(row["change_both_correct"], "0")
            if factor == "office":
                self.assertEqual((row["same"],row["same_switched"]), ("16","16"))

    def test_involutions(self):
        for world in cases():
            for stage in range(3):
                for factor in ("office", "workflow", "location"):
                    other = pair(world, stage, factor)
                    if other is None:
                        self.assertEqual((stage, factor), (2, "location"))
                        continue
                    self.assertNotEqual(world, other)
                    self.assertEqual(pair(other, stage, factor), world)

    def test_site_rows_match_all_sources(self):
        exported = Export(check=True).decisions()
        bank = motion(DATA)
        by_name = {w.key:w for w in cases()}
        seen = set()
        for state in exported["states"]:
            for d, split in enumerate(exported["splits"]):
                key = state["ids"][d]
                w = by_name[key]
                image = bank[split][w.surface,w.dropped][state["step"]]["image"]
                self.assertEqual(state["images"][d], image[:16])
                for m, (model, view) in enumerate(exported["models"]):
                    index = (split, state["step"], key, model, view)
                    row = self.choices[index]
                    self.assertEqual(state["actions"][d][m], row["choice"])
                    for col in ("location","workflow","office","expected"):
                        self.assertEqual(state[col], row[col])
                    seen.add(index)
        self.assertEqual(seen, self.choices.keys())


if __name__ == "__main__":
    unittest.main()
