using System.Diagnostics;
using System.Text.Json;
using System.Windows;
using System.Windows.Interop;
using System.Windows.Threading;
using Microsoft.Web.WebView2.Core;
using Forms=System.Windows.Forms;

namespace Jarvis.Desktop;
public sealed class Controller {
    readonly App app;readonly Storage store=new();readonly Voice voice=new();
    readonly Downloads downloads;Shell main=null!,panel=null!;Forms.NotifyIcon tray=null!;
    CancellationTokenSource? job;CancellationTokenSource? pause;TaskCompletionSource<bool>? approval;
    string? approvalId;string approvalTitle="",approvalDetail="",approvalMode="";
    string status="idle",transcript="",progressName="";double level,progress;bool busy;
    public bool Quitting {get;private set;}
    IntPtr target; readonly Dictionary<int,Action> shortcuts=[];readonly DispatcherTimer focusTimer=new(){Interval=TimeSpan.FromMilliseconds(250)};
    readonly List<CancellationTokenSource> timers=[];string[] systemVoices=[];UpdateInfo? update;
    public Controller(App application){
        app=application;
        downloads=new(Path.Combine(store.Root,"models"),(name,value)=>OnUi(()=>{progressName=name;progress=value;Publish();ShowPanel();}));
        voice.Event=(name,value)=>OnUi(()=>{switch(name){case "level":level=Convert.ToDouble(value);break;case "listening":status="listening";ShowPanel();break;case "partial":transcript=value?.ToString()??"";break;case "error":Error(value?.ToString()??"Microphone error");break;case "idle":status="idle";break;}Publish();});
        voice.Command=text=>OnUi(()=>_ = Submit(text));voice.Busy=()=>busy&&approval==null;
    }
    void OnUi(Action action){if(app.Dispatcher.CheckAccess())action();else app.Dispatcher.BeginInvoke(action);}
    public async Task Initialize(){
        main=new(this,false);panel=new(this,true);
        var environment=await CoreWebView2Environment.CreateAsync(null,Path.Combine(store.Root,"webview"));
        main.Show();await main.Initialize(environment);await panel.Initialize(environment);PositionPanel();
        tray=new Forms.NotifyIcon{Text="Jarvis Assistant",Icon=System.Drawing.SystemIcons.Application,Visible=true};
        var menu=new Forms.ContextMenuStrip();menu.Items.Add("Jarvis Assistant",null,(_,_)=>OnUi(()=>{main.Show();main.Activate();}));
        menu.Items.Add("Мініпанель / Mini panel",null,(_,_)=>OnUi(ShowPanel));menu.Items.Add("Стоп / Stop",null,(_,_)=>OnUi(Stop));
        menu.Items.Add("Вийти / Quit",null,(_,_)=>OnUi(Quit));tray.ContextMenuStrip=menu;tray.DoubleClick+=(_,_)=>OnUi(()=>{main.Show();main.Activate();});
        var source=HwndSource.FromHwnd(new WindowInteropHelper(main).Handle);source.AddHook((IntPtr hwnd,int msg,IntPtr w,IntPtr l,ref bool handled)=>{if(msg==0x0312&&shortcuts.TryGetValue(w.ToInt32(),out var action)){handled=true;action();}return IntPtr.Zero;});
        RegisterKeys(store.Settings);
        focusTimer.Tick+=(_,_)=>{var handle=Native.GetForegroundWindow();if(Native.External(handle))target=handle;};focusTimer.Start();
        try{systemVoices=Voice.Voices();}catch(Exception e){store.Record("Windows voices",e.Message,false);}
        Publish();
    }
    object State()=>new{settings=store.Settings,chat=store.Chat,log=store.Log,notes=store.Notes,busy,mic=voice.Enabled,status,transcript,level,progress,progressName,pending=approval==null?null:new{id=approvalId,title=approvalTitle,detail=approvalDetail,mode=approvalMode},systemVoices,hasKey=store.Key.Length>0,version="2.0.0",modelReady=File.Exists(store.Settings.LocalModel),voiceReady=File.Exists(Path.Combine(downloads.Root,"piper-voice","uk_UA-ukrainian_tts-medium.onnx")),monitors=Forms.Screen.AllScreens.Select((s,i)=>$"{i+1} · {s.Bounds.Width}×{s.Bounds.Height}").ToArray()};
    public void Publish(){var state=State();main?.Send(state);panel?.Send(state);}
    void PositionPanel(){
        var s=store.Settings;var monitors=Forms.Screen.AllScreens;var work=monitors[Math.Clamp(s.Monitor,0,monitors.Length-1)].WorkingArea;
        var dpi=main==null?new System.Windows.DpiScale(1,1):System.Windows.Media.VisualTreeHelper.GetDpi(main);
        panel.Width=s.OverlaySize switch{0=>340,2=>460,_=>400};panel.Height=approval!=null?290:s.OverlaySize==0?160:210;panel.Opacity=Math.Clamp(s.Opacity,.65,1);
        panel.Left=s.OverlayCorner=="left"?work.Left/dpi.DpiScaleX+18:work.Right/dpi.DpiScaleX-panel.Width-18;
        panel.Top=work.Bottom/dpi.DpiScaleY-panel.Height-18;
    }
    void ShowPanel(){if(panel==null)return;PositionPanel();if(store.Settings.Overlay||approval!=null){panel.Show();panel.Topmost=true;}}
    void RegisterKeys(Settings settings){
        var definitions=new List<(string Key,Action Action)>{(settings.ListenHotkey,()=>_ = Listen()),(settings.StopHotkey,Stop),(settings.PanelHotkey,ShowPanel)};
        definitions.AddRange(settings.Scenarios.Where(s=>s.Hotkey.Length>0).Select(s=>(s.Hotkey,(Action)(()=>_ = RunScenario(s.Id)))));
        var parsed=definitions.Select(d=>(Rules.ParseHotkey(d.Key),d.Action)).ToArray();
        if(parsed.Select(p=>p.Item1).Distinct().Count()!=parsed.Length)throw new InvalidOperationException("Комбінації клавіш повторюються.");
        var hwnd=new WindowInteropHelper(main).Handle;foreach(var id in shortcuts.Keys)Native.UnregisterHotKey(hwnd,id);shortcuts.Clear();
        int index=1;foreach(var (key,action) in parsed){if(!Native.RegisterHotKey(hwnd,index,key.Modifiers|0x4000,key.Key))throw new InvalidOperationException("Комбінація зайнята іншою програмою: "+definitions[index-1].Key);shortcuts[index++]=action;}
    }
    void ValidateSettings(Settings s){
        if(!new[]{"uk","ru","en"}.Contains(s.Language)||!new[]{"uk","ru","en"}.Contains(s.SpeechLanguage)||!new[]{"uk","ru","en"}.Contains(s.ReplyLanguage))throw new InvalidOperationException("Unsupported language");
        if(s.Mode is not ("local" or "cloud")||s.WakeWord.Trim().Length is <1 or >40||s.Volume is <0 or >100||s.Rate is <-10 or >10||s.Opacity is <.65 or >1||!double.IsFinite(s.Opacity))throw new InvalidOperationException("Invalid settings");
        foreach(var key in new[]{"trash","input","open"})if(!s.Confirmations.TryGetValue(key,out var mode)||mode is not ("voice" or "button" or "off"))throw new InvalidOperationException("Invalid confirmation setting");
        if(s.Scenarios.Count>200||s.Scenarios.Select(x=>x.Id).Distinct().Count()!=s.Scenarios.Count)throw new InvalidOperationException("Invalid scenario list");
        foreach(var scenario in s.Scenarios){if(string.IsNullOrWhiteSpace(scenario.Name)||scenario.Steps.Count==0)throw new InvalidOperationException("Scenario needs a name and steps");Rules.Validate(new Plan{Actions=scenario.Steps});if(scenario.Hotkey.Length>0)Rules.ParseHotkey(scenario.Hotkey);}
    }
    async Task SaveSettings(Settings settings){
        if(busy)throw new InvalidOperationException("Зачекай завершення задачі або натисни Стоп.");
        ValidateSettings(settings);var previous=store.Settings;
        try{RegisterKeys(settings);}catch{RegisterKeys(previous);throw;}
        if(previous.SpeechLanguage!=settings.SpeechLanguage||previous.WakeWord!=settings.WakeWord)await voice.Stop();
        store.Save(settings);PositionPanel();if(!settings.Overlay)panel.Hide();Publish();
    }
    public async Task<object?> Handle(string method,JsonElement args,Shell sender){
        string Str(string key)=>args.TryGetProperty(key,out var value)?value.GetString()??"":"";
        switch(method){
            case "state":return State();
            case "saveSettings":await SaveSettings(Json.Decode<Settings>(args.GetRawText()));return State();
            case "saveKey":store.SaveKey(Str("key"));Publish();return true;
            case "submit":await Submit(Str("text"));return true;
            case "draft":return await Draft(Str("text"));
            case "runScenario":await RunScenario(Str("id"));return true;
            case "dryRun":{var steps=Json.Decode<List<Step>>(args.GetProperty("steps").GetRawText());Rules.Validate(new Plan{Actions=steps});foreach(var step in steps)if(step.Type is "open_file" or "reveal" or "trash")Rules.UserFile(step.Value,Environment.GetFolderPath(Environment.SpecialFolder.UserProfile));return string.Join("\n",steps.Select((s,i)=>$"{i+1}. {s.Type} · {s.Value}"));}
            case "stop":Stop();return true;
            case "confirm":if(Str("id")!=approvalId||approval==null)throw new InvalidOperationException("Це підтвердження вже неактуальне.");approval.TrySetResult(args.GetProperty("approve").GetBoolean());return true;
            case "microphone":if(voice.Enabled)await voice.Stop();else await Listen(false);Publish();return true;
            case "listen":await Listen();return true;
            case "pauseMic":{pause?.Cancel();pause=new();await voice.Stop();Publish();var token=pause.Token;_ = Task.Run(async()=>{try{await Task.Delay(TimeSpan.FromMinutes(15),token);OnUi(()=>_ = Listen(false));}catch(OperationCanceledException){}});return true;}
            case "showPanel":ShowPanel();return true;
            case "showMain":main.Show();main.Activate();return true;
            case "hide":sender.Hide();return true;
            case "minimize":sender.WindowState=WindowState.Minimized;return true;
            case "drag":if(System.Windows.Input.Mouse.LeftButton==System.Windows.Input.MouseButtonState.Pressed)sender.DragMove();return true;
            case "download":await Download(Str("kind"));return true;
            case "testAI":{await StartJob(async ct=>{var p=await LocalModel.Ask(store.Settings,store.Key,"Reply with an empty actions array and a short greeting.",[],"",false,null,downloads,Status,ct);store.Record("AI connection",p.Reply,true);});return true;}
            case "previewVoice":await StartJob(ct=>voice.Say(store.Settings.ReplyLanguage switch{"en"=>"I'm here. What can I help you with?","ru"=>"Я здесь. Чем могу помочь?",_=>"Я тут. Чим можу допомогти?"},store.Settings,downloads.Root,ct));return true;
            case "importVoice":return ImportVoice();
            case "playClip":{var clip=store.Settings.Voices.FirstOrDefault(v=>v.Id==Str("id"))??throw new InvalidOperationException("Clip not found");await StartJob(ct=>Voice.Play(clip.Clip,store.Settings.Volume,ct));return true;}
            case "clearChat":if(busy)throw new InvalidOperationException("Зачекай завершення задачі.");store.Chat.Clear();store.Write("chat.json",store.Chat);Publish();return true;
            case "checkUpdates":update=await Updates.Check(store.Settings.UpdateRepository,CancellationToken.None);return update;
            case "downloadUpdate":if(update==null)throw new InvalidOperationException("Спочатку перевір оновлення.");await StartJob(async ct=>{var folder=Path.Combine(store.Root,"updates");var file=Path.Combine(folder,"Jarvis-"+update.Version+".zip");await downloads.FileAsync(update.Url,file,ct,update.Hash);Native.Open(folder);});return true;
            case "export":{var dialog=new Microsoft.Win32.SaveFileDialog{FileName="Jarvis-settings.json",Filter="JSON|*.json"};if(dialog.ShowDialog(main)==true){var exported=store.Settings with{LocalModel="",LlamaPath="",VisionModel="",VisionProjector="",Voices=store.Settings.Voices.Select(v=>v with{Clip=""}).ToList()};File.WriteAllText(dialog.FileName,Json.Encode(exported));}return true;}
            case "import":{var dialog=new Microsoft.Win32.OpenFileDialog{Filter="JSON|*.json"};if(dialog.ShowDialog(main)==true){if(new FileInfo(dialog.FileName).Length>2_000_000)throw new InvalidOperationException("Settings file is too large");await SaveSettings(Json.Decode<Settings>(File.ReadAllText(dialog.FileName)));}return true;}
            default:throw new InvalidOperationException("Unknown request");
        }
    }
    VoiceProfile? ImportVoice(){
        var dialog=new Microsoft.Win32.OpenFileDialog{Filter="Audio|*.wav;*.mp3"};if(dialog.ShowDialog(main)!=true)return null;
        if(new FileInfo(dialog.FileName).Length>30*1024*1024)throw new InvalidOperationException("Максимальний розмір запису — 30 МБ.");
        var folder=Path.Combine(store.Root,"clips");Directory.CreateDirectory(folder);var clip=new VoiceProfile{Name=Path.GetFileNameWithoutExtension(dialog.FileName),Clip=Path.Combine(folder,Guid.NewGuid()+Path.GetExtension(dialog.FileName))};
        File.Copy(dialog.FileName,clip.Clip);store.Settings.Voices.Add(clip);store.Save(store.Settings);Publish();return clip;
    }
    async Task Listen(bool arm=true){
        try{if(!voice.Enabled){if(busy)throw new InvalidOperationException("Зачекай завершення задачі.");await StartJob(async ct=>{var path=await downloads.Speech(store.Settings.SpeechLanguage,ct);Status("Готую мікрофон…");await voice.Start(path,store.Settings.WakeWord);});}if(arm)voice.Arm();ShowPanel();Publish();}
        catch(Exception e){Error(e.Message);}
    }
    async Task Download(string kind)=>await StartJob(async ct=>{
        switch(kind){case "text":store.Settings.LlamaPath=await downloads.Llama(ct);store.Settings.LocalModel=await downloads.Text(ct);break;
        case "speech":await downloads.Speech(store.Settings.SpeechLanguage,ct);break;
        case "voice":await downloads.Piper(ct);break;
        case "vision":store.Settings.LlamaPath=await downloads.Llama(ct);var v=await downloads.Vision(ct);store.Settings.VisionModel=v.Model;store.Settings.VisionProjector=v.Projector;break;
        default:throw new InvalidOperationException("Unknown model");}
        store.Save(store.Settings);
    });
    async Task StartJob(Func<CancellationToken,Task> action){
        if(busy)throw new InvalidOperationException("Уже виконую задачу. Натисни Стоп, щоб перервати.");
        busy=true;status="working";job=new();ShowPanel();Publish();
        try{await action(job.Token);}finally{busy=false;job.Dispose();job=null;progressName="";status="idle";Publish();}
    }
    void Status(string message){status="working";transcript=message;Publish();}
    async Task<bool> Approve(Step step,string mode,CancellationToken ct){
        if(mode=="off")return true;
        approvalId=Guid.NewGuid().ToString("N");approvalTitle=step.Type;approvalDetail=step.Value;approvalMode=mode;approval=new(TaskCreationOptions.RunContinuationsAsynchronously);status="confirm";Publish();ShowPanel();
        try{return await approval.Task.WaitAsync(TimeSpan.FromSeconds(60),ct);}
        catch(TimeoutException){return false;}
        finally{approval=null;approvalId=null;status="working";PositionPanel();Publish();}
    }
    async Task<string> Execute(List<Step> steps,CancellationToken ct){
        Rules.Validate(new Plan{Actions=steps});var result=new List<string>();var policy=new Dictionary<string,string>(store.Settings.Confirmations);
        foreach(var step in steps){
            ct.ThrowIfCancellationRequested();Status(step.Type+" · "+step.Value);
            var category=step.Type=="trash"?"trash":new[]{"type_text","shortcut","key","mouse","click"}.Contains(step.Type)?"input":new[]{"open_app","open_file","search"}.Contains(step.Type)?"open":null;
            var fingerprint=step.Type=="trash"?Native.Identity(step.Value):((long,DateTime)?)null;
            if(category!=null&&!await Approve(step,policy[category],ct))throw new OperationCanceledException("Скасовано.");
            string output;
            if(step.Type=="note"){store.Note(step.Value);output="Нотатку збережено.";}
            else if(step.Type=="timer"){var cancel=new CancellationTokenSource();timers.Add(cancel);_ = Task.Run(async()=>{try{await Task.Delay(TimeSpan.FromSeconds(step.Seconds),cancel.Token);OnUi(()=>{transcript="Таймер завершено.";status="idle";ShowPanel();Publish();tray.ShowBalloonTip(5000,"Jarvis","Таймер завершено.",Forms.ToolTipIcon.Info);});}catch(OperationCanceledException){}finally{OnUi(()=>{timers.Remove(cancel);cancel.Dispose();});}});output="Таймер запущено.";}
            else if(step.Type=="play_clip"){var clip=store.Settings.Voices.FirstOrDefault(v=>v.Id==step.Value)??throw new InvalidOperationException("Власний запис не знайдено.");await Voice.Play(clip.Clip,store.Settings.Volume,ct);output="Запис відтворено.";}
            else{if(step.Type=="highlight"&&!store.Settings.Screen)throw new InvalidOperationException("Увімкни контекст екрана в налаштуваннях.");output=await Native.Execute(step,target,ct,fingerprint);}
            store.Record(step.Type+" · "+step.Value,output,true);result.Add(output);
            if(step.Type is "open_app" or "open_file"){await Task.Delay(800,ct);var active=Native.GetForegroundWindow();if(Native.External(active))target=active;}
            Publish();
        }
        return string.Join("\n",result);
    }
    public async Task Submit(string text){
        if(string.IsNullOrWhiteSpace(text)||text.Length>10000)return;
        var norm=Rules.Normalize(text);
        if(norm is "стоп" or "stop" or "скасувати" or "cancel" or "отмена"){Stop();return;}
        if(approval!=null&&(norm is "підтверджую" or "подтверждаю" or "confirm")){if(approvalMode=="voice")approval.TrySetResult(true);return;}
        if(busy){return;}
        var history=store.Chat.ToArray();store.Message("user",text);
        try{await StartJob(async ct=>{
            string context=store.Settings.Screen?await Task.Run(()=>Native.ScreenText(target),ct):"";
            string? image=store.Settings.Screen&&store.Settings.SendScreenshot?Native.Screenshot(target):null;
            var basic=Planner.Basic(text,store.Settings);var plan=basic??await LocalModel.Ask(store.Settings,store.Key,text,history,context,false,image,downloads,Status,ct);
            var output=await Execute(plan.Actions,ct);
            if(basic==null&&plan.Actions.LastOrDefault()?.Type=="find"){
                var follow=await LocalModel.Ask(store.Settings,store.Key,text,history,context+"\nTOOL RESULTS:\n"+output,false,null,downloads,Status,ct);
                if(follow.Actions.Any(s=>s.Type=="find"))follow.Actions.Clear();
                output+="\n"+await Execute(follow.Actions,ct);plan=follow;
            }
            var answer=plan.Reply.Length>0?plan.Reply:output;
            if(string.IsNullOrWhiteSpace(answer))answer="Готово.";
            store.Message("assistant",answer);transcript=answer;store.Save(store.Settings);Publish();
            if(store.Settings.Speak){try{await voice.Say(answer.Length>600?answer[..600]:answer,store.Settings,downloads.Root,ct);}catch(OperationCanceledException){throw;}catch(Exception e){store.Record("Voice",e.Message,false);}}
        });}catch(OperationCanceledException){store.Message("assistant","Задачу зупинено.");}catch(Exception e){store.Message("assistant",e.Message);Error(e.Message);}finally{Publish();}
    }
    async Task<Plan> Draft(string text){
        Plan? plan=null;await StartJob(async ct=>{plan=await LocalModel.Ask(store.Settings,store.Key,text,[],"",true,null,downloads,Status,ct);});return plan!;
    }
    async Task RunScenario(string id){
        var scenario=store.Settings.Scenarios.FirstOrDefault(s=>s.Id==id)??throw new InvalidOperationException("Scenario not found");
        try{await StartJob(async ct=>{var result=await Execute(scenario.Steps,ct);store.Message("assistant",result);});}catch(OperationCanceledException){}catch(Exception e){Error(e.Message);}Publish();
    }
    void Error(string message){store.Record("Error",message,false);transcript=message;status="error";Publish();ShowPanel();}
    void Stop(){job?.Cancel();approval?.TrySetResult(false);voice.StopSpeaking();Native.Stop();status="idle";transcript="";Publish();}
    void Quit(){Quitting=true;Stop();pause?.Cancel();foreach(var timer in timers)timer.Cancel();focusTimer.Stop();voice.Dispose();tray.Dispose();foreach(var id in shortcuts.Keys)Native.UnregisterHotKey(new WindowInteropHelper(main).Handle,id);main.Browser.Dispose();panel.Browser.Dispose();app.Shutdown();}
}
