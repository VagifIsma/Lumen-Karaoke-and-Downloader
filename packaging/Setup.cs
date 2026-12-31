using System;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Drawing;
using System.Windows.Forms;
using System.Threading.Tasks;
using Microsoft.Win32;
[assembly: AssemblyTitle("Lumen Karaoke Studio")]
[assembly: AssemblyVersion("1.5.0.0")]
[assembly: AssemblyCompany("Vagif Ismayilov")]
class Lumen : Form {
    const string TitleText = "Lumen Karaoke Studio";
    const string Reg = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\LumenKaraokeStudio";
    static string InstallBase = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Programs","LumenKaraoke");
    static string Root = Path.Combine(InstallBase,"1.5.0");
    static string Python = @"env\Scripts\python.exe";
    static string ProgramFile = "Lumen.exe";
    static bool Test;
    static string Here = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
    static string Log;
    static readonly object Gate = new object();
    Label status = new Label();
    Button install = new Button();
    ProgressBar bar = new ProgressBar();
    CheckBox desktop = new CheckBox();
    bool running;
    [STAThread]
    static int Main(string[] args){
        Application.EnableVisualStyles();
        try {
            Test = args.Length==1 && args[0]=="--verify";
            if(Test){
                InstallBase=Path.Combine(Here,"verification");
                Root=Path.Combine(InstallBase,"1.5.0");
            }
            Log=Path.Combine(InstallBase,"setup.log");
            if(args.Length==1 && args[0]=="--uninstall" && Here==Root){
                if(MessageBox.Show("Remove Lumen and its private Python environment? Songs and recordings will be kept.", TitleText,MessageBoxButtons.YesNo)!=DialogResult.Yes) return 0;
                string copy=Path.Combine(Path.GetTempPath(),"Lumen-Remove-"+Guid.NewGuid()+".exe");
                File.Copy(Application.ExecutablePath,copy);
                Process.Start(copy,"--cleanup "+Process.GetCurrentProcess().Id);
                return 0;
            }
            if(args.Length==2 && args[0]=="--cleanup" && Path.GetFileName(Application.ExecutablePath).StartsWith("Lumen-Remove-")){
                try{Process.GetProcessById(int.Parse(args[1])).WaitForExit(5000);}catch(ArgumentException){}
                if(!File.Exists(Path.Combine(Root,"lumen.version")))return 1;
                foreach(var folder in new[]{Environment.SpecialFolder.Programs,Environment.SpecialFolder.DesktopDirectory}){
                    string file=Shortcut(folder);
                    if(File.Exists(file)) File.Delete(file);
                }
                foreach(var dir in new[]{"env","python","ui","bin","__pycache__"}){
                    string path=Path.Combine(Root,dir);
                    if(Directory.Exists(path))Directory.Delete(path,true);
                }
                foreach(var name in File.ReadAllLines(Path.Combine(Root,"lumen.files"))){
                    if(name!=Path.GetFileName(name))continue;
                    File.Delete(Path.Combine(Root,name));
                }
                File.Delete(Path.Combine(Root,"lumen.files"));
                File.Delete(Path.Combine(Root,ProgramFile));
                File.Delete(Path.Combine(Root,"lumen.version"));
                Registry.CurrentUser.DeleteSubKeyTree(Reg,false);
                return 0;
            }
            if(Test){
                try{ new Lumen().Setup(); return 0; }
                catch(Exception ex){File.WriteAllText(Path.Combine(Here,"verification-error.log"),ex.ToString());return 1;}
            }
            if(Here==Root && File.Exists(Path.Combine(Root,Python))){
                StartApp();
            }else Application.Run(new Lumen());
            return 0;
        }catch(Exception ex){ MessageBox.Show(ex.Message, TitleText); return 1; }
    }
    static void StartApp(){
        var p=new ProcessStartInfo(Path.Combine(Root,Python),"-E -s -X utf8 app.py");
        p.UseShellExecute=false; p.CreateNoWindow=true; p.WorkingDirectory=Root;
        Process.Start(p);
    }
    static string Shortcut(Environment.SpecialFolder folder){
        return Path.Combine(Environment.GetFolderPath(folder),TitleText+".lnk");
    }
    static void MakeShortcut(Environment.SpecialFolder folder){
        dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        dynamic link=shell.CreateShortcut(Shortcut(folder));
        link.TargetPath=Path.Combine(Root,ProgramFile);
        link.WorkingDirectory=Root; link.Description=TitleText;
        link.Save();
    }
    public Lumen(){
        Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        Text=TitleText; ClientSize=new Size(560,315);
        Font=new Font("Segoe UI",10); BackColor=Color.FromArgb(10,23,37); ForeColor=Color.White;
        FormBorderStyle=FormBorderStyle.FixedDialog; MaximizeBox=false; StartPosition=FormStartPosition.CenterScreen;
        var hero=new Label {Text="Lumen  /  Karaoke Studio",Font=new Font("Segoe UI",20,FontStyle.Bold),ForeColor=Color.Aquamarine};
        hero.SetBounds(26,24,508,52);
        status.SetBounds(30,88,500,82);
        status.Text="Install for this Windows account. A private Python runtime and audio tools will download automatically. Allow several minutes and 3 GB of free space.";
        bar.SetBounds(30,175,495,9);
        desktop.SetBounds(30,223,240,46); desktop.Text="Create desktop shortcut"; desktop.Checked=true;
        install.SetBounds(350,220,175,48); install.Text="Install"; install.BackColor=Color.Aquamarine;
        install.ForeColor=BackColor; install.FlatStyle=FlatStyle.Flat;
        Controls.AddRange(new Control[]{hero,status,bar,desktop,install});
        FormClosing+=(s,e)=>{if(running)e.Cancel=true;};
        install.Click+=async(s,e)=>{
            if(install.Text=="Launch"){
                StartApp();Close();return;
            }
            running=true; install.Enabled=desktop.Enabled=false; bar.Style=ProgressBarStyle.Marquee;
            try{
                await Task.Run((Action)Setup);
                MakeShortcut(Environment.SpecialFolder.Programs);
                if(desktop.Checked)MakeShortcut(Environment.SpecialFolder.DesktopDirectory);
                using(var k=Registry.CurrentUser.CreateSubKey(Reg)){
                    k.SetValue("DisplayName",TitleText); k.SetValue("DisplayVersion","1.5.0");
                    k.SetValue("DisplayIcon",Path.Combine(Root,ProgramFile));
                    k.SetValue("UninstallString","\""+Path.Combine(Root,ProgramFile)+"\" --uninstall");
                }
                status.Text="Ready to sing. The first song downloads the separation and speech recognition models.";
                bar.Value=100; install.Text="Launch";
            }catch(Exception ex){
                status.Text="Setup stopped. Check your connection and try again.\r\n"+ex.Message;
                install.Text="Retry"; desktop.Enabled=true;
                if(File.Exists(Log))Process.Start("notepad.exe","\""+Log+"\"");
            }finally{running=false;install.Enabled=true;bar.Style=ProgressBarStyle.Blocks;}
        };
    }
    void Stage(string text){
        lock(Gate)File.AppendAllText(Log,text+Environment.NewLine);
        if(!Test) BeginInvoke((Action)(()=>status.Text=text));
    }
    void Run(string exe,string arguments){
        var info=new ProcessStartInfo(Path.Combine(Root,exe),arguments);
        info.UseShellExecute=false;info.CreateNoWindow=true;info.WorkingDirectory=Root;
        info.RedirectStandardError=info.RedirectStandardOutput=true;
        info.EnvironmentVariables["UV_PYTHON_INSTALL_DIR"]=Path.Combine(Root,"python");
        info.EnvironmentVariables["UV_NO_PROGRESS"]="1";
        info.EnvironmentVariables["UV_SYSTEM_CERTS"]="true";
        info.EnvironmentVariables["UV_HTTP_TIMEOUT"]="180";
        info.EnvironmentVariables["UV_LINK_MODE"]="copy";
        info.EnvironmentVariables["PYTHONNOUSERSITE"]="1";
        using(var p=new Process{StartInfo=info}){
            DataReceivedEventHandler handler=(s,e)=>{if(e.Data!=null)lock(Gate)File.AppendAllText(Log,e.Data+Environment.NewLine);};
            p.OutputDataReceived+=handler;p.ErrorDataReceived+=handler;
            p.Start();p.BeginOutputReadLine();p.BeginErrorReadLine();p.WaitForExit();
            if(p.ExitCode!=0)throw new Exception("See setup.log for details.");
        }
    }
    void Setup(){
        Directory.CreateDirectory(Root);
        File.WriteAllText(Log,DateTime.Now.ToString()+Environment.NewLine);
        Stage("1 / 4   Preparing Lumen…");
        using(var resource=Assembly.GetExecutingAssembly().GetManifestResourceStream("payload.zip"))
        using(var zip=new ZipArchive(resource,ZipArchiveMode.Read)){
            File.WriteAllText(Path.Combine(Root,"lumen.files"),"");
            foreach(var entry in zip.Entries){
                if(entry.Name=="")continue;
                string file=Path.GetFullPath(Path.Combine(Root,entry.FullName));
                if(!file.StartsWith(Root+"\\",StringComparison.OrdinalIgnoreCase))throw new InvalidDataException();
                Directory.CreateDirectory(Path.GetDirectoryName(file));
                entry.ExtractToFile(file,true);
                if(Path.GetDirectoryName(file)==Root) File.AppendAllText(Path.Combine(Root,"lumen.files"),entry.Name+Environment.NewLine);
            }
        }
        Stage("2 / 4   Downloading the private Python runtime…");
        if(!File.Exists(Path.Combine(Root,Python)))Run("uv.exe","--no-config python install 3.12 --no-bin --no-registry");
        if(!File.Exists(Path.Combine(Root,Python)))Run("uv.exe","--no-config venv --managed-python --python 3.12 env");
        Stage("3 / 4   Installing audio tools and CPU inference. This can take several minutes…");
        Run("uv.exe",@"--no-config pip install --python env\Scripts\python.exe -r windows.txt");
        Stage("4 / 4   Checking the player, FFmpeg and voice models…");
        Run(Python,"-E -s verify_install.py");
        File.Copy(Application.ExecutablePath,Path.Combine(Root,ProgramFile),true);
        File.WriteAllText(Path.Combine(Root,"lumen.version"),"1.5.0");
    }
}
