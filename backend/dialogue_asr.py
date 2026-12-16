"""Local, user-reviewed alternatives for short Indonesian conversations."""

import re

from focus_diagnostics import speech_regions
from focus_policy import loop, tokens
from focus_shadow import RATE

# Keep the Indonesian decoder for code-switching. These are style cues, not
# replacement rules or translations. Never put reference text in the prompt.
PROMPTS = {
    "id": "Gue tadi tuh nggak tahu. Eh, emang gitu ya? Udah deh, coba aja dulu.",
    "jv": "Piye kabare, Mas? Aku wis ngerti, kok. Lha terus sing liyane kuwi gimana?",
    "su": "Kumaha atuh, nya? Abdi mah henteu terang, da kitu téa. Ieu téh aya naon, Kang?",
}


def load_model():
    from faster_whisper import WhisperModel

    return WhisperModel("small", device="cpu", compute_type="int8", cpu_threads=2,
                        num_workers=1, local_files_only=True)


def vocabulary(value):
    """Allow short spellings from the project owner, never a free-form instruction."""
    terms = [term.strip() for term in value.split(",") if term.strip()]
    if len(terms) > 6 or any(not re.fullmatch(r"[\w'-]{1,24}", t) for t in terms):
        raise ValueError("Masukkan maksimal enam kata tunggal, pisahkan dengan koma.")
    return ", ".join(dict.fromkeys(terms))


def suggest(audio, profile, model_factory=load_model, *, terms=""):
    """A draft is never a confirmed caption. Require speech before relaxing silence filtering."""
    if not speech_regions(audio):
        return "", "no_speech"
    prompt = PROMPTS[profile] if profile else ""
    segments, _ = model_factory().transcribe(
        audio, language="id", initial_prompt=prompt or None, hotwords=vocabulary(terms) or None,
        temperature=0.0, beam_size=3,
        condition_on_previous_text=False, no_speech_threshold=None, vad_filter=False,
        word_timestamps=False, max_new_tokens=16 + len(audio) // (RATE // 10),
        no_repeat_ngram_size=4,
    )
    text = " ".join(s.text.strip() for s in segments).strip()
    parts = tokens(text)
    if (not parts or len(text) > 1200 or loop(parts) or any(len(w) >= 64 for w in parts)
            or (len(parts) >= 4 and f" {' '.join(parts)} " in f" {' '.join(tokens(prompt))} ")):
        return "", "unreliable"
    return text, "draft"
