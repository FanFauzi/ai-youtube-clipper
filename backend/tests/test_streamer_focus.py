"""Run from backend. No gated weights, audio files or GPU required."""

from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import transcription_service as service

import numpy as np

from streamer_focus import GAP, MAX_WINDOW, PAD, RATE, restore_words, target_ranges, transcribe_focus, windows


def word(start, end, text):
    return SimpleNamespace(start=start, end=end, word=text)


class StreamerTests(unittest.TestCase):
    def test_keep_overlap_and_merge_touching_padded_turns(self):
        turns = [(0, 1, "game"), (1, 3, "target"), (3.2, 4, "target"), (2, 6, "game")]
        spans = target_ranges(turns, 1.1, 1.9, RATE * 6)
        self.assertEqual(spans, [(RATE - PAD, 4 * RATE + PAD)])

    def test_majority_by_duration_and_clamp_to_audio(self):
        turns = [(0, 2, "a"), (2, 3, "b"), (4, 6, "a")]
        self.assertEqual(target_ranges(turns, 0, 3, RATE * 6),
                         [(0, 2 * RATE + PAD), (4 * RATE - PAD, 6 * RATE)])

    def test_reject_bad_anchor_silence_and_equal_votes(self):
        turns = [(0, 1, "a"), (1, 2, "b")]
        for start, end in [(-1, 2), (0, 4), (1, 1), (2, 3), (0, 2), (float("nan"), 1)]:
            with self.subTest(start=start, end=end), self.assertRaises(ValueError):
                target_ranges(turns, start, end, RATE * 3)

    def test_long_turn_is_bounded_and_complete(self):
        audio = np.arange(MAX_WINDOW * 2 + 10, dtype=np.float32)
        parts = list(windows(audio, [(0, len(audio))]))
        self.assertEqual([len(x) for x, _ in parts], [MAX_WINDOW, MAX_WINDOW, 10])
        np.testing.assert_array_equal(np.concatenate([x for x, _ in parts]), audio)
        self.assertEqual(parts[-1][1], [(0, 10, 2 * MAX_WINDOW)])

    def test_words_remap_to_video_and_do_not_cross_gaps(self):
        audio = np.ones(RATE * 8, dtype=np.float32)
        signal, mapping = next(windows(audio, [(RATE, 2 * RATE), (7 * RATE, 8 * RATE)]))
        self.assertFalse(signal[RATE:RATE + GAP].any())
        result = list(restore_words([SimpleNamespace(words=[
            word(0, 0.3, " halo"), word(0.3, 1.1, " semua"),
            word(1.1, 1.2, " skip"), word(1.2, 1.6, " lanjut"),
        ])], mapping))
        self.assertEqual(result, [
            dict(start=1.0, end=2.0, text="halo semua", language="id"),
            dict(start=7.0, end=7.35, text="lanjut", language="id"),
        ])


class FocusWorkerTests(unittest.TestCase):
    @patch("transcription_service.subprocess.run")
    def test_worker_vocabulary_is_per_invocation_and_does_not_trigger_retry(self, run):
        audio = np.zeros(RATE, dtype=np.float32)
        run.return_value = SimpleNamespace(returncode=0, stdout=b"{}")
        service._run_focus(audio, (0, 1), learned_terms="batire")
        self.assertEqual(run.call_args.kwargs["env"]["FOCUS_LEARNED_TERMS"], "batire")
        service._run_focus(audio, (0, 1))
        self.assertEqual(run.call_args.kwargs["env"]["FOCUS_LEARNED_TERMS"], "")
        model, pipeline = Mock(), Mock()
        pipeline.return_value.speaker_diarization = [(SimpleNamespace(start=0, end=1), "target")]
        model.transcribe.return_value = ([], None)
        with patch.dict("sys.modules", torch=Mock()):
            transcribe_focus(audio, model, pipeline, 0, 1, learned_terms="batire")
        model.transcribe.assert_called_once()
        self.assertEqual(model.transcribe.call_args.kwargs["hotwords"], "batire")

    @patch("transcription_service.subprocess.run")
    def test_private_worker_diagnostics_are_not_in_api_error(self, run):
        run.return_value = SimpleNamespace(returncode=1, stderr=b"internal details")
        with self.assertRaisesRegex(RuntimeError, "Fokus streamer gagal") as error:
            service._run_focus(np.zeros(16000, dtype=np.float32), (0, 1))
        self.assertNotIn("internal details", str(error.exception))

    @patch("transcription_service.subprocess.run")
    def test_anchor_failure_has_actionable_message(self, run):
        run.return_value = SimpleNamespace(returncode=1, stderr=b"warning\nContoh ambigu. Pilih ulang.")
        with self.assertRaisesRegex(RuntimeError, "Contoh ambigu"):
            service._run_focus(np.zeros(16000, dtype=np.float32), (0, 1))

    def test_focus_keeps_bilingual_transcript_in_separate_file(self):
        project = SimpleNamespace(video_path="sample.mp4", status="new")
        db = Mock()
        db.get.return_value = project
        main = SimpleNamespace(SessionLocal=lambda: db, Project=object)
        audio = np.zeros(32000, dtype=np.float32)
        response = {"segments": [dict(id=0, start=0, end=1, language="id", text="halo")]}
        with (
            patch.dict("os.environ", FOCUS_CROSS_TURN="off"),
            patch.dict("sys.modules", {"main": main}),
            patch("faster_whisper.WhisperModel") as model,
            patch("faster_whisper.audio.decode_audio", return_value=audio),
            patch("pathlib.Path.is_file", return_value=True),
            patch("pathlib.Path.write_text"),
            patch.object(service, "_run_focus", return_value=response) as focus,
        ):
            service.transcribe_project("test", (0, 1))
        model.assert_not_called()
        focus.assert_called_once_with(audio, (0, 1), cross_turn="off", learned_terms="")
        self.assertEqual(project.status, "transcribed")
        self.assertEqual(project.transcript_path, "transcript_streamer.json")
        self.assertEqual(project.transcription_language, "id")


if __name__ == "__main__":
    unittest.main()
