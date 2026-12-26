using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Threading;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Markup;
using System.Windows.Media;
using System.Web.Script.Serialization;
using Forms = System.Windows.Forms;
using IOPath = System.IO.Path;

class Assistant {
    const string Repo="https://github.com/MengStar-L/OnePlusPadPro-Armada";
    static readonly string Home=Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
    static readonly string Here=AppDomain.CurrentDomain.BaseDirectory;
    static readonly string[] Keys={"game-touch","keyboard","gesture","controls","mtp","ssh"};
    static readonly string[] Boxes={"Touch","Keyboard","Gesture","Controls","Mtp","Ssh"};
    static readonly JavaScriptSerializer Json=new JavaScriptSerializer();
    static readonly Assembly App=Assembly.GetExecutingAssembly();
    Window w;
    string work=IOPath.Combine(Home,"OPD-Armada"), source="", folder="";
    bool apps, busy, ended, writing, smoke;
    Button B(string n){return (Button)w.FindName(n);}
    TextBlock T(string n){return (TextBlock)w.FindName(n);}
    TextBox X(string n){return (TextBox)w.FindName(n);}
    CheckBox C(string n){return (CheckBox)w.FindName(n);}
    UIElement U(string n){return (UIElement)w.FindName(n);}
    static Brush Color(string s){return (Brush)new BrushConverter().ConvertFrom(s);}
    static void Visit(string link){ Process.Start(new ProcessStartInfo(link){UseShellExecute=true}); }

    static string Detect(string path){
        if(String.IsNullOrWhiteSpace(path))return "";
        foreach(string id in new[]{"13eb708bbb65","07ea51fc9cd8","77f2f22ff4f9"}){
            bool remote=id.StartsWith("77");
            string version=(remote?"7.3.0-g":"7.4.0-g")+id;
            string name="caihong-armada-rootfs-"+version+".ext4.sparse.img.zst.part-0";
            if(File.Exists(IOPath.Combine(path,"caihong-boot-linux-"+version+".img")) &&
                Enumerable.Range(0,remote?3:4).All(i=>File.Exists(IOPath.Combine(path,name+i))))
                return remote?"v0.2  ·  Linux 7.3 实验版":id.StartsWith("13")?"#53  ·  实机版本":"#54  ·  实验版本，未实机验证";
        }
        return "";
    }
    void Pick(string root){
        source=root;
        if(root!="")foreach(string suffix in new[]{"","inputs","ci53","ci54",@"offline\images\ci53",@"offline\images\ci54"}){
            string path=IOPath.Combine(root,suffix);
            if(Detect(path)!=""){source=path; break;}
        }
        string ver=Detect(source);
        X("Source").Text=source=="" ? "自动下载  ·  Armada OS v0.2（Linux 7.3 实验版）" : source;
        U("Auto").Visibility=source==""?Visibility.Collapsed:Visibility.Visible;
        U("GetImage").Visibility=source==""?Visibility.Visible:Visibility.Collapsed;
        T("Found").Text=source==""?"来自上游 GitHub Release，约 5.23 GiB，支持断点续传。尚未实机验证。":
            ver==""?"文件不全，请选择完整的一套文件或切回自动下载。":ver+"　·　安装前将校验本地文件。";
        T("Found").Foreground=Color(ver.StartsWith("#53")?"#087759":"#7F4A13");
    }
    void Location(){
        var d=new DriveInfo(IOPath.GetPathRoot(work));
        X("Work").Text=work+"   ·   可用 "+(d.AvailableFreeSpace>>30)+" GiB";
        X("Work").ToolTip=work;
    }
    void Browse(bool image){
        using(var dialog=new Forms.FolderBrowserDialog()){
            dialog.Description=image?"请选择包含全部系统分卷和启动文件的文件夹":"选择本地磁盘上的保存位置，助手会新建 OPD-Armada 文件夹";
            dialog.ShowNewFolderButton=!image;
            if(dialog.ShowDialog()!=Forms.DialogResult.OK)return;
            if(image)Pick(dialog.SelectedPath);
            else{
                var drive=new DriveInfo(IOPath.GetPathRoot(dialog.SelectedPath));
                if(drive.DriveType!=DriveType.Fixed || drive.DriveFormat!="NTFS" || dialog.SelectedPath.Contains(",")){
                    MessageBox.Show(w,"请选用本地 NTFS 固定磁盘，路径不能含逗号。");return;
                }
                work=IOPath.Combine(dialog.SelectedPath,"OPD-Armada");Location();
            }
        }
    }
    void Tab(bool tools){
        apps=tools;
        U("SystemPanel").Visibility=U("Helpers").Visibility=apps?Visibility.Collapsed:Visibility.Visible;
        foreach(string s in new[]{"SystemTab","AppsTab"}){
            bool active=(s=="AppsTab")==apps;
            B(s).Background=Color(active?"#193567":"#E3E9F3");
            B(s).Foreground=Color(active?"White":"#465876");
        }
        B("Start").Content=apps?"生成工具包":"检查并继续";
        T("Hint").Text=apps?"无需连接平板或重装系统。选择工具，生成后将 apps 文件夹复制到 Armada。":"请先备份个人资料，连接已解锁、已 root 的平板，在 ColorOS 开启 USB 调试。首次分区和覆盖系统有丢失数据或无法开机的风险，写入前会再次确认。";
        T("Status").Text=apps?"常用三项可以离线打包。":"含自动下载请预留 96 GiB。助手会自动备份，并按需联网准备工具。";
        U("Open").Visibility=Visibility.Collapsed;
    }

    bool Confirm(string key,string msg){
        var risk=new Dictionary<string,string>{{"FIRST","进入首次分区流程"},{"SHRINK OPD2404 64","我已备份并有恢复途径"},
            {"COMMIT GPT","缩小数据区并改写分区表"},{"ERASE LINUX","清空 Linux 并安装"},{"FLASH BOOT_A","覆盖 boot_a"},{"EXPERIMENTAL 54","接受实验版本"},{"EXPERIMENTAL 73","使用 7.3 实验版"}};
        if(key=="SDK"){
            var choice=MessageBox.Show(w,msg+"\n\n是 = 同意并下载，否 = 仅打开许可页面，取消 = 停止。","Android SDK",MessageBoxButton.YesNoCancel,MessageBoxImage.Question,MessageBoxResult.Cancel);
            if(choice==MessageBoxResult.No)Visit("https://developer.android.com/studio/terms");
            return choice==MessageBoxResult.Yes;
        }
        if(!risk.ContainsKey(key)){
            string label=key.EndsWith(" OK")?"已成功进入并回到 ColorOS？":"确认继续？";
            return MessageBox.Show(w,msg+"\n\n"+label,"Armada OS", MessageBoxButton.YesNo,MessageBoxImage.Question,MessageBoxResult.No)==MessageBoxResult.Yes;
        }
        var d=new Window {Title="请核对操作",Owner=w,Width=480,SizeToContent=SizeToContent.Height,
            WindowStartupLocation=WindowStartupLocation.CenterOwner,ResizeMode=ResizeMode.NoResize,
            Background=Brushes.White,FontFamily=w.FontFamily,FontSize=14};
        var box=new StackPanel {Margin=new Thickness(24)};
        box.Children.Add(new TextBlock{Text=risk[key],FontSize=19,FontWeight=FontWeights.Bold,Foreground=Color("#A73F1D")});
        box.Children.Add(new TextBlock{Text=msg,Margin=new Thickness(0,14,0,17),TextWrapping=TextWrapping.Wrap});
        var accept=new CheckBox{Content="我已读完提示，了解并接受此次操作的风险"};
        box.Children.Add(accept);
        var panel=new StackPanel{Orientation=Orientation.Horizontal,HorizontalAlignment=HorizontalAlignment.Right,Margin=new Thickness(0,21,0,0)};
        var cancel=new Button{Content="取消",IsCancel=true,Padding=new Thickness(17,8,17,8)};
        var ok=new Button{Content=risk[key],IsEnabled=false,Margin=new Thickness(10,0,0,0),Padding=new Thickness(17,8,17,8)};
        accept.Checked+=(s,e)=>ok.IsEnabled=true;accept.Unchecked+=(s,e)=>ok.IsEnabled=false;
        ok.Click+=(s,e)=>d.DialogResult=true;
        panel.Children.Add(cancel);panel.Children.Add(ok);box.Children.Add(panel);d.Content=box;
        bool yes=d.ShowDialog()==true;
        if(yes && (key=="COMMIT GPT" || key=="ERASE LINUX" || key=="FLASH BOOT_A"))writing=true;
        return yes;
    }
    void Log(string msg){
        var l=X("Log");
        if(l.Text.Length>45000)l.Text=l.Text.Substring(l.Text.Length-24000);
        l.AppendText(msg+Environment.NewLine);l.ScrollToEnd();
    }
    void Fail(string reason){
        ended=true;
        T("Status").Text="已停止。"+reason+(writing?" 已进入写入流程，请勿拔线、强制重启或重复操作。请参阅恢复指南。":"");
        T("Status").Foreground=Color("#A73F1D");
    }
    static void Send(Process p,string line){
        var data=new UTF8Encoding(false).GetBytes(line+"\n");
        p.StandardInput.BaseStream.Write(data,0,data.Length);
        p.StandardInput.BaseStream.Flush();
    }
    void Handle(string line,Process p){
        if(!line.StartsWith("@@")){
            Log(line);
            if(!ended && line.Length>0 && line.Length<90 && !line.Contains(@":\") && !line.StartsWith("  "))
                T("Status").Text=line;
            return;
        }
        var parts=Json.Deserialize<string[]>(line.Substring(2));
        string kind=parts[0],value=parts[1];
        if(kind=="ask"){
            T("Status").Text="等待你确认下一步";
            Send(p,Confirm(value,parts[2])?"OK":"CANCEL");
        }else if(kind=="stock"){
            var file=new Microsoft.Win32.OpenFileDialog{Title=value,Filter="原厂启动备份|*.img"};
            Send(p,file.ShowDialog(w)==true ? file.FileName:"");
        }else if(kind=="stage"){Log(value);T("Status").Text=value;}
        else if(kind=="folder"){folder=value;U("Open").Visibility=Visibility.Visible;}
        else if(kind=="done"){ended=true;T("Status").Text=value;T("Status").Foreground=Color("#087759");Log(value);}
        else if(kind=="fail")Fail(value);
    }
    static void Extract(string path){
        using(var stream=App.GetManifestResourceStream("suite.zip"))
        using(var zip=new ZipArchive(stream,ZipArchiveMode.Read)){
            foreach(var item in zip.Entries){
                string dest=IOPath.GetFullPath(IOPath.Combine(path,item.FullName));
                if(!dest.StartsWith(path+IOPath.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase))throw new IOException("资源路径异常");
                Directory.CreateDirectory(IOPath.GetDirectoryName(dest));
                if(item.Name.Length>0)item.ExtractToFile(dest);
            }
        }
    }
    void Start(string mode){
        if(busy)return;
        var items=Keys.Where((name,i)=>C(Boxes[i]).IsChecked==true).ToArray();
        if(mode=="auto" && source!="" && Detect(source)==""){
            T("Status").Text="文件不全，请重新选择文件夹或切回自动下载。";return;
        }
        if(mode=="apps" && items.Length==0){MessageBox.Show(w,"请至少选一个工具。");return;}
        if((mode=="apps"||mode=="auto") && items.Contains("ssh") &&
            MessageBox.Show(w,"将为电脑生成能以 root 登录平板的无口令私钥，请勿共享工作目录。确认启用这个选项？","SSH 调试",MessageBoxButton.YesNo,MessageBoxImage.Warning,MessageBoxResult.No)!=MessageBoxResult.Yes)return;
        string cfg=Json.Serialize(new{mode=mode,items=items,work=work,source=source});
        busy=true;ended=false;writing=false;folder="";
        U("Inputs").IsEnabled=false;U("Open").Visibility=Visibility.Collapsed;
        U("Busy").Visibility=Visibility.Visible; X("Log").Clear();
        T("Status").Foreground=Color("#37516C");T("Status").Text="正在准备…";
        var t=new Thread(()=>RunWorker(cfg));t.IsBackground=true;t.Start();
    }
    void RunWorker(string cfg){
        var root=IOPath.Combine(IOPath.GetTempPath(),"Armada-"+Guid.NewGuid().ToString("N"));
        try{
            Directory.CreateDirectory(root);
            Extract(root);
            var psi=new ProcessStartInfo(IOPath.Combine(root,@"runtime\python.exe"),@"-X utf8 -IBu suite\windows\worker.py"){
                WorkingDirectory=root,UseShellExecute=false,CreateNoWindow=true,
                RedirectStandardInput=true,RedirectStandardOutput=true,RedirectStandardError=true,
                StandardOutputEncoding=Encoding.UTF8,StandardErrorEncoding=Encoding.UTF8};
            using(var p=new Process{StartInfo=psi}){
                p.ErrorDataReceived+=(s,e)=>{if(e.Data!=null)w.Dispatcher.BeginInvoke(new Action(()=>Log(e.Data)));};
                p.Start();p.BeginErrorReadLine();
                Send(p,cfg);
                string line;
                while((line=p.StandardOutput.ReadLine())!=null){
                    string value=line;
                    w.Dispatcher.Invoke(new Action(()=>Handle(value,p)));
                }
                p.WaitForExit();
                if(!ended)throw new IOException("程序提前退出，请查看详情。");
            }
        }catch(Exception ex){w.Dispatcher.Invoke(new Action(()=>Fail(ex.Message)));}
        finally{
            try{Directory.Delete(root,true);}catch(IOException){}catch(UnauthorizedAccessException){}
            w.Dispatcher.Invoke(new Action(()=>{
                busy=false;U("Inputs").IsEnabled=true;U("Busy").Visibility=Visibility.Collapsed;
                if(smoke)w.Close();
            }));
        }
    }
    public int Run(string[] args){
        smoke=args.Length==2 && args[0]=="--offline-test";
        using(var stream=App.GetManifestResourceStream("Main.xaml")) w=(Window)XamlReader.Load(stream);
        w.MaxHeight=SystemParameters.WorkArea.Height-12;
        if(smoke){
            work=IOPath.GetFullPath(args[1]);
            w.ShowInTaskbar=false;w.Opacity=0;
        }
        Location();Pick("");
        if(!smoke){
            string best="";
            foreach(string d in new[]{Here,IOPath.Combine(Home,"Downloads")}){
                Pick(d);
                string found=Detect(source);
                if(found.StartsWith("#53")){best=source;break;}
                if(found!="" && best=="")best=source;
            }
            Pick(best);
        }
        Tab(smoke);
        B("AppsTab").Click+=(s,e)=>Tab(true);
        B("SystemTab").Click+=(s,e)=>Tab(false);
        B("Browse").Click+=(s,e)=>Browse(true);
        B("Change").Click+=(s,e)=>Browse(false);
        B("Start").Click+=(s,e)=>Start(apps?"apps":"auto");
        B("Check").Click+=(s,e)=>Start("check");
        B("Backup").Click+=(s,e)=>Start("backup");
        B("Default").Click+=(s,e)=>{for(int i=0;i<Boxes.Length;i++)C(Boxes[i]).IsChecked=i<3;};
        B("Auto").Click+=(s,e)=>Pick("");
        B("GetImage").Click+=(s,e)=>Start("download");
        B("Guide").Click+=(s,e)=>Visit(Repo+(writing?"/blob/main/docs/recovery.md":"#readme"));
        B("Open").Click+=(s,e)=>{if(Directory.Exists(folder))Visit(folder);};
        w.Closing+=(s,e)=>{if(busy){e.Cancel=true;MessageBox.Show(w,"操作仍在进行，请等待完成后再关闭窗口。");}};
        if(smoke)w.Loaded+=(s,e)=>Start("apps");
        w.ShowDialog();
        if(smoke){
            File.WriteAllText(IOPath.Combine(work,"smoke.txt"),T("Status").Text+"\n"+X("Log").Text);
            return File.Exists(IOPath.Combine(folder,@"apps\selected"))?0:1;
        }
        return 0;
    }
    [STAThread] static int Main(string[] args){
        try{
            bool first;
            using(var m=new Mutex(true,@"Local\OPD2404-Armada-Setup",out first)){
                if(!first){if(args.Length==0)MessageBox.Show("助手已经打开，请回到原窗口。");return 2;}
                return new Assistant().Run(args);
            }
        }catch(Exception ex){
            if(args.Length==2 && args[0]=="--offline-test")File.WriteAllText(IOPath.Combine(args[1],"error.txt"),ex.ToString());
            else MessageBox.Show(ex.Message,"Armada OS");
            return 1;
        }
    }
}
