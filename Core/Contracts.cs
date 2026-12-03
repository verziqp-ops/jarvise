using System.Text.Json;
using System.Text.Json.Serialization;
using System.Text.RegularExpressions;

namespace Jarvis.Core;

public static class Json {
    public static readonly JsonSerializerOptions Options = new(JsonSerializerDefaults.Web) { WriteIndented = true };
    public static string Encode(object value) => JsonSerializer.Serialize(value, Options);
    public static T Decode<T>(string value) => JsonSerializer.Deserialize<T>(value, Options) ?? throw new InvalidDataException("Empty data");
}
public record Step {
    public string Type { get; set; } = "open_app";
    public string Value { get; set; } = "";
    public string Extra { get; set; } = "";
    public double Seconds { get; set; } = 0.1;
}
public record Plan {
    public bool Continue {get;set;} = false;
    public string Reply { get; set; } = "";
    public List<Step> Actions { get; set; } = [];
    public string Name { get; set; } = "";
    public List<string> Phrases { get; set; } = [];
    public string Hotkey { get; set; } = "";
}
public record Scenario {
    public string Id { get; set; } = Guid.NewGuid().ToString("N");
    public string Name { get; set; } = "";
    public List<string> Phrases { get; set; } = [];
    public string Hotkey { get; set; } = "";
    public bool Pinned { get; set; } = true;
    public List<Step> Steps { get; set; } = [];
    public string Application { get; set; } = "";
}
public record VoiceProfile {
    public string Id { get; set; } = Guid.NewGuid().ToString("N");
    public string Name { get; set; } = "";
    public string Description { get; set; } = "";
    public string Clip { get; set; } = "";
    public string ModelPath { get; set; } = "";
    public string Language { get; set; } = "uk";
    public int Speaker { get; set; } = 0;
}
public record Settings {
    public string Microphone {get;set;} = "";
    public string Headphones {get;set;} = "";
    public bool LargerUkrainianSpeech {get;set;} = false;
    public bool ReviewVoice {get;set;} = true;
    public string SpeechRegion {get;set;} = "";

    public string ModelDirectory {get;set;} = "";
    public string Language { get; set; } = "uk";
    public string SpeechLanguage { get; set; } = "uk";
    public string ReplyLanguage { get; set; } = "uk";
    public string Mode { get; set; } = "local";
    public string Endpoint { get; set; } = "https://api.openai.com/v1";
    public string Model { get; set; } = "";
    public string LocalModel { get; set; } = "";
    public string LlamaPath { get; set; } = "";
    public string VisionModel { get; set; } = "";
    public string VisionProjector { get; set; } = "";
    public string WakeWord { get; set; } = "Джарвіс";
    public string Voice { get; set; } = "jarvis";
    public string SystemVoice { get; set; } = "";
    public string VoiceEngine { get; set; } = "piper";
    public string CustomVoice { get; set; } = "";
    public bool Agent { get; set; } = true;
    public string Style { get; set; } = "professional";
    public string StyleDescription { get; set; } = "";
    public bool Speak { get; set; } = true;
    public double VoicePitch {get;set;} = 0;
    public int Volume { get; set; } = 80;
    public int Rate { get; set; } = 0;
    public int Lexicon { get; set; } = 0;
    public bool Screen { get; set; } = false;
    public bool SendScreenshot { get; set; } = false;
    public bool Overlay { get; set; } = true;
    public bool Avatar {get;set;} = false;
    public bool Motion { get; set; } = true;
    public string Accent { get; set; } = "violet";
    public string ListenHotkey { get; set; } = "Ctrl+Alt+J";
    public string StopHotkey { get; set; } = "Ctrl+Alt+F12";
    public string PanelHotkey { get; set; } = "Ctrl+Alt+O";
    public string OverlayCorner { get; set; } = "right";
    public int OverlaySize { get; set; } = 1;
    public int Monitor { get; set; } = 0;
    public double Opacity { get; set; } = 1;
    public Dictionary<string,string> Confirmations { get; set; } = new() { ["trash"]="voice", ["input"]="voice", ["open"]="off" };
    public List<Scenario> Scenarios { get; set; } = [];
    public List<VoiceProfile> Voices { get; set; } = [];
    public string UpdateRepository { get; set; } = "verziqp-ops/jarvise";
    public Dictionary<string,string> AppAliases { get; set; } = new();
}
public record TaskStep(Step Action,string Result,string Status);
public record TaskRun {
    public string Title {get;set;}="";
    public DateTimeOffset Time {get;set;}=DateTimeOffset.Now;
    public List<TaskStep> Steps {get;set;}=[];
    public string Status {get;set;}="running";
    public List<Step> Remaining {get;set;}=[];
}
public record ChatMessage(string Role, string Content, DateTimeOffset Time);
public record LogEntry(string Title, string Detail, bool Success, DateTimeOffset Time);

public static class Rules {
    public static readonly HashSet<string> Types = ["open_app","search","find","open_file","reveal","trash","type_text","shortcut","key","mouse","click","media","wait","note","timer","highlight","play_clip","screen_text","click_text","scroll","open_chat","save_session","restore_session"];
    public static string Normalize(string text) => Regex.Replace(text.Trim().ToLowerInvariant(), @"[^\p{L}\p{N}+]+", " ").Trim();
    public static void Validate(Step step) {
        if(step.Value==null||step.Extra==null)throw new InvalidDataException("Action fields cannot be null");
        if (!Types.Contains(step.Type)) throw new InvalidDataException("Unsupported action: " + step.Type);
        if (step.Value.Length > 8000 || step.Extra.Length > 1000) throw new InvalidDataException("Action is too large");
        if (!double.IsFinite(step.Seconds) || step.Seconds < 0 || step.Seconds > 86400) throw new InvalidDataException("Invalid duration");
        if (step.Type == "key" && (step.Seconds > 5 || !Regex.IsMatch(step.Value, @"^(?:[a-z0-9]|space|enter|tab|escape|left|right|up|down)$"))) throw new InvalidDataException("Key must be a supported key held for at most 5 seconds");
        if (step.Type == "click" && step.Value is not ("left" or "right")) throw new InvalidDataException("Invalid mouse button");
        if (step.Type == "mouse" && (!int.TryParse(step.Value, out var x) || !int.TryParse(step.Extra,out var y) || Math.Abs((long)x)>1200 || Math.Abs((long)y)>1200)) throw new InvalidDataException("Invalid mouse movement");
        if (step.Type == "shortcut") ParseHotkey(step.Value);
        if (step.Type == "search" && step.Extra is not ("google" or "youtube" or "")) throw new InvalidDataException("Unsupported search engine");
        if (step.Type=="scroll" && (!int.TryParse(step.Value,out var delta)||Math.Abs((long)delta)>10)) throw new InvalidDataException("Scroll must be between -10 and 10");
        if (step.Type is "click_text" or "highlight" or "open_chat" && string.IsNullOrWhiteSpace(step.Value)) throw new InvalidDataException("Visible text is required");
    }
    public static void Validate(Plan plan) {
        if(plan.Actions==null||plan.Reply==null)throw new InvalidDataException("Plan fields cannot be null");
        if (plan.Actions.Count > 12) throw new InvalidDataException("A plan can have at most 12 actions");
        foreach(var step in plan.Actions) Validate(step);
    }
    public static (uint Modifiers,uint Key) ParseHotkey(string text) {
        var parts = text.Split('+',StringSplitOptions.TrimEntries|StringSplitOptions.RemoveEmptyEntries);
        if (parts.Length == 0) throw new InvalidDataException("Hotkey is empty");
        uint mod=0;
        foreach(var part in parts[..^1]) {
            var m = part.ToLowerInvariant() switch {"ctrl"=>2u,"alt"=>1u,"shift"=>4u,"win"=>8u,_=>throw new InvalidDataException("Unknown modifier")};
            if ((mod&m)!=0) throw new InvalidDataException("Duplicate modifier"); mod|=m;
        }
        var last=parts[^1].ToUpperInvariant();
        uint key = last switch {"SPACE"=>32,"ENTER"=>13,"TAB"=>9,"ESC" or "ESCAPE"=>27,"LEFT"=>37,"UP"=>38,"RIGHT"=>39,"DOWN"=>40,_=>0};
        if (last.Length==1 && char.IsAsciiLetterOrDigit(last[0])) key=last[0];
        else if(Regex.IsMatch(last,@"^F(?:[1-9]|1[0-9]|2[0-4])$")) key=(uint)(111+int.Parse(last[1..]));
        if(key==0) throw new InvalidDataException("Unknown key: "+last);
        return (mod,key);
    }
    public static Uri Endpoint(Settings settings) {
        var endpoint=settings.Endpoint.Trim().TrimEnd('/');
        if(!endpoint.EndsWith("/chat/completions",StringComparison.OrdinalIgnoreCase)) endpoint+="/chat/completions";
        if(!Uri.TryCreate(endpoint,UriKind.Absolute,out var uri) || uri.UserInfo!="" || uri.Query!="" || uri.Fragment!="") throw new InvalidDataException("Invalid API URL");
        if(settings.Mode=="local" ? uri.Scheme!="http" || !uri.IsLoopback : uri.Scheme!="https") throw new InvalidDataException("Cloud requires HTTPS; local requires loopback HTTP");
        return uri;
    }
    public static string UserFile(string path,string home) {
        var full=Path.GetFullPath(path); var root=Path.GetFullPath(home).TrimEnd(Path.DirectorySeparatorChar)+Path.DirectorySeparatorChar;
        if(!full.StartsWith(root,StringComparison.OrdinalIgnoreCase) || !File.Exists(full)) throw new InvalidDataException("Choose an existing file in your user folder");
        for(var info=new FileInfo(full) as FileSystemInfo;info!=null;info=(info is FileInfo f?f.Directory:((DirectoryInfo)info).Parent)) {
            if((info.Attributes&FileAttributes.ReparsePoint)!=0) throw new InvalidDataException("Linked paths are not supported for file actions");
            if(string.Equals(info.FullName.TrimEnd(Path.DirectorySeparatorChar),home.TrimEnd(Path.DirectorySeparatorChar),StringComparison.OrdinalIgnoreCase)) break;
        }
        return full;
    }
}
