from __future__ import annotations
from pathlib import Path
import asyncio

async def _synthesize(text: str, voice: str, rate: str, output: Path):
    import edge_tts
    communicate = edge_tts.Communicate(text, voice, rate=rate)
    words = []
    with output.open("wb") as f:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                # Edge-TTS usa ticks de 100 ns para offset/duration.
                words.append({
                    "palavra": chunk["text"],
                    "inicio_s": chunk["offset"] / 10_000_000,
                    "fim_s": (chunk["offset"] + chunk["duration"]) / 10_000_000,
                })
    if not words:
        raise RuntimeError("Edge-TTS não retornou eventos WordBoundary; não é seguro estimar tempos.")
    return words

def synthesize(text: str, voice: str, speed: float, output: Path) -> list[dict]:
    rate_pct = round((speed - 1.0) * 100)
    rate = f"{rate_pct:+d}%"
    return asyncio.run(_synthesize(text, voice, rate, output))
