# When did “this one” arrive?

[简体中文](README.zh-CN.md) · [Replay events](sample/replay.jsonl) · [Cue times](sample/cues.csv) · [Protocol](protocol.md)

A Windows console recorder for studying timing in spoken references to moving images. It sends Chinese text-to-speech audio through a local System.Speech dictation engine at playback speed. It opens no microphone, speaker, desktop app or network connection. It never executes an instruction.

**One example.** For “就这个” (“this one”), the synthesizer marked “这个” at 1,110 ms. The first partial containing that word arrived at 1,914.55 ms. The final text arrived at 2,848.67 ms and placed the word at 1,120 ms. A viewer looking only at the latest frame would be looking 1.74 seconds after the source mark.

## Replay without future information

Use [replay.jsonl](sample/replay.jsonl) directly. At playback time *t*, reveal only records whose `available_ms` is at most *t*. A final result includes word intervals when available. A word’s `start_ms` describes an earlier point in the audio. It cannot be used until that result arrives. The stream has no expected text, utterance IDs or synthesis boundaries. For evaluation, join the [reference cues](sample/cues.csv) offline.

| File | Contents |
| --- | --- |
| [utterances.csv](sample/utterances.csv) | One row per input, including differences, synthesis duration, active bounds, chunk arrival, first partial and final callback |
| [events.csv](sample/events.csv) | All callbacks and retrospective source IDs |
| [cues.csv](sample/cues.csv) | Source mark, first matching partial, final word position and arrival for 这个, 那个 and 它 |
| [tts_tokens.csv](sample/tts_tokens.csv) | Synthesizer token starts in the full audio timeline |
| [observations.json](sample/observations.json) and [reads.csv](sample/reads.csv) | Original stopwatch ticks, event payloads, synthesis progress and paced block boundaries |
| [summary.json](sample/summary.json) | Counts, engine setup, latency, endpoint sensitivity and delivery jitter |

## Run

Capture needs Windows, .NET Framework 4.8, a zh-CN desktop synthesizer and recognizer, and PowerShell. Reports and verification use only the Python 3 standard library. No package restore or API key is needed.

```powershell
.\run.ps1 -Name first
python -B -X utf8 .\verify.py .\runs\first
```

Choose a new run name each time. Append `-KeepWave` to retain the exact PCM as `runs\first\local-only\tape.wav`. Default capture keeps no sound file. Treat generated audio as local until redistribution rights are checked. To recompute from the bundled log without invoking a speech engine, use these commands.

```powershell
python -B -X utf8 .\summarize.py .\sample
python -B -X utf8 .\verify.py .\sample
```

## What was measured

On 2026-12-16, one fixed 44.020-second sequence produced 12 detections, 68 partials, 12 final results and no rejection. Microsoft Huihui Desktop generated the speech. The recognizer used DictationGrammar alone, with no phrase list or text-specific training. Audio was synthesized before recognition. The recorded engine and grammar setup took 63.50 ms. Another 23.23 ms elapsed before attaching the stream. These startup times are excluded from utterance latencies.

Medians in milliseconds, including erroneous finals. Length counts characters after removing punctuation and whitespace. Each group has four observations. Each column is summarized independently.

| Characters | Active span | First partial from onset | Final from onset | Final from offset | Normalized matches |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1–3 | 546 | 505 | 1,939 | 1,388 | 4/4 |
| 4–7 | 1,337 | 489 | 2,754 | 1,411 | 4/4 |
| 8+ | 2,005 | 498 | 3,419 | 1,395 | 1/4 |
| All | 1,337 | 498 | 2,754 | 1,403 | 9/12 |

Eight outputs matched literally. “不，放到右边” became “不放到右边”. Removing punctuation hides a possible reversal of meaning. Three other outputs differed even after normalization. One partial correctly contained “位置” but the final changed it to “畏惧”. Text agreement alone cannot establish task success.

## Clocks and limitations

- All media times start at the first nonempty PCM read. Process time is a single monotonic Stopwatch. Audio is 16 kHz, signed 16-bit mono. Active bounds run from the first sample with absolute amplitude at least 260 to one past the last such sample. Internal pauses count. Thresholds of 130, 260 and 520 gave maximum onset and offset spreads of 23.88 and 44.63 ms.
- Each full read waited until the last requested sample was due. Across 1,098 reads the median scheduling lag was 7.77 ms and the largest was 16.02 ms. The block containing the last active sample became ready a median of 32.75 ms after that sample’s nominal end. Median final delay from this block was 1,367 ms. Block readiness is measured immediately before logging the return, not inside the engine.
- Associate a terminal event with a source only when its audio span overlaps one active interval. Partials inherit that retrospective ID from their detection episode. Keep split, missed, rejected and unmatched outcomes. No confidence cutoff is used to discard results. End-silence settings were 430 and 770 ms. They do not predict callback delay by themselves.
- For nine references, the median wait after the synthesis word mark was 801 ms for the first partial containing the cue and 1,739 ms for the final. The final word estimate adds the result’s audio position to the word clip offset. Absolute differences from the TTS marks had a median of 5 ms and maximum of 20 ms. Both are software estimates. The comparison uses no human alignment labels.
- This is one fixed run, no randomization, one voice and one machine. It measures callback arrival with synthesized speech. It does not measure a physical microphone, a person’s intended referent, video understanding or robot behavior.
