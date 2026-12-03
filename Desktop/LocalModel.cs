using System.Diagnostics;
using System.Net;
using System.Net.Http;
using System.Net.Sockets;
using System.Text;

namespace Jarvis.Desktop;
public static class LocalModel {
    public static async Task<Plan> Ask(Settings original,string key,string text,IEnumerable<ChatMessage> history,string context,bool draft,string? image,Downloads download,Action<string> status,CancellationToken ct){
        if(original.Mode=="cloud")return await Planner.Ask(original,key,text,history,context,draft,image,ct);
        original.LlamaPath=File.Exists(original.LlamaPath)?original.LlamaPath:await download.Llama(ct);
        original.LocalModel=File.Exists(original.LocalModel)?original.LocalModel:await download.Text(ct);
        var model=image==null?original.LocalModel:original.VisionModel;
        if(!File.Exists(model)||(image!=null&&!File.Exists(original.VisionProjector)))throw new InvalidOperationException("Спочатку завантаж модель зору у розділі ШІ та екран.");
        var listener=new TcpListener(IPAddress.Loopback,0);listener.Start();int port=((IPEndPoint)listener.LocalEndpoint).Port;listener.Stop();
        var secret=Guid.NewGuid().ToString("N");
        var start=new ProcessStartInfo(original.LlamaPath){UseShellExecute=false,CreateNoWindow=true,RedirectStandardError=true,RedirectStandardOutput=true,WorkingDirectory=Path.GetDirectoryName(original.LlamaPath)!};
        foreach(var arg in new[]{"-m",model,"--host","127.0.0.1","--port",port.ToString(),"--ctx-size","4096","--parallel","1","--n-gpu-layers","0","--api-key",secret})start.ArgumentList.Add(arg);
        if(image!=null){start.ArgumentList.Add("--mmproj");start.ArgumentList.Add(original.VisionProjector);}
        using var process=Process.Start(start)??throw new InvalidOperationException("Could not start llama.cpp");
        var log=new StringBuilder();void Capture(object sender,DataReceivedEventArgs e){lock(log){if(e.Data!=null){log.AppendLine(e.Data);if(log.Length>3000)log.Remove(0,log.Length-3000);}}}
        process.ErrorDataReceived+=Capture;process.OutputDataReceived+=Capture;process.BeginErrorReadLine();process.BeginOutputReadLine();
        try{
            status("Завантажую модель у пам’ять…");using var client=new HttpClient(new HttpClientHandler{UseProxy=false}){Timeout=TimeSpan.FromSeconds(1)};
            client.DefaultRequestHeaders.Authorization=new System.Net.Http.Headers.AuthenticationHeaderValue("Bearer",secret);
            var ready=false;var deadline=DateTime.UtcNow.AddSeconds(120);
            while(!process.HasExited&&DateTime.UtcNow<deadline){ct.ThrowIfCancellationRequested();try{using var response=await client.GetAsync($"http://127.0.0.1:{port}/health",ct);if(response.IsSuccessStatusCode){ready=true;break;}}catch(HttpRequestException){}catch(TaskCanceledException)when(!ct.IsCancellationRequested){}await Task.Delay(300,ct);}
            if(!ready){lock(log)throw new InvalidOperationException("llama.cpp: "+log);}
            status("Обмірковую запит…");var runtime=original with{Endpoint=$"http://127.0.0.1:{port}/v1",Model=Path.GetFileName(model)};
            return await Planner.Ask(runtime,secret,text,history,context,draft,image,ct);
        }finally{if(!process.HasExited){process.Kill(true);await process.WaitForExitAsync();}}
    }
}
