"""Evaluate only the full recording with the same settings as the window test."""

from evaluate_diarization_wer import main


if __name__ == "__main__":
    main(default_mode="full")
