using System.Security.Cryptography;
using System.Text;

namespace Jarvis.Desktop;
public sealed class Storage {
    static readonly string LegacyRoot=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Jarvis Desktop");
    public string Root {get;}=Environment.GetEnvironmentVariable("JARVIS_DATA_DIR") is {Length:>0} selected?Path.GetFullPath(selected):LegacyRoot;
    public string DefaultModelsRoot=>!Root.Equals(LegacyRoot,StringComparison.OrdinalIgnoreCase)&&Directory.Exists(Path.Combine(LegacyRoot,"models"))?Path.Combine(LegacyRoot,"models"):Path.Combine(Root,"models");
    public Settings Settings {get;private set;}
    public List<ChatMessage> Chat {get;private set;}=[];
    public List<LogEntry> Log {get;private set;}=[];
    public List<string> Notes {get;private set;}=[];
    public string Key {get;private set;}="";
    public Storage(){
        if(!Root.Equals(LegacyRoot,StringComparison.OrdinalIgnoreCase)&&!File.Exists(Path.Combine(Root,"settings.json"))){
            Directory.CreateDirectory(Root);
            foreach(var name in new[]{"settings.json","chat.json","log.json","notes.json","secret.bin","speech-secret.bin","last-task.json","session.json"}){
                var old=Path.Combine(LegacyRoot,name);
                if(File.Exists(old)&&!File.Exists(Path.Combine(Root,name)))File.Copy(old,Path.Combine(Root,name));
            }
        }
        Directory.CreateDirectory(Root);Settings=Read("settings.json",new Settings());Chat=Read("chat.json",new List<ChatMessage>());Log=Read("log.json",new List<LogEntry>());Notes=Read("notes.json",new List<string>());
        try{if(File.Exists(Path.Combine(Root,"secret.bin")))Key=Encoding.UTF8.GetString(ProtectedData.Unprotect(File.ReadAllBytes(Path.Combine(Root,"secret.bin")),null,DataProtectionScope.CurrentUser));}catch(CryptographicException){Key="";}
    }
    T Read<T>(string name,T fallback){try{return Json.Decode<T>(File.ReadAllText(Path.Combine(Root,name)));}catch{return fallback;}}
    public void Write(string name,object value){var path=Path.Combine(Root,name);File.WriteAllText(path+".tmp",Json.Encode(value));File.Move(path+".tmp",path,true);}
    public void Save(Settings settings){Write("settings.json",settings);Settings=settings;}
    public string SpeechKey {
        get {
            var path=Path.Combine(Root,"speech-secret.bin");
            if(!File.Exists(path))return "";
            try{return Encoding.UTF8.GetString(ProtectedData.Unprotect(File.ReadAllBytes(path),null,DataProtectionScope.CurrentUser));}
            catch(CryptographicException){return "";}
        }
    }
    public void SaveSpeechKey(string key)=>File.WriteAllBytes(Path.Combine(Root,"speech-secret.bin"),ProtectedData.Protect(Encoding.UTF8.GetBytes(key),null,DataProtectionScope.CurrentUser));
    public void SaveKey(string key){Key=key;File.WriteAllBytes(Path.Combine(Root,"secret.bin"),ProtectedData.Protect(Encoding.UTF8.GetBytes(key),null,DataProtectionScope.CurrentUser));}
    public void Message(string role,string content){Chat.Add(new(role,content,DateTimeOffset.Now));if(Chat.Count>200)Chat.RemoveRange(0,Chat.Count-200);Write("chat.json",Chat);}
    public void Record(string title,string detail,bool ok){Log.Insert(0,new(title,detail,ok,DateTimeOffset.Now));Log=Log.Take(200).ToList();Write("log.json",Log);}
    public void Note(string text){Notes.Add(text);Write("notes.json",Notes);}
}
