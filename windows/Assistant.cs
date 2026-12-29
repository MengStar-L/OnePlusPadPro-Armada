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
    static string FindSource(string root){
        if(root!="")foreach(string suffix in new[]{"","inputs","ci53","ci54",@"offline\images\ci53",@"offline\images\ci54"}){
            string path=IOPath.Combine(root,suffix);
            if(Detect(path)!="")return path;
        }
        return root;
    }
    bool Local {get{return ((RadioButton)U("Local")).IsChecked==true;}}
    string Cache {get{return IOPath.Combine(work,@"images\caihong-v0.2");}}
    void Pick(string root){
        source=FindSource(root);
        ((RadioButton)U(source==""?"Auto":"Local")).IsChecked=true;
        Location();
    }
    void Location(){
        bool local=Local;
        string ver=Detect(source);
        bool tested=ver.StartsWith("#53"), older=ver.StartsWith("v0.2");
        bool cached=Detect(Cache).StartsWith("v0.2");
        T("Version").Text=tested?"Linux 7.4 · 已在 12 + 256 GB 上启动":
            ver!=""?(older?"Linux 7.3":"Linux 7.4")+" 实验版 · 尚未实机验证":
            source==""?"已有安装包，选择文件夹":"未找到完整的安装包";
        T("Version").ToolTip=ver==""?null:ver;
        T("Version").Foreground=Color(tested?"#087759":source==""?"#52657F":"#915311");
        U("GetImage").Visibility=local?Visibility.Collapsed:Visibility.Visible;
        U("Browse").Visibility=local?Visibility.Visible:Visibility.Collapsed;
        B("Browse").Content=source==""?"选择文件夹":"更换安装包";
        B("GetImage").Content=cached?"检查下载文件":"仅下载到电脑";
        B("GetImage").ToolTip=cached?"检查已下载的文件，缺失时补下，不连接平板":"不连接平板，只下载并校验系统文件";
        T("Found").Foreground=Color(local && source!="" && ver==""?"#AB3819":"#243956");
        if(local){
            T("Found").Text=ver!=""?"已找到 "+(older?"4":"5")+" 个文件，无需重新下载系统。":
                source==""?"请选择存放系统安装包的文件夹。":"文件不全或版本不支持，请更换文件夹。";
            T("Source").Text=source==""?"把全部分卷和启动文件放在一起，无需手动合并。":"安装包位置　"+source;
            T("Source").ToolTip=source==""?null:source;
        }else{
            T("Found").Text=cached?"已找到下载的安装包，安装前会重新校验。":"安装时自动下载约 5.23 GiB，无需提前准备。";
            T("Source").Text=cached?Cache:"断网后可以续传。仅下载时无需连接平板。";
            T("Source").ToolTip=Cache;
        }
        T("WorkLabel").Text=apps?"工具包保存位置":local?"电脑上的备份和临时文件":"电脑上的安装包和备份";
        T("Work").Text=work;
        T("Work").ToolTip=work;
        int extra=local||cached?26:32;
        try{
            var d=new DriveInfo(IOPath.GetPathRoot(work));
            long free=d.AvailableFreeSpace>>30;
            bool low=!apps && free<24+extra;
            T("Space").Text=d.Name.Substring(0,1)+" 盘可用 "+free+" GiB"+
                (apps?"":" · 需预留所选容量 + "+extra+" GiB")+(low?"，建议换盘":"");
            T("Space").Foreground=Color(low?"#AB3819":"#52657F");
        }catch(IOException){
            T("Space").Text="无法读取磁盘，请更改位置";
            T("Space").Foreground=Color("#AB3819");
        }
    }
    void Browse(bool image){
        using(var dialog=new Forms.FolderBrowserDialog()){
            dialog.Description=image?"请选择存放 Armada OS 系统分卷和启动文件的文件夹":"选择本地磁盘上的保存位置，助手会新建 OPD-Armada 文件夹";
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
        Location();
        U("SystemPanel").Visibility=U("Helpers").Visibility=apps?Visibility.Collapsed:Visibility.Visible;
        foreach(string s in new[]{"SystemTab","AppsTab"}){
            bool active=(s=="AppsTab")==apps;
            B(s).Background=Color(active?"#193567":"#E3E9F3");
            B(s).Foreground=Color(active?"White":"#465876");
        }
        B("Start").Content=apps?"生成工具包":"检查并继续";
        T("Status").Foreground=Color("#37516C");
        T("Hint").Text=apps?"无需连接平板或重装系统。选择工具，生成后将 apps 文件夹复制到 Armada。":"请先备份个人资料，在已解锁、已 root 的 ColorOS 中开启 USB 调试。分区、重装或写入引导可能导致数据丢失或无法开机。";
        T("Status").Text=apps?"常用三项可以离线打包。":"点「检查并继续」自动识别配置。首次安装可选空间，重装沿用原大小。";
        U("Open").Visibility=Visibility.Collapsed;
    }

    // The worker checks the same bounds independently after the dialog returns.
    string ChooseCapacity(string[] parts){
        int free=int.Parse(parts[2]),reserve=int.Parse(parts[3]),min=int.Parse(parts[4]);
        int max=int.Parse(parts[5]),pc=int.Parse(parts[6]),extra=int.Parse(parts[7]);
        if(min<1 || max<min || max>free-reserve || max>pc-extra)return "";
        var d=new Window{Title="首次安装 · 空间分配",Owner=w,Width=520,
            WindowStartupLocation=WindowStartupLocation.CenterOwner,SizeToContent=SizeToContent.Height,
            ResizeMode=ResizeMode.NoResize,Background=Brushes.White,FontFamily=w.FontFamily,
            FontSize=14,Foreground=Color("#17253D"),MaxHeight=SystemParameters.WorkArea.Height-12};
        var box=new StackPanel{Margin=new Thickness(24,20,24,20)};
        var title=new TextBlock{Text="给 Armada OS 分配多少空间？",FontWeight=FontWeights.Bold,FontSize=20};
        box.Children.Add(title);
        box.Children.Add(new TextBlock{Text=parts[1],Foreground=Color("#52657F"),Margin=new Thickness(0,5,0,18)});
        var card=new StackPanel();
        var top=new DockPanel();
        var input=new TextBox{Width=82,Padding=new Thickness(6,4,6,4),FontSize=18,
            FontWeight=FontWeights.SemiBold,TextAlignment=TextAlignment.Center,MaxLength=6,
            Background=Brushes.White,BorderBrush=Color("#98B6F4"),BorderThickness=new Thickness(1)};
        System.Windows.Automation.AutomationProperties.SetName(input,"Armada OS 空间，单位 GiB");
        var unit=new TextBlock{Text="GiB",Margin=new Thickness(6,0,0,0),VerticalAlignment=VerticalAlignment.Center};
        DockPanel.SetDock(unit,Dock.Right);DockPanel.SetDock(input,Dock.Right);
        top.Children.Add(unit);top.Children.Add(input);
        top.Children.Add(new TextBlock{Text="平板当前可用 "+free+" GiB",FontWeight=FontWeights.SemiBold,VerticalAlignment=VerticalAlignment.Center});
        card.Children.Add(top);
        var slider=new Slider{Minimum=min,Maximum=max,TickFrequency=1,IsSnapToTickEnabled=true,
            SmallChange=1,LargeChange=8,Margin=new Thickness(0,14,0,2),IsEnabled=max>min};
        System.Windows.Automation.AutomationProperties.SetName(slider,"分配给 Armada OS 的空间");
        card.Children.Add(slider);
        var limits=new DockPanel();
        var hi=new TextBlock{Text="最多 "+max+" GiB",Foreground=Color("#52657F"),FontSize=12};
        DockPanel.SetDock(hi,Dock.Right);
        limits.Children.Add(hi);
        limits.Children.Add(new TextBlock{Text="最少 "+min+" GiB",Foreground=Color("#52657F"),FontSize=12});
        card.Children.Add(limits);
        var result=new TextBlock{FontSize=14,FontWeight=FontWeights.SemiBold,Margin=new Thickness(0,16,0,0),TextWrapping=TextWrapping.Wrap};
        card.Children.Add(result);
        box.Children.Add(new Border{Background=Color("#F0F5FE"),CornerRadius=new CornerRadius(10),
            Padding=new Thickness(16),Child=card});
        var detail=new TextBlock{Margin=new Thickness(0,15,0,0),TextWrapping=TextWrapping.Wrap,
            Foreground=Color("#52657F"),FontSize=13,LineHeight=22};
        box.Children.Add(detail);
        box.Children.Add(new TextBlock{Text="这一步只选择容量。修改分区表前会再次确认。",
            Foreground=Color("#875217"),Margin=new Thickness(0,12,0,0),TextWrapping=TextWrapping.Wrap,FontSize=13});
        var row=new StackPanel{Orientation=Orientation.Horizontal,HorizontalAlignment=HorizontalAlignment.Right,Margin=new Thickness(0,20,0,0)};
        var cancel=new Button{Content="取消",IsCancel=true};
        var next=new Button{Content="使用此容量",FontWeight=FontWeights.SemiBold,Background=Color("#2554CD"),
            Foreground=Brushes.White,Margin=new Thickness(10,0,0,0)};
        cancel.Style=next.Style=(Style)w.FindResource(typeof(Button));
        row.Children.Add(cancel);row.Children.Add(next);box.Children.Add(row);
        d.Content=new ScrollViewer{Content=box,VerticalScrollBarVisibility=ScrollBarVisibility.Auto};
        bool syncing=false;
        slider.ValueChanged+=(s,e)=>{if(!syncing)input.Text=((int)Math.Round(slider.Value)).ToString();};
        input.TextChanged+=(s,e)=>{
            int size;
            bool valid=int.TryParse(input.Text,System.Globalization.NumberStyles.None,
                System.Globalization.CultureInfo.InvariantCulture,out size) && size>=min && size<=max;
            next.IsEnabled=valid;
            if(valid){syncing=true;slider.Value=size;syncing=false;}
            result.Foreground=Color(valid?"#1649B9":"#A73F1D");
            result.Text=valid?"分配后，ColorOS 预计还剩 "+(free-size)+" GiB 可用":
                "请输入 "+min+" 到 "+max+" 之间的整数。";
            detail.Text="为 ColorOS 和临时安装包预留 "+reserve+" GiB。"+
                (max<free-reserve?"当前上限受电脑磁盘空间限制，可取消后更改保存位置。":"")+
                (valid?"\n电脑可用 "+pc+" GiB，本次预计需要 "+(size+extra)+" GiB。":"");
        };
        input.Text=Math.Min(max,64).ToString();
        next.Click+=(s,e)=>d.DialogResult=true;
        if(smoke){
            d.ShowInTaskbar=false;d.Opacity=0;
            d.Loaded+=(s,e)=>{
                input.Text=(max+1).ToString();bool ok=!next.IsEnabled;
                input.Text=(min-1).ToString();ok=ok && !next.IsEnabled;
                input.Text="25.5";ok=ok && !next.IsEnabled;
                input.Text=min.ToString();ok=ok && next.IsEnabled && slider.Value==min;
                slider.Value=max;
                d.DialogResult=ok && next.IsEnabled && input.Text==max.ToString();
            };
        }
        return d.ShowDialog()==true && next.IsEnabled?int.Parse(input.Text).ToString():"";
    }

    bool Confirm(string key,string msg){
        if(key.StartsWith("SHRINK OPD2404 "))key="SHRINK";
        var risk=new Dictionary<string,string>{{"FIRST","进入首次分区流程"},{"SHRINK","我已备份并有恢复途径"},{"EXPERIMENTAL SIZE","了解未实测风险"},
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
        if(kind=="capacity"){
            T("Status").Text="选择分配给 Armada OS 的空间";
            Send(p,ChooseCapacity(parts));
        }else if(kind=="ask"){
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
        if(mode=="auto" && Local && Detect(source)==""){
            if(source=="")Browse(true);
            if(Detect(source)==""){Location();return;}
        }
        if(mode=="apps" && items.Length==0){MessageBox.Show(w,"请至少选一个工具。");return;}
        if((mode=="apps"||mode=="auto") && items.Contains("ssh") &&
            MessageBox.Show(w,"将为电脑生成能以 root 登录平板的无口令私钥，请勿共享工作目录。确认启用这个选项？","SSH 调试",MessageBoxButton.YesNo,MessageBoxImage.Warning,MessageBoxResult.No)!=MessageBoxResult.Yes)return;
        string cfg=Json.Serialize(new{mode=mode,items=items,work=work,source=Local?source:""});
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
                busy=false;Location();U("Inputs").IsEnabled=true;U("Busy").Visibility=Visibility.Collapsed;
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
        string best="";
        if(!smoke)foreach(string d in new[]{Here,IOPath.Combine(Home,"Downloads")}){
            string candidate=FindSource(d);
            string found=Detect(candidate);
            if(found.StartsWith("#53")){best=candidate;break;}
            if(found!="" && best=="")best=candidate;
        }
        Pick(best);
        Tab(smoke);
        foreach(string name in new[]{"Auto","Local"})
            ((RadioButton)U(name)).Checked+=(s,e)=>Location();
        B("AppsTab").Click+=(s,e)=>Tab(true);
        B("SystemTab").Click+=(s,e)=>Tab(false);
        B("Browse").Click+=(s,e)=>Browse(true);
        B("Change").Click+=(s,e)=>Browse(false);
        B("Start").Click+=(s,e)=>Start(apps?"apps":"auto");
        B("Check").Click+=(s,e)=>Start("check");
        B("Backup").Click+=(s,e)=>Start("backup");
        B("Default").Click+=(s,e)=>{for(int i=0;i<Boxes.Length;i++)C(Boxes[i]).IsChecked=i<3;};
        B("GetImage").Click+=(s,e)=>Start("download");
        B("Guide").Click+=(s,e)=>Visit(Repo+(writing?"/blob/main/docs/recovery.md":"#readme"));
        B("Open").Click+=(s,e)=>{if(Directory.Exists(folder))Visit(folder);};
        w.Closing+=(s,e)=>{if(busy){e.Cancel=true;MessageBox.Show(w,"操作仍在进行，请等待完成后再关闭窗口。");}};
        if(smoke)w.Loaded+=(s,e)=>{
            // Exercise both image choices without contacting a device or the network.
            Tab(false);
            Pick(work);
            ((RadioButton)U("Auto")).IsChecked=true;
            bool switched=!Local && U("GetImage").IsVisible && !U("Browse").IsVisible;
            ((RadioButton)U("Local")).IsChecked=true;
            if(ChooseCapacity(new[]{"capacity","模拟设备","127","16","24","81","113","32"})!="81" ||
               ChooseCapacity(new[]{"capacity","模拟设备","40","16","24","24","113","32"})!="24" ||
               !switched || !Local || source!=work || U("GetImage").IsVisible || !U("Browse").IsVisible){
                Fail("安装包来源或容量选择异常");w.Close();return;
            }
            Pick("");
            Tab(true);
            Start("apps");
        };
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
