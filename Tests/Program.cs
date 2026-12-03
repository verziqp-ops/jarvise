using Jarvis.Core;
int count=0;
void Check(bool ok){if(!ok)throw new Exception("Failed check "+count);count++;}
void Reject(Action action){try{action();}catch(InvalidDataException){count++;return;}throw new Exception("Expected rejection");}
var settings=new Settings();
Check(Planner.Basic("відкрий діскорд вже",settings)?.Actions[0].Value=="discord");
Check(Planner.Basic("Open calculator please",settings)?.Actions[0].Value=="calculator");
Check(Planner.Basic("напиши привіт світ",settings)?.Actions[0].Value=="привіт світ");
settings.Scenarios.Add(new(){Name="Home",Phrases=["я вдома","я вже вдома"],Steps=[new(){Type="open_app",Value="discord"}]});
Check(Planner.Basic("Я вже вдома!",settings)?.Actions[0].Value=="discord");
Check(Planner.Basic("Поясни теорію відносності",settings)==null);
Reject(()=>Rules.Validate(new Step{Type="shell",Value="whoami"}));
Reject(()=>Rules.Validate(new Step{Type="key",Value="w",Seconds=10}));
Reject(()=>Rules.Validate(new Step{Type="mouse",Value="2147483647",Extra="0"}));
Reject(()=>Rules.Validate(new Step{Type="timer",Seconds=double.NaN}));
Reject(()=>Rules.ParseHotkey("Ctrl+Ctrl+J"));
Check(Rules.ParseHotkey("Ctrl+Alt+F12")== (3u,123u));
Reject(()=>Rules.Endpoint(new(){Mode="cloud",Endpoint="http://example.org/v1"}));
Reject(()=>Rules.Endpoint(new(){Mode="local",Endpoint="http://example.org/v1"}));
Check(Rules.Endpoint(new(){Mode="local",Endpoint="http://127.0.0.1:1234/v1"}).IsLoopback);
Reject(()=>Rules.Validate(new Plan{Actions=Enumerable.Range(0,13).Select(_=>new Step()).ToList()}));
Console.WriteLine($"Passed {count} core behavior and validation checks.");
