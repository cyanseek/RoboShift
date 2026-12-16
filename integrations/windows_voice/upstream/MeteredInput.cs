using System;
using System.IO;
using System.Windows.Threading;

namespace DeskPilot
{
    // SAPI's microphone level callback isn't available on every PCM stream.
    // For in-memory 16 kHz / 16-bit mono practice audio, report the actual
    // level of each block, without changing any samples sent to the recognizer.
    internal sealed partial class Voice
    {
        bool pcmLevels;
        internal Stream Metered(Dispatcher dispatcher,Stream input)
        {
            var speech=engine;
            if (speech==null) throw new InvalidOperationException();
            pcmLevels=true;
            return new MeteredInput(input,level=>dispatcher.BeginInvoke(new Action(()=>{
                if (engine==speech && Level!=null) Level(level);
            })));
        }

        sealed class MeteredInput : Stream
        {
            readonly Stream input;
            readonly Action<int> report;
            public MeteredInput(Stream stream,Action<int> notify) { input=stream; report=notify; }
            public override bool CanRead { get { return true; } }
            public override bool CanWrite { get { return false; } }
            public override bool CanSeek { get { return input.CanSeek; } }
            public override long Position { get { return input.Position; } set { input.Position=value; } }
            public override long Length { get { return input.Length; } }
            public override int Read(byte[] buffer,int offset,int count) {
                int n=input.Read(buffer,offset,Math.Min(count,4096));
                double energy=0;
                for (int i=offset;i+1<offset+n;i+=2) {
                    double sample=(short)(buffer[i] | (buffer[i+1]<<8));
                    energy+=sample*sample;
                }
                double rms=n<2 ? 0 : Math.Sqrt(energy/(n/2));
                // Meter scale covers -55 dBFS to 0 dBFS.
                int value=(int)Math.Round(100+2000.0/55*Math.Log10(Math.Max(1,rms)/32768));
                report(Math.Max(0,Math.Min(100,value)));
                return n;
            }
            public override void Flush() { }
            public override void SetLength(long value) { throw new NotSupportedException(); }
            public override long Seek(long offset,SeekOrigin origin) { return input.Seek(offset,origin); }
            public override void Write(byte[] buffer,int offset,int count) { throw new NotSupportedException(); }
        }
    }
}
