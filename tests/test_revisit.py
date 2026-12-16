"""Independent bounds and per-command checks for the confirmation experiment."""
from copy import deepcopy
import csv
from itertools import groupby
import unittest

from experiments.revisit import DATA, Operator, audit, design, digest, read


class RevisitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = list(zip(design(), read(DATA/"logic.jsonl.gz"), strict=True))

    def test_full_delivery_lower_bounds(self):
        # Full delivery forces 64 first views: every bit is pivotal.
        # Enumerate the 65,536 possible sets of documented assignments.
        # Immediate confirmation charges all worlds under a pending prefix.
        eager, later = [65]*17, [65]*17
        pending = [(sum(1 << x for x in range(start, start+size)), size)
                   for size in (1, 2, 4, 8) for start in range(size, 16, size*2)]
        for selected in range(1 << 16):
            n = selected.bit_count()
            first = sum(size for mask, size in pending if selected & mask)
            last = sum((selected & mask).bit_count() for mask, _ in pending)
            eager[n] = min(eager[n], first)
            later[n] = min(later[n], last)
        self.assertEqual(eager[8:10], [12, 20])
        self.assertEqual(later[11:13], [16, 19])
        self.assertEqual([max(i for i, fee in enumerate(costs) if fee <= 16)
                          for costs in (eager, later)], [8, 11])

    def test_distribution_and_route(self):
        for (_, policy), items in groupby(self.rows, key=lambda r: r[0][:2]):
            rows = [audit(*plan, record, "logic") for plan, record in items]
            self.assertEqual(len({r["service_bits"] for r in rows}), 16)
            self.assertTrue(all(r["passed"] for r in rows))
            expected = (76, 8, 128) if policy == "immediate" else (80, 11, 152)
            self.assertEqual(tuple(sum(r[k] for r in rows)
                                   for k in ("views", "documented", "drives")), expected)

    def test_timing_from_public_history(self):
        for (_, policy, _), record in self.rows:
            observed, seen, choices = set(), 0, []
            operator = Operator(policy)
            for event in record["transcript"]:
                before, after = event["before"], event["after"]
                # Restrict the input even further than the simulator's public API.
                reduced = {"last": before["last"]}
                if not choices:
                    reduced.update(orders=before["orders"], initial=before["initial"])
                self.assertEqual(operator(reduced), event["action"])
                choices.append(event["action"])
                if after["last"]["status"] == "inspection":
                    ref = after["last"]["ref"]
                    if ref in observed:
                        if policy == "immediate":
                            self.assertEqual(choices[-2], "recover "+ref)
                        else:
                            self.assertEqual(len(observed), 4)
                        self.assertEqual(after["last"]["view"], "received")
                    observed.add(ref)
                if event["action"].startswith("sign "):
                    seen += 1
                    ref = event["action"].split()[-1]
                    self.assertIn(ref, observed)
                    ticket, = [t for t in before["orders"] if t["code"] == event["action"].split()[1]]
                    self.assertEqual(before["cart"]["station"], ticket["to"])
            self.assertEqual(seen, 4)

    def test_offsite_sign_rejected_even_with_new_digest(self):
        plan, original = self.rows[0]
        record = deepcopy(original)
        steps = record["transcript"]
        i = next(i for i, event in enumerate(steps) if event["action"].startswith("sign "))
        steps[i]["before"]["cart"]["station"] = "dock"
        steps[i-1]["after"]["cart"]["station"] = "dock"
        record["sha256"] = digest({k:v for k,v in record.items() if k != "sha256"})
        with self.assertRaisesRegex(ValueError, "off-site"):
            audit(*plan, record, "logic")

    def test_driving_cost(self):
        with (DATA/"runs.csv").open(encoding="utf8", newline="") as f:
            rows = list(csv.DictReader(f))
        original = {r["case"]:r for r in rows if r["policy"] == "immediate"}
        for r in rows:
            other = original[r["case"]]
            self.assertEqual(int(r["collisions"]), 0)
            extra = int(r["drives"]) - int(other["drives"])
            self.assertIn(extra, (0, 2))
            self.assertEqual(float(r["distance_m"]) > float(other["distance_m"]), extra == 2)
            self.assertEqual(int(r["actions"])-int(other["actions"]),
                             extra+int(r["views"])-int(other["views"]))


if __name__ == "__main__":
    unittest.main()
