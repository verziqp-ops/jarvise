using System.Diagnostics;
using System.Text.Json;
using System.Windows;
using System.Windows.Interop;
using System.Windows.Threading;
using Microsoft.Web.WebView2.Core;
using Forms=System.Windows.Forms;

namespace Jarvis.Desktop;
public sealed class Controller {
    readonly App app;readonly Storage store=new();readonly Voice voice=new();readonly Recorder recorder=new();
    TaskRun? lastTask;List<Step> retrySteps=[];string retryTitle="";Action? undo;
    public string AssetFolder=>Path.Combine(store.Root,"assets");
    CoreWebView2Environment? webEnvironment;Shell? companion;
    readonly Downloads downloads;Shell main=null!,panel=null!;Forms.NotifyIcon tray=null!;
    CancellationTokenSource? job;CancellationTokenSource? pause;TaskCompletionSource<bool>? approval;
    string? approvalId;string approvalTitle="",approvalDetail="",approvalMode="";
    string status="idle",transcript="",progressName="";double level,progress;bool busy;
    public bool Quitting {get;private set;}
    IntPtr target; readonly Dictionary<int,Action> shortcuts=[];readonly DispatcherTimer focusTimer=new(){Interval=TimeSpan.FromMilliseconds(250)};
    readonly List<CancellationTokenSource> timers=[];string[] systemVoices=[];UpdateInfo? update;
    public Controller(App application){
        app=application;
        downloads=new(store.Settings.ModelDirectory.Length>0?store.Settings.ModelDirectory:store.DefaultModelsRoot,(name,value)=>OnUi(()=>{progressName=name;progress=value;Publish();ShowPanel();}));
        voice.Event=(name,value)=>OnUi(()=>{switch(name){case "level":level=Convert.ToDouble(value);main?.SendLevel(level);panel?.SendLevel(level);return;case "listening":voiceDraft=null;status="listening";ShowPanel();break;case "partial":transcript=value?.ToString()??"";break;case "error":Error(value?.ToString()??"Microphone error");break;case "idle":if(voiceDraft==null){status="idle";transcript="";}break;}Publish();});
        voice.Command=text=>OnUi(()=>{
            var command=Rules.Normalize(text);
            if((approval!=null&&command is ("підтверджую" or "подтверждаю" or "confirm")) ||
                (busy&&command is ("стоп" or "stop" or "скасувати" or "cancel" or "отмена"))){_ = Submit(text);return;}
            if(busy||command is ("підтверджую" or "подтверждаю" or "confirm" or "стоп" or "stop" or "скасувати" or "cancel" or "отмена"))return;
            if(store.Settings.ReviewVoice){voiceDraft=text;status="review";ShowPanel();Publish();}
            else _ = Submit(text);
        });voice.Busy=()=>busy&&approval==null;
    }
    void OnUi(Action action){if(app.Dispatcher.CheckAccess())action();else app.Dispatcher.BeginInvoke(action);}
    public async Task Initialize(){
        try{var path=Path.Combine(store.Root,"last-task.json");if(File.Exists(path)){lastTask=Json.Decode<TaskRun>(File.ReadAllText(path));retrySteps=lastTask.Remaining;retryTitle=lastTask.Title;}}catch{}
        main=new(this,false);panel=new(this,true);
        var environment=await CoreWebView2Environment.CreateAsync(null,Path.Combine(store.Root,"webview"));
        webEnvironment=environment;main.Show();await main.Initialize(environment);await panel.Initialize(environment);PositionPanel();
        tray=new Forms.NotifyIcon{Text="Jarvis Assistant",Icon=System.Drawing.SystemIcons.Application,Visible=true};
        var menu=new Forms.ContextMenuStrip();menu.Items.Add("Jarvis Assistant",null,(_,_)=>OnUi(()=>{main.Show();main.Activate();}));
        menu.Items.Add("Мініпанель / Mini panel",null,(_,_)=>OnUi(ShowPanel));menu.Items.Add("Стоп / Stop",null,(_,_)=>OnUi(Stop));
        menu.Items.Add("Вийти / Quit",null,(_,_)=>OnUi(Quit));tray.ContextMenuStrip=menu;tray.DoubleClick+=(_,_)=>OnUi(()=>{main.Show();main.Activate();});
        var source=HwndSource.FromHwnd(new WindowInteropHelper(main).Handle);source.AddHook((IntPtr hwnd,int msg,IntPtr w,IntPtr l,ref bool handled)=>{if(msg==0x0312&&shortcuts.TryGetValue(w.ToInt32(),out var action)){handled=true;action();}return IntPtr.Zero;});
        try{RegisterKeys(store.Settings);}catch(Exception e){store.Record("Hotkeys",e.Message,false);}
        focusTimer.Tick+=(_,_)=>{var handle=Native.GetForegroundWindow();if(Native.External(handle))target=handle;};focusTimer.Start();
        try{systemVoices=Voice.Voices();}catch(Exception e){store.Record("Windows voices",e.Message,false);}
        try{RefreshAudioDevices();}catch(Exception e){store.Record("Audio devices",e.Message,false);}
        if(store.Settings.Avatar)await ShowCompanion();
        Publish();
    }
    object State()=>new{settings=store.Settings,chat=store.Chat,log=store.Log,notes=store.Notes,busy,mic=voice.Enabled,status,transcript,level,progress,progressName,pending=approval==null?null:new{id=approvalId,title=approvalTitle,detail=approvalDetail,mode=approvalMode},systemVoices,hasKey=store.Key.Length>0,version="2.1.3",voiceDraft,microphones,headphones,modelsPath=downloads.Root,modelsFreeBytes=ModelStorage.FreeBytes(downloads.Root),lastTask,recording=recorder.Active,canUndo=undo!=null,voiceSource=VoiceSource(),modelReady=File.Exists(store.Settings.LocalModel),voiceReady=VoiceReady(),monitors=Forms.Screen.AllScreens.Select((s,i)=>$"{i+1} · {s.Bounds.Width}×{s.Bounds.Height}").ToArray()};
    public void Publish(){if(panel!=null)PositionPanel();var state=State();main?.Send(state);panel?.Send(state);companion?.Send(state);}
    void PositionPanel(){
        var s=store.Settings;var monitors=Forms.Screen.AllScreens;var work=monitors[Math.Clamp(s.Monitor,0,monitors.Length-1)].WorkingArea;
        var dpi=main==null?new System.Windows.DpiScale(1,1):System.Windows.Media.VisualTreeHelper.GetDpi(main);
        var compact=!busy&&status!="listening"&&status!="error"&&approval==null&&voiceDraft==null;
        panel.MinWidth=64;panel.MinHeight=38;
        panel.Width=approval!=null?380:compact?76:s.OverlaySize switch{0=>272,2=>360,_=>310};
        panel.Height=approval!=null?296:compact?40:voiceDraft!=null?116:status=="error"?104:66;panel.Opacity=Math.Clamp(s.Opacity,.65,1);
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
        if(!double.IsFinite(s.VoicePitch)||Math.Abs(s.VoicePitch)>6)throw new InvalidOperationException("Pitch must be between -6 and 6 semitones");
        if(s.VoiceEngine is not ("piper" or "system" or "custom" or "neural"))throw new InvalidOperationException("Unknown voice engine");
        if(s.Mode is not ("local" or "cloud")||s.WakeWord.Trim().Length is <1 or >40||s.Volume is <0 or >100||s.Rate is <-10 or >10||s.Opacity is <.65 or >1||!double.IsFinite(s.Opacity))throw new InvalidOperationException("Invalid settings");
        foreach(var key in new[]{"trash","input","open"})if(!s.Confirmations.TryGetValue(key,out var mode)||mode is not ("voice" or "button" or "off"))throw new InvalidOperationException("Invalid confirmation setting");
        if(s.Scenarios.Count>200||s.Scenarios.Select(x=>x.Id).Distinct().Count()!=s.Scenarios.Count)throw new InvalidOperationException("Invalid scenario list");
        foreach(var scenario in s.Scenarios){if(string.IsNullOrWhiteSpace(scenario.Name)||scenario.Steps.Count==0)throw new InvalidOperationException("Scenario needs a name and steps");Rules.Validate(new Plan{Actions=scenario.Steps});if(scenario.Hotkey.Length>0)Rules.ParseHotkey(scenario.Hotkey);}
    }
    async Task SaveSettings(Settings settings){
        if(busy)throw new InvalidOperationException("Зачекай завершення задачі або натисни Стоп.");
        settings.ModelDirectory=store.Settings.ModelDirectory;
        ValidateSettings(settings);var previous=store.Settings;
        try{RegisterKeys(settings);}catch{RegisterKeys(previous);throw;}
        bool restart=voice.Enabled&&(previous.SpeechLanguage!=settings.SpeechLanguage||previous.WakeWord!=settings.WakeWord||previous.Microphone!=settings.Microphone||previous.LargerUkrainianSpeech!=settings.LargerUkrainianSpeech);
        if(restart)await voice.Stop();
        store.Save(settings);PositionPanel();if(!settings.Overlay)panel.Hide();Publish();if(restart)await Listen(false);
    }
    public async Task<object?> Handle(string method,JsonElement args,Shell sender){
        string Str(string key)=>args.TryGetProperty(key,out var value)?value.GetString()??"":"";
        switch(method){
            case "state":return State();
            case "refreshAudio":RefreshAudioDevices();Publish();return true;
            case "saveSpeechKey":store.SaveSpeechKey(Str("key").Trim());return true;
            case "reference":Native.Open(Str("id") switch {
                "jarvis"=>"https://www.youtube.com/watch?v=nGIwJ53XpxU",
                "mita"=>"https://www.youtube.com/watch?v=r-bgCU8a5CM",
                "anime"=>"https://voicevox.hiroshiba.jp/",
                "azure"=>"https://speech.microsoft.com/portal/voicegallery",
                _=>throw new InvalidOperationException("Unknown reference")
            });return true;
            case "reviewVoice":{
                if(voiceDraft==null||busy)return false;
                var phrase=Str("text").Trim();if(phrase.Length==0||phrase.Length>2000)return false;
                voiceDraft=null;status="idle";Publish();await Submit(phrase);return true;
            }
            case "discardVoice":voiceDraft=null;status="idle";transcript="";Publish();return true;
            case "patchSettings":{
                var node=System.Text.Json.Nodes.JsonNode.Parse(Json.Encode(store.Settings))!.AsObject();
                foreach(var property in args.EnumerateObject())node[property.Name]=System.Text.Json.Nodes.JsonNode.Parse(property.Value.GetRawText());
                await SaveSettings(Json.Decode<Settings>(node.ToJsonString()));return State();
            }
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
            case "maximize":sender.WindowState=sender.WindowState==WindowState.Maximized?WindowState.Normal:WindowState.Maximized;return true;
            case "drag":if(System.Windows.Input.Mouse.LeftButton==System.Windows.Input.MouseButtonState.Pressed)sender.DragMove();return true;
            case "chooseModelsFolder":return await ChooseModelsFolder();
            case "download":await Download(Str("kind"));return true;
            case "testAI":{if(store.Settings.Mode=="local"&&!File.Exists(store.Settings.LocalModel)&&!await EnsureModelFolder())return false;await StartJob(async ct=>{var p=await LocalModel.Ask(store.Settings,store.Key,"Reply with an empty actions array and a short greeting.",[],"",false,null,downloads,Status,ct);store.Record("AI connection",p.Reply,true);});return true;}
            case "previewVoice":if(store.Settings.VoiceEngine=="piper"&&!await EnsureModelFolder())return false;await StartJob(async ct=>{if(store.Settings.VoiceEngine=="piper")await downloads.Piper(store.Settings.ReplyLanguage,ct);await voice.Say(store.Settings.ReplyLanguage switch{"en"=>"I'm here. What can I help you with?","ru"=>"Я здесь. Чем могу помочь?",_=>"Я тут. Чим можу допомогти?"},store.Settings,downloads.Root,ct,store.Settings.VoiceEngine=="neural"?store.SpeechKey:"");});return true;
            case "importVoice":return ImportVoice();
            case "importVoiceModel":return await ImportVoiceModel();
            case "importAvatar":{
                var dialog=new Microsoft.Win32.OpenFileDialog{Filter="Companion image|*.png;*.jpg;*.jpeg;*.gif;*.webp"};if(dialog.ShowDialog(main)!=true)return false;
                if(new FileInfo(dialog.FileName).Length>10*1024*1024)throw new InvalidOperationException("Максимальний розмір аватара — 10 МБ.");
                Directory.CreateDirectory(AssetFolder);File.Copy(dialog.FileName,Path.Combine(AssetFolder,"companion.image"),true);store.Settings.Avatar=true;store.Save(store.Settings);await ShowCompanion();Publish();return true;
            }
            case "hideAvatar":store.Settings.Avatar=false;store.Save(store.Settings);companion?.Hide();Publish();return true;
            case "retryTask":if(retrySteps.Count==0)throw new InvalidOperationException("Немає кроків для повтору.");lastTask?.Steps.RemoveAll(step=>step.Status is "failed" or "cancelled");await StartJob(ct=>Execute(retrySteps.ToList(),ct,retryTitle,true));return true;
            case "undo":if(undo==null)throw new InvalidOperationException("Цю дію неможливо скасувати.");undo();undo=null;Publish();return true;
            case "startRecording":if(busy)throw new InvalidOperationException("Заверши поточну задачу.");recorder.Start();Publish();return true;
            case "stopRecording":{var steps=recorder.Stop();Publish();return steps;}
            case "saveSession":store.Write("session.json",Native.CaptureSession());return true;
            case "restoreSession":return Native.RestoreSession(Json.Decode<List<Native.WindowPosition>>(File.ReadAllText(Path.Combine(store.Root,"session.json"))));
            case "playClip":{var clip=store.Settings.Voices.FirstOrDefault(v=>v.Id==Str("id"))??throw new InvalidOperationException("Clip not found");await StartJob(ct=>Voice.Play(clip.Clip,store.Settings.Volume,ct,device:store.Settings.Headphones));return true;}
            case "clearChat":if(busy)throw new InvalidOperationException("Зачекай завершення задачі.");store.Chat.Clear();store.Write("chat.json",store.Chat);Publish();return true;
            case "checkUpdates":update=await Updates.Check(store.Settings.UpdateRepository,CancellationToken.None);return update;
            case "downloadUpdate":{
                if(update==null)throw new InvalidOperationException("Спочатку перевір оновлення.");
                await StartJob(ct=>InstallUpdate.Prepare(update,downloads,ct));
                app.Dispatcher.BeginInvoke(new Action(Quit),DispatcherPriority.Background);
                return true;
            }
            case "export":{var dialog=new Microsoft.Win32.SaveFileDialog{FileName="Jarvis-settings.json",Filter="JSON|*.json"};if(dialog.ShowDialog(main)==true){var exported=store.Settings with{ModelDirectory="",LocalModel="",LlamaPath="",VisionModel="",VisionProjector="",Avatar=false,Voices=store.Settings.Voices.Select(v=>v with{Clip="",ModelPath=""}).ToList()};File.WriteAllText(dialog.FileName,Json.Encode(exported));}return true;}
            case "import":{var dialog=new Microsoft.Win32.OpenFileDialog{Filter="JSON|*.json"};if(dialog.ShowDialog(main)==true){if(new FileInfo(dialog.FileName).Length>2_000_000)throw new InvalidOperationException("Settings file is too large");await SaveSettings(Json.Decode<Settings>(File.ReadAllText(dialog.FileName)));}return true;}
            default:throw new InvalidOperationException("Unknown request");
        }
    }
    VoiceProfile? ImportVoice(){
        var dialog=new Microsoft.Win32.OpenFileDialog{Filter="Audio/video|*.wav;*.mp3;*.mp4"};if(dialog.ShowDialog(main)!=true)return null;
        if(new FileInfo(dialog.FileName).Length>30*1024*1024)throw new InvalidOperationException("Максимальний розмір запису — 30 МБ.");
        var folder=Path.Combine(store.Root,"clips");Directory.CreateDirectory(folder);var clip=new VoiceProfile{Name=Path.GetFileNameWithoutExtension(dialog.FileName),Clip=Path.Combine(folder,Guid.NewGuid()+Path.GetExtension(dialog.FileName))};
        File.Copy(dialog.FileName,clip.Clip);store.Settings.Voices.Add(clip);store.Save(store.Settings);Publish();return clip;
    }
    async Task Listen(bool arm=true){
        try{if(!voice.Enabled){if(busy)throw new InvalidOperationException("Зачекай завершення задачі.");if(!await EnsureModelFolder())return;await StartJob(async ct=>{var path=await downloads.Speech(store.Settings.SpeechLanguage,ct,store.Settings.LargerUkrainianSpeech);Status("Готую мікрофон…");await voice.Start(path,store.Settings.WakeWord,store.Settings.Microphone);});}if(arm)voice.Arm();ShowPanel();Publish();}
        catch(Exception e){Error(e.Message);}
    }
    async Task Download(string kind){if(!await EnsureModelFolder())return;await StartJob(async ct=>{
        switch(kind){case "text":store.Settings.LlamaPath=await downloads.Llama(ct);store.Settings.LocalModel=await downloads.Text(ct);break;
        case "speech":await downloads.Speech(store.Settings.SpeechLanguage,ct,store.Settings.LargerUkrainianSpeech);break;
        case "voice":await downloads.Piper(store.Settings.ReplyLanguage,ct);break;
        case "vision":store.Settings.LlamaPath=await downloads.Llama(ct);var v=await downloads.Vision(ct);store.Settings.VisionModel=v.Model;store.Settings.VisionProjector=v.Projector;break;
        default:throw new InvalidOperationException("Unknown model");}
        store.Save(store.Settings);
    });}
    string? voiceDraft;
    Voice.AudioDevice[] microphones=[],headphones=[];
    void RefreshAudioDevices(){microphones=Voice.Devices(true);headphones=Voice.Devices(false);}
    bool choosingFolder;
    async Task<bool> EnsureModelFolder()=>store.Settings.ModelDirectory.Length>0||await ChooseModelsFolder();
    async Task<bool> ChooseModelsFolder(){
        if(busy)throw new InvalidOperationException("Спочатку зупини поточне завантаження або задачу.");
        if(choosingFolder)return false;
        choosingFolder=true;
        try{
            var dialog=new Forms.FolderBrowserDialog{UseDescriptionForTitle=true,Description="Обери диск або папку для моделей. Усередині створю папку Jarvis Models і перенесу наявні моделі після перевірки.",ShowNewFolderButton=true};
            var preferred=DriveInfo.GetDrives().Where(d=>d.IsReady&&d.DriveType==DriveType.Fixed).OrderByDescending(d=>d.AvailableFreeSpace).FirstOrDefault();
            dialog.SelectedPath=store.Settings.ModelDirectory.Length>0?store.Settings.ModelDirectory:preferred?.RootDirectory.FullName??downloads.Root;
            if(dialog.ShowDialog()!=Forms.DialogResult.OK)return false;
            var selected=Path.GetFullPath(dialog.SelectedPath);
            var destination=Path.GetFileName(Path.TrimEndingDirectorySeparator(selected)).Equals("Jarvis Models",StringComparison.OrdinalIgnoreCase)?selected:Path.Combine(selected,"Jarvis Models");
            await voice.Stop();var source=downloads.Root;int retained=0;
            await StartJob(async ct=>{
                retained=await ModelStorage.Relocate(source,destination,(name,value)=>OnUi(()=>{progressName=name;progress=value;Publish();}),()=>{
                    var settings=Json.Decode<Settings>(Json.Encode(store.Settings));settings.ModelDirectory=destination;
                    settings.LocalModel=ModelStorage.Remap(settings.LocalModel,source,destination);
                    settings.LlamaPath=ModelStorage.Remap(settings.LlamaPath,source,destination);
                    settings.VisionModel=ModelStorage.Remap(settings.VisionModel,source,destination);
                    settings.VisionProjector=ModelStorage.Remap(settings.VisionProjector,source,destination);
                    foreach(var profile in settings.Voices)profile.ModelPath=ModelStorage.Remap(profile.ModelPath,source,destination);
                    store.Save(settings);downloads.SetRoot(destination);
                },ct);
                store.Record("Папка моделей",destination+(retained>0?$" · Не вдалося прибрати {retained} старих копій. Їх збережено.":" · Моделі перенесено й перевірено."),true);
            });
            return true;
        }finally{choosingFolder=false;}
    }
    async Task StartJob(Func<CancellationToken,Task> action){
        if(busy)throw new InvalidOperationException("Уже виконую задачу. Натисни Стоп, щоб перервати.");
        busy=true;status="working";job=new();ShowPanel();Publish();
        try{await action(job.Token);}catch(Exception e){if(e is not OperationCanceledException)Error(e.Message);throw;}finally{busy=false;job.Dispose();job=null;progressName="";if(status!="error")status="idle";Publish();}
    }
    void Status(string message){status="working";transcript=message;Publish();}
    async Task<bool> Approve(Step step,string mode,CancellationToken ct){
        if(mode=="off")return true;
        approvalId=Guid.NewGuid().ToString("N");approvalTitle=step.Type;approvalDetail=step.Value;approvalMode=mode;approval=new(TaskCreationOptions.RunContinuationsAsynchronously);status="confirm";Publish();ShowPanel();
        try{return await approval.Task.WaitAsync(TimeSpan.FromSeconds(60),ct);}
        catch(TimeoutException){return false;}
        finally{approval=null;approvalId=null;status="working";PositionPanel();Publish();}
    }
    async Task<string> Execute(List<Step> steps,CancellationToken ct,string title="",bool append=false){
        Rules.Validate(new Plan{Actions=steps});var result=new List<string>();var policy=new Dictionary<string,string>(store.Settings.Confirmations);
        if(!append||lastTask==null)lastTask=new(){Title=title.Length>0?title:"Задача"};
        lastTask.Status="running";retrySteps=[];retryTitle=lastTask.Title;
        for(int index=0;index<steps.Count;index++){
            var step=steps[index];ct.ThrowIfCancellationRequested();Status(step.Type+" · "+step.Value);
            var taskIndex=lastTask.Steps.Count;lastTask.Steps.Add(new(step,"","running"));Publish();
            try{
                var category=step.Type=="trash"?"trash":new[]{"type_text","shortcut","key","mouse","click","click_text","scroll","open_chat","restore_session"}.Contains(step.Type)?"input":new[]{"open_app","open_file","search"}.Contains(step.Type)?"open":null;
                var fingerprint=step.Type=="trash"?Native.Identity(step.Value):((long,DateTime)?)null;
                if(category!=null&&!await Approve(step,policy[category],ct))throw new OperationCanceledException("Скасовано.");
                string output;
                if(step.Type=="note"){store.Note(step.Value);var value=step.Value;undo=()=>{var index=store.Notes.LastIndexOf(value);if(index>=0)store.Notes.RemoveAt(index);store.Write("notes.json",store.Notes);};output="Нотатку збережено.";}
                else if(step.Type=="timer"){
                    var cancel=new CancellationTokenSource();timers.Add(cancel);undo=()=>cancel.Cancel();
                    _ = Task.Run(async()=>{try{await Task.Delay(TimeSpan.FromSeconds(step.Seconds),cancel.Token);OnUi(()=>{transcript="Таймер завершено.";ShowPanel();Publish();tray.ShowBalloonTip(5000,"Jarvis","Таймер завершено.",Forms.ToolTipIcon.Info);});}catch(OperationCanceledException){}finally{OnUi(()=>{timers.Remove(cancel);if(undo!=null)undo=null;cancel.Dispose();});}});output="Таймер запущено.";
                }
                else if(step.Type=="play_clip"){var clip=store.Settings.Voices.FirstOrDefault(v=>v.Id==step.Value)??throw new InvalidOperationException("Власний запис не знайдено.");await Voice.Play(clip.Clip,store.Settings.Volume,ct,device:store.Settings.Headphones);output="Запис відтворено.";}
                else if(step.Type=="save_session"){store.Write("session.json",Native.CaptureSession());output="Розташування вікон збережено.";}
                else if(step.Type=="restore_session"){var previous=Native.CaptureSession();output=Native.RestoreSession(Json.Decode<List<Native.WindowPosition>>(File.ReadAllText(Path.Combine(store.Root,"session.json"))));undo=()=>Native.RestoreSession(previous);}
                else if(step.Type=="open_chat"){
                    Native.App("viber");await Task.Delay(1200,ct);var active=Native.GetForegroundWindow();
                    if(!Native.External(active)||!Native.ApplicationName(active).Contains("viber",StringComparison.OrdinalIgnoreCase))throw new InvalidOperationException("Viber не став активним. Відкрий Viber й повтори команду.");
                    target=active;await Native.Execute(new(){Type="shortcut",Value="Ctrl+F"},target,ct);await Native.Execute(new(){Type="type_text",Value=step.Value},target,ct);
                    output="Ім’я введено в пошук Viber. Вибери потрібний контакт; повідомлення не надсилалося.";
                }
                else{
                    if(step.Type is "highlight" or "screen_text" or "click_text" && !store.Settings.Screen)throw new InvalidOperationException("Увімкни контекст екрана в налаштуваннях.");
                    output=await Native.Execute(step,target,ct,fingerprint);
                }
                store.Record(step.Type+" · "+step.Value,output,true);result.Add(output);lastTask.Steps[taskIndex]=new(step,output,"success");
                if(step.Type is "open_app" or "open_file" or "click_text" or "scroll"){
                    await Task.Delay(700,ct);var active=Native.GetForegroundWindow();if(Native.External(active))target=active;
                    if(store.Settings.Screen)result.Add(await Task.Run(()=>Native.ScreenText(target),ct));
                }
            }catch(Exception e){
                lastTask.Steps[taskIndex]=new(step,e is OperationCanceledException?"Скасовано.":e.Message,e is OperationCanceledException?"cancelled":"failed");lastTask.Status=e is OperationCanceledException?"cancelled":"failed";
                retrySteps=steps.Skip(index).ToList();lastTask.Remaining=retrySteps.ToList();store.Record(step.Type+" · "+step.Value,e.Message,false);store.Write("last-task.json",lastTask);Publish();throw;
            }
            Publish();
        }
        lastTask.Status="success";lastTask.Remaining=[];store.Write("last-task.json",lastTask);return string.Join("\n",result);
    }
    public async Task Submit(string text){
        if(string.IsNullOrWhiteSpace(text)||text.Length>10000)return;
        var norm=Rules.Normalize(text);
        if(norm is "стоп" or "stop" or "скасувати" or "cancel" or "отмена"){Stop();return;}
        if(approval!=null&&(norm is "підтверджую" or "подтверждаю" or "confirm")){if(approvalMode=="voice")approval.TrySetResult(true);return;}
        if(busy){return;}
        if(store.Settings.Mode=="local"&&Planner.Basic(text,store.Settings)==null&&!File.Exists(store.Settings.LocalModel)&&!await EnsureModelFolder())return;
        var history=store.Chat.ToArray();store.Message("user",text);
        try{await StartJob(async ct=>{
            string context=store.Settings.Screen?await Task.Run(()=>Native.ScreenText(target),ct):"";
            string? image=store.Settings.Screen&&store.Settings.SendScreenshot?Native.Screenshot(target):null;
            var basic=Planner.Basic(text,store.Settings);var plan=basic??await LocalModel.Ask(store.Settings,store.Key,text,history,context,false,image,downloads,Status,ct);
            var output=await Execute(plan.Actions,ct,text);
            var executed=new HashSet<string>(plan.Actions.Where(a=>a.Type is not ("screen_text" or "find" or "wait")).Select(Json.Encode));
            for(int round=0;round<4&&basic==null&&store.Settings.Agent&&(plan.Continue||plan.Actions.LastOrDefault()?.Type=="find");round++){
                var follow=await LocalModel.Ask(store.Settings,store.Key,text,history,context+"\nCOMPLETED ACTIONS: "+string.Join(",",executed)+"\nTOOL RESULTS:\n"+output,false,null,downloads,Status,ct);
                if(follow.Actions.Any(a=>executed.Contains(Json.Encode(a)))){follow.Actions.Clear();follow.Continue=false;follow.Reply="Зупинив повтор уже виконаної дії. Уточни наступний крок.";}
                output+="\n"+await Execute(follow.Actions,ct,text,true);
                foreach(var a in follow.Actions.Where(a=>a.Type is not ("screen_text" or "find" or "wait")))executed.Add(Json.Encode(a));plan=follow;
            }
            var answer=plan.Reply.Length>0?plan.Reply:output;
            if(string.IsNullOrWhiteSpace(answer))answer="Готово.";
            store.Message("assistant",answer);transcript=answer;store.Save(store.Settings);Publish();
            if(store.Settings.Speak){try{await voice.Say(answer.Length>600?answer[..600]:answer,store.Settings,downloads.Root,ct,store.Settings.VoiceEngine=="neural"?store.SpeechKey:"");}catch(OperationCanceledException){throw;}catch(Exception e){store.Record("Voice",e.Message,false);}}
        });}catch(OperationCanceledException){store.Message("assistant","Задачу зупинено.");}catch(Exception e){store.Message("assistant",e.Message);Error(e.Message);}finally{Publish();}
    }
    async Task<Plan> Draft(string text){
        if(store.Settings.Mode=="local"&&!File.Exists(store.Settings.LocalModel)&&!await EnsureModelFolder())throw new OperationCanceledException("Вибір папки скасовано.");
        Plan? plan=null;await StartJob(async ct=>{plan=await LocalModel.Ask(store.Settings,store.Key,text,[],"",true,null,downloads,Status,ct);});return plan!;
    }
    async Task RunScenario(string id){
        var scenario=store.Settings.Scenarios.FirstOrDefault(s=>s.Id==id)??throw new InvalidOperationException("Scenario not found");
        if(scenario.Application.Length>0&&!Native.ApplicationName(target).Equals(scenario.Application,StringComparison.OrdinalIgnoreCase))return;
        try{await StartJob(async ct=>{var result=await Execute(scenario.Steps,ct,scenario.Name);store.Message("assistant",result);});}catch(OperationCanceledException){}catch(Exception e){Error(e.Message);}Publish();
    }
    async Task ShowCompanion(){
        if(!File.Exists(Path.Combine(AssetFolder,"companion.image"))||webEnvironment==null)return;
        if(companion==null){companion=new Shell(this,true,true);await companion.Initialize(webEnvironment);}
        var area=SystemParameters.WorkArea;companion.Width=190;companion.Height=240;companion.Left=area.Left+18;companion.Top=area.Bottom-260;companion.Show();
    }
    bool VoiceReady(){var cfg=store.Settings;var (_,name)=Downloads.VoiceModel(cfg.ReplyLanguage,cfg.Voice!="jarvis");return cfg.VoiceEngine=="system"?systemVoices.Length>0:cfg.VoiceEngine=="custom"?File.Exists(cfg.Voices.FirstOrDefault(v=>v.Id==cfg.CustomVoice)?.ModelPath):File.Exists(Path.Combine(downloads.Root,"voices",name,name+".onnx"));}
    string VoiceSource(){
        var cfg=store.Settings;if(cfg.VoiceEngine=="neural")return "Azure Speech · "+NeuralSpeech.VoiceFor(cfg).Name;
        if(cfg.VoiceEngine=="system")return "Windows · "+(cfg.SystemVoice.Length>0?cfg.SystemVoice:cfg.ReplyLanguage);
        if(cfg.VoiceEngine=="custom")return "Piper · "+(cfg.Voices.FirstOrDefault(v=>v.Id==cfg.CustomVoice)?.Name??"Обери ONNX-модель");
        var (_,name)=Downloads.VoiceModel(cfg.ReplyLanguage,cfg.Voice!="jarvis");
        return "Piper · "+name+(cfg.ReplyLanguage=="uk"?cfg.Voice switch{"jarvis"=>" · Mykyta","anime"=>" · Tetiana",_=>" · Lada"}:"");
    }
    async Task<VoiceProfile?> ImportVoiceModel(){
        if(!await EnsureModelFolder())return null;
        var dialog=new Microsoft.Win32.OpenFileDialog{Filter="Piper ONNX|*.onnx"};if(dialog.ShowDialog(main)!=true)return null;
        var config=dialog.FileName+".json";if(!File.Exists(config))throw new InvalidOperationException("Поклади .onnx.json поруч із .onnx моделлю.");
        using var doc=JsonDocument.Parse(File.ReadAllText(config));var language=doc.RootElement.GetProperty("language").GetProperty("code").GetString()??"uk";
        var folder=Path.Combine(downloads.Root,"custom-voices",Guid.NewGuid().ToString("N"));Directory.CreateDirectory(folder);var path=Path.Combine(folder,"voice.onnx");File.Copy(dialog.FileName,path);File.Copy(config,path+".json");
        var profile=new VoiceProfile{Name=Path.GetFileNameWithoutExtension(dialog.FileName),Language=language.Split('_')[0],ModelPath=path};
        store.Settings.Voices.Add(profile);store.Settings.VoiceEngine="custom";store.Settings.CustomVoice=profile.Id;store.Save(store.Settings);Publish();return profile;
    }
    void Error(string message){store.Record("Error",message,false);transcript=message;status="error";Publish();ShowPanel();}
    void Stop(){voiceDraft=null;job?.Cancel();approval?.TrySetResult(false);voice.StopSpeaking();Native.Stop();status="idle";transcript="";Publish();}
    void Quit(){Quitting=true;Stop();pause?.Cancel();foreach(var timer in timers)timer.Cancel();focusTimer.Stop();recorder.Dispose();voice.Dispose();tray.Dispose();foreach(var id in shortcuts.Keys)Native.UnregisterHotKey(new WindowInteropHelper(main).Handle,id);main.Browser.Dispose();panel.Browser.Dispose();companion?.Browser.Dispose();app.Shutdown();}
}
