from unittest import TestCase
from unittest.mock import patch

import numpy as np

import highlights
import moments


def timeline(*events):
    return moments.Timeline(dict(channels=sorted({e[1] for e in events}), events=sorted(events)))


class MeasurementTests(TestCase):
    def test_rms_requires_sustained_rise_above_background(self):
        hits = {}
        samples = np.zeros(moments.RATE * 3, np.float32)
        moments.levels(samples, 0, hits)
        samples[:] = .03
        samples[0] = 1
        moments.levels(samples, 0, hits)
        self.assertFalse(hits)
        samples[moments.RATE:moments.RATE + 4000] = .3
        moments.levels(samples, 24, hits)
        self.assertEqual(hits, {(25, "volume"): (25.05, 1)})

    def test_audio_map_ignores_speech_whisper_and_out_of_range_frames(self):
        scores = np.zeros((5, 521), np.float32)
        scores[0, [0, 12, 19]] = .99
        scores[1, 18] = .81
        scores[2, 11] = .52
        scores[3, 13] = .19
        scores[4, 6] = .9
        hits = {}
        moments.classify_audio(scores, 24, 2, hits)
        self.assertEqual(hits, {(24, "laugh"): (24.96, .81), (25, "shout"): (25.44, .52)})

    def test_persistent_transition_ignores_flash_in_both_directions(self):
        hits, channels = {}, set()
        raw = b"".join(bytes([n]) * moments.WIDTH * moments.HEIGHT * 3 for n in (0, 255, 0, 0, 255, 255))
        with patch("media_models.verified", return_value=None), patch("vertical._run", return_value=raw):
            moments.visual_scan("demo", 3, hits, channels)
        self.assertEqual(channels, {"cut"})
        self.assertEqual(hits, {(2, "cut"): (2.25, 1)})

    def test_expression_shift_requires_overlapping_face(self):
        from unittest.mock import Mock
        model = moments.Expressions.__new__(moments.Expressions)
        model.net = Mock()
        model.detector = Mock()
        model.last = None
        frame = np.zeros((256, 448, 3), np.uint8)
        box = np.float32([[0, 0, 100, 112, 38, 52, 74, 52, 56, 72, 42, 92, 71, 92, .95]])
        model.detector.detect.return_value = (1, box)
        model.net.forward.side_effect = [np.array(row) for row in ([0, 5], [5, 0], [5, 0], [0, 5])]
        self.assertEqual(model.observe(frame), 0)
        self.assertGreater(model.observe(frame), .9)
        self.assertEqual(model.observe(frame), 0)
        box[0, 0] += 200
        self.assertEqual(model.observe(frame), 0)

    def test_failed_channel_does_not_block_other_reader(self):
        def volume(path, duration, hits, channels):
            channels.add("volume")
            moments.record(hits, "volume", 1.5, .6)

        with patch("moments.audio_scan", volume), patch("moments.visual_scan", side_effect=RuntimeError,
                                                        __name__="visual_scan"), self.assertLogs("moments"):
            self.assertEqual(moments.scan("demo", 10), dict(channels=["volume"], events=[(1.5, "volume", .6)]))


class RankingTests(TestCase):
    def test_scores_never_merge_distant_or_adjacent_clip_events(self):
        stream = timeline((.9, "laugh", 1), (1.1, "volume", 1), (1.5, "cut", .9),
                          (1.7, "cut", 1), (24, "shout", 1), (25, "expression", 1))
        peak = stream.peak(1, 25)
        self.assertEqual(peak, {"volume": (1, 1.1), "cut": (1, 1.7)})
        self.assertEqual(stream.peak(25, 30), {"expression": (1, 25)})
        score = stream.combine(dict(score=80, factors={}), peak)
        self.assertEqual(score["score"], 59)
        self.assertEqual(sum(score["factors"].values()), score["score"])

    def test_missing_weights_return_to_transcript(self):
        for channels in (["volume"], list(moments.POINTS)):
            stream = timeline(*[(1, name, 1) for name in channels])
            score = stream.combine(dict(score=100, factors={}), stream.peak(0, 20))
            self.assertEqual(score["score"], 100)
            self.assertEqual(len(score["events"]), len(channels))

    def test_sparse_dialogue_still_requires_strong_reaction(self):
        data = dict(duration=30, segments=[dict(start=2, end=25, text="aku baru tahu kalau ini bisa jadi begitu")])
        self.assertFalse(highlights.candidates(data))
        self.assertFalse(highlights.candidates(data, timeline((7, "volume", 1), (8, "cut", 1))))
        for stream in (timeline((8, "laugh", .4)), timeline((15, "shout", .8)),
                       timeline((7, "volume", .9), (8, "expression", .7))):
            clip, = highlights.candidates(data, stream)
            self.assertEqual(clip["id"], "2000-25000")
            self.assertFalse(highlights.candidates(dict(duration=30, segments=[]), stream))

    def test_events_can_promote_a_moment_outside_initial_five(self):
        data = dict(duration=300, segments=[dict(start=45*i, end=45*i + 30,
                    text=" ".join(f"kata{i}x{n}" for n in range(25)) + ".") for i in range(6)])
        self.assertNotIn(225, [c["start"] for c in highlights.candidates(data)])
        ranked = highlights.candidates(data, timeline((250, "laugh", .95)))
        self.assertEqual(ranked[0]["start"], 225)
        self.assertEqual(len(ranked), 5)
