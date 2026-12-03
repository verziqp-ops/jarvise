using System.Diagnostics;
using System.Text.Json;
using System.Text.RegularExpressions;
using System.Threading.Channels;
using System.Speech.Synthesis;
using NAudio.Wave;
using NAudio.Wave.SampleProviders;
using Vosk;

namespace Jarvis.Desktop;
public sealed class Voice : IDisposable {
    WaveInEvent? input; CancellationTokenSource? lifetime;Task? worker;volatile bool armed; DateTime armedUntil;int resetRequested;
    public bool Enabled=>input!=null;
    public bool Speaking {get;private set;}
    public Action<string,object?> Event {get;set;}=(_,_)=>{};
    public Action<string> Command {get;set;}=_=>{};
    public Func<bool> Busy {get;set;}=()=>false;
    SpeechSynthesizer? synthesizer;Process? piper;
    public record AudioDevice(string Id,string Name);
    public static AudioDevice[] Devices(bool recording){
        int count=recording?WaveInEvent.DeviceCount:WaveOut.DeviceCount;
        return Enumerable.Range(0,count).Select(i=>{
            var name=recording?WaveInEvent.GetCapabilities(i).ProductName:WaveOut.GetCapabilities(i).ProductName;
            return new AudioDevice(i+":"+name,name);
        }).ToArray();
    }
    static int DeviceNumber(string id,bool recording){
        if(id.Length==0)return -1;
        var match=Devices(recording).FirstOrDefault(item=>item.Id==id);
        if(match!=null)return int.Parse(match.Id.Split(':',2)[0]);
        var name=id.Split(':',2).Last();
        var named=Devices(recording).Where(item=>item.Name==name).ToArray();
        if(named.Length==1)return int.Parse(named[0].Id.Split(':',2)[0]);
        throw new InvalidOperationException("Обраний аудіопристрій недоступний. Підключи його або обери інший.");
    }
    public async Task Start(string path,string wake,string microphone){
        var device=DeviceNumber(microphone,true);
        await Stop();lifetime=new();var ct=lifetime.Token;
        var channel=Channel.CreateBounded<byte[]>(new BoundedChannelOptions(24){FullMode=BoundedChannelFullMode.DropOldest,SingleReader=true,SingleWriter=true});
        var ready=new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        worker=Task.Run(async()=>{
            try{
                Vosk.Vosk.SetLogLevel(-1);using var model=new Model(path);using var recognizer=new VoskRecognizer(model,16000);
                ready.TrySetResult();var pattern=new Regex(@"(?:^|\s)(?:"+(Rules.Normalize(wake) is "джарвіс" or "джарвис" or "jarvis"?"джарвіс|джарвис|jarvis":Regex.Escape(wake.ToLowerInvariant()))+@")(?:\s|$)",RegexOptions.IgnoreCase);
                await foreach(var bytes in channel.Reader.ReadAllAsync(ct)){
                    if(Interlocked.Exchange(ref resetRequested,0)==1)recognizer.Reset();
                    if(Speaking){recognizer.Reset();continue;}
                    double sum=0;for(int i=0;i+1<bytes.Length;i+=2){var n=BitConverter.ToInt16(bytes,i);sum+=(double)n*n;}var level=Math.Min(1,Math.Sqrt(sum/Math.Max(1,bytes.Length/2))/3500);
                    if(armed)Event("level",level);
                    if(armed&&DateTime.UtcNow>armedUntil){armed=false;recognizer.Reset();Event("idle",null);}
                    bool final=recognizer.AcceptWaveform(bytes,bytes.Length);using var doc=JsonDocument.Parse(final?recognizer.Result():recognizer.PartialResult());
                    var phrase=doc.RootElement.GetProperty(final?"text":"partial").GetString()??"";var match=pattern.Match(phrase);
                    if(match.Success&&!Busy()&&!armed){armed=true;armedUntil=DateTime.UtcNow.AddSeconds(10);Event("listening",null);}
                    var text=match.Success?phrase[(match.Index+match.Length)..].Trim():phrase;
                    if(armed&&text.Length>0)Event("partial",text);
                    if(final&&text.Length>0){var normalized=Rules.Normalize(text);if(normalized is "стоп" or "stop" or "скасувати" or "cancel" or "отмена" or "підтверджую" or "подтверждаю" or "confirm"){Command(normalized);armed=false;}else if(armed&&!Busy()){armed=false;Command(text);}}
                }
            }catch(OperationCanceledException){ready.TrySetCanceled();}catch(Exception e){ready.TrySetException(e);Event("error",e.Message);}
        },ct);
        await ready.Task;
        try{
            input=new WaveInEvent{DeviceNumber=device,WaveFormat=new WaveFormat(16000,16,1),BufferMilliseconds=100};
            input.DataAvailable+=(_,e)=>{var copy=new byte[e.BytesRecorded];Array.Copy(e.Buffer,copy,e.BytesRecorded);channel.Writer.TryWrite(copy);};
            input.RecordingStopped+=(_,e)=>{channel.Writer.TryComplete();if(e.Exception!=null)Event("error",e.Exception.Message);};
            input.StartRecording();Event("mic",true);
        }catch{await Stop();throw;}
    }
    public void Arm(){Interlocked.Exchange(ref resetRequested,1);armedUntil=DateTime.UtcNow.AddSeconds(10);armed=true;Event("listening",null);}
    public async Task Stop(){input?.StopRecording();input?.Dispose();input=null;lifetime?.Cancel();if(worker!=null){try{await worker;}catch(OperationCanceledException){}}worker=null;lifetime?.Dispose();lifetime=null;armed=false;Event("mic",false);}
    public static string[] Voices(){using var synth=new SpeechSynthesizer();return synth.GetInstalledVoices().Where(v=>v.Enabled).Select(v=>v.VoiceInfo.Name).ToArray();}
    public async Task Say(string text,Settings settings,string modelRoot,CancellationToken ct,string speechKey=""){
        if(!settings.Speak||string.IsNullOrWhiteSpace(text))return;
        StopSpeaking();Speaking=true;
        try{
            Directory.CreateDirectory(modelRoot);
            if(settings.VoiceEngine=="neural"){
                var output=Path.Combine(modelRoot,"speech-"+Guid.NewGuid()+".wav");
                try{
                    await NeuralSpeech.Generate(text,settings,speechKey,output,ct);
                    await Play(output,settings.Volume,ct,device:settings.Headphones);
                }finally{File.Delete(output);}
                return;
            }
            var female=settings.Voice!="jarvis";
            var (_,modelName)=Downloads.VoiceModel(settings.ReplyLanguage,female);
            var piperPath=Directory.Exists(Path.Combine(modelRoot,"piper"))?Directory.GetFiles(Path.Combine(modelRoot,"piper"),"piper.exe",SearchOption.AllDirectories).FirstOrDefault():null;
            var model=Path.Combine(modelRoot,"voices",modelName,modelName+".onnx");
            var custom=settings.Voices.FirstOrDefault(v=>v.Id==settings.CustomVoice);
            if(settings.VoiceEngine=="custom") {
                if(custom==null||!File.Exists(custom.ModelPath))throw new InvalidOperationException("Імпортуй ONNX-модель власного голосу, або обери Piper.");
                if(custom.Language!=settings.ReplyLanguage)throw new InvalidOperationException("Мова власної моделі не збігається з мовою відповіді.");
                model=custom.ModelPath;
            }
            if(settings.VoiceEngine is "piper" or "custom"){
                if(piperPath==null||!File.Exists(model))throw new InvalidOperationException("Обраний голос ще не завантажено. Натисни «Завантажити голоси» у розділі Голос і стиль. Автоматична підміна Windows вимкнена.");
                var output=Path.Combine(modelRoot,"speech-"+Guid.NewGuid()+".wav");
                try{
                    var info=new ProcessStartInfo(piperPath){UseShellExecute=false,CreateNoWindow=true,RedirectStandardInput=true,RedirectStandardError=true,RedirectStandardOutput=true,StandardInputEncoding=new System.Text.UTF8Encoding(false),WorkingDirectory=Path.GetDirectoryName(piperPath)!};
                    var speaker=settings.VoiceEngine=="custom"?custom!.Speaker.ToString():settings.ReplyLanguage=="uk"?(settings.Voice switch{"anime"=>"2","mita"=>"0","jarvis"=>"1",_=>"0"}):"0";var length=(1.0-settings.Rate*.035+(settings.Voice=="confident"?.12:0)).ToString(System.Globalization.CultureInfo.InvariantCulture);
                    foreach(var arg in new[]{"--model",model,"--output_file",output,"--speaker",speaker,"--length_scale",length})info.ArgumentList.Add(arg);
                    piper=Process.Start(info)??throw new InvalidOperationException("Piper did not start");
                    var error=piper.StandardError.ReadToEndAsync(ct);var stdout=piper.StandardOutput.ReadToEndAsync(ct);
                    await piper.StandardInput.WriteLineAsync(text.AsMemory(),ct);piper.StandardInput.Close();await piper.WaitForExitAsync(ct);await stdout;
                    if(piper.ExitCode!=0)throw new InvalidOperationException("Piper: "+await error);
                    var pitch=settings.VoicePitch+(settings.VoiceEngine=="custom"?0:settings.Voice switch{"anime"=>1.5,"mita"=>.5,"confident"=>-1.5,_=>-1});
                    await Play(output,settings.Volume,ct,pitch,settings.Headphones);
                }finally{if(piper!=null){if(!piper.HasExited)piper.Kill(true);piper.Dispose();piper=null;}if(File.Exists(output))File.Delete(output);}
            }else{
                synthesizer=new SpeechSynthesizer{Volume=100,Rate=settings.Rate};
                using var audio=new MemoryStream();
                synthesizer.SetOutputToWaveStream(audio);
                if(settings.SystemVoice.Length>0)synthesizer.SelectVoice(settings.SystemVoice);
                else{var match=synthesizer.GetInstalledVoices().FirstOrDefault(v=>v.Enabled&&v.VoiceInfo.Culture.TwoLetterISOLanguageName==settings.ReplyLanguage);if(match==null)throw new InvalidOperationException(settings.ReplyLanguage=="uk"?"Завантаж український голос Piper у розділі Голос і стиль.":"Встанови голос Windows для вибраної мови.");synthesizer.SelectVoice(match.VoiceInfo.Name);}
                var complete=new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);synthesizer.SpeakCompleted+=(_,e)=>{if(e.Error!=null)complete.TrySetException(e.Error);else complete.TrySetResult();};
                using var cancel=ct.Register(()=>synthesizer?.SpeakAsyncCancelAll());synthesizer.SpeakAsync(text);await complete.Task.WaitAsync(ct);
                synthesizer.SetOutputToNull();
                audio.Position=0;
                using var reader=new WaveFileReader(audio);
                await PlayWave(reader,settings.Volume,ct,0,settings.Headphones);
            }
        }finally{Speaking=false;}
    }
    public static async Task Play(string path,int volume,CancellationToken ct,double semitones=0,string device=""){
        using WaveStream reader=Path.GetExtension(path).Equals(".mp4",StringComparison.OrdinalIgnoreCase)?new MediaFoundationReader(path):new AudioFileReader(path);
        await PlayWave(reader,volume,ct,semitones,device);
    }
    static async Task PlayWave(WaveStream reader,int volume,CancellationToken ct,double semitones,string device){
        ISampleProvider signal=new SampleChannel(reader){Volume=Math.Clamp(volume,0,100)/100f};
        if(Math.Abs(semitones)>.01)signal=new SmbPitchShiftingSampleProvider(signal){PitchFactor=(float)Math.Pow(2,semitones/12)};
        using var output=new WaveOutEvent{DeviceNumber=DeviceNumber(device,false)};
        output.Init(signal);output.Play();
        try{while(output.PlaybackState==PlaybackState.Playing)await Task.Delay(80,ct);}finally{output.Stop();}
    }
    public void StopSpeaking(){synthesizer?.SpeakAsyncCancelAll();synthesizer?.Dispose();synthesizer=null;if(piper!=null&&!piper.HasExited)piper.Kill(true);Speaking=false;}
    public void Dispose(){StopSpeaking();input?.Dispose();lifetime?.Cancel();}
}
