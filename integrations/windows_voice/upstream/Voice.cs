using System;
using System.Linq;
using System.Speech.Recognition;
using System.Windows.Threading;

namespace DeskPilot
{
    internal sealed partial class Voice : IDisposable
    {
        SpeechRecognitionEngine engine;
        public bool Active { get { return engine!=null; } }
        public Action<string, bool> Heard;
        public Action<string> Failed;
        public Action<string> Preview;
        public Action<int> Level;
        public Action Rejected;
        public string Language { get { return engine==null ? "" : engine.RecognizerInfo.Culture.Name; } }

        internal static RecognizerInfo Installed(bool zh)
        {
            var language=zh ? "zh" : "en";
            return SpeechRecognitionEngine.InstalledRecognizers()
                .Where(r=>r.Culture.TwoLetterISOLanguageName==language)
                .OrderByDescending(r=>r.Culture.Name==(zh ? "zh-CN" : "en-US")).FirstOrDefault();
        }

        internal static SpeechRecognitionEngine Create(bool zh)
        {
            var info=Installed(zh);
            if (info==null) throw new InvalidOperationException(Ui.T("English desktop speech recognition is unavailable.","没有可用的中文桌面语音识别器。"));
            var speech=new SpeechRecognitionEngine(info);
            try {
                var choices=new Choices(zh ? Commands.SpeechZh : Commands.SpeechEn);
                var grammar=new GrammarBuilder { Culture=info.Culture };
                grammar.Append(choices);
                speech.LoadGrammar(new Grammar(grammar) { Name="Quick commands", Priority=1 });
                try { speech.LoadGrammar(new DictationGrammar()); }
                catch (InvalidOperationException) { }
                speech.EndSilenceTimeout=TimeSpan.FromMilliseconds(430);
                speech.EndSilenceTimeoutAmbiguous=TimeSpan.FromMilliseconds(770);
                return speech;
            } catch { speech.Dispose(); throw; }
        }

        public void Start(Dispatcher dispatcher)
        {
            Listen(dispatcher,r=>r.SetInputToDefaultAudioDevice());
        }

        internal void Listen(Dispatcher dispatcher,Action<SpeechRecognitionEngine> source)
        {
            Dispose();
            var speech=Create(Ui.Zh);
            engine=speech;
            pcmLevels=false;
            speech.AudioLevelUpdated+=(s,e)=> {
                int level=e.AudioLevel;
                dispatcher.BeginInvoke(new Action(()=>{ if (engine==speech && !pcmLevels && Level!=null) Level(level); }));
            };
            speech.SpeechHypothesized+=(s,e)=> {
                string t=e.Result.Text;
                dispatcher.BeginInvoke(new Action(()=>{ if (engine==speech) Preview(t); }));
            };
            speech.SpeechRecognized+=(s,e)=> {
                string t=e.Result.Text;
                bool confident=e.Result.Confidence>=0.65f;
                dispatcher.BeginInvoke(new Action(()=>{ if (engine==speech) Heard(t,confident); }));
            };
            speech.SpeechRecognitionRejected+=(s,e)=>dispatcher.BeginInvoke(new Action(()=>{
                if (engine==speech) Rejected();
            }));
            speech.RecognizeCompleted+=(s,e)=>dispatcher.BeginInvoke(new Action(()=>{
                if (engine==speech) { Dispose(); Failed(Ui.T("Microphone stopped.","麦克风已停止。")); }
            }));
            try {
                source(speech);
                speech.RecognizeAsync(RecognizeMode.Multiple);
            } catch { Dispose(); throw; }
        }
        public void Dispose()
        {
            var speech=engine;
            engine=null;
            if (speech==null) return;
            try { speech.RecognizeAsyncCancel(); }
            catch (InvalidOperationException) { }
            speech.Dispose();
        }
    }
}
