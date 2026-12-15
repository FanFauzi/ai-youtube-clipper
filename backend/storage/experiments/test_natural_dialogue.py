import json
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

import numpy as np

from benchmark_natural_dialogue import RATE, timing_summary, trial
from report_natural_dialogue import measure, matched, report


def span(start=0, end=1, speaker="A", kind="solo", text="halo"):
    return dict(start=start, end=end, speaker=speaker, kind=kind, text=text)


class NaturalDialogueTests(unittest.TestCase):
    def test_first_pass_uses_model_and_does_not_inject(self):
        word = NS(word=" halo", start=0, end=1, probability=0.95)
        first = NS(text="halo", tokens=[1], words=[word], avg_logprob=-0.2,
                   no_speech_prob=0.1, compression_ratio=1.2)
        model = Mock()
        model.transcribe.side_effect = lambda *args, **kwargs: (iter([first]), None)
        runs = [trial(model, np.ones(RATE, dtype=np.float32), [(0, RATE, 0)],
                      [(0, 1, "A")], "A", i) for i in range(3)]
        self.assertEqual(model.transcribe.call_count, 3)
        record = dict(sha256="fixed", seconds=1, runs=runs, packed=False)
        ref = dict(sha256=["fixed"], utterances=[span()])
        result = report(ref, [record])
        self.assertTrue(result["stable"])
        self.assertEqual(result["trials"][0]["pilot"]["solo"]["A"]["errors"], 0)
        self.assertNotIn("halo", json.dumps(result))
        self.assertLess(list(runs[1]).index("pilot"), list(runs[1]).index("local"))

    def test_each_turn_scored_independently_and_boundary_is_half_open(self):
        ref = dict(utterances=[span(), span(1, 2, "B", text="sip"), span(2, 3, text="lagi")])
        r = measure(ref, [(1, "sip"), (2.1, "halo"), (2.3, "lagi"), (3, "lain")])
        self.assertEqual(r["solo"]["B"]["errors"], 0)
        self.assertEqual(r["solo"]["A"]["errors"], 2)
        self.assertEqual(r["outside"], 1)

    def test_overlap_is_only_ordered_coverage(self):
        ref = dict(utterances=[span(kind="mixed", text="ya ya sudah"),
                                span(speaker="B", kind="mixed", text="halo")])
        r = measure(ref, [(0.2, "ya"), (0.4, "halo"), (0.6, "sudah")])
        self.assertFalse(r["solo"])
        self.assertEqual(r["mixed"]["A"], dict(matched=2, words=3))
        self.assertEqual(r["mixed"]["B"]["matched"], 1)
        self.assertEqual(matched(["a", "b"], ["b", "a"]), 1)

    def test_reject_misalignment_and_incomplete_trials(self):
        data = dict(sha256="x", seconds=2, runs=[{}] * 3, packed=False)
        for ref in [dict(sha256=["y"], utterances=[span()]),
                    dict(sha256=["x"], utterances=[span(), span(0.5, 2)]),
                    dict(sha256=["x"], utterances=[span(end=3)])]:
            with self.assertRaises(ValueError):
                report(ref, [data])
        data["runs"].pop()
        with self.assertRaises(ValueError):
            report(dict(sha256=["x"], utterances=[span()]), [data])

    def test_median_of_paired_totals(self):
        def cost(n):
            return dict(wall=n, cpu=n)
        rows = [dict(first=cost(a), local=cost(b), pilot=cost(b)) for a, b in [(1, 7), (6, 2), (2, 1)]]
        result = timing_summary(rows)
        self.assertEqual(result["local"]["cpu"], [1, 2, 7])
        self.assertEqual(result["local"]["total_cpu"], 8)
