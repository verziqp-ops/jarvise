using Jarvis.Core;
int count=0;
void Check(bool ok){if(!ok)throw new Exception("Failed check "+count);count++;}
void Reject(Action action){try{action();}catch(InvalidDataException){count++;return;}throw new Exception("Expected rejection");}
var settings=new Settings();
Check(Planner.Basic("відкрий діскорд вже",settings)?.Actions[0].Value=="discord");
Check(Planner.Basic("Open calculator please",settings)?.Actions[0].Value=="calculator");
Check(Planner.Basic("відкрий вайбер",settings)?.Actions[0].Value=="viber");
Check(Planner.Basic("відкрий чат гпт",settings)?.Actions[0].Value=="chatgpt");
Check(Planner.Basic("відкрий вайбер чат мама",settings)?.Actions[0] is {Type:"open_chat",Value:"мама"});
Check(Planner.Basic("напиши привіт світ",settings)?.Actions[0].Value=="привіт світ");
settings.Scenarios.Add(new(){Name="Home",Phrases=["я вдома","я вже вдома"],Steps=[new(){Type="open_app",Value="discord"}]});
Check(Planner.Basic("Я вже вдома!",settings)?.Actions[0].Value=="discord");
Check(Planner.Basic("Поясни теорію відносності",settings)==null);
Reject(()=>Rules.Validate(new Step{Type="shell",Value="whoami"}));
Reject(()=>Rules.Validate(new Step{Type="key",Value="w",Seconds=10}));
Reject(()=>Rules.Validate(new Step{Type="mouse",Value="2147483647",Extra="0"}));
Reject(()=>Rules.Validate(new Step{Type="timer",Seconds=double.NaN}));
Reject(()=>Rules.Validate(new Step{Type="scroll",Value="11"}));
Reject(()=>Rules.Validate(new Step{Type="click_text",Value=""}));
Check(Downloads.VoiceModel("uk",true).Name=="uk_UA-ukrainian_tts-medium");
Check(Downloads.VoiceModel("ru",true).Name=="ru_RU-irina-medium");
Check(Downloads.VoiceModel("en",false).Name=="en_US-ryan-medium");
Reject(()=>Rules.ParseHotkey("Ctrl+Ctrl+J"));
Check(Rules.ParseHotkey("Ctrl+Alt+F12")== (3u,123u));
Reject(()=>Rules.Endpoint(new(){Mode="cloud",Endpoint="http://example.org/v1"}));
Reject(()=>Rules.Endpoint(new(){Mode="local",Endpoint="http://example.org/v1"}));
Check(Rules.Endpoint(new(){Mode="local",Endpoint="http://127.0.0.1:1234/v1"}).IsLoopback);
Reject(()=>Rules.Validate(new Plan{Actions=Enumerable.Range(0,13).Select(_=>new Step()).ToList()}));
var migrationRoot=Path.Combine(Path.GetTempPath(),"jarvis-storage-test-"+Guid.NewGuid().ToString("N"));
Directory.CreateDirectory(migrationRoot);
try{
    string Folder(string name){var path=Path.Combine(migrationRoot,name);Directory.CreateDirectory(path);return path;}
    var source=Folder("source");var destination=Path.Combine(migrationRoot,"destination");Directory.CreateDirectory(Path.Combine(source,"text"));
    var model=Path.Combine(source,"text","model.gguf");await File.WriteAllTextAsync(model,"GGUF-test-model");
    bool committed=false;
    var retained=await ModelStorage.Relocate(source,destination,(_,_)=>{},()=>{
        Check(File.Exists(model));Check(File.Exists(Path.Combine(destination,"text","model.gguf")));committed=true;
    },CancellationToken.None);
    Check(committed&&retained==0&&!File.Exists(model));
    Check(await File.ReadAllTextAsync(Path.Combine(destination,"text","model.gguf"))=="GGUF-test-model");
    Check(ModelStorage.Remap(model,source,destination)==Path.Combine(destination,"text","model.gguf"));
    var outside=Path.Combine(migrationRoot,"source-other","x.gguf");Check(ModelStorage.Remap(outside,source,destination)==outside);
    Reject(()=>ModelStorage.Relocate(source,Path.Combine(source,"nested"),(_,_)=>{},()=>{},CancellationToken.None).GetAwaiter().GetResult());
    var conflictSource=Folder("conflict-source");var conflictTarget=Folder("conflict-target");
    await File.WriteAllTextAsync(Path.Combine(conflictSource,"model"),"source");
    await File.WriteAllTextAsync(Path.Combine(conflictTarget,"model"),"different");
    Reject(()=>ModelStorage.Relocate(conflictSource,conflictTarget,(_,_)=>{},()=>throw new Exception("Should not commit"),CancellationToken.None).GetAwaiter().GetResult());
    Check(await File.ReadAllTextAsync(Path.Combine(conflictSource,"model"))=="source");
    Check(await File.ReadAllTextAsync(Path.Combine(conflictTarget,"model"))=="different");
    var failSource=Folder("commit-fail");await File.WriteAllTextAsync(Path.Combine(failSource,"model"),"keep");
    try{await ModelStorage.Relocate(failSource,Path.Combine(migrationRoot,"fail-target"),(_,_)=>{},()=>throw new IOException("Simulated settings write failure"),CancellationToken.None);throw new Exception("Expected commit failure");}catch(IOException){Check(File.Exists(Path.Combine(failSource,"model")));}
    using var cancelled=new CancellationTokenSource();cancelled.Cancel();
    try{await ModelStorage.Relocate(failSource,Path.Combine(migrationRoot,"cancel-target"),(_,_)=>{},()=>throw new Exception("Should not commit"),cancelled.Token);throw new Exception("Expected cancellation");}catch(OperationCanceledException){Check(File.Exists(Path.Combine(failSource,"model")));}
    var sameSource=Folder("same-source");var sameTarget=Folder("same-target");
    await File.WriteAllTextAsync(Path.Combine(sameSource,"model"),"same");await File.WriteAllTextAsync(Path.Combine(sameTarget,"model"),"same");
    await ModelStorage.Relocate(sameSource,sameTarget,(_,_)=>{},()=>{},CancellationToken.None);
    Check(!File.Exists(Path.Combine(sameSource,"model"))&&File.Exists(Path.Combine(sameTarget,"model")));
}
finally{Directory.Delete(migrationRoot,true);}
Console.WriteLine($"Passed {count} core behavior and validation checks.");
if(Environment.GetEnvironmentVariable("JARVIS_TEST_ENDPOINT") is {} endpoint){
    var local=new Settings{Mode="local",Endpoint=endpoint,Model="qwen",ReplyLanguage="uk"};
    using var timeout=new CancellationTokenSource(TimeSpan.FromMinutes(3));
    var plan=await Planner.Ask(local,"","Скажи лише слово «Привіт» у полі reply та поверни порожній масив actions.",[],"",false,null,timeout.Token);
    if(string.IsNullOrWhiteSpace(plan.Reply)||plan.Actions.Count!=0||!System.Text.RegularExpressions.Regex.IsMatch(plan.Reply,@"[А-Яа-яІіЇїЄє]"))throw new Exception("Live model returned an unexpected answer");
    Console.WriteLine("Live llama.cpp API answered with a valid action-free JSON plan: "+plan.Reply);
}
