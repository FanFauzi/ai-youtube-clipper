"""Run from backend with python -m unittest discover -s tests."""

import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np

import transcription_service as service


def segment(start, end, text, quality=-0.3, **options):
    return SimpleNamespace(start=start, end=end, text=text, avg_logprob=quality, **options)


def candidate(start, end, language, quality, text):
    return dict(start=start, end=end, language=language, quality=quality, text=text)


class SelectionTests(unittest.TestCase):
    def test_unrelated_text_can_be_two_decodes_of_one_utterance(self):
        english = candidate(0.1, 5.9, "en", -0.8, "a very different sentence")
        indonesian = candidate(0, 6, "id", -0.2, "satu kalimat")
        for order in ([english, indonesian], [indonesian, english]):
            self.assertEqual(service._merge_candidates(order), [indonesian])

    def test_many_to_one_competition_with_language_switch(self):
        first = candidate(0, 3, "id", -0.2, "selamat pagi")
        second = candidate(3, 6, "en", -0.1, "thank you")
        combined = candidate(0, 6, "en", -0.7, "good morning thank you")
        self.assertEqual(service._merge_candidates([second, combined, first]), [first, second])

    def test_small_overlap_and_repeated_words_at_distinct_times_survive(self):
        first = candidate(0, 2, "en", -0.5, "OK")
        second = candidate(1.9, 4, "id", -0.3, "siap")
        third = candidate(4, 5, "en", -0.4, "OK")
        self.assertEqual(service._merge_candidates([second, third, first]), [first, second, third])

    def test_wide_match_does_not_hide_the_preceding_language(self):
        first = candidate(0, 4, "id", -0.4, "buka pintunya")
        second = candidate(4, 7, "id", -0.4, "Are you ready?")
        english = candidate(0, 7, "en", -0.2, "are you ready")
        self.assertEqual(service._merge_candidates([english, second, first]), [
            first, {**english, "start": 4}
        ])
        self.assertEqual(english["start"], 0)

    def test_ambiguous_matches_do_not_invent_a_timestamp(self):
        repeated = [
            candidate(0, 5, "en", -0.1, "lets go"),
            candidate(1, 2, "id", -0.3, "LETS GO!"),
            candidate(3, 4, "id", -0.3, "lets go"),
        ]
        self.assertEqual(service._align_matching_phrases(repeated), repeated)

    def test_tie_is_order_independent(self):
        left = candidate(1, 2, "en", -0.2, "OK")
        right = candidate(1, 2, "id", -0.2, "OK")
        self.assertEqual(service._merge_candidates([left, right]), [right])
        self.assertEqual(service._merge_candidates([right, left]), [right])

    def test_filters_bad_segments_and_clamps_whisper_times(self):
        model = Mock()
        model.transcribe.return_value = (iter([
            segment(-1, 2, " hello ", 0.0),
            segment(0, 1, "bad", -1.3),
            segment(0, 1, "no speech", no_speech_prob=0.9),
            segment(0, 1, "loop", compression_ratio=3.2),
            segment(0, 1, "..."),
            segment(2, 3, "outside"),
        ]), None)
        actual = service._transcribe_candidate(model, np.zeros(service.SAMPLE_RATE), "en")
        self.assertEqual(actual, [candidate(0.0, 1.0, "en", 0.0, "hello")])

    def test_quality_penalizes_repetition_and_silence(self):
        model = Mock()
        model.transcribe.side_effect = [
            ([segment(0, 1, "ulang", -0.1, compression_ratio=2.8, no_speech_prob=0.4)], None),
            ([segment(0, 1, "clean", -0.2)], None),
        ]
        audio = np.zeros(service.SAMPLE_RATE)
        candidates = service._transcribe_candidate(model, audio, "id")
        candidates.extend(service._transcribe_candidate(model, audio, "en"))
        self.assertEqual(service._merge_candidates(candidates)[0]["language"], "en")


class AudioTests(unittest.TestCase):
    @patch("faster_whisper.vad.get_speech_timestamps", return_value=[{"start": 0, "end": 16000}])
    def test_learned_vocabulary_only_hints_existing_indonesian_pass(self, vad):
        model = Mock()
        model.transcribe.return_value = ([segment(0, 1, "kata lain")], None)
        output = service._transcribe_audio(model, np.zeros(16000), learned_terms="mabar")
        self.assertEqual(output[0]["text"], "kata lain")
        indonesian, english = model.transcribe.call_args_list
        self.assertEqual(indonesian.kwargs["hotwords"], "mabar")
        self.assertNotIn("hotwords", english.kwargs)

    @patch("faster_whisper.vad.get_speech_timestamps", return_value=[])
    def test_silence_skips_both_decoders(self, vad):
        model = Mock()
        self.assertEqual(service._transcribe_audio(model, np.zeros(16000)), [])
        model.transcribe.assert_not_called()

    @patch("faster_whisper.vad.get_speech_timestamps")
    def test_id_and_en_within_one_chunk_keep_absolute_time_and_contiguous_ids(self, vad):
        vad.return_value = [{"start": 16000, "end": 32000}, {"start": 64000, "end": 96000}]
        model = Mock()
        model.transcribe.side_effect = [
            ([segment(0, 1, "ya", -0.1)], None),
            ([segment(0, 1, "yeah", -0.8)], None),
            ([], None),
            ([segment(0.25, 3, "here")], None),
        ]
        result = service._transcribe_audio(model, np.zeros(100000))
        self.assertEqual(result, [
            dict(start=1.0, end=2.0, id=0, language="id", text="ya"),
            dict(start=4.25, end=6.0, id=1, language="en", text="here"),
        ])
        self.assertEqual(vad.call_count, 1)
        self.assertEqual(vad.call_args.kwargs["max_speech_duration_s"], 20)
        calls = model.transcribe.call_args_list
        self.assertEqual([c.kwargs["language"] for c in calls], ["id", "en", "id", "en"])
        for call in calls:
            self.assertFalse(call.kwargs["vad_filter"])
            self.assertEqual(call.kwargs["temperature"], 0.0)

    def test_project_counts_only_selected_segments(self):
        project = SimpleNamespace(video_path="example.mp4", status="new")
        db = Mock()
        db.get.return_value = project
        main = SimpleNamespace(SessionLocal=lambda: db, Project=object)
        selected = [
            dict(start=0.0, end=1.0, id=0, language="id", text="halo"),
            dict(start=1.0, end=2.0, id=1, language="en", text="hi"),
        ]
        with (
            patch.dict("sys.modules", {"main": main}),
            patch("faster_whisper.WhisperModel"),
            patch("faster_whisper.audio.decode_audio", return_value=np.zeros(32000)),
            patch("pathlib.Path.is_file", return_value=True),
            patch("pathlib.Path.write_text") as write,
            patch.object(service, "_transcribe_audio", return_value=selected),
        ):
            service.transcribe_project("test")
        data = json.loads(write.call_args.args[0])
        self.assertEqual(data["language"], "mixed")
        self.assertEqual(data["language_segment_counts"], {"id": 1, "en": 1})
        self.assertEqual(data["segments"], selected)
        self.assertEqual(project.status, "transcribed")
        db.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
