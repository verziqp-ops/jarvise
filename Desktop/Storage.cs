using System.Security.Cryptography;
using System.Text;

namespace Jarvis.Desktop;
public sealed class Storage {
    public string Root {get;}=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Jarvis Desktop");
    public Settings Settings {get;private set;}
    public List<ChatMessage> Chat {get;private set;}=[];
    public List<LogEntry> Log {get;private set;}=[];
    public List<string> Notes {get;private set;}=[];
    public string Key {get;private set;}="";
    public Storage(){
        Directory.CreateDirectory(Root);Settings=Read("settings.json",new Settings());Chat=Read("chat.json",new List<ChatMessage>());Log=Read("log.json",new List<LogEntry>());Notes=Read("notes.json",new List<string>());
        try{if(File.Exists(Path.Combine(Root,"secret.bin")))Key=Encoding.UTF8.GetString(ProtectedData.Unprotect(File.ReadAllBytes(Path.Combine(Root,"secret.bin")),null,DataProtectionScope.CurrentUser));}catch(CryptographicException){Key="";}
    }
    T Read<T>(string name,T fallback){try{return Json.Decode<T>(File.ReadAllText(Path.Combine(Root,name)));}catch{return fallback;}}
    public void Write(string name,object value){var path=Path.Combine(Root,name);File.WriteAllText(path+".tmp",Json.Encode(value));File.Move(path+".tmp",path,true);}
    public void Save(Settings settings){Settings=settings;Write("settings.json",settings);}
    public void SaveKey(string key){Key=key;File.WriteAllBytes(Path.Combine(Root,"secret.bin"),ProtectedData.Protect(Encoding.UTF8.GetBytes(key),null,DataProtectionScope.CurrentUser));}
    public void Message(string role,string content){Chat.Add(new(role,content,DateTimeOffset.Now));if(Chat.Count>200)Chat.RemoveRange(0,Chat.Count-200);Write("chat.json",Chat);}
    public void Record(string title,string detail,bool ok){Log.Insert(0,new(title,detail,ok,DateTimeOffset.Now));Log=Log.Take(200).ToList();Write("log.json",Log);}
    public void Note(string text){Notes.Add(text);Write("notes.json",Notes);}
}
