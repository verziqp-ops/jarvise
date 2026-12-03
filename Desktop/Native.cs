using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Interop;
using System.Windows.Media;
using Microsoft.VisualBasic.FileIO;
using Drawing=System.Drawing;
using Forms=System.Windows.Forms;

namespace Jarvis.Desktop;
public static class Native {
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hwnd);
    [DllImport("user32.dll")] public static extern bool IsWindow(IntPtr hwnd);
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hwnd,out uint process);
    [DllImport("user32.dll")] public static extern bool RegisterHotKey(IntPtr hwnd,int id,uint mod,uint key);
    [DllImport("user32.dll")] public static extern bool UnregisterHotKey(IntPtr hwnd,int id);
    [DllImport("user32.dll")] static extern void keybd_event(byte key,byte scan,uint flags,UIntPtr extra);
    [DllImport("user32.dll")] static extern void mouse_event(uint flags,int dx,int dy,uint data,UIntPtr extra);
    [DllImport("user32.dll")] static extern short GetAsyncKeyState(int key);
    [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr hwnd,out RECT rect);
    [DllImport("user32.dll")] static extern bool MoveWindow(IntPtr hwnd,int x,int y,int width,int height,bool repaint);
    [DllImport("user32.dll")] static extern bool EnumWindows(EnumCallback callback,IntPtr param);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr hwnd);
    delegate bool EnumCallback(IntPtr hwnd,IntPtr param);
    [DllImport("user32.dll",EntryPoint="GetWindowLongW")] static extern int GetWindowLong(IntPtr hwnd,int index);
    [DllImport("user32.dll",EntryPoint="SetWindowLongW")] static extern int SetWindowLong(IntPtr hwnd,int index,int value);
    [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr hwnd,int attribute,ref int value,int size);
    [StructLayout(LayoutKind.Sequential)] struct RECT{public int Left,Top,Right,Bottom;}
    public static void Round(Window window){var value=2;DwmSetWindowAttribute(new WindowInteropHelper(window).Handle,33,ref value,4);}
    public static bool External(IntPtr target){GetWindowThreadProcessId(target,out var pid);return target!=IntPtr.Zero&&pid!=Environment.ProcessId&&IsWindow(target);}
    public static void Stop(){foreach(var key in new byte[]{0x10,0x11,0x12,0x5b,0x57,0x41,0x53,0x44})keybd_event(key,0,2,UIntPtr.Zero);}
    public static void Shortcut(string value){var(mod,key)=Rules.ParseHotkey(value);var pressed=new List<byte>();try{foreach(var pair in new[]{(2u,(byte)0x11),(1u,(byte)0x12),(4u,(byte)0x10),(8u,(byte)0x5b)})if((mod&pair.Item1)!=0){keybd_event(pair.Item2,0,0,UIntPtr.Zero);pressed.Add(pair.Item2);}keybd_event((byte)key,0,0,UIntPtr.Zero);pressed.Add((byte)key);}finally{foreach(var k in pressed.AsEnumerable().Reverse())keybd_event(k,0,2,UIntPtr.Zero);}}
    public static void Open(string value){Process.Start(new ProcessStartInfo(value){UseShellExecute=true});}
    public static void App(string value){
        var name=value.ToLowerInvariant().Trim();var known=name switch{"calculator"=>"calc.exe","notepad"=>"notepad.exe","explorer"=>"explorer.exe","settings"=>"ms-settings:","discord"=>"discord://","chatgpt"=>"https://chatgpt.com/","viber"=>"viber://","steam"=>"steam://open/main","spotify"=>"spotify:",_=>""};
        if(name=="viber"){var exe=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Viber","Viber.exe");if(File.Exists(exe)){Open(exe);return;}}
        if(known.Length>0){Open(known);return;}
        if(name.Length<2||name.IndexOfAny(['\\','/',':','"'])>=0)throw new InvalidOperationException("Вкажи назву встановленої програми.");
        foreach(var folder in new[]{Environment.GetFolderPath(Environment.SpecialFolder.StartMenu),Environment.GetFolderPath(Environment.SpecialFolder.CommonStartMenu)}){
            if(!Directory.Exists(folder))continue;var links=Directory.EnumerateFiles(folder,"*.lnk",System.IO.SearchOption.AllDirectories).Where(f=>Path.GetFileNameWithoutExtension(f).Contains(name=="vscode"?"Visual Studio Code":name,StringComparison.OrdinalIgnoreCase)).ToArray();
            if(links.Length==1){Open(links[0]);return;}
            if(links.Length>1)throw new InvalidOperationException("Знайдено кілька програм: "+string.Join(", ",links.Select(Path.GetFileNameWithoutExtension)));
        }
        throw new InvalidOperationException("Програму не знайдено в меню Пуск: "+value);
    }
    public static async Task<string[]> Find(string query,CancellationToken ct){
        if(string.IsNullOrWhiteSpace(query))throw new InvalidOperationException("Вкажи назву файлу.");
        return await Task.Run(()=>{var result=new List<string>();var dirs=new Queue<string>();dirs.Enqueue(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile));var until=DateTime.UtcNow.AddSeconds(12);
            while(dirs.Count>0&&result.Count<25&&DateTime.UtcNow<until){ct.ThrowIfCancellationRequested();var dir=dirs.Dequeue();try{foreach(var file in Directory.EnumerateFiles(dir)){if(Path.GetFileName(file).Contains(query,StringComparison.OrdinalIgnoreCase))result.Add(file);if(result.Count>=25)break;}foreach(var sub in Directory.EnumerateDirectories(dir)){var info=new DirectoryInfo(sub);if(info.Name is "AppData" or "node_modules"||info.Name.StartsWith('.')||(info.Attributes&FileAttributes.ReparsePoint)!=0)continue;dirs.Enqueue(sub);}}catch(UnauthorizedAccessException){}catch(IOException){}}
            return result.ToArray();},ct);
    }
    public static (long Size,DateTime Time) Identity(string value){var path=Rules.UserFile(value,Environment.GetFolderPath(Environment.SpecialFolder.UserProfile));var f=new FileInfo(path);return(f.Length,f.LastWriteTimeUtc);}
    public static async Task<string> Execute(Step step,IntPtr target,CancellationToken ct,(long Size,DateTime Time)? fingerprint=null){
        Rules.Validate(step);ct.ThrowIfCancellationRequested();
        switch(step.Type){
            case "open_app":App(step.Value);return "Запит на відкриття надіслано Windows.";
            case "search":Open((step.Extra=="youtube"?"https://www.youtube.com/results?search_query=":"https://www.google.com/search?q=")+Uri.EscapeDataString(step.Value));return "Пошук відкрито.";
            case "find":return Json.Encode(new{matches=await Find(step.Value,ct)});
            case "open_file":case "reveal":case "trash":{
                var path=Rules.UserFile(step.Value,Environment.GetFolderPath(Environment.SpecialFolder.UserProfile));
                if(step.Type=="trash"){if(fingerprint!=Identity(path))throw new InvalidOperationException("Файл змінився після підтвердження.");FileSystem.DeleteFile(path,UIOption.OnlyErrorDialogs,RecycleOption.SendToRecycleBin);return "Файл переміщено в кошик.";}
                if(step.Type=="reveal"){var info=new ProcessStartInfo("explorer.exe"){UseShellExecute=false};info.ArgumentList.Add("/select,"+path);Process.Start(info);return "Файл показано у Провіднику.";}
                if(!new[]{".txt",".md",".pdf",".docx",".xlsx",".pptx",".png",".jpg",".jpeg",".webp",".mp4",".mkv",".mp3",".wav",".csv",".odt"}.Contains(Path.GetExtension(path).ToLowerInvariant()))throw new InvalidOperationException("Цей тип файлу можна показати у Провіднику.");
                Open(path);return "Запит на відкриття файлу надіслано.";
            }
            case "media":if(step.Value=="desktop"){Shortcut("Win+D");return "Робочий стіл.";}var media=step.Value switch{"up"=>0xaf,"down"=>0xae,"play"=>0xb3,"next"=>0xb0,"prev"=>0xb1,_=>throw new InvalidOperationException("Unknown media key")};keybd_event((byte)media,0,0,UIntPtr.Zero);keybd_event((byte)media,0,2,UIntPtr.Zero);return "Медіакоманду надіслано.";
            case "wait":await Task.Delay(TimeSpan.FromSeconds(Math.Min(30,step.Seconds)),ct);return "Готово.";
            case "highlight":Highlight(target,step.Value);return "Підсвічено на 5 секунд.";
            case "screen_text":return ScreenText(target);
            case "click_text":InvokeText(target,step.Value);return "Елемент активовано. Перевір екран перед наступною дією.";
        }
        if(!new[]{"type_text","shortcut","key","mouse","click","scroll"}.Contains(step.Type))throw new InvalidOperationException("Unsupported native action");
        if(!External(target))throw new InvalidOperationException("Спочатку активуй програму, якою потрібно керувати.");
        SetForegroundWindow(target);await Task.Delay(150,ct);
        if(GetForegroundWindow()!=target)throw new InvalidOperationException("Windows не дозволила активувати цільове вікно. Відкрий його й повтори команду голосом.");
        switch(step.Type){
            case "type_text":{
                var previous=System.Windows.Clipboard.ContainsText()?System.Windows.Clipboard.GetText():null;
                System.Windows.Clipboard.SetText(step.Value);try{Shortcut("Ctrl+V");await Task.Delay(200,ct);}finally{if(System.Windows.Clipboard.ContainsText()&&System.Windows.Clipboard.GetText()==step.Value){if(previous!=null)System.Windows.Clipboard.SetText(previous);else System.Windows.Clipboard.Clear();}}break;
            }
            case "shortcut":Shortcut(step.Value);break;
            case "key":{
                var(_,key)=Rules.ParseHotkey(step.Value);keybd_event((byte)key,0,0,UIntPtr.Zero);
                try{var until=DateTime.UtcNow.AddSeconds(step.Seconds);while(DateTime.UtcNow<until&&GetForegroundWindow()==target)await Task.Delay(20,ct);}finally{keybd_event((byte)key,0,2,UIntPtr.Zero);}break;
            }
            case "mouse":mouse_event(1,int.Parse(step.Value),int.Parse(step.Extra),0,UIntPtr.Zero);break;
            case "click":mouse_event(step.Value=="left"?2u:8u,0,0,0,UIntPtr.Zero);mouse_event(step.Value=="left"?4u:16u,0,0,0,UIntPtr.Zero);break;
            case "scroll":mouse_event(0x0800,0,0,unchecked((uint)(int.Parse(step.Value)*120)),UIntPtr.Zero);break;
        }
        return "Введення надіслано цільовому вікну.";
    }
    static IEnumerable<AutomationElement> Elements(IntPtr target){
        if(!External(target))yield break;
        var root=AutomationElement.FromHandle(target);var walker=TreeWalker.ControlViewWalker;var queue=new Queue<AutomationElement>();queue.Enqueue(root);int count=0;
        while(queue.Count>0&&count++<500){var node=queue.Dequeue();yield return node;var child=walker.GetFirstChild(node);int siblings=0;while(child!=null&&siblings++<100){queue.Enqueue(child);child=walker.GetNextSibling(child);}}
    }
    static string ElementId(AutomationElement element)=>"#"+string.Join("-",element.GetRuntimeId());
    static AutomationElement Match(IntPtr target,string label){
        var matches=Elements(target).Where(e=>!e.Current.IsOffscreen&&(label.StartsWith('#')?ElementId(e)==label:e.Current.Name.Equals(label,StringComparison.OrdinalIgnoreCase))).Take(3).ToArray();
        if(matches.Length==0&&!label.StartsWith('#'))matches=Elements(target).Where(e=>!e.Current.IsOffscreen&&e.Current.Name.Contains(label,StringComparison.OrdinalIgnoreCase)).Take(3).ToArray();
        if(matches.Length!=1)throw new InvalidOperationException(matches.Length==0?"Видимий елемент не знайдено.":"Знайдено кілька елементів. Уточни назву або ID.");
        return matches[0];
    }
    public static void InvokeText(IntPtr target,string label){
        var element=Match(target,label);
        if(!element.Current.IsEnabled)throw new InvalidOperationException("Елемент вимкнений.");
        if(element.TryGetCurrentPattern(InvokePattern.Pattern,out var invoke))((InvokePattern)invoke).Invoke();
        else if(element.TryGetCurrentPattern(SelectionItemPattern.Pattern,out var select))((SelectionItemPattern)select).Select();
        else if(element.TryGetCurrentPattern(TogglePattern.Pattern,out var toggle))((TogglePattern)toggle).Toggle();
        else throw new InvalidOperationException("Цей елемент не підтримує безпечне натискання через Windows.");
    }
    public static string ScreenText(IntPtr target){
        try{
            var elements=Elements(target).Where(e=>!e.Current.IsOffscreen&&!e.Current.IsPassword).ToArray();
            var names=string.Join("\n",elements.Where(e=>!string.IsNullOrWhiteSpace(e.Current.Name)).Take(180).Select(e=>ElementId(e)+" | "+e.Current.ControlType.ProgrammaticName+" | "+e.Current.Name));
            var document=elements.FirstOrDefault(e=>e.Current.ControlType==ControlType.Document&&e.TryGetCurrentPattern(TextPattern.Pattern,out _));
            if(document!=null&&document.TryGetCurrentPattern(TextPattern.Pattern,out var pattern))names+="\nDOCUMENT TEXT:\n"+((TextPattern)pattern).DocumentRange.GetText(12000);
            return names;
        }catch(Exception e){return "Screen text unavailable: "+e.Message;}
    }
    public static string ApplicationName(IntPtr target){try{GetWindowThreadProcessId(target,out var pid);return Process.GetProcessById((int)pid).ProcessName;}catch{return "";}}
    public record WindowPosition(long Handle,int Process,int X,int Y,int Width,int Height);
    public static List<WindowPosition> CaptureSession(){
        var windows=new List<WindowPosition>();EnumWindows((handle,_)=>{if(External(handle)&&IsWindowVisible(handle)&&GetWindowRect(handle,out var rect)&&rect.Right>rect.Left&&rect.Bottom>rect.Top){GetWindowThreadProcessId(handle,out var pid);windows.Add(new(handle.ToInt64(),(int)pid,rect.Left,rect.Top,rect.Right-rect.Left,rect.Bottom-rect.Top));}return true;},IntPtr.Zero);return windows;
    }
    public static string RestoreSession(List<WindowPosition> windows){int count=0;foreach(var w in windows){var handle=new IntPtr(w.Handle);GetWindowThreadProcessId(handle,out var pid);if(!External(handle)||pid!=w.Process)continue;if(MoveWindow(handle,w.X,w.Y,w.Width,w.Height,true))count++;}return $"Відновлено розташування {count} наявних вікон.";}
    public static string Screenshot(IntPtr target){
        if(!External(target)||!GetWindowRect(target,out var r))throw new InvalidOperationException("Немає активного вікна для знімка.");
        var bounds=Drawing.Rectangle.Intersect(new Drawing.Rectangle(r.Left,r.Top,r.Right-r.Left,r.Bottom-r.Top),Forms.SystemInformation.VirtualScreen);
        if(bounds.Width<=0||bounds.Height<=0)throw new InvalidOperationException("Вікно поза екраном.");
        using var source=new Drawing.Bitmap(bounds.Width,bounds.Height);using(var g=Drawing.Graphics.FromImage(source))g.CopyFromScreen(bounds.Location,Drawing.Point.Empty,bounds.Size);
        var scale=Math.Min(1,1280.0/source.Width);using var resized=new Drawing.Bitmap(source,new Drawing.Size((int)(source.Width*scale),(int)(source.Height*scale)));using var stream=new MemoryStream();resized.Save(stream,Drawing.Imaging.ImageFormat.Jpeg);return Convert.ToBase64String(stream.ToArray());
    }
    public static void Highlight(IntPtr target,string label){
        Rect box;
        try{box=Match(target,label).Current.BoundingRectangle;}
        catch(InvalidOperationException){
            System.Windows.Automation.Text.TextPatternRange? found=null;
            foreach(var document in Elements(target).Where(e=>!e.Current.IsPassword&&e.Current.ControlType==ControlType.Document)){
                if(!document.TryGetCurrentPattern(TextPattern.Pattern,out var pattern))continue;
                var range=((TextPattern)pattern).DocumentRange.FindText(label,false,true);if(range!=null){if(found!=null)throw new InvalidOperationException("Є кілька збігів у документі.");found=range;}
            }
            if(found==null)throw new InvalidOperationException("Текст не знайдено в доступному документі.");
            found.ScrollIntoView(true);var rectangles=found.GetBoundingRectangles();
            if(rectangles.Length<1)throw new InvalidOperationException("Текст не став видимим. Прокрути документ.");
            box=rectangles[0];
        }
        if(box.IsEmpty||box.Width<1)throw new InvalidOperationException("Елемент без видимих меж.");
        var virtualScreen=Forms.SystemInformation.VirtualScreen;
        var window=new Window{WindowStyle=WindowStyle.None,ResizeMode=ResizeMode.NoResize,AllowsTransparency=true,Background=Brushes.Transparent,Topmost=true,ShowInTaskbar=false,ShowActivated=false};
        window.SourceInitialized+=(_,_)=>{var handle=new WindowInteropHelper(window).Handle;SetWindowLong(handle,-20,GetWindowLong(handle,-20)|0x20|0x08000000);};
        window.Show();var dpi=VisualTreeHelper.GetDpi(window);window.Left=virtualScreen.Left/dpi.DpiScaleX;window.Top=virtualScreen.Top/dpi.DpiScaleY;window.Width=virtualScreen.Width/dpi.DpiScaleX;window.Height=virtualScreen.Height/dpi.DpiScaleY;
        var geometry=new GeometryGroup{FillRule=FillRule.EvenOdd};geometry.Children.Add(new RectangleGeometry(new Rect(0,0,window.Width,window.Height)));geometry.Children.Add(new RectangleGeometry(new Rect((box.Left-virtualScreen.Left)/dpi.DpiScaleX-4,(box.Top-virtualScreen.Top)/dpi.DpiScaleY-4,(box.Width+8)/dpi.DpiScaleX,(box.Height+8)/dpi.DpiScaleY),6,6));
        window.Content=new System.Windows.Shapes.Path{Data=geometry,Fill=new SolidColorBrush(Color.FromArgb(175,0,0,0))};
        var until=DateTime.UtcNow.AddSeconds(5);var timer=new System.Windows.Threading.DispatcherTimer{Interval=TimeSpan.FromMilliseconds(50)};timer.Tick+=(_,_)=>{if(DateTime.UtcNow>=until||GetAsyncKeyState(27)<0){timer.Stop();window.Close();}};timer.Start();
    }
}
