using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Net;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;
[assembly: AssemblyTitle("SCA 设计工作台 · 自配版")]
[assembly: AssemblyProduct("SCA 设计工作台 · 自配版")]
[assembly: AssemblyDescription("SimpleCAD 本地设计、核对和导出")]
[assembly: AssemblyVersion("1.17.0.0")]
[assembly: AssemblyFileVersion("1.17.0.0")]

static class Desktop
{
    public static readonly string Home = (Array.IndexOf(Environment.GetCommandLineArgs(),"--self-test")>=0 && !String.IsNullOrEmpty(Environment.GetEnvironmentVariable("SCA_TEAM_DIAGNOSTICS"))) ? Path.GetFullPath(Environment.GetEnvironmentVariable("SCA_TEAM_DIAGNOSTICS")) : Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"SCAStudio-API");
    static string Binaries;
    public static bool Check;
    static Mutex Single;
    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr hwnd);
    [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr hwnd, int n);
    [STAThread]
    static void Main(string[] args)
    {
        Check=Array.IndexOf(args,"--self-test")>=0;
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        try {
            Directory.CreateDirectory(Home);
            bool first;
            Single=new Mutex(true,@"Local\SCAStudio.Api.Desktop"+(Check?".Check":""),out first);
            if(!first){
                Process me=Process.GetCurrentProcess();
                foreach(var p in Process.GetProcessesByName(me.ProcessName)){
                    if(p.Id!=me.Id && p.MainWindowHandle!=IntPtr.Zero){ShowWindow(p.MainWindowHandle,9);SetForegroundWindow(p.MainWindowHandle);break;}
                }
                return;
            }
            Binaries=Path.Combine(Home,"app-"+Payload.App.Substring(0,14));
            AppDomain.CurrentDomain.AssemblyResolve+=delegate(object s,ResolveEventArgs e){
                string n=new AssemblyName(e.Name).Name;
                if(n!="Microsoft.Web.WebView2.Core" && n!="Microsoft.Web.WebView2.WinForms")return null;
                return Assembly.LoadFrom(Path.Combine(Binaries,n+".dll"));
            };
            Install("app",Payload.App,Binaries,null);
            Application.Run(new StudioForm(Binaries));
        } catch(Exception ex){Fail(ex);}
        finally {GC.KeepAlive(Single);}
    }
    public static void Fail(Exception ex){
        Environment.ExitCode=1;
        string message=ex.GetBaseException().Message;
        try{File.WriteAllText(Path.Combine(Home,Check?"self-test.txt":"startup-error.txt"),ex.ToString(),Encoding.UTF8);}catch{}
        if(!Check)MessageBox.Show("工作台启动失败。\n\n"+message+"\n\n请检查本机磁盘空间和 Edge WebView2 运行环境。","SCA 设计工作台",MessageBoxButtons.OK,MessageBoxIcon.Error);
    }
    public static void Install(string resource,string digest,string target,Action<int> update)
    {
        string marker=Path.Combine(target,"ready.sha256");
        if(File.Exists(marker) && File.ReadAllText(marker)==digest)return;
        string temp=target+".unpack-"+Guid.NewGuid().ToString("N").Substring(0,8);
        Directory.CreateDirectory(temp);
        try{
            using(var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream(resource)){
                using(var sha=SHA256.Create()){
                    string actual=BitConverter.ToString(sha.ComputeHash(stream)).Replace("-","").ToLowerInvariant();
                    if(actual!=digest)throw new InvalidDataException("应用资源不完整，请重新获取可执行文件。");
                }
                stream.Position=0;
                using(var package=new ZipArchive(stream,ZipArchiveMode.Read)){
                    var known=new HashSet<string>();
                    int num=0,last=-1,total=package.Entries.Count;
                    foreach(var file in package.Entries){
                        string path=Path.GetFullPath(Path.Combine(temp,file.FullName));
                        if(!path.StartsWith(temp+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase))throw new InvalidDataException();
                        string parent=Path.GetDirectoryName(path);
                        if(known.Add(parent))Directory.CreateDirectory(parent);
                        file.ExtractToFile(path);
                        int percent=++num*100/total;
                        if(last!=percent && update!=null){last=percent;update(percent);}
                    }
                }
            }
            File.WriteAllText(Path.Combine(temp,"ready.sha256"),digest);
            if(Directory.Exists(target)) throw new IOException("运行环境的校验信息有误，请检查 "+target);
            Directory.Move(temp,target);
        }finally{if(Directory.Exists(temp))Directory.Delete(temp,true);}
    }
}

sealed class StudioForm : Form
{
    readonly string app;
    readonly string py=Path.Combine(Desktop.Home,"python-"+Payload.Runtime.Substring(0,14));
    string data;
    string url;
    readonly string windowAccess=Guid.NewGuid().ToString("N")+Guid.NewGuid().ToString("N");
    readonly string testConfig=Path.Combine(Desktop.Home,"diagnostics-config",Guid.NewGuid().ToString("N"));
    Process service;
    IntPtr job;
    bool ready,exiting;
    Label loading,subtitle;
    System.Windows.Forms.Timer monitor;
    const string Title="SCA 设计工作台 · 自配版 1.17.0";
    public StudioForm(string basePath){
        app=basePath;
        Text=Title;
        Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        AutoScaleMode=AutoScaleMode.Dpi;
        var area=Screen.PrimaryScreen.WorkingArea;
        Size=new Size(Math.Min(1460,(int)(area.Width*.91)),Math.Min(960,(int)(area.Height*.91)));
        StartPosition=FormStartPosition.CenterScreen;
        MinimumSize=new Size(720,510);
        BackColor=Color.FromArgb(245,248,253);
        loading=new Label {AutoSize=false,Text="SCA  设计工作台",Height=64,ForeColor=Color.FromArgb(42,76,208),Font=new Font("Microsoft YaHei UI",21,FontStyle.Bold),TextAlign=ContentAlignment.MiddleCenter};
        subtitle=new Label {AutoSize=false,Text="正在启动本机工作台…",ForeColor=Color.FromArgb(79,98,129),Font=new Font("Microsoft YaHei UI",11),Height=45,TextAlign=ContentAlignment.MiddleCenter};
        Controls.Add(loading);Controls.Add(subtitle);
        Resize+=delegate{CenterText();};CenterText();
        if(Desktop.Check){ShowInTaskbar=false;Opacity=0;}
        Shown+=async delegate{try{await Launch();}catch(Exception ex){Desktop.Fail(ex);exiting=true;Close();}};
        FormClosed+=delegate{
            if(monitor!=null)monitor.Stop();
            if(job!=IntPtr.Zero) CloseHandle(job);
            else if(service!=null&&!service.HasExited)service.Kill();
            if(Desktop.Check){
                try{
                    string dir=Path.Combine(testConfig,"settings");
                    File.Delete(Path.Combine(dir,"providers.dat"));
                    Directory.Delete(dir,false);
                    Directory.Delete(testConfig,false);
                }catch(IOException){}catch(UnauthorizedAccessException){}
            }
        };
        FormClosing+=delegate(object sender,FormClosingEventArgs e){
            if(exiting||Desktop.Check||service==null||service.HasExited||!ready)return;
            if(Running()&&MessageBox.Show("仍有设计正在生成或建模。退出会停止本轮，已保存的版本会保留。","退出工作台？",MessageBoxButtons.OKCancel,MessageBoxIcon.Information,MessageBoxDefaultButton.Button2)==DialogResult.Cancel)e.Cancel=true;
        };
    }
    void CenterText(){
        loading.SetBounds(0,ClientSize.Height/2-72,ClientSize.Width,64);
        subtitle.SetBounds(0,ClientSize.Height/2-2,ClientSize.Width,45);
    }
    bool Running(){
        try{
            foreach(string path in Directory.GetDirectories(data)){
                var p=Path.Combine(path,"project.json");
                if(!File.Exists(p))continue;
                string json=File.ReadAllText(p);
                foreach(string s in new[]{"building","checking","exporting","modeling"})
                    if(json.Contains("\"stage\": \""+s+"\""))return true;
            }
        }catch{}
        return false;
    }
    static bool Available(string endpoint){
        try{
            var req=(HttpWebRequest)WebRequest.Create(endpoint+"/studio/status");
            req.Timeout=550;req.Proxy=null;req.KeepAlive=false;req.AllowAutoRedirect=false;
            using(var res=req.GetResponse())using(var r=new StreamReader(res.GetResponseStream())){
                var body=r.ReadToEnd();
                return body.Contains("\"studio\": true") && body.Contains("\"studio_release\": 1170") && body.Contains("\"edition\": \"api\"");
            }
        }catch{return false;}
    }
    async Task Launch(){
        data=Path.Combine(Desktop.Home,"designs");
        int port=18760;
        if(Desktop.Check){
            var tmp=new System.Net.Sockets.TcpListener(IPAddress.Loopback,0);tmp.Start();
            port=((IPEndPoint)tmp.LocalEndpoint).Port;tmp.Stop();
            data=Path.Combine(Desktop.Home,"diagnostics");
        }
        url="http://127.0.0.1:"+port;
        if(!await Task.Run(()=>Available(url))){
            await Task.Run(()=>Desktop.Install("python",Payload.Runtime,py,delegate(int pct){
                if(!IsDisposed)BeginInvoke((Action)(()=>subtitle.Text="首次启动，正在准备 SimpleCAD 运行环境　"+pct+"%"));
            }));
            if(IsDisposed)return;
            subtitle.Text="正在启动 SimpleCAD 与本机项目服务…";
            Directory.CreateDirectory(data);
            string unit=Path.Combine(app,"app");
            var info=new ProcessStartInfo(Path.Combine(py,"python.exe"),"-B -u studio.py"){
                WorkingDirectory=unit, UseShellExecute=false, CreateNoWindow=true, WindowStyle=ProcessWindowStyle.Hidden,
                RedirectStandardError=true, RedirectStandardOutput=true,StandardErrorEncoding=Encoding.UTF8
            };
            info.EnvironmentVariables.Remove("PYTHONPATH");
            info.EnvironmentVariables.Remove("PYTHONHOME");
            info.EnvironmentVariables.Remove("VIRTUAL_ENV");
            info.EnvironmentVariables["PYTHONNOUSERSITE"]="1";
            info.EnvironmentVariables["PYTHONUTF8"]="1";
            // Never inherit an API credential or an account-based model choice.
            var remove=new List<string>();
            foreach(string key in info.EnvironmentVariables.Keys)
                if(key.EndsWith("_API_KEY") || key.StartsWith("OPENAI_") || key.StartsWith("ANTHROPIC_")
                    || key.StartsWith("DEEPSEEK_") || key.StartsWith("CODEX_") || key=="SCA_STUDIO_MODEL")remove.Add(key);
            foreach(string key in remove)info.EnvironmentVariables.Remove(key);
            info.EnvironmentVariables["SCA_API_HOME"]=Desktop.Check ? testConfig : Desktop.Home;
            info.EnvironmentVariables["SCA_WINDOW_ACCESS"]=windowAccess;
            info.EnvironmentVariables["SCA_PROJECTS_DIR"]=data;
            info.EnvironmentVariables["SCA_STUDIO_PORT"]=port.ToString();
            service=new Process{StartInfo=info};
            var output=new StringBuilder();
            service.ErrorDataReceived+=delegate(object s,DataReceivedEventArgs a){if(a.Data!=null&&output.Length<4000)output.AppendLine(a.Data);};
            service.Start();
            job=Own(service);
            service.BeginErrorReadLine();
            service.BeginOutputReadLine();
            for(int i=0;i<130;i++){
                if(IsDisposed)return;
                if(service.HasExited)throw new Exception("无法启动本机服务。\n"+output.ToString());
                if(await Task.Run(()=>Available(url)))break;
                await Task.Delay(160);
            }
            if(!Available(url))throw new Exception("本地端口没有响应。"+url);
        }
        if(IsDisposed)return;
        await Browser();
        monitor=new System.Windows.Forms.Timer{Interval=3500};
        monitor.Tick+=delegate{
            if(service!=null && service.HasExited||service==null && !Available(url)){
                monitor.Stop();if(!exiting){exiting=true;Desktop.Fail(new Exception("本机服务已关闭。请重新打开应用。"));Close();}
            }
        };
        monitor.Start();
    }
    async Task Browser(){
        subtitle.Text="正在载入设计界面…";
        CoreWebView2Environment.SetLoaderDllFolderPath(app);
        string profile=Path.Combine(Desktop.Home,Desktop.Check?"TestView":"UserView");
        var env=await CoreWebView2Environment.CreateAsync(null,profile,null);
        var w=new WebView2{Dock=DockStyle.Fill,DefaultBackgroundColor=BackColor};
        Controls.Add(w);
        await w.EnsureCoreWebView2Async(env);
        w.AllowExternalDrop=true;
        var core=w.CoreWebView2;
        // Do not expose the window credential to script or any external request.
        string keyEndpoint=url+"/studio/provider-key";
        core.AddWebResourceRequestedFilter(keyEndpoint,CoreWebView2WebResourceContext.All);
        core.WebResourceRequested+=delegate(object sender,CoreWebView2WebResourceRequestedEventArgs args){
            if(service!=null && !service.HasExited && core.Source==url+"/" &&
               args.Request.Uri==keyEndpoint && args.Request.Method=="POST")
                args.Request.Headers.SetHeader("X-SCA-Window",windowAccess);
        };
        var voice=new VoiceInput(delegate(string text){
            if(!IsDisposed && !Disposing && core.Source==url+"/")core.PostWebMessageAsString(text);
        });
        core.WebMessageReceived+=delegate(object source,CoreWebView2WebMessageReceivedEventArgs a){
            if(a.Source!=url+"/" || core.Source!=url+"/")return;
            try{
                string message=a.TryGetWebMessageAsString();
                if(message=="sca:choose-folder"){
                    // Schedule the modal dialog after the WebView event has unwound.
                    BeginInvoke(new Action(delegate{
                        if(IsDisposed || core.Source!=url+"/")return;
                        using(var picker=new FolderBrowserDialog()){
                            picker.Description="选择工作区文件夹。放入「参考资料」的文本可供建模时读取。";
                            picker.ShowNewFolderButton=true;
                            string path=picker.ShowDialog(this)==DialogResult.OK?picker.SelectedPath:"";
                            if(!IsDisposed && core.Source==url+"/")core.PostWebMessageAsString("sca:folder:"+path);
                        }
                    }));
                }else voice.Command(message);
            }catch(ArgumentException){}
        };
        core.NavigationStarting+=delegate {voice.Dispose();};
        Deactivate+=delegate {voice.Dispose();};
        FormClosed+=delegate {voice.Dispose();};
        core.Settings.IsStatusBarEnabled=false;
        core.Settings.AreDevToolsEnabled=false;
        core.Settings.IsZoomControlEnabled=true;
        core.Settings.IsPasswordAutosaveEnabled=false;
        core.Settings.IsGeneralAutofillEnabled=false;
        core.NavigationStarting+=delegate(object sender,CoreWebView2NavigationStartingEventArgs a){
            if(!a.Uri.StartsWith(url+"/") && a.Uri!="about:blank" && !a.Uri.StartsWith("blob:"+url+"/"))a.Cancel=true;
        };
        core.NewWindowRequested+=delegate(object sender,CoreWebView2NewWindowRequestedEventArgs a){
            a.Handled=true;Uri dst;
            if(Uri.TryCreate(a.Uri,UriKind.Absolute,out dst) && a.IsUserInitiated &&
                  ((dst.Scheme=="http" && dst.Host=="127.0.0.1") || dst.AbsoluteUri=="https://platform.deepseek.com/api_keys"))
                Process.Start(new ProcessStartInfo(dst.AbsoluteUri){UseShellExecute=true});
        };
        core.DownloadStarting+=delegate(object sender,CoreWebView2DownloadStartingEventArgs a){
            var defer=a.GetDeferral();
            BeginInvoke((Action)delegate{
                try{
                    using(var dialog=new SaveFileDialog()){
                        dialog.Title="保存设计文件";
                        dialog.FileName=Path.GetFileName(a.ResultFilePath);
                        dialog.Filter=dialog.FileName.EndsWith(".step",StringComparison.OrdinalIgnoreCase)?"STEP 实体|*.step":dialog.FileName.EndsWith(".svg",StringComparison.OrdinalIgnoreCase)?"参考线稿|*.svg":"设计包|*.zip";
                        dialog.OverwritePrompt=true;
                        if(dialog.ShowDialog(this)==DialogResult.OK){a.ResultFilePath=dialog.FileName;a.Handled=true;}
                        else a.Cancel=true;
                    }
                }finally{defer.Complete();}
            });
        };
        var loaded=new TaskCompletionSource<bool>();
        core.NavigationCompleted+=delegate(object sender,CoreWebView2NavigationCompletedEventArgs a){loaded.TrySetResult(a.IsSuccess);};
        core.Navigate(url+"/");
        if(await Task.WhenAny(loaded.Task,Task.Delay(20000))!=loaded.Task || !await loaded.Task)throw new Exception("无法加载 "+url);
        loading.Visible=subtitle.Visible=false;
        w.BringToFront();w.Focus();ready=true;
        if(Desktop.Check){
            string status=null;
            for(int i=0;i<80;i++){
                status=await core.ExecuteScriptAsync("typeof assemblyPlayer !== 'undefined' && document.getElementById('tryAssembly') && typeof gallery !== 'undefined' && document.getElementById('galleryNav') && typeof shelf !== 'undefined' && document.getElementById('shelfGroups') && document.querySelector('#shelfGroups [aria-current=page]') && typeof partBar !== 'undefined' && document.getElementById('partNav') && typeof surface !== 'undefined' && typeof speechBar !== 'undefined' && typeof roadmap !== 'undefined' && typeof findings !== 'undefined' && document.getElementById('roadPanel') && typeof tuner !== 'undefined' && typeof makePreviewView === 'function' && document.getElementById('message') && document.getElementById('library') && document.getElementById('messageLog') && document.getElementById('knowledge') && document.getElementById('view').getContext('webgl2') && typeof providerUI !== 'undefined' && document.getElementById('providerTrigger').dataset.ready === 'false' && document.getElementById('account').textContent");
                if(status!=null&&status.Contains("设置密钥"))break;
                await Task.Delay(300);
            }
            if(status==null||!status.Contains("设置密钥"))throw new Exception("请检查模型设置、界面或 WebGL。"+status);
            await core.ExecuteScriptAsync("document.getElementById('providerTrigger').click()");
            for(int i=0;i<40;i++){
                status=await core.ExecuteScriptAsync("document.getElementById('providerDialog').open && document.getElementById('psmodel').value === 'deepseek-flash' && document.getElementById('pskey').type === 'password' && !document.getElementById('pskey').value");
                if(status=="true")break;
                await Task.Delay(100);
            }
            if(status!="true")throw new Exception("默认供应商或密钥设置页面不可用。");
            string checkScript=@"(() => {
              const node=id=>document.getElementById(id);
              const click=id=>node(id).click();
              const waitFor=async(ready,step)=>{
                for(let i=0;i<80;i++){
                  if(ready())return;
                  await new Promise(resolve=>setTimeout(resolve,75))
                }
                throw Error(step)
              };
              window.scaCheck='pending';
              (async()=>{
                if(!node('psformat')||node('psformat').value!=='chat'||!node('psurl').textContent.endsWith('/chat/completions'))throw Error('format');
                const fixture='local-self-check-'+crypto.randomUUID();
                node('pskey').value=fixture;node('pskey').dispatchEvent(new Event('input',{bubbles:true}));
                click('psReveal');
                if(node('pskey').type!=='text'||node('pskey').value!==fixture)throw Error('editing');
                click('psSave');
                await waitFor(()=>!node('providerDialog').open&&node('providerTrigger').dataset.ready==='true','save');
                click('providerTrigger');
                await waitFor(()=>node('providerDialog').open&&node('pskey').placeholder.endsWith(fixture.slice(-4)),'readback');
                if(node('pskey').value||JSON.stringify(info).includes(fixture))throw Error('redaction');
                click('psReveal');
                await waitFor(()=>node('pskey').readOnly&&node('pskey').value===fixture&&node('pskey').type==='text','saved-display');
                click('psReveal');
                if(node('pskey').value||node('pskey').type!=='password')throw Error('conceal');
                click('psRemove');click('psRemove');
                await waitFor(()=>!node('providerDialog').open&&node('providerTrigger').dataset.ready==='false','clear');
                window.scaCheck='passed'
              })().catch(e=>{window.scaCheck=['format','editing','save','readback','redaction','saved-display','conceal','clear'].includes(e.message)?e.message:'error'})
            })()";
            await core.ExecuteScriptAsync(checkScript);
            for(int i=0;i<140;i++){
                status=await core.ExecuteScriptAsync("window.scaCheck");
                if(status!="\"pending\"")break;
                await Task.Delay(100);
            }
            if(status!="\"passed\"")throw new Exception("模型设置回读检查未通过。"+status);
            File.WriteAllText(Path.Combine(Desktop.Home,"self-test.txt"),"1.17.0 API-only UI OK, WebGL2 OK, format, save, readback, reveal, conceal and removal OK\n"+py+"\n"+app,Encoding.UTF8);
            exiting=true;BeginInvoke((Action)Close);
        }
    }
    // Only children of a server started by this window are bound to its lifetime.
    [DllImport("kernel32.dll",CharSet=CharSet.Unicode)] static extern IntPtr CreateJobObject(IntPtr attr,string name);
    [DllImport("kernel32.dll")] static extern bool SetInformationJobObject(IntPtr job,int info,IntPtr ptr,uint len);
    [DllImport("kernel32.dll")] static extern bool AssignProcessToJobObject(IntPtr job,IntPtr proc);
    [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr obj);
    static IntPtr Own(Process p){
        IntPtr h=CreateJobObject(IntPtr.Zero,null);
        if(h==IntPtr.Zero)return IntPtr.Zero;
        // JOBOBJECT_EXTENDED_LIMIT_INFORMATION, Windows x64. LimitFlags = KILL_ON_JOB_CLOSE.
        byte[] bytes=new byte[144];BitConverter.GetBytes((uint)0x2000).CopyTo(bytes,16);
        var mem=Marshal.AllocHGlobal(bytes.Length);
        try{
            Marshal.Copy(bytes,0,mem,bytes.Length);
            if(SetInformationJobObject(h,9,mem,(uint)bytes.Length)&&AssignProcessToJobObject(h,p.Handle))return h;
            CloseHandle(h);return IntPtr.Zero;
        }finally{Marshal.FreeHGlobal(mem);}
    }
}
