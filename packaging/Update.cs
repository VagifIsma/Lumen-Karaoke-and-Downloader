// Compact Windows update for an existing per-user Lumen installation.
// The original launcher stays in its installation directory so shortcuts,
// the virtual environment and the original uninstaller keep working.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Text;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: AssemblyTitle("Lumen Karaoke Studio Update")]
[assembly: AssemblyCompany("Vagif Ismayilov")]
class Update {
    const string Reg = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\LumenKaraokeStudio";
    const string Caption = "Lumen Update";
    static readonly string Here = AppDomain.CurrentDomain.BaseDirectory;
    static readonly string Base = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Programs","LumenKaraoke");
    static readonly string Target = Assembly.GetExecutingAssembly().GetName().Version.ToString(3);
    static bool verify, quiet;
    static string Root, log;

    static string InstalledRoot(){
        using(var key=Registry.CurrentUser.OpenSubKey(Reg)){
            string icon=key==null ? null : key.GetValue("DisplayIcon") as string;
            if(!String.IsNullOrEmpty(icon)){
                var dir=Directory.GetParent(Path.GetFullPath(icon));
                Version version;
                if(dir!=null && dir.Parent!=null &&
                    String.Equals(dir.Parent.FullName,Base,StringComparison.OrdinalIgnoreCase) &&
                    Version.TryParse(dir.Name,out version) &&
                    File.Exists(Path.Combine(dir.FullName,"Lumen.exe")))
                    return dir.FullName;
            }
        }
        throw new InvalidOperationException("Install Lumen-Setup.exe first. / Сначала установите Lumen-Setup.exe.");
    }

    static void CheckApp(string python, string folder){
        var info=new ProcessStartInfo(python,"-E -s -B -X utf8 verify_install.py");
        info.UseShellExecute=false;
        info.CreateNoWindow=true;
        info.WorkingDirectory=folder;
        info.RedirectStandardError=true;
        using(var p=Process.Start(info)){
            string error=p.StandardError.ReadToEnd();
            p.WaitForExit();
            if(p.ExitCode!=0)throw new Exception("Verification failed. / Проверка не пройдена.\r\n"+error);
        }
    }

    static void Apply(string python){
        string stage=Path.Combine(Root,".lumen-"+Guid.NewGuid().ToString("N"));
        string backup=Path.Combine(stage,"backup");
        var files=new List<string>();
        var changed=new List<string>();
        bool clean=true;
        Directory.CreateDirectory(backup);
        try{
            using(var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream("changes.zip"))
            using(var zip=new ZipArchive(stream,ZipArchiveMode.Read)){
                foreach(var entry in zip.Entries){
                    if(entry.Name.Length==0)continue;
                    var name=entry.FullName.Replace('/','\\');
                    if(!(name==entry.Name || name=="ui\\"+entry.Name) ||
                       name.Contains(":") || name.Contains("..") || name.EndsWith(".exe",StringComparison.OrdinalIgnoreCase))
                        throw new InvalidDataException("Invalid package path");
                    var dest=Path.Combine(stage,name);
                    Directory.CreateDirectory(Path.GetDirectoryName(dest));
                    entry.ExtractToFile(dest);
                    files.Add(name);
                }
            }
            string deps=Path.Combine(Root,"windows.txt");
            if(File.ReadAllText(deps).Replace("\r","")!=File.ReadAllText(Path.Combine(stage,"windows.txt")).Replace("\r",""))
                throw new Exception("Runtime changed. Use Lumen-Setup.exe. / Для новых зависимостей нужен Lumen-Setup.exe.");
            CheckApp(python,stage);
            var manifest=new List<string>(File.ReadAllLines(Path.Combine(Root,"lumen.files")));
            foreach(var name in files)
                if(name==Path.GetFileName(name) && !manifest.Contains(name))manifest.Add(name);
            File.WriteAllLines(Path.Combine(stage,"lumen.files"),manifest);
            File.WriteAllText(Path.Combine(stage,"lumen.version"),Target);
            files.Add("lumen.files");
            files.Add("lumen.version");
            foreach(var name in files){
                string src=Path.Combine(stage,name), final=Path.Combine(Root,name), old=Path.Combine(backup,name);
                Directory.CreateDirectory(Path.GetDirectoryName(old));
                if(File.Exists(final))File.Replace(src,final,old);
                else File.Move(src,final);
                changed.Add(name);
            }
            CheckApp(python,Root);
            if(!verify){
                using(var key=Registry.CurrentUser.OpenSubKey(Reg,true))key.SetValue("DisplayVersion",Target);
            }
        }catch{
            changed.Reverse();
            foreach(string name in changed){
                string old=Path.Combine(backup,name), dest=Path.Combine(Root,name);
                try{
                    if(File.Exists(old))File.Replace(old,dest,null);
                    else File.Delete(dest);
                }catch{clean=false;}
            }
            if(!clean)throw new Exception("Recovery files / Резервные файлы: "+backup);
            throw;
        }finally{
            if(clean)try{Directory.Delete(stage,true);}catch(IOException){}catch(UnauthorizedAccessException){}
        }
    }

    [STAThread]
    static int Main(string[] args){
        verify=args.Length==1 && args[0]=="--verify";
        quiet=args.Length==1 && args[0]=="--install";
        bool restart=args.Length==2 && args[0]=="--restart";
        try{
            Root=verify ? Path.Combine(Here,"patch-test") : InstalledRoot();
            log=Path.Combine(Root,"update.log");
            Version current=new Version(File.ReadAllText(Path.Combine(Root,"lumen.version")).Trim());
            if(current>=new Version(Target)){
                if(!quiet && !verify) MessageBox.Show("Already current. / Обновление не требуется.",Caption);
                return 0;
            }
            if(!verify && !quiet && !restart &&
                MessageBox.Show("Update Lumen "+current+" → "+Target+"?\r\nClose Lumen first. / Сначала закройте Lumen.",Caption,MessageBoxButtons.OKCancel)!=DialogResult.OK) return 0;
            if(restart){
                try{
                    using(var parent=Process.GetProcessById(Int32.Parse(args[1])))
                        if(!parent.WaitForExit(30000))throw new Exception("Lumen is still running.");
                }catch(ArgumentException){}
            }
            string python=Path.Combine(verify?Path.Combine(Here,"verification",Target):Root,@"env\Scripts\python.exe");
            using(var gate=new FileStream(Path.Combine(Root,"update.lock"),FileMode.OpenOrCreate,FileAccess.ReadWrite,FileShare.None,1,FileOptions.DeleteOnClose)){
                if(!verify){
                    foreach(var proc in Process.GetProcessesByName("python")){
                        using(proc){
                            string filename;
                            try{filename=proc.MainModule.FileName;}catch{continue;}
                            if(filename.StartsWith(Root+"\\",StringComparison.OrdinalIgnoreCase))
                                throw new Exception("Close Lumen first. / Сначала закройте Lumen.");
                        }
                    }
                }
                Apply(python);
            }
            File.WriteAllText(log,current+" -> "+Target+" OK");
            if(!verify && !quiet)Process.Start(Path.Combine(Root,"Lumen.exe"));
            return 0;
        }catch(Exception e){
            if(log!=null)try{File.WriteAllText(log,e.ToString());}catch{}
            if(!verify && !quiet)MessageBox.Show(e.Message,Caption,MessageBoxButtons.OK,MessageBoxIcon.Error);
            return 1;
        }
    }
}
