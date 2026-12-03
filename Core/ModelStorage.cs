using System.Security.Cryptography;

namespace Jarvis.Core;

public static class ModelStorage {
    public static long? FreeBytes(string path) {
        try {var drive=new DriveInfo(Path.GetPathRoot(Path.GetFullPath(path))!);return drive.IsReady?drive.AvailableFreeSpace:null;}
        catch(IOException){return null;}catch(UnauthorizedAccessException){return null;}
    }
    public static void RequireSpace(string path,long bytes) {
        if(bytes<0)throw new ArgumentOutOfRangeException(nameof(bytes));
        if(FreeBytes(path) is {} free && free<bytes)
            throw new IOException($"Недостатньо місця в {Path.GetPathRoot(Path.GetFullPath(path))}. Потрібно ще приблизно {Math.Ceiling((bytes-free)/1048576d)} МБ. Обери інший диск у «ШІ та екран → Папка моделей».");
    }
    public static string Remap(string path,string source,string destination) {
        if(string.IsNullOrWhiteSpace(path))return path;
        var full=Path.GetFullPath(path);var prefix=Path.TrimEndingDirectorySeparator(Path.GetFullPath(source))+Path.DirectorySeparatorChar;
        return full.StartsWith(prefix,StringComparison.OrdinalIgnoreCase)?Path.Combine(destination,Path.GetRelativePath(source,full)):path;
    }
    static string Normalize(string path)=>Path.TrimEndingDirectorySeparator(Path.GetFullPath(path));
    static void RejectLinks(string path) {
        if((File.Exists(path)||Directory.Exists(path))&&(File.GetAttributes(path)&FileAttributes.ReparsePoint)!=0)throw new InvalidDataException("Папка моделей містить символічне посилання.");
        for(DirectoryInfo? folder=new(Path.GetDirectoryName(path)!);folder!=null;folder=folder.Parent)
            if(folder.Exists&&(folder.Attributes&FileAttributes.ReparsePoint)!=0)throw new InvalidDataException("Папка моделей містить символічне посилання.");
    }
    static void CheckRoot(string source,string destination) {
        if(source.Equals(destination,StringComparison.OrdinalIgnoreCase))return;
        if(destination.StartsWith(source+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase)||source.StartsWith(destination+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase))
            throw new InvalidDataException("Обери окрему папку: нова папка моделей не може бути всередині старої або містити її.");
        foreach(var value in new[]{source,destination}){
            for(DirectoryInfo? folder=new(value);folder!=null;folder=folder.Parent)
                if(folder.Exists&&(folder.Attributes&FileAttributes.ReparsePoint)!=0)throw new InvalidDataException("Для моделей обери звичайну папку без символічних посилань.");
        }
    }
    static List<FileInfo> Files(string source) {
        var files=new List<FileInfo>();if(!Directory.Exists(source))return files;
        var folders=new Stack<string>();folders.Push(source);
        while(folders.TryPop(out var folder)){
            foreach(var path in Directory.EnumerateFileSystemEntries(folder)){
                var attributes=File.GetAttributes(path);
                if((attributes&FileAttributes.ReparsePoint)!=0)throw new InvalidDataException("У папці моделей є символічне посилання. Перенесення зупинено.");
                if((attributes&FileAttributes.Directory)!=0)folders.Push(path);else files.Add(new FileInfo(path));
            }
        }
        return files;
    }
    static async Task<bool> SameFile(string left,string right,CancellationToken ct) {
        if(new FileInfo(left).Length!=new FileInfo(right).Length)return false;
        await using var a=File.OpenRead(left);await using var b=File.OpenRead(right);
        return (await SHA256.HashDataAsync(a,ct)).SequenceEqual(await SHA256.HashDataAsync(b,ct));
    }
    // Commit settings only after all copies are verified. Old files are removed only after commit.
    public static async Task<int> Relocate(string source,string destination,Action<string,double> progress,Action commit,CancellationToken ct) {
        source=Normalize(source);destination=Normalize(destination);CheckRoot(source,destination);
        Directory.CreateDirectory(destination);
        var probe=Path.Combine(destination,".jarvis-write-"+Guid.NewGuid().ToString("N"));
        try{await File.WriteAllTextAsync(probe,"",ct);}finally{if(File.Exists(probe))File.Delete(probe);}
        if(source.Equals(destination,StringComparison.OrdinalIgnoreCase)){commit();return 0;}
        var files=Files(source);
        long required=0;
        foreach(var file in files){
            var target=Path.Combine(destination,Path.GetRelativePath(source,file.FullName));
            RejectLinks(target);
            if(File.Exists(target)){if(!await SameFile(file.FullName,target,ct))throw new InvalidDataException("У вибраній папці вже є інший файл: "+Path.GetFileName(target)+". Обери порожню папку.");}
            else required=checked(required+file.Length);
        }
        RequireSpace(destination,checked(required+32*1024*1024));
        var copies=new List<(string Source,string Target,long Size,DateTime Modified)>();long done=0;
        foreach(var file in files){
            ct.ThrowIfCancellationRequested();var target=Path.Combine(destination,Path.GetRelativePath(source,file.FullName));
            RejectLinks(target);
            Directory.CreateDirectory(Path.GetDirectoryName(target)!);
            var size=file.Length;var modified=file.LastWriteTimeUtc;
            if(!File.Exists(target)){
                var temp=target+".jarvis-move-"+Guid.NewGuid().ToString("N");
                try{
                    await using(var input=new FileStream(file.FullName,FileMode.Open,FileAccess.Read,FileShare.Read,262144,true))
                    await using(var output=new FileStream(temp,FileMode.CreateNew,FileAccess.Write,FileShare.None,262144,true)){
                        var buffer=new byte[262144];int read;var last=DateTime.MinValue;
                        while((read=await input.ReadAsync(buffer,ct))>0){await output.WriteAsync(buffer.AsMemory(0,read),ct);done+=read;if((DateTime.UtcNow-last).TotalMilliseconds>200){progress(file.Name,required>0?(double)done/required:1);last=DateTime.UtcNow;}}
                    }
                    if(!await SameFile(file.FullName,temp,ct))throw new IOException("Перевірка перенесеного файлу не пройшла: "+file.Name);
                    File.Move(temp,target);
                }finally{if(File.Exists(temp))File.Delete(temp);}
            }
            copies.Add((file.FullName,target,size,modified));
        }
        ct.ThrowIfCancellationRequested();commit();int retained=0;
        foreach(var copy in copies){
            try{
                var file=new FileInfo(copy.Source);
                if(file.Exists&&file.Length==copy.Size&&file.LastWriteTimeUtc==copy.Modified&&await SameFile(copy.Source,copy.Target,CancellationToken.None))File.Delete(copy.Source);
                else retained++;
            }catch(IOException){retained++;}catch(UnauthorizedAccessException){retained++;}
        }
        progress("Перенесення завершено",1);
        return retained;
    }
}
