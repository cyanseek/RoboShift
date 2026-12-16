import json
from collections import Counter
from functools import partial
from itertools import product
from pathlib import Path
import unittest
from unittest.mock import patch

from experiments import ties
from experiments.inspection import Tree, family
from roboshift.takeover import Handoff, ROOT, cases, read_bank


class TiedTrees(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bank = read_bank()
        cls.result = ties.study(cls.bank)
        cls.rows = cls.result["trees"]

    def test_original_only(self):
        # Neither a second-change world nor a saved tree may enter synthesis.
        with patch.object(Path, "read_bytes", side_effect=AssertionError), \
             patch.object(ties, "family", side_effect=AssertionError), \
             patch.object(ties, "Revision", side_effect=AssertionError), \
             patch.object(ties, "catalogue", wraps=ties.catalogue) as probes:
            original = ties.study(self.bank, original_only=True)
        self.assertEqual([call.args[0] for call in probes.call_args_list],
                         [(Handoff, world) for world in cases()])
        self.assertEqual(original["program_sha256"], self.result["program_sha256"])
        self.assertEqual(original["trees"], [
            dict(program=r["program"], original=r["original"]) for r in self.rows
        ])

    def test_all_read_orders_and_pointwise_costs(self):
        # Two-move cases expose all three independent order choices.
        orders = set()
        timing = Counter()
        for row in self.rows:
            loan, returns = set(), set()
            normalized = []
            by_workflow = Counter()
            for engine, world in family():
                actor = Tree(row["program"])
                with engine(world, self.bank) as task:
                    obs = task.observe()
                    while not obs["done"]:
                        obs = task.step(actor(obs))
                    trace = task.result()["commands"]
                moves = trace.count("advance")
                by_workflow[world.workflow, moves] += 1
                # Quotient out adjacent read permutations within a phase.
                normalized.append(" ".join(trace).replace("look desk", "desk look"))
                expected = (3, 6, 7) if world.workflow == "loan" else (3, 5, 6)
                self.assertEqual(len(trace), expected[moves])
                if moves == 2:
                    if world.workflow == "loan":
                        loan.add((trace[0], trace[3]))
                    else:
                        returns.add(tuple(trace[2:5]))
            self.assertEqual((len(loan), len(returns)), (1, 1))
            self.assertEqual([by_workflow[w, n] for w in ("loan", "return") for n in range(3)],
                             [48, 12, 4, 32, 16, 16])
            timing[tuple(normalized)] += 1
            orders.add((*loan.pop(), returns.pop()))
        self.assertEqual(sorted(timing.values()), [4, 8])
        variants = [("desk", "look", "advance"), ("look", "desk", "advance"),
                    ("look", "advance", "desk")]
        reads = ("desk", "look")
        self.assertEqual(orders, set(product(reads, reads, variants)))
        self.assertEqual(len(self.rows), len(orders))

    def test_scores_and_failure_sets(self):
        def counts(score):
            return tuple(score[key] for key in
                         ("n", "passed", "witnessed", "actions", "desk", "look", "advance"))

        self.assertEqual(self.result["minimum"], 516)
        self.assertEqual(Counter(r["transfer"]["passed"] for r in self.rows), {236: 8, 252: 4})
        for row in self.rows:
            self.assertEqual(counts(row["original"]), (128, 128, 92, 516, 144, 176, 68))
            self.assertFalse(row["original"]["errors"])
            score = row["transfer"]
            p = score["passed"]
            self.assertEqual(counts(score), (256, p, 184, 1032, 288, 352, 136))
            self.assertEqual(score["errors"], {"wrong-disposition": 256 - p})
            failed = [
                [world.key, True] for world in cases()
                if world.dropped and self.bank[world.surface, True][0]["view"] == "pending"
                and ((world.workflow == "loan" and not world.hold and not world.flip)
                     or (world.workflow == "return" and p == 236))
            ]
            self.assertEqual(sum(score["failures"].values(), []), failed)

    def test_no_unseen_transfer_history(self):
        # The two possible desk responses after the second move already occur
        # on original returns. No invented default can affect a transferred tree.
        for row in self.rows:
            histories, revised = set(), set()
            for engine, world in family(extended=True):
                actor = Tree(row["program"])
                history = [world.workflow]
                with engine(world, self.bank) as task:
                    obs = task.observe()
                    while not obs["done"]:
                        action = actor(obs)
                        obs = task.step(action)
                        history.append((action, obs["office"], obs["zone"]))
                target = histories if engine is Handoff else revised
                target.add(tuple(history))
            self.assertLessEqual(revised, histories)

    def test_controls_and_archived_examples(self):
        controls = self.result["controls"]
        for name, expected in {
            "delayed": ((128, 92, 516), (252, 184, 1032)),
            "delayed_and_refresh_final_loan": ((128, 92, 520), (256, 184, 1040)),
            "refresh_both": ((128, 128, 588), (256, 256, 1176)),
        }.items():
            scores = [controls[name][grid] for grid in ("original", "transfer")]
            self.assertEqual(tuple((s["passed"], s["witnessed"], s["actions"])
                                   for s in scores), expected)
        archive = json.loads((ROOT / "inspection.json").read_bytes())
        programs = [r["program"] for r in self.rows]
        self.assertIn(archive["original"]["frontier"][0]["program"], programs)
        self.assertIn(archive["delayed_return"]["program"], programs)
        for extended in (False, True):
            specs = family(extended)
            rule = ties.evaluate(specs, self.bank, lambda: ties.delayed)
            tree = partial(Tree, archive["delayed_return"]["program"])
            self.assertEqual(rule, ties.evaluate(specs, self.bank, tree))
        self.assertEqual(self.result, json.loads(ties.RESULT.read_bytes()))
