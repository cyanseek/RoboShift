# Local Windows voice for RoboShift

[中文](README.zh-CN.md)

Pick the blue kit and say **“Send this to West.”** The desk offers to reroute W1. Pick the green kit, repeat the phrase and it opens W2. W2 is already heading west, so Apply stays disabled. Nothing moves while the transcript is being reviewed.

## Try it without a microphone

Use a Windows PC with .NET Framework 4.8, a Windows desktop speech recognizer and a matching desktop TTS voice for the examples. Start from the RoboShift checkout with its usual dependencies installed.

```powershell
python -m roboshift desk --windows-voice --lang zh --task second-shift --layout 0 --open
```

Use `--lang en` on a PC with an English desktop recognizer. Add `--mode logic` for a lightweight desk. The switch compiles the bundled C# source into a temporary directory, checks the installed languages and starts the regular loopback desk. No OpenSkydive app, API key or separate speech server is needed.

1. Select S2 on the arm camera. Click **▶ To West** below the input. In Chinese the synthesized phrase is “把这个送到西站”.
2. Listen and check the machine transcript. Click **Send** to see W1's proposed destination. Choose **Back** to leave it unchanged.
3. Select S3. Play the same sample, check it and open W2. The sample uses exactly the audio played by the browser. It carries no order ID, slot or transcript to the recognizer.

For live input, choose **Local voice → Enable for this page**. Hold the mic button or V outside the text field. Grant browser permission, wait for **Listening**, speak one command, then release within eight seconds. Esc cancels. If a permission prompt interrupts the hold, press again. The example buttons never request a microphone.

Try “send this to East”, “drive dock” or “receipts”. The [vocabulary](Connector.cs) is intentionally small. Negations, names, background speech and compound phrases can be misheard even with a high score. Read the text and check the slot before pressing Send. The desk's existing action and confirmation rules still apply. Selecting another kit during recognition discards that take. Changes after recognition trigger the desk's existing review for “this”.

## Data path and limits

- Without `--windows-voice`, the optional browser speech feature retains its original consent dialog. A browser may use an online service in that mode. Local mode never calls the browser SpeechRecognition API or falls back to it. If a desktop language is unavailable, switch the desk language or type.
- A trusted hold starts `getUserMedia` only after enabling voice. Web Audio converts to 16 kHz mono. An AudioWorklet encodes signed 16-bit little-endian PCM. Release stops the tracks. Esc, loss of focus, a hidden page or exceeding the limit discards the take. Audio already posted before cancellation may finish processing locally. Its result is discarded.
- The two fixed sample IDs request local synthesis via `POST /api/voice/sample`. Live and sample PCM both go to `POST /api/voice` on the same `http://127.0.0.1:<port>` origin. The server checks the host, origin, content type, language and exact length, allowing 6,400–256,000 bytes (0.2–8 s) without transfer or content encoding. It pipes PCM to one time-bounded child process. The single-user server handles requests serially. No audio files, speech logs or cloud calls are made by the connector during use. Submitted actions may enter normal shift records.
- [OpenSkydive-Windows](https://github.com/cyanseek/OpenSkydive-Windows) supplies `DeskPilot.Voice.Create` and the metered PCM reader. The helper never calls `Voice.Start` or asks Windows for a capture device. Quick commands and optional Windows dictation compete in one pass. Only a single recognized phrase in the desk vocabulary scoring at least 0.65 can fill the draft. A rejection, multiple events or silence leaves it intact. A confidence score is not a probability of safe execution.
- [Vendored sources and license](upstream/NOTICE.md). Simulation only. No hardware controller or automatic command dispatch is attached.

## Check the integration

With Node.js 20+, `playwright-core` and its headless Chromium already installed, run from the repository root.

```powershell
$env:DESK_PYTHON = (Get-Command python).Source
$env:VOICE_MODE = 'physics'
node integrations/windows_voice/check.cjs
```

`TEST_HEADLESS` can name a compatible Chromium headless shell. The default test mode is `logic`. This smoke test needs Chinese desktop recognition and TTS. It starts isolated local desks, blocks external page requests, uses a temporary synthetic WAV as Chromium's fake audio device and removes the test directory. The test compares playback bytes with the bytes submitted to the real recognizer. It checks two selections, draft preservation, late permission, Esc, overrun, HTTP guards and an unchanged simulation. This is a synthetic Windows integration check, not a human speech accuracy study. Language packs and voices can change results.
