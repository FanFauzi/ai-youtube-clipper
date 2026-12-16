import hashlib
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import numpy as np

from benchmark_gap_recovery import RATE, compare


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.audio = np.full(4 * RATE, 0.1, dtype=np.float32)
        digest = hashlib.sha256(self.audio).hexdigest()
        self.record = dict(packed=False, seconds=4, sha256=digest, runs=[
            dict(first=dict(cpu=5), original=[dict(start=0, end=1, text="lama"),
                                              dict(start=3, end=4, text="tetap")])])
        self.ref = dict(sha256=[digest], utterances=[dict(start=0, end=4, speaker="A",
                        kind="solo", text="lama kata baru tetap")])

    @patch("benchmark_gap_recovery.speech_regions", return_value=[(1, 3)])
    def test_score_insertion_and_charge_first_pass(self, speech):
        model = Mock()
        segment = NS(text="kata baru", tokens=[1], avg_logprob=-0.2, no_speech_prob=0.05,
                     compression_ratio=1.1, words=[
                         NS(word=" kata", start=0, end=1, probability=0.8),
                         NS(word=" baru", start=1, end=2, probability=0.8)])
        model.transcribe.return_value = (iter([segment]), None)
        report = compare(model, self.audio, self.record, self.ref)
        trial, = report["trials"]
        self.assertEqual(trial["before"]["solo"]["A"]["deletions"], 2)
        self.assertEqual(trial["after"]["solo"]["A"]["errors"], 0)
        self.assertEqual(trial["total_cpu"], 5 + trial["retry"]["cpu"])
        self.assertEqual([w["text"] for w in trial["words"]], ["lama", "kata", "baru", "tetap"])
        self.assertEqual(len(self.record["runs"][0]["original"]), 2)

    def test_wrong_audio_reference_and_packed_data_are_rejected(self):
        model = Mock()
        for data, ref in [(dict(self.record, packed=True), self.ref),
                          (dict(self.record, sha256="wrong"), self.ref),
                          (self.record, dict(self.ref, sha256=["wrong"]))]:
            with self.assertRaises(ValueError):
                compare(model, self.audio, data, ref)
        model.transcribe.assert_not_called()


if __name__ == "__main__":
    unittest.main()
