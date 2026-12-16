# Single-pass protocol

Record one continuous stream in the order of phrases.txt, one Chinese desktop voice at rate 0 and volume 100, 16 kHz mono signed little-endian PCM. Use a single Windows desktop recognizer with DictationGrammar only. Do not train or load a phrase list. No external commands, audio devices, network, warm-up utterances, retries or phrase selection based on accuracy. No PRNG is used. Each of 12 fixed utterances appears once.

Preserve all TTS silence and add 800 ms at the beginning, 1300 ms between utterances and 2300 ms at the end. Deliver each full SAPI Read block no earlier than the scheduled end of its last sample. The first nonempty read anchors the playback clock. Capture all callbacks on one process Stopwatch. Set the two endpoint silence parameters to 430 and 770 ms. Record loader milestones separately.

Use the first and one-past-last samples whose absolute amplitudes reach 260 for speech bounds. Also compute 130 and 520 from the same waveform to quantify threshold sensitivity. The primary reference for each latency is the nominal sample time on this paced stream. Also report observed block delivery time.

Match an accepted or rejected event to a source line only when its SAPI audio interval overlaps the active interval of exactly one line. Retain unmatched, split, rejected and missed lines. Do not use text agreement for alignment. Score normalized exact match only for a single accepted result, ignoring spaces and punctuation. Summarize response delay separately from accuracy. Annotate length by normalized characters, 1–3, 4–7 and 8 or more. Report actual signal duration separately.

The task is an observation of software latency with synthesized speech. No human, microphone, physical action or recognition-accuracy population inference is part of this protocol.
