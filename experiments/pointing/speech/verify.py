"""Cross-check one recording and its replay without rerunning recognition."""
import csv
import hashlib
import json
import statistics
import sys
from pathlib import Path

p = Path(sys.argv[1])


def rows(name):
    with (p/name).open(encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


raw = json.loads((p/"observations.json").read_text(encoding="utf-8"))
origin, hz = raw["stream_zero_ticks"], raw["clock_hz"]
replay = [json.loads(line) for line in (p/"replay.jsonl").read_text(encoding="utf-8").splitlines()]
events = sorted(raw["events"], key=lambda e: e["ticks"])
assert len(replay) == len(events) and replay[-1]["event"] == "complete"
for source, item in zip(events, replay):
    assert item["event"] == source["type"]
    assert abs(item["available_ms"] - (source["ticks"]-origin)*1000/hz) <= .0001
    assert set(item) <= {"event", "available_ms", "text", "confidence", "words"}
    assert item.get("text") == source.get("text")
    assert "words" not in item or item["event"] == "recognized"
    for word in item.get("words", []):
        assert 0 <= word["start_ms"] <= word["end_ms"] <= item["available_ms"]
assert [s["text"] for s in raw["segments"]] == Path(__file__).with_name("phrases.txt").read_text(encoding="utf-8").splitlines()
for line in (p/"capture.sha256").read_text(encoding="ascii").splitlines():
    digest, file = line.split("  ")
    assert Path(file).name == file
    assert hashlib.sha256(Path(__file__).with_name(file).read_bytes()).hexdigest() == digest
reads = rows("reads.csv")
assert all(int(b["end_byte"])-int(b["start_byte"]) == int(b["requested"]) for b in reads[:-1])
assert all(int(a["ready_ticks"])<=int(b["entry_ticks"]) for a, b in zip(reads, reads[1:]))
assert int(reads[-1]["end_byte"]) == 2*raw["total_samples"]
assert raw["finished"]
print("PASS source hashes, fixed prompts, full reads, EOF and", len(replay), "replay events")
times, errors = [], []
for cue in rows("cues.csv"):
    if not cue["asr_cue_ms"]:
        continue
    sentence = raw["segments"][int(cue["id"])-1]
    marker, = [e for e in raw["tts_progress"] if e["id"] == sentence["id"] and e["text"] == cue["cue"]]
    token = sentence["text"][marker["first_char"]:marker["first_char"]+marker["chars"]]
    assert token == cue["cue"]
    reference = sentence["start_sample"]/16 + marker["local_audio_ms"]
    final, = [item for item in replay if item["available_ms"] == float(cue["final_ms"]) and item["event"] == "recognized"]
    observed, = [w for w in final["words"] if w["text"] == token]
    assert observed["start_ms"] == float(cue["asr_cue_ms"])
    assert abs(reference-float(cue["tts_cue_ms"])) < .0001
    times.append(final["available_ms"]-reference)
    errors.append(abs(observed["start_ms"]-reference))
if times:
    print("Paired word marks", len(times), "median wait", round(statistics.median(times), 4),
          "ms, median absolute mark difference", statistics.median(errors), "ms")
print("This validates the log, not the accuracy of live speech recognition.")
