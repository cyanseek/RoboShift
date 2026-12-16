using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Speech.AudioFormat;
using System.Speech.Recognition;
using System.Speech.Synthesis;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;

namespace DeskPilot
{
    // The original OpenSkydive sources use these two host bindings.
    internal static class Ui
    {
        internal static bool Zh;
        internal static string T(string en, string zh) { return Zh ? zh : en; }
    }

    internal static class Commands
    {
        internal static readonly string[] SpeechZh = Chinese().ToArray();
        internal static readonly string[] SpeechEn = English().ToArray();

        static IEnumerable<string> Chinese()
        {
            foreach (string s in new[] { "查回执", "查看回执", "查询回执", "核对回执",
                "回车库", "返回车库", "开回车库", "扫描", "扫码", "装车", "卸货", "卸车",
                "检查收货台", "查看收货台", "补推一次", "发出样品", "暂停", "接管" })
                yield return s;
            foreach (string dest in new[] { "东站", "西站" })
            {
                foreach (string verb in new[] { "去", "前往", "开往", "开到", "开车去" })
                    yield return verb + dest;
                foreach (string obj in new[] { "这个", "它", "红色", "蓝色", "绿色", "黄色",
                                             "第一单", "第二单", "第三单", "第四单" })
                    foreach (string verb in new[] { "改到", "送到", "送往" })
                        yield return "把" + obj + verb + dest;
            }
            foreach (string bay in new[] { "A", "B" })
                foreach (string verb in new[] { "搬到", "放到", "移到" })
                    yield return "把这个" + verb + " " + bay;
        }

        static IEnumerable<string> English()
        {
            foreach (string s in new[] { "receipts", "drive dock", "visit", "unload", "pause",
                    "load A", "load B", "move this to A", "move this to B" })
                yield return s;
            foreach (string dest in new[] { "East", "West" })
            {
                yield return "drive " + dest;
                foreach (string obj in new[] { "this", "blue", "red", "green", "yellow" })
                    yield return "send " + obj + " to " + dest;
            }
        }

        // No fuzzy matching. Results outside the desk vocabulary stay empty.
        internal static string Match(string text)
        {
            Func<string, string> key = s => s.Normalize(NormalizationForm.FormKC)
                .Trim().TrimEnd('.', '。').Replace(" ", "").ToLowerInvariant();
            string value = key(text);
            return (Ui.Zh ? SpeechZh : SpeechEn).FirstOrDefault(s => key(s) == value);
        }
    }

    internal sealed partial class Voice
    {
        // MeteredInput is the upstream 16 kHz PCM reader. Never call Voice.Start.
        internal static Stream FromPcm(Stream input, Action<int> level)
        {
            return new MeteredInput(input, level);
        }
    }

    internal static class Connector
    {
        const int MinBytes = 6400, MaxBytes = 256000;
        static readonly SpeechAudioFormatInfo Format = new SpeechAudioFormatInfo(
            16000, AudioBitsPerSample.Sixteen, AudioChannel.Mono);

        static void Json(object obj)
        {
            byte[] b = Encoding.UTF8.GetBytes(new JavaScriptSerializer().Serialize(obj));
            Console.OpenStandardOutput().Write(b, 0, b.Length);
        }

        static string Speaker(SpeechSynthesizer tts, string lang)
        {
            return tts.GetInstalledVoices().Where(v => v.Enabled &&
                v.VoiceInfo.Culture.TwoLetterISOLanguageName == lang)
                .OrderByDescending(v => v.VoiceInfo.Culture.Name == (lang == "zh" ? "zh-CN" : "en-US"))
                .Select(v => v.VoiceInfo.Name).FirstOrDefault();
        }

        static void Probe()
        {
            string[] langs = new[] { "zh", "en" }.Where(s => Voice.Installed(s == "zh") != null).ToArray();
            string[] samples = new string[0];
            try
            {
                using (var tts = new SpeechSynthesizer())
                    samples = langs.Where(s => Speaker(tts, s) != null).ToArray();
            }
            catch (InvalidOperationException) { }
            Json(new { languages = langs, samples = samples });
        }

        static void Sample(string lang, string id)
        {
            if (id != "east" && id != "west") throw new ArgumentException();
            string prompt = Ui.Zh ? "把这个送到" + (id == "west" ? "西站" : "东站")
                                  : "send this to " + (id == "west" ? "West" : "East");
            using (var pcm = new MemoryStream())
            using (var tts = new SpeechSynthesizer())
            {
                tts.SelectVoice(Speaker(tts, lang));
                tts.SetOutputToAudioStream(pcm, Format);
                tts.Speak(prompt);
                tts.SetOutputToNull();
                if (pcm.Length < MinBytes || pcm.Length > MaxBytes) throw new InvalidDataException();
                pcm.WriteTo(Console.OpenStandardOutput());
            }
        }

        static void Recognize()
        {
            byte[] buffer = new byte[MaxBytes + 1];
            int n = 0, read;
            using (var source = Console.OpenStandardInput())
                while (n < buffer.Length && (read = source.Read(buffer, n, buffer.Length - n)) > 0)
                    n += read;
            if (n < MinBytes || n > MaxBytes || n % 2 != 0) throw new InvalidDataException();

            int peak = 0;
            using (var stream = new MemoryStream())
            using (var metered = Voice.FromPcm(stream, level => peak = Math.Max(peak, level)))
            using (var engine = Voice.Create(Ui.Zh))
            using (var done = new ManualResetEvent(false))
            {
                // Silence gives the same SAPI start and end margins to both input paths.
                stream.Write(new byte[11200], 0, 11200);
                stream.Write(buffer, 0, n);
                stream.Write(new byte[38400], 0, 38400);
                stream.Position = 0;
                RecognitionResult first = null;
                bool rejected = false;
                engine.SpeechRecognized += (s, e) => {
                    if (first == null) first = e.Result;
                    else rejected = true;
                };
                engine.SpeechRecognitionRejected += (s, e) => rejected = true;
                engine.RecognizeCompleted += (s, e) => {
                    if (e.Error != null || e.Cancelled) rejected = true;
                    done.Set();
                };
                engine.SetInputToAudioStream(metered, Format);
                engine.RecognizeAsync(RecognizeMode.Multiple);
                if (!done.WaitOne(8000)) throw new TimeoutException();
                string hit = first != null && !rejected && peak > 0 && first.Confidence >= 0.65f
                    ? Commands.Match(first.Text) : null;
                Json(new { text = hit ?? "", confidence = hit == null ? 0 : Math.Round(first.Confidence, 4) });
            }
        }

        static int Main(string[] args)
        {
            try
            {
                if (args.Length == 1 && args[0] == "--probe") Probe();
                else if (args.Length >= 2 && (args[1] == "zh" || args[1] == "en"))
                {
                    Ui.Zh = args[1] == "zh";
                    if (args.Length == 2 && args[0] == "--pcm") Recognize();
                    else if (args.Length == 3 && args[0] == "--sample") Sample(args[1], args[2]);
                    else return 2;
                }
                else return 2;
                return 0;
            }
            catch (Exception) { return 1; } // No raw audio, hypotheses or device info in logs.
        }
    }
}
