import copy
import hashlib
import json
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

import numpy as np

from audit_dialogue_artifacts import RATE, audit
from benchmark_split_dialogue import compare


def recording(text, *, turns=(), flags=(), cuts=()):
    words = [dict(text=t, start=i / 5, end=(i + 1) / 5) for i, t in enumerate(text.split())]
    points = [0, *cuts, 25]
    mapping = [(int(a * RATE), int(b * RATE), int(a * RATE)) for a, b in zip(points, points[1:])]
    return dict(sha256="test", target="A", seconds=25, turns=turns, mapping=mapping,
                packed=bool(cuts), runs=[
                    dict(index=i, original=copy.deepcopy(words), first=dict(cpu=1, wall=1),
                         local=dict(decision=dict(flags=flags, suspects=[]))) for i in range(3)])


class ArtifactTests(unittest.TestCase):
    def test_long_periodic_token_without_disclosing_text_or_changing_input(self):
        data = recording("halo " + "Ha" * 445 + "h! selesai")
        original = copy.deepcopy(data)
        result = audit(data)
        self.assertEqual(data, original)
        self.assertTrue(result["stable_audit"])
        self.assertNotIn("Ha", json.dumps(result))
        event, = result["trials"][0]["events"]
        self.assertEqual((event["characters"], event["period"]), (891, 2))
        self.assertEqual((event["start"], event["end"]), (0.2, 0.4))

    def test_threshold_counts_normalized_characters_per_token(self):
        result = audit(recording("a" * 63 + "-" + "b" * 10 + " " + "c" * 63 + "d"))
        event, = result["trials"][0]["events"]
        self.assertEqual(event["characters"], 64)
        self.assertIsNone(event["period"])

    def test_expressive_speech_and_short_answers(self):
        for data in (recording("ayo! " * 7), recording("iya " * 5, turns=[(0.3, 0.6, "B")]),
                     recording("ha" * 10), recording("ini dia " * 3, cuts=[0.6])):
            self.assertEqual(audit(data)["trials"][0]["events"], [])

    def test_short_cut_is_a_listening_cue_and_long_gap_ends_a_run(self):
        data = recording("Hei, hei HEI! hei hei hei", cuts=[0.6])
        event, = audit(data)["trials"][0]["events"]
        self.assertEqual((event["cuts"], event["speaker_boundaries"]), (1, 0))
        for word in data["runs"][1]["original"][3:]:
            word["start"] += 0.7
            word["end"] += 0.7
        result = audit(data)
        self.assertFalse(result["stable_audit"])
        self.assertEqual(result["trials"][1]["events"], [])

    def test_boundary_repeat_keeps_previous_warning_distinct(self):
        data = recording("maju terus " * 4, turns=[(0.4, 0.8, "B")])
        data["runs"][0]["local"]["decision"]["suspects"] = [dict(start=1, end=1.2)]
        event, = audit(data)["trials"][0]["events"]
        self.assertEqual((event["copies"], event["unit_tokens"]), (4, 2))
        self.assertTrue(event["overlaps_previous"])

    def test_variant_phrase_requires_compression_and_boundaries_without_cuts(self):
        text = "aku mau ke aku mau ke aku aku ke aku ke"
        params = dict(flags=["compression"], turns=[(0.4, 1.2, "B")])
        event, = audit(recording(text, **params))["trials"][0]["events"]
        self.assertEqual((event["kind"], event["words"]), ("compressed_phrase", 11))
        for data in (recording(text, cuts=[1], **params), recording(text, flags=["compression"]),
                     recording(text, turns=params["turns"])):
            self.assertEqual(audit(data)["trials"][0]["events"], [])
        exact, = audit(recording("lari lagi " * 6, **params))["trials"][0]["events"]
        self.assertEqual(exact["kind"], "boundary_repeat")

    def test_empty_is_explicit_and_partial_or_invalid_trials_fail(self):
        data = recording("")
        self.assertTrue(audit(data)["trials"][0]["empty"])
        data["runs"].pop()
        with self.assertRaises(ValueError):
            audit(data)
        data = recording("hai")
        data["runs"][0]["original"][0]["end"] = 26
        with self.assertRaises(ValueError):
            audit(data)


class SplitTests(unittest.TestCase):
    def setUp(self):
        self.audio = np.linspace(0.1, 0.2, 25 * RATE, dtype=np.float32)
        self.data = recording("")
        self.data["sha256"] = hashlib.sha256(self.audio).hexdigest()
        self.ref = dict(sha256=[self.data["sha256"]], utterances=[
            dict(start=14.5, end=16, speaker="A", kind="solo", text="halo")])

    def test_two_calls_per_trial_without_sample_loss_and_with_original_clock(self):
        model = Mock()
        model.transcribe.side_effect = lambda *args, **kwargs: (
            iter([NS(words=[NS(word=" halo", start=0, end=1)])]), None)
        result = compare(model, self.audio, self.data, self.ref)
        self.assertEqual(result["summary"]["after"]["first_trial"]["solo_errors"], 0)
        self.assertTrue(result["summary"]["after"]["stable_scores"])
        self.assertEqual(model.transcribe.call_count, 6)
        parts = [call.args[0] for call in model.transcribe.call_args_list[:2]]
        np.testing.assert_array_equal(np.concatenate(parts), self.audio)
        for row in result["trials"]:
            self.assertEqual(row["before"]["solo"]["A"]["errors"], 1)
            self.assertEqual(row["after"]["solo"]["A"]["errors"], 0)
            self.assertEqual(row["words"][1]["start"], row["cut"])

    def test_mismatched_input_or_packed_baseline_never_reaches_model(self):
        model = Mock()
        self.data["packed"] = True
        with self.assertRaises(ValueError):
            compare(model, self.audio, self.data, self.ref)
        self.data["packed"] = False
        self.audio[0] = 1
        with self.assertRaises(ValueError):
            compare(model, self.audio, self.data, self.ref)
        model.transcribe.assert_not_called()


if __name__ == "__main__":
    unittest.main()
