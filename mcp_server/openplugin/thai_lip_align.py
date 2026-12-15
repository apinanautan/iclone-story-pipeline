"""Offline Thai dialogue timing for the Story Pipeline panel (no network or iClone changes)."""
import difflib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import unicodedata
import wave

def normalized(value):
    return "".join(c for c in unicodedata.normalize("NFC", value).lower()
                   if c.isalnum() or unicodedata.category(c).startswith("M"))

def phoneme_shape(token):
    f = re.sub(r"[0-9ˈˌːˑ\u200d̚]", "", token).strip()
    if not f or f in ("h", "ʔ"):
        return None
    rules = (
        ("aoɒɑɔ", "AH"), ("æɛ", "AE"), ("e", "EE"), ("iɪ", "IH"),
        ("uʊw", "W_OO"), ("o", "OH"), ("ɯəɤɜ", "ER"), ("pbm", "B_M_P"),
        ("fv", "F_V"), ("sz", "S_Z"), ("ʃʒcɕ", "CH_J"), ("tdln", "T_L_D_N"),
        ("kɡgŋ", "K_G_H_NG"), ("rɹɾ", "R"), ("j", "EE"))
    if f[0] in "oɔ":
        return "OH"
    return next((key for chars, key in rules if f[0] in chars), None)

def arbitrate(words, script):
    """Match a Thai script against local recognition. Keep the recorded word times."""
    text = normalized(script)
    stream = ""
    spans = []
    for word, start, end in words:
        key = normalized(word)
        if key:
            spans.append((len(stream), len(stream) + len(key), start, end))
            stream += key
    pairs = {}
    for a, b, count in difflib.SequenceMatcher(None, stream, text, autojunk=False).get_matching_blocks():
        pairs.update((a + i, b + i) for i in range(count))
    coverage = len(pairs) / max(len(text), len(stream), 1)
    if coverage < 0.62:
        raise ValueError("เสียงกับบทต่างกันมาก (%d%%) กรุณาเลือกเสียงเฉพาะประโยคที่พูด" % round(coverage * 100))
    aligned = []
    for l, r, start, end in spans:
        found = [pairs[i] for i in range(l, r) if i in pairs]
        if found and end > start:
            aligned.append((text[min(found):max(found) + 1], start, end))
    return aligned, coverage

def main(request_path):
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    from faster_whisper import WhisperModel
    request = json.loads(Path(request_path).read_text(encoding="utf-8"))
    source = Path(request["audio"])
    if source.suffix.lower() != ".wav":
        raise ValueError("โหมดไทยใช้ไฟล์ WAV เฉพาะบทพูด")
    with wave.open(str(source), "rb") as sound:
        duration = sound.getnframes() / sound.getframerate()
    if not 0.25 <= duration <= 90:
        raise ValueError("ใช้คลิปบทพูดระหว่าง 0.25 ถึง 90 วินาที")
    espeak = shutil.which("espeak-ng") or str(Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "eSpeak NG" / "espeak-ng.exe")
    if not Path(espeak).is_file():
        raise RuntimeError("ไม่พบ eSpeak NG ในเครื่อง")
    model = WhisperModel("small", device="cpu", compute_type="int8", local_files_only=True, cpu_threads=4)
    import numpy as np
    import imageio_ffmpeg
    binary = imageio_ffmpeg.get_ffmpeg_exe()
    pcm = subprocess.run([binary, "-v", "error", "-i", str(source), "-f", "f32le",
                          "-ac", "1", "-ar", "16000", "-"], capture_output=True,
                         check=True, timeout=30).stdout
    samples = np.frombuffer(pcm, dtype="<f4").copy()
    segments, _ = model.transcribe(samples, language="th", word_timestamps=True,
                                   beam_size=3, condition_on_previous_text=False)
    words = [(word.word, max(0, word.start), min(duration, word.end))
             for seg in segments for word in (seg.words or ())]
    aligned, coverage = arbitrate(words, request["script"])
    keys = {0: ("NONE", 100)}
    prev_end = 0
    for word, first, last in aligned:
        first, last = round(first * 6000), round(last * 6000)
        if last - first < 160:
            continue
        result = subprocess.run([espeak, "-q", "--ipa=1", "-v", "th", "-b", "1", word],
                                 capture_output=True, check=True, timeout=5)
        phonemes = [(p, phoneme_shape(p)) for p in re.split(r"[_\s]+", result.stdout.decode("utf-8", "replace"))]
        phones = [(p, k) for p, k in phonemes if k is not None]
        if not phones:
            continue
        if first - prev_end > 360:
            keys[prev_end] = ("NONE", 100)
        weights = [1.55 if k in ("AH","AE","EE","IH","OH","ER","W_OO") else .65 for p, k in phones]
        span = last - first
        elapsed = 0.0
        for (_, shape), weight in zip(phones, weights):
            frame = min(last - 1, first + round(elapsed * span / sum(weights)))
            keys[frame] = (shape, 76 if shape != "B_M_P" else 94)
            elapsed += weight
        prev_end = max(prev_end, last)
    end_tick = round(duration * 6000)
    keys[min(end_tick - 1, prev_end)] = ("NONE", 100)
    keys[end_tick - 1] = ("NONE", 100)
    if sum(1 for value in keys.values() if value[0] != "NONE") < 2:
        raise ValueError("ถอดจังหวะบทพูดไม่พอ จึงยังไม่สร้างคีย์")
    return {"duration_ticks": end_tick, "coverage": coverage,
            "keys": [[i, *keys[i]] for i in sorted(keys)]}

if __name__ == "__main__":
    try:
        print(json.dumps(main(sys.argv[1]), ensure_ascii=True))
    except Exception as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=True))
        sys.exit(1)
