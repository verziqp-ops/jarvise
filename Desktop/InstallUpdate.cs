using System.Diagnostics;
using System.IO.Compression;
using System.Text;

namespace Jarvis.Desktop;

static class InstallUpdate {
    public static async Task Prepare(UpdateInfo update,Downloads downloads,CancellationToken ct){
        var install=Path.TrimEndingDirectorySeparator(AppContext.BaseDirectory);
        var work=Path.Combine(install,".jarvis-update-"+Guid.NewGuid().ToString("N"));
        var stage=Path.Combine(work,"stage");var backup=Path.Combine(work,"backup");
        Directory.CreateDirectory(stage);
        try{
            var archive=Path.Combine(work,"update.zip");
            await downloads.FileAsync(update.Url,archive,ct,update.Hash);
            using(var zip=ZipFile.OpenRead(archive)){
                ModelStorage.RequireSpace(install,zip.Entries.Sum(entry=>entry.Length)+32*1024*1024);
                foreach(var entry in zip.Entries){
                    ct.ThrowIfCancellationRequested();
                    if(entry.Name.Length==0)continue;
                    var full=Path.GetFullPath(Path.Combine(stage,entry.FullName));
                    if(!full.StartsWith(stage+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase))
                        throw new InvalidDataException("Некоректний шлях в оновленні.");
                    var relative=Path.GetRelativePath(stage,full);
                    var segments=relative.Split(Path.DirectorySeparatorChar);
                    if(segments.Any(segment=>segment.Contains(':')||segment!=segment.TrimEnd(' ','.'))||
                       (segments.Length>1&&segments[0] is not ("wwwroot" or "engines" or "runtimes")&&
                        !System.Text.RegularExpressions.Regex.IsMatch(segments[0],@"\A[a-z]{2,3}(-[A-Za-z]{2,8})?\z")))
                        throw new InvalidDataException("В оновленні є файл поза папками програми.");
                    for(var target=Path.Combine(install,relative);!target.Equals(install,StringComparison.OrdinalIgnoreCase);target=Path.GetDirectoryName(target)!){
                        if((File.Exists(target)||Directory.Exists(target))&&(File.GetAttributes(target)&FileAttributes.ReparsePoint)!=0)
                            throw new InvalidDataException("Оновлення не може записувати через символічне посилання.");
                    }
                    Directory.CreateDirectory(Path.GetDirectoryName(full)!);entry.ExtractToFile(full);
                }
            }
            if(!File.Exists(Path.Combine(stage,"Jarvis.exe"))||!File.Exists(Path.Combine(stage,"wwwroot","index.html")))
                throw new InvalidDataException("Неповний пакет Jarvis.");
            var config=Convert.ToBase64String(Encoding.UTF8.GetBytes(Json.Encode(new{ProcessId=Environment.ProcessId,Install=install,Work=work,Stage=stage,Backup=backup})));
            var script="$payload = '"+config+"'\n"+File.ReadAllText(Path.Combine(install,"InstallUpdate.ps1"));
            var shell=Path.Combine(Environment.SystemDirectory,"WindowsPowerShell","v1.0","powershell.exe");
            var start=new ProcessStartInfo(shell){UseShellExecute=false,CreateNoWindow=true,WorkingDirectory=install};
            foreach(var argument in new[]{"-NoProfile","-NonInteractive","-EncodedCommand",Convert.ToBase64String(Encoding.Unicode.GetBytes(script))})start.ArgumentList.Add(argument);
            using var helper=Process.Start(start)??throw new IOException("Не вдалося запустити встановлення оновлення.");
        }catch{
            try{Directory.Delete(work,true);}catch(IOException){}catch(UnauthorizedAccessException){}
            throw;
        }
    }
}
