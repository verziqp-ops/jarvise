using System.Windows;
using System.Windows.Threading;
using System.Text.Json;
using System.Windows.Interop;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.Wpf;
using Forms=System.Windows.Forms;

namespace Jarvis.Desktop;
public sealed class App : Application {
    [STAThread] public static void Main(){
        using var singleton=new Mutex(true,"Local\\JarvisAssistant2",out var first);
        if(!first){MessageBox.Show("Jarvis уже працює. Відкрий його значок біля годинника.","Jarvis");return;}
        var app=new App{ShutdownMode=ShutdownMode.OnExplicitShutdown};
        app.DispatcherUnhandledException+=(_,e)=>{MessageBox.Show(e.Exception.Message,"Jarvis");e.Handled=true;};
        app.Startup+=async(_,_)=>{try{var controller=new Controller(app);await controller.Initialize();}catch(Exception e){MessageBox.Show("Jarvis не зміг запуститися.\n"+e.Message+"\nПеревір наявність Microsoft Edge WebView2 Runtime.","Jarvis");app.Shutdown();}};
        app.Run();
    }
}
public sealed class Shell : Window {
    readonly Controller controller;readonly bool overlay;readonly bool companion;
    public WebView2 Browser {get;}=new();
    public bool Ready {get;private set;}
    public Shell(Controller owner,bool mini,bool avatar=false){
        companion=avatar;
        controller=owner;overlay=mini;Title="Jarvis Assistant";Width=mini?390:1040;Height=mini?96:Math.Min(820,SystemParameters.WorkArea.Height-40);MinWidth=mini?70:790;MinHeight=mini?50:560;
        WindowStyle=WindowStyle.None;ResizeMode=mini?ResizeMode.NoResize:ResizeMode.CanResize;ShowActivated=!mini;ShowInTaskbar=!mini;Topmost=mini;
        Background=new System.Windows.Media.SolidColorBrush(System.Windows.Media.Color.FromRgb(15,17,25));Content=Browser;
        if(!mini)WindowStartupLocation=WindowStartupLocation.CenterScreen;
        SourceInitialized+=(_,_)=>Native.Round(this);
        if(mini&&!avatar){
            SizeChanged+=(_,_)=>ClipPanel();
            DpiChanged+=(_,_)=>Dispatcher.BeginInvoke(new Action(ClipPanel));
            Loaded+=(_,_)=>ClipPanel();
        }
        Closing+=(_,e)=>{if(!controller.Quitting){e.Cancel=true;Hide();}};
    }
    [System.Runtime.InteropServices.DllImport("gdi32.dll")]
    static extern IntPtr CreateRoundRectRgn(int left,int top,int right,int bottom,int width,int height);
    [System.Runtime.InteropServices.DllImport("gdi32.dll")]
    static extern bool DeleteObject(IntPtr handle);
    [System.Runtime.InteropServices.DllImport("user32.dll")]
    static extern int SetWindowRgn(IntPtr window,IntPtr region,bool redraw);
    void ClipPanel(){
        var handle=new WindowInteropHelper(this).Handle;
        if(handle==IntPtr.Zero||ActualWidth<1||ActualHeight<1)return;
        var dpi=System.Windows.Media.VisualTreeHelper.GetDpi(this);
        var region=CreateRoundRectRgn(0,0,(int)Math.Ceiling(ActualWidth*dpi.DpiScaleX),
            (int)Math.Ceiling(ActualHeight*dpi.DpiScaleY),(int)Math.Round(32*dpi.DpiScaleX),(int)Math.Round(32*dpi.DpiScaleY));
        if(region!=IntPtr.Zero&&SetWindowRgn(handle,region,true)==0)DeleteObject(region);
    }
    public async Task Initialize(CoreWebView2Environment environment){
        await Browser.EnsureCoreWebView2Async(environment);
        var core=Browser.CoreWebView2;
        core.Settings.AreDevToolsEnabled=false;core.Settings.AreDefaultContextMenusEnabled=false;core.Settings.IsStatusBarEnabled=false;core.Settings.IsZoomControlEnabled=false;core.Settings.AreHostObjectsAllowed=false;
        Directory.CreateDirectory(controller.AssetFolder);core.SetVirtualHostNameToFolderMapping("assets.jarvis.local",controller.AssetFolder,CoreWebView2HostResourceAccessKind.DenyCors);
        core.SetVirtualHostNameToFolderMapping("jarvis.local",Path.Combine(AppContext.BaseDirectory,"wwwroot"),CoreWebView2HostResourceAccessKind.DenyCors);
        core.NavigationStarting+=(_,e)=>{if(!e.Uri.StartsWith("https://jarvis.local/",StringComparison.Ordinal))e.Cancel=true;};
        core.NewWindowRequested+=(_,e)=>e.Handled=true;
        core.PermissionRequested+=(_,e)=>e.State=CoreWebView2PermissionState.Deny;
        core.DownloadStarting+=(_,e)=>e.Cancel=true;
        core.WebMessageReceived+=async(_,e)=>{
            if(!e.Source.StartsWith("https://jarvis.local/",StringComparison.Ordinal))return;
            string? id=null;try{using var doc=JsonDocument.Parse(e.WebMessageAsJson);var root=doc.RootElement;id=root.GetProperty("id").GetString();var result=await controller.Handle(root.GetProperty("method").GetString()!,root.GetProperty("args"),this);core.PostWebMessageAsJson(Json.Encode(new{id,result}));}
            catch(Exception error){core.PostWebMessageAsJson(Json.Encode(new{id,error=error.Message}));}
        };
        core.NavigationCompleted+=(_,_)=>{Ready=true;controller.Publish();};
        core.Navigate("https://jarvis.local/index.html"+(companion?"#avatar":overlay?"#overlay":""));
    }
    public void SendLevel(double level){if(Ready)Browser.CoreWebView2.PostWebMessageAsJson(Json.Encode(new{@event="level",data=level}));}
    public void Send(object data){if(Ready)Browser.CoreWebView2.PostWebMessageAsJson(Json.Encode(new{ @event="state",data}));}
}
