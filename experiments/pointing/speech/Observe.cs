using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Speech.AudioFormat;
using System.Speech.Recognition;
using System.Speech.Synthesis;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;

internal static class Observe
{
    const int Rate = 16000, Lead = 800, Gap = 1300, Tail = 2300;
    static readonly UTF8Encoding Utf8 = new UTF8Encoding(false);
    static readonly SpeechAudioFormatInfo Format = new SpeechAudioFormatInfo(Rate, AudioBitsPerSample.Sixteen, AudioChannel.Mono);
    static readonly Stopwatch Watch = new Stopwatch();
    static readonly List<object> Marks = new List<object>(), Segments = new List<object>(),
        Progress = new List<object>(), Events = new List<object>();
    static long Now { get { return Watch.ElapsedTicks; } }
    static void Mark(string name) { Marks.Add(new { stage = name, ticks = Now }); }

    // Full reads are essential. The recognizer can treat an early short read
    // as EOF. Never deliver a block ahead of the final sample's deadline.
    sealed class PacedPcm : MemoryStream
    {
        internal long Zero = -1;
        internal readonly List<string> Reads = new List<string> { "start_byte,end_byte,requested,entry_ticks,due_ticks,ready_ticks" };
        internal PacedPcm(byte[] data) : base(data, false) { }
        public override int Read(byte[] buffer, int offset, int count)
        {
            long entry = Now, start = Position;
            int n = base.Read(buffer, offset, count);
            if (n == 0) return 0;
            if (Zero < 0) Zero = entry;
            long due = Zero + (long)Math.Ceiling(Position * (double)Stopwatch.Frequency / (2 * Rate));
            for (;;) {
                long left = due - Now;
                if (left <= 0) break;
                Thread.Sleep(Math.Max(1, (int)(left * 1000 / Stopwatch.Frequency)));
            }
            long ready = Now;
            Reads.Add(String.Join(",", start, Position, count, entry, due, ready));
            return n;
        }
    }

    static int[] Active(byte[] pcm, int start, int threshold)
    {
        int a = 0, b = pcm.Length;
        while (a < b && Math.Abs((int)BitConverter.ToInt16(pcm, a)) < threshold) a += 2;
        while (b > a && Math.Abs((int)BitConverter.ToInt16(pcm, b-2)) < threshold) b -= 2;
        return a == b ? null : new [] { start+a/2, start+b/2 };
    }

    static byte[] Synthesize(string[] lines, out string voiceName)
    {
        using (var audio = new MemoryStream())
        using (var tts = new SpeechSynthesizer()) {
            var zh = CultureInfo.GetCultureInfo("zh-CN");
            tts.SelectVoice(tts.GetInstalledVoices(zh).First(v => v.Enabled).VoiceInfo.Name);
            voiceName = tts.Voice.Name;
            tts.Rate = 0; tts.Volume = 100;
            var prompts = lines.Select(t => new Prompt(t)).ToArray();
            tts.SpeakProgress += (s,e) => {
                var t = Now;
                lock (Progress) Progress.Add(new {
                    id = Array.IndexOf(prompts,e.Prompt)+1, ticks=t, text=e.Text,
                    first_char=e.CharacterPosition, chars=e.CharacterCount,
                    local_audio_ms=e.AudioPosition.TotalMilliseconds
                });
            };
            Mark("voice_ready");
            audio.Write(new byte[Lead*32],0,Lead*32);
            for (int i=0; i<lines.Length; i++) {
                using (var piece = new MemoryStream()) {
                    long start = Now;
                    tts.SetOutputToAudioStream(piece, Format);
                    tts.Speak(prompts[i]);
                    tts.SetOutputToNull();
                    long end = Now;
                    var pcm = piece.ToArray();
                    int first = (int)audio.Length / 2;
                    if ((pcm.Length & 1) != 0) throw new InvalidDataException("Invalid PCM");
                    Segments.Add(new {
                        id = i+1, text = lines[i], synth_start_ticks = start, synth_end_ticks = end,
                        start_sample = first, end_sample = first + pcm.Length/2,
                        at130 = Active(pcm, first, 130), at260 = Active(pcm, first, 260), at520 = Active(pcm, first, 520)
                    });
                    audio.Write(pcm,0,pcm.Length);
                    int pad = (i+1==lines.Length ? Tail : Gap)*32;
                    audio.Write(new byte[pad],0,pad);
                }
            }
            return audio.ToArray();
        }
    }

    static void Log(string kind, RecognitionResult result, long when)
    {
        double? at = null, duration = null;
        string audioError = null;
        var words = new List<object>();
        if (result != null && kind != "partial") {
            try {
                var a = result.Audio;
                if (a != null) { at=a.AudioPosition.TotalMilliseconds; duration=a.Duration.TotalMilliseconds; }
                foreach (var word in result.Words) {
                    double? pos=null, length=null;
                    try {
                        var clip = result.GetAudioForWordRange(word,word);
                        if (clip!=null) { pos=clip.AudioPosition.TotalMilliseconds; length=clip.Duration.TotalMilliseconds; }
                    } catch (Exception) { } // Some engines do not expose word timing.
                    words.Add(new { text=word.Text, confidence=word.Confidence, audio_ms=pos, duration_ms=length });
                }
            } catch (Exception ex) { audioError=ex.GetType().Name; }
        }
        lock (Events) Events.Add(new {
            type=kind, ticks=when, text=result==null ? null : result.Text,
            confidence=result==null ? (float?)null : result.Confidence,
            audio_ms=at, duration_ms=duration, audio_error=audioError, words=words, logged_ticks=Now
        });
    }

    static void SaveWave(string dir, byte[] data)
    {
        Directory.CreateDirectory(dir);
        using (var w = new BinaryWriter(File.Open(Path.Combine(dir,"tape.wav"),FileMode.CreateNew))) {
            w.Write(Encoding.ASCII.GetBytes("RIFF")); w.Write(36+data.Length);
            w.Write(Encoding.ASCII.GetBytes("WAVEfmt ")); w.Write(16); w.Write((short)1); w.Write((short)1);
            w.Write(Rate); w.Write(Rate*2); w.Write((short)2); w.Write((short)16);
            w.Write(Encoding.ASCII.GetBytes("data")); w.Write(data.Length); w.Write(data);
        }
    }

    static int Main(string[] args)
    {
        Watch.Start();
        Thread.CurrentThread.CurrentCulture = CultureInfo.InvariantCulture;
        if (args.Length<2) throw new ArgumentException("Observe phrases.txt NEW_DIRECTORY [--keep-wave]");
        string dir=args[1];
        if (Directory.Exists(dir)) throw new IOException("Use a new output directory");
        Directory.CreateDirectory(dir);
        var lines=File.ReadAllLines(args[0],Utf8).Where(s=>!String.IsNullOrWhiteSpace(s)).ToArray();
        Mark("synthesis_start");
        string voice;
        byte[] data=Synthesize(lines,out voice);
        Mark("synthesis_end");
        string sha;
        using (var hash=SHA256.Create()) sha=BitConverter.ToString(hash.ComputeHash(data)).Replace("-","").ToLowerInvariant();
        if (args.Contains("--keep-wave")) SaveWave(Path.Combine(dir,"local-only"), data);
        Mark("engine_load_start");
        var installed=SpeechRecognitionEngine.InstalledRecognizers().First(r=>r.Culture.Name=="zh-CN");
        using (var done=new ManualResetEventSlim())
        using (var stream=new PacedPcm(data))
        using (var engine=new SpeechRecognitionEngine(installed)) {
            Mark("engine_created");
            engine.LoadGrammar(new DictationGrammar());
            engine.EndSilenceTimeout=TimeSpan.FromMilliseconds(430);
            engine.EndSilenceTimeoutAmbiguous=TimeSpan.FromMilliseconds(770);
            Mark("dictation_loaded");
            engine.SpeechDetected+=(s,e)=>{
                long t=Now;
                lock (Events) Events.Add(new { type="detected", ticks=t, audio_ms=e.AudioPosition.TotalMilliseconds });
            };
            engine.SpeechHypothesized+=(s,e)=>Log("partial",e.Result,Now);
            engine.SpeechRecognitionRejected+=(s,e)=>Log("rejected",e.Result,Now);
            engine.SpeechRecognized+=(s,e)=>Log("recognized",e.Result,Now);
            bool ok=false;
            engine.RecognizeCompleted+=(s,e)=>{
                long t=Now;
                ok=e.Error==null && !e.Cancelled && e.InputStreamEnded;
                lock (Events) Events.Add(new { type="complete", ticks=t, cancelled=e.Cancelled,
                    error=e.Error==null ? null : e.Error.GetType().Name, input_ended=e.InputStreamEnded,
                    audio_ms=e.AudioPosition.TotalMilliseconds });
                done.Set();
            };
            engine.SetInputToAudioStream(stream,Format);
            Mark("stream_attached");
            Console.WriteLine("One pass. zh-CN dictation, {0} utterances, {1:F3} s PCM.",lines.Length,data.Length/32000.0);
            Mark("recognize_call");
            engine.RecognizeAsync(RecognizeMode.Multiple);
            Mark("recognize_return");
            if (!done.Wait((int)Math.Ceiling(data.Length/32.0)+15000)) {
                Mark("timeout"); engine.RecognizeAsyncCancel(); done.Wait(3000);
            }
            Mark("queue_wait_end");
            var json = new JavaScriptSerializer();
            var record = new {
                schema=1, language=installed.Culture.Name, recognizer=installed.Name, voice=voice,
                grammar="DictationGrammar", end_silence_ms=430, ambiguous_ms=770,
                sample_rate=Rate, bits=16, channels=1, pcm_sha256=sha, total_samples=data.Length/2,
                clock_hz=Stopwatch.Frequency, high_resolution=Stopwatch.IsHighResolution,
                stream_zero_ticks=stream.Zero, lead_ms=Lead, gap_ms=Gap, tail_ms=Tail,
                finished=ok, stages=Marks, segments=Segments, tts_progress=Progress, events=Events
            };
            File.WriteAllLines(Path.Combine(dir,"reads.csv"),stream.Reads,Utf8);
            File.WriteAllText(Path.Combine(dir,"observations.json"),json.Serialize(record)+"\n",Utf8);
            Console.WriteLine("RecognizeCompleted with EOF: {0}. Wrote {1} observations.",ok,Events.Count);
            return ok ? 0 : 2;
        }
    }
}
