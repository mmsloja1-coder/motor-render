from __future__ import annotations

def _stamp(seconds: float) -> str:
    ms = max(0, round(seconds * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"

def make_srt(words: list[dict], max_words: int = 4) -> str:
    lines = []
    for idx in range(0, len(words), max_words):
        group = words[idx:idx + max_words]
        if not group:
            continue
        start = float(group[0]["inicio_s"])
        end = float(group[-1]["fim_s"])
        text = " ".join(str(w["palavra"]) for w in group)
        lines.extend([str(idx // max_words + 1), f"{_stamp(start)} --> {_stamp(end)}", text, ""])
    return "\n".join(lines)
