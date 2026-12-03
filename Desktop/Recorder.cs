using System.Diagnostics;
using System.Runtime.InteropServices;

namespace Jarvis.Desktop;
// Explicitly activated recorder. Captures shortcuts/clicks, never ordinary typed characters.
public sealed class Recorder : IDisposable {
    [DllImport("user32.dll")] static extern IntPtr SetWindowsHookEx(int type,Hook callback,IntPtr module,uint thread);
    [DllImport("user32.dll")] static extern bool UnhookWindowsHookEx(IntPtr hook);
    [DllImport("user32.dll")] static extern IntPtr CallNextHookEx(IntPtr hook,int code,IntPtr w,IntPtr l);
    [DllImport("user32.dll")] static extern short GetAsyncKeyState(int key);
    delegate IntPtr Hook(int code,IntPtr w,IntPtr l);
    readonly Hook keyboard;IntPtr handle;DateTime last;
    readonly List<Step> steps=[];
    public bool Active=>handle!=IntPtr.Zero;
    public Recorder(){keyboard=Receive;}
    public void Start(){if(Active)return;steps.Clear();last=DateTime.UtcNow;handle=SetWindowsHookEx(13,keyboard,IntPtr.Zero,0);if(handle==IntPtr.Zero)throw new InvalidOperationException("Windows не дозволила запис комбінацій.");}
    IntPtr Receive(int code,IntPtr w,IntPtr l){
        if(code>=0&&w.ToInt32()==0x100&&Native.External(Native.GetForegroundWindow())&&steps.Count<12){
            var key=Marshal.ReadInt32(l);var flags=Marshal.ReadInt32(l,8);
            if((flags&0x10)==0&&key is >=0x30 and <=0x5a){
                var mods=new List<string>();if(GetAsyncKeyState(0x11)<0)mods.Add("Ctrl");if(GetAsyncKeyState(0x12)<0)mods.Add("Alt");if(GetAsyncKeyState(0x10)<0)mods.Add("Shift");if(GetAsyncKeyState(0x5b)<0)mods.Add("Win");
                if(mods.Contains("Ctrl")||mods.Contains("Alt")||mods.Contains("Win")){
                    if((DateTime.UtcNow-last).TotalMilliseconds>200){mods.Add(((char)key).ToString());steps.Add(new(){Type="shortcut",Value=string.Join("+",mods)});last=DateTime.UtcNow;}
                }
            }
        }
        return CallNextHookEx(handle,code,w,l);
    }
    public List<Step> Stop(){if(Active)UnhookWindowsHookEx(handle);handle=IntPtr.Zero;return steps.ToList();}
    public void Dispose()=>Stop();
}
