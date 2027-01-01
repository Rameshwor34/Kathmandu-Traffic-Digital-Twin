using System;
using System.IO;
using UnityEditor;
using UnityEngine;

// Run the same checks from the editor window. Messages go to the log file that the
// command-line script would write, so the Python steps read either one.
[InitializeOnLoad]
public static class Core120Menu
{
    const string LogKey="KTDT.Core.MenuLog";
    public static bool Active=>!string.IsNullOrEmpty(SessionState.GetString(LogKey,""));
    static Core120Menu()
    {
        file=SessionState.GetString(LogKey,"");
        if(Active)Application.logMessageReceivedThreaded+=Write;
    }
    static readonly object gate=new();
    static string file;
    static void Write(string text,string stack,LogType type)
    {
        lock(gate)File.AppendAllText(file,text+"\n"+(type==LogType.Exception?stack+"\n":""));
    }
    static void Begin(string mode,Action run)
    {
        if(Application.isPlaying)throw new InvalidOperationException("Leave Play mode first");
        file=Path.Combine(Core120World.Data,mode+".log");
        File.WriteAllText(file,"Started from the editor menu "+DateTime.UtcNow.ToString("u")+"\n");
        SessionState.SetString(LogKey,file);
        Application.logMessageReceivedThreaded+=Write;
        run();
    }
    [MenuItem("KTDT/Core/Run checks and quit")]
    public static void Check(){Begin("Check",Core120Studio.Check);}
    [MenuItem("KTDT/Core/Render Pulchowk views and quit")]
    public static void Compare(){Begin("Compare",Core120Studio.Compare);}
}
