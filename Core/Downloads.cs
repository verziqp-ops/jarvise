using System.IO.Compression;
using System.Security.Cryptography;
using System.Text.Json;

namespace Jarvis.Core;

public sealed class Downloads(string root,Action<string,double> progress) {
    public string Root => root;
    public void SetRoot(string path)=>root=Path.GetFullPath(path);
    public static HttpClient Client() { var c=new HttpClient(){Timeout=TimeSpan.FromMinutes(30)};c.DefaultRequestHeaders.UserAgent.ParseAdd("Jarvis-Assistant/2.0");return c; }
    public async Task FileAsync(string url,string path,CancellationToken ct,string? sha256=null) {
        if(!Uri.TryCreate(url,UriKind.Absolute,out var uri)||uri.Scheme!="https") throw new InvalidDataException("HTTPS download required");
        Directory.CreateDirectory(Path.GetDirectoryName(path)!);
        var temp=path+".part";
        try {
            using var client=Client(); using var res=await client.GetAsync(uri,HttpCompletionOption.ResponseHeadersRead,ct);if(!res.IsSuccessStatusCode) throw new HttpRequestException($"Завантаження {Path.GetFileName(path)}: HTTP {(int)res.StatusCode} · {uri.Host}. Перевір інтернет або онови програму.", null, res.StatusCode);
            if(res.RequestMessage?.RequestUri?.Scheme!="https") throw new InvalidDataException("Unsafe redirect");
            var total=res.Content.Headers.ContentLength;
            if(total is >0)ModelStorage.RequireSpace(Path.GetDirectoryName(path)!,checked(total.Value+32*1024*1024));
            await using(var src=await res.Content.ReadAsStreamAsync(ct)) await using(var dst=System.IO.File.Create(temp)) {
                var buffer=new byte[262144];long count=0;var last=DateTime.MinValue;int read;
                while((read=await src.ReadAsync(buffer,ct))>0) {await dst.WriteAsync(buffer.AsMemory(0,read),ct);count+=read;if((DateTime.UtcNow-last).TotalMilliseconds>200){progress(Path.GetFileName(path),total>0?(double)count/total.Value:0);last=DateTime.UtcNow;}}
                if(count==0 || (total.HasValue&&count!=total)) throw new InvalidDataException("Incomplete download");
            }
            if(sha256!=null) {await using var stream=System.IO.File.OpenRead(temp);var hash=Convert.ToHexString(await SHA256.HashDataAsync(stream,ct));if(!hash.Equals(sha256,StringComparison.OrdinalIgnoreCase)) throw new InvalidDataException("SHA256 mismatch");}
            System.IO.File.Move(temp,path,true);progress(Path.GetFileName(path),1);
        } finally {if(System.IO.File.Exists(temp)) System.IO.File.Delete(temp);}
    }
    public async Task<string> Unpack(string url,string name,string required,CancellationToken ct,string? sha256=null) {
        var target=Path.Combine(root,name);
        var present=Directory.Exists(target)?Directory.GetFiles(target,required,SearchOption.AllDirectories).FirstOrDefault():null;
        if(present!=null)return present;
        var staging=Path.Combine(root,Guid.NewGuid().ToString("N"));Directory.CreateDirectory(staging);
        try{
            var zip=Path.Combine(staging,"data.zip");await FileAsync(url,zip,ct,sha256);
            var output=Path.Combine(staging,"files");Directory.CreateDirectory(output);
            using(var archive=ZipFile.OpenRead(zip)){
                ModelStorage.RequireSpace(output,checked(archive.Entries.Sum(e=>e.Length)+32*1024*1024));
                foreach(var entry in archive.Entries){ct.ThrowIfCancellationRequested();var path=Path.GetFullPath(Path.Combine(output,entry.FullName));if(!path.StartsWith(output+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase))throw new InvalidDataException("Invalid ZIP entry");if(entry.Name.Length==0){Directory.CreateDirectory(path);continue;}Directory.CreateDirectory(Path.GetDirectoryName(path)!);entry.ExtractToFile(path);}
            }
            var match=Directory.GetFiles(output,required,SearchOption.AllDirectories).FirstOrDefault()??throw new InvalidDataException("Missing "+required);
            var relative=Path.GetRelativePath(output,match);if(Directory.Exists(target)) Directory.Delete(target,true);Directory.Move(output,target);return Path.Combine(target,relative);
        }finally{Directory.Delete(staging,true);}
    }
    public async Task<string> Speech(string language,CancellationToken ct,bool largerUkrainian=false) {
        var model=language switch{"en"=>"vosk-model-small-en-us-0.15","ru"=>"vosk-model-small-ru-0.22",_=>largerUkrainian?"vosk-model-small-uk-v3-small":"vosk-model-small-uk-v3-nano"};
        var file=await Unpack("https://alphacephei.com/vosk/models/"+model+".zip",model,"final.mdl",ct);
        return Path.GetDirectoryName(Path.GetDirectoryName(file))!;
    }
    public const string LlamaRelease="b12948";
    public const string LlamaUrl="https://github.com/ggml-org/llama.cpp/releases/download/"+LlamaRelease+"/llama-"+LlamaRelease+"-bin-win-cpu-x64.zip";
    public const string LlamaSha256="44f151f8bce9b3915fb7a0fa557f22c4498b7c1f307ab94e10910e25a9cddcd1";
    public async Task<string> Llama(CancellationToken ct) {
        var bundled=Path.Combine(AppContext.BaseDirectory,"engines","llama","llama-server.exe");
        if(System.IO.File.Exists(bundled))return bundled;
        return await Unpack(LlamaUrl,"llama-"+LlamaRelease,"llama-server.exe",ct,LlamaSha256);
    }
    public async Task<string> Text(CancellationToken ct) {
        var name="qwen2.5-1.5b-instruct-q4_k_m.gguf";var path=Path.Combine(root,"text",name);
        if(!System.IO.File.Exists(path)) await FileAsync("https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/91cad51170dc346986eccefdc2dd33a9da36ead9/"+name,path,ct,"6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e");
        CheckGguf(path);return path;
    }
    public async Task<(string Model,string Projector)> Vision(CancellationToken ct) {
        using var client=Client();using var doc=JsonDocument.Parse(await client.GetStringAsync("https://huggingface.co/api/models/ggml-org/Qwen2.5-VL-3B-Instruct-GGUF",ct));
        var names=doc.RootElement.GetProperty("siblings").EnumerateArray().Select(x=>x.GetProperty("rfilename").GetString()!).ToArray();
        var model=names.First(n=>n.EndsWith("q4_k_m.gguf",StringComparison.OrdinalIgnoreCase)&&!n.Contains('/')&&!n.Contains("mmproj"));
        var proj=names.Where(n=>n.StartsWith("mmproj")&&n.EndsWith(".gguf")).OrderBy(n=>!n.Contains("f16")).First();
        var revision=doc.RootElement.GetProperty("sha").GetString();
        foreach(var name in new[]{model,proj}) {var path=Path.Combine(root,"vision",name);if(!System.IO.File.Exists(path))await FileAsync($"https://huggingface.co/ggml-org/Qwen2.5-VL-3B-Instruct-GGUF/resolve/{revision}/{name}",path,ct);CheckGguf(path);}
        return(Path.Combine(root,"vision",model),Path.Combine(root,"vision",proj));
    }
    static void CheckGguf(string path) {bool valid;using(var stream=System.IO.File.OpenRead(path)){Span<byte> header=stackalloc byte[4];valid=stream.Read(header)==4&&header.SequenceEqual("GGUF"u8);}if(!valid){System.IO.File.Delete(path);throw new InvalidDataException("Invalid GGUF model");}}
    public static (string Folder,string Name) VoiceModel(string language,bool female) => language switch {
        "en" => (female?"en/en_US/lessac/medium":"en/en_US/ryan/medium",female?"en_US-lessac-medium":"en_US-ryan-medium"),
        "ru" => (female?"ru/ru_RU/irina/medium":"ru/ru_RU/denis/medium",female?"ru_RU-irina-medium":"ru_RU-denis-medium"),
        _ => ("uk/uk_UA/ukrainian_tts/medium","uk_UA-ukrainian_tts-medium")
    };
    public async Task Piper(string language,CancellationToken ct) {
        await Unpack("https://github.com/rhasspy/piper/releases/download/2023.11.14-2/piper_windows_amd64.zip","piper","piper.exe",ct);
        foreach(var female in new[]{false,true}){
            var (folder,name)=VoiceModel(language,female);
            var baseUrl="https://huggingface.co/rhasspy/piper-voices/resolve/0f820d155f56c1eff931a0089e248431b2194181/"+folder+"/";
            foreach(var suffix in new[]{".onnx",".onnx.json",".MODEL_CARD"}){
                var fileName=suffix==".MODEL_CARD"?"MODEL_CARD":name+suffix;
                var path=Path.Combine(root,"voices",name,suffix==".MODEL_CARD"?"MODEL_CARD":fileName);
                if(!System.IO.File.Exists(path))await FileAsync(baseUrl+fileName,path,ct);
            }
        }
    }
}
public record UpdateInfo(string Version,string Url,string Hash,string Notes);
public static class Updates {
    public static async Task<UpdateInfo?> Check(string repository,CancellationToken ct) {
        if(!System.Text.RegularExpressions.Regex.IsMatch(repository,@"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$"))throw new InvalidDataException("Use owner/repository");
        using var client=Downloads.Client();var url=$"https://github.com/{repository}/releases/latest/download/update.json";
        using var response=await client.GetAsync(url,ct);
        if(response.StatusCode==System.Net.HttpStatusCode.NotFound)return null;
        response.EnsureSuccessStatusCode();var result=Json.Decode<UpdateInfo>(await response.Content.ReadAsStringAsync(ct));
        if(!Version.TryParse(result.Version,out var version)||!System.Text.RegularExpressions.Regex.IsMatch(result.Hash,@"^[a-fA-F0-9]{64}$")||!Uri.TryCreate(result.Url,UriKind.Absolute,out var uri)||uri.Scheme!="https"||uri.Host!="github.com"||!uri.AbsolutePath.StartsWith("/"+repository+"/releases/download/",StringComparison.Ordinal))throw new InvalidDataException("Invalid update manifest");
        return version>new Version(2,1,3)?result:null;
    }
}
