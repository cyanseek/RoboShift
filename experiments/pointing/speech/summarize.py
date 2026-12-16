"""Recompute one log. No speech engine, microphone or nonstandard Python packages."""
import csv
import hashlib
import json
import math
import statistics
import struct
import sys
import unicodedata
import wave
from collections import Counter
from pathlib import Path


def csv_out(path, rows):
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def norm(s):
    return "".join(c for c in s if not c.isspace() and not unicodedata.category(c).startswith("P"))


def stats(values):
    v = sorted(x for x in values if x is not None)
    if not v:
        return {"n": 0}
    return dict(n=len(v), min=v[0], median=round(statistics.median(v), 4),
                p95_nearest_rank=v[math.ceil(.95*len(v))-1], max=v[-1])


def delta(a, b):
    return None if a is None or b is None else round(a-b, 4)


def audit_wave(path, raw):
    if not path.exists():
        return "not retained"
    with wave.open(str(path), "rb") as w:
        assert (w.getframerate(), w.getsampwidth(), w.getnchannels()) == (16000, 2, 1)
        assert w.getnframes() == raw["total_samples"]
        data = w.readframes(w.getnframes())
    assert hashlib.sha256(data).hexdigest() == raw["pcm_sha256"]
    for s in raw["segments"]:
        start, end = s["start_sample"], s["end_sample"]
        samples = [abs(a) for a, in struct.iter_unpack("<h", data[2*start:2*end])]
        for limit in (130, 260, 520):
            hits = [start+i for i, a in enumerate(samples) if a >= limit]
            assert (None if not hits else [hits[0], hits[-1]+1]) == s["at"+str(limit)]
    return "PCM SHA-256, format, sample count and all three amplitude bounds verified"


def main(folder):
    raw = json.loads((folder / "observations.json").read_text(encoding="utf-8"))
    assert raw["schema"] == 1 and raw["sample_rate"] == 16000
    audio_check = audit_wave(folder / "local-only" / "tape.wav", raw)
    zero, hz = raw["stream_zero_ticks"], raw["clock_hz"]

    def clock(ticks):
        return round((ticks-zero)*1000/hz, 4)

    with (folder / "reads.csv").open(encoding="utf-8") as f:
        reads = [{k: int(v) for k, v in r.items()} for r in csv.DictReader(f)]
    end = 0
    for b in reads:
        assert b["start_byte"] == end < b["end_byte"]
        end = b["end_byte"]
        assert b["ready_ticks"] >= b["due_ticks"] >= zero
        assert abs(clock(b["due_ticks"]) - end/32) <= 1000/hz + 0.0001

    def delivered(sample):
        return next((clock(b["ready_ticks"]) for b in reads if b["end_byte"] > sample*2), None)

    # Source ID by interval overlap only. A partial has no audio range here.
    # Link it to the next terminal result within the same detection episode.
    segments = raw["segments"]
    events, pending, assignments, replay = [], [], {}, []
    for i, e in enumerate(raw["events"], 1):
        kind, at, length = e["type"], e.get("audio_ms"), e.get("duration_ms")
        row = dict(event_id=i, kind=kind, arrival_ms=clock(e["ticks"]), source_id=None,
                   text=e.get("text"), confidence=e.get("confidence"), audio_ms=at, duration_ms=length)
        events.append(row)
        # Live replay has its own schema. Do not leak segment IDs, reference
        # text or future token times to a system consuming the event stream.
        live = {"event": kind, "available_ms": row["arrival_ms"]}
        if kind in ("partial", "recognized", "rejected"):
            live.update(text=row["text"], confidence=row["confidence"])
        if kind == "recognized" and at is not None:
            live["words"] = [
                dict(text=w["text"], confidence=w["confidence"],
                     start_ms=round(at+w["audio_ms"], 4), end_ms=round(at+w["audio_ms"]+w["duration_ms"], 4))
                for w in e["words"] if w["audio_ms"] is not None and w["duration_ms"] is not None]
        replay.append(live)
        if kind == "detected":
            pending = [row]
        elif kind == "partial":
            pending.append(row)
        elif kind in ("recognized", "rejected"):
            hits = [s["id"] for s in segments if at is not None and length is not None and s["at260"]
                    and max(at, s["at260"][0]/16) < min(at+length, s["at260"][1]/16)]
            if len(hits) == 1:
                for item in pending + [row]:
                    item["source_id"] = hits[0]
                assignments.setdefault(hits[0], []).append((row, pending, e["words"]))
            pending = []
    csv_out(folder / "events.csv", events)
    ordered = sorted(replay, key=lambda event: event["available_ms"])
    with (folder / "replay.jsonl").open("w", encoding="utf-8") as f:
        for item in ordered:
            print(json.dumps(item, ensure_ascii=False, separators=(",", ":")), file=f)

    lines, cues, words, sensitivity = [], [], [], []
    for s in segments:
        key, ref = s["id"], s["text"]
        hits = assignments.get(key, [])
        row, previous, recognized = hits[0] if len(hits) == 1 else ({}, [], [])
        valid = row.get("kind") == "recognized"
        end_event = row.get("arrival_ms")
        final = end_event if valid else None
        text = row.get("text") or ""
        exact = valid and norm(ref) == norm(text)
        state = ("missed" if not hits else "split" if len(hits)>1 else "rejected" if not valid else
                 "exact" if exact else "mismatch")
        n = len(norm(ref))
        group = "short" if n <= 3 else "medium" if n <= 7 else "long"
        partials = [p for p in previous if p["kind"] == "partial"]
        first = partials[0]["arrival_ms"] if partials else None
        onset, offset = [x/16 for x in s["at260"]] if s["at260"] else (None, None)
        first_chunk = delivered(s["at260"][0]) if s["at260"] else None
        last_chunk = delivered(s["at260"][1]-1) if s["at260"] else None
        bounds = [s["at"+str(level)] for level in (130, 260, 520)]
        spans = [(max(x)-min(x))/16 for x in zip(*bounds)] if all(bounds) else [None, None]
        sensitivity.append(spans)
        lines.append(dict(
            id=key, reference=ref, chars=n, group=group, state=state, recognized=text,
            literal_equal=valid and ref == text, normalized_equal=exact, confidence=row.get("confidence"),
            event_ids="|".join(str(e["event_id"]) for e, _, _ in hits),
            synthesis_ms=round((s["synth_end_ticks"]-s["synth_start_ticks"])*1000/hz, 4),
            speech_start_ms=onset, speech_end_ms=offset, speech_span_ms=delta(offset, onset),
            first_chunk_ms=first_chunk, last_chunk_ms=last_chunk, first_partial_ms=first,
            partial_count=len(partials), terminal_ms=end_event, final_ms=final,
            partial_after_start_ms=delta(first, onset), final_after_start_ms=delta(final, onset),
            final_after_end_ms=delta(final, offset), final_after_last_chunk_ms=delta(final, last_chunk),
            onset_spread_ms=spans[0], offset_spread_ms=spans[1]))
        # SpeakProgress positions are relative to each separately rendered TTS prompt.
        for tok in [e for e in raw["tts_progress"] if e["id"] == key]:
            token = tok["text"]
            tts = round(s["start_sample"]/16+tok["local_audio_ms"], 4)
            words.append(dict(id=key, token=token, source_char=tok["first_char"], tts_ms=tts))
            if token not in ("这个", "那个", "它"):
                continue
            matches = [w for w in recognized if w["text"] == token] if valid else []
            a = matches[0] if len(matches) == 1 else {}
            pos = None
            if a.get("audio_ms") is not None:
                assert 0 <= a["audio_ms"] <= row["duration_ms"]
                pos = round(row["audio_ms"]+a["audio_ms"], 4)
            mention = next((p["arrival_ms"] for p in partials if token in p["text"]), None)
            cues.append(dict(id=key, cue=token, reference=ref, recognized=text,
                tts_cue_ms=tts, first_cue_partial_ms=mention, asr_cue_ms=pos, final_ms=final,
                partial_after_cue_ms=delta(mention, tts), final_after_cue_ms=delta(final, tts),
                asr_minus_tts_ms=delta(pos, tts), cue_confidence=a.get("confidence")))
    csv_out(folder / "utterances.csv", lines)
    csv_out(folder / "cues.csv", cues)
    csv_out(folder / "tts_tokens.csv", words)
    stages = {m["stage"]: clock(m["ticks"]) for m in raw["stages"]}
    result = dict(
        verified_wave=audio_check, stream_duration_ms=raw["total_samples"]/16,
        stream_zero_process_ms=round(zero*1000/hz, 4), clock_hz=hz, stages_ms=stages,
        engine_load_ms=delta(stages["dictation_loaded"], stages["engine_load_start"]),
        stream_attach_ms=delta(stages["stream_attached"], stages["dictation_loaded"]),
        stream_read_complete=end == raw["total_samples"]*2, completed=raw["finished"],
        completion_ms=[e["arrival_ms"] for e in events if e["kind"]=="complete"],
        events=Counter(e["kind"] for e in events),
        unmapped_terminal_ids=[e["event_id"] for e in events if e["kind"] in ("recognized", "rejected") and not e["source_id"]],
        block_late_ms=stats([delta(clock(b["ready_ticks"]), clock(b["due_ticks"])) for b in reads]),
        first_chunk_lag_ms=stats([delta(r["first_chunk_ms"],r["speech_start_ms"]) for r in lines]),
        last_chunk_lag_ms=stats([delta(r["last_chunk_ms"],r["speech_end_ms"]) for r in lines]),
        speech_onset_spread_ms=stats([s[0] for s in sensitivity]),
        speech_end_spread_ms=stats([s[1] for s in sensitivity]),
        cue_partial_delay_ms=stats([r["partial_after_cue_ms"] for r in cues]),
        cue_final_delay_ms=stats([r["final_after_cue_ms"] for r in cues]),
        cue_alignment_abs_difference_ms=stats([abs(r["asr_minus_tts_ms"]) for r in cues if r["asr_minus_tts_ms"] is not None]),
        by_length={})
    for group in ("all", "short", "medium", "long"):
        rows = [r for r in lines if group == "all" or r["group"] == group]
        fields = ["speech_span_ms", "partial_after_start_ms", "final_after_start_ms", "final_after_end_ms", "final_after_last_chunk_ms"]
        result["by_length"][group] = dict(
            n=len(rows), counts=Counter(r["state"] for r in rows), literal=sum(r["literal_equal"] for r in rows),
            **{k:stats([r[k] for r in rows]) for k in fields})
    (folder / "summary.json").write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(result["by_length"]["all"], ensure_ascii=False))
    if not result["stream_read_complete"] or not result["completed"]:
        raise SystemExit("Incomplete observation, retained for diagnosis.")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
