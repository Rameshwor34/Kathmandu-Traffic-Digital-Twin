using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

// Renders a list of views asked for in .ktdt_cache/core120/shots/ask.txt, in Play mode, into PNG files.
// Only reads that one local file. Lines:
//   refresh                                       compile changed scripts, then continue
//   check                                         run the Play checks; the editor quits afterwards
//   stroller                                    check that drivers stop for a visitor on foot
//   plain                                         use the shapes without the detailed kit
//   ride  <name> <mode 0-2> <distance> [turn] [hour]
//   visit <name> <place index> [hour]
//   pace  <name> <distance>                     120 ride frames (negative: overview) with a one-pixel readback
//   variants                                    keep the shader variants in use for the Windows app
//   app   <folder>                              start the built app in its self-check mode
//   build <folder>                              build the Windows app into a folder of the project
//   clip  <name> ride <mode> <metre> <metres per second> <seconds> <hour>      frames at 30 per second
//   clip  <name> eye <x> <z> <height> <yaw> <pitch> <dx> <dz> <dheight> <dyaw> <seconds> <hour>   camera move over the clip
//   export <name> <x> <z> <radius>              write one place for the website's 3D viewer
//   eye   <name> <x> <z> <height> <yaw> <pitch> [fov] [hour]
[InitializeOnLoad]
public static class Core120Remote
{
    static string Folder=>Path.Combine(Core120World.Data,"shots");
    static string Ask=>Path.Combine(Folder,"ask.txt");
    const string Busy="KTDT.Core.Shots";
    static double next;
    static readonly Queue<string[]> todo=new();
    static Core120World world;
    static RenderTexture target;
    static Texture2D image;
    static int ticks,last=-1;
    static string[] now;
    static double began,mark;
    static readonly List<double> spent=new();
    static Core120Remote(){EditorApplication.update+=Poll;}
    static void Say(string text)=>File.AppendAllText(Path.Combine(Folder,"log.txt"),DateTime.Now.ToString("HH:mm:ss ")+text+"\n");
    static void Catch(string text,string stack,LogType type)
    {
        if(type is LogType.Exception or LogType.Error||text.StartsWith("KTDT"))Say(type+" "+text+(type==LogType.Exception?"\n"+stack:""));
    }
    static float F(string s)=>float.Parse(s,CultureInfo.InvariantCulture);
    static void Poll()
    {
        if(SessionState.GetBool(Busy,false)&&Application.isPlaying){Tick();return;}
        if(EditorApplication.timeSinceStartup<next||EditorApplication.isCompiling||EditorApplication.isUpdating||
            EditorApplication.isPlayingOrWillChangePlaymode)return;
        next=EditorApplication.timeSinceStartup+1;
        if(!File.Exists(Ask))return;
        var lines=new List<string>(File.ReadAllLines(Ask));
        if(lines.Count==0)return;
        if(lines[0].Trim()=="refresh")
        {
            lines.RemoveAt(0);
            if(lines.Count==0)File.Delete(Ask);else File.WriteAllLines(Ask,lines);
            Say("refresh");AssetDatabase.Refresh();return;
        }
        if(lines[0].Trim()=="check"&&!EditorUtility.scriptCompilationFailed)
        {
            File.Delete(Ask);Say("check");Core120Menu.Check();return;
        }
        if(lines[0].StartsWith("app "))
        {
            // Start the finished Windows app in its self-check mode; it saves four views and quits.
            File.Delete(Ask);
            string exe=Path.Combine(Core120World.Root,lines[0].Substring(4).Trim(),"Kathmandu.exe");
            System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(exe,$"-ktdt-shots \"{Path.Combine(Folder,"app")}\" -screen-width 1920 -screen-height 1080 -screen-fullscreen 0 -logFile \"{Path.Combine(Folder,"app.log")}\""){UseShellExecute=false});
            Say("app started");return;
        }
        if(lines[0].StartsWith("build ")&&!EditorUtility.scriptCompilationFailed)
        {
            File.Delete(Ask);Say("building");
            try{Say(Core120Build.Run(Path.Combine(Core120World.Root,lines[0].Substring(6).Trim())));Say("done");}
            catch(Exception e){Say("failed "+e);}
            return;
        }
        if(EditorUtility.scriptCompilationFailed){Say("scripts do not compile");File.Move(Ask,Ask+".failed-"+DateTime.Now.Ticks);return;}
        File.Move(Ask,Path.Combine(Folder,"doing.txt"));
        if(!EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo())return;
        EditorSceneManager.NewScene(NewSceneSetup.EmptyScene,NewSceneMode.Single);
        SessionState.SetBool(Busy,true);
        EditorApplication.EnterPlaymode();
    }
    static void Tick()
    {
        try
        {
            if(Time.frameCount==last)return;
            last=Time.frameCount;
            if(!world)
            {
                Application.runInBackground=true;
                Application.logMessageReceived+=Catch;
                todo.Clear();
                Core120World.PlainMode=false;Core120World.BusyTraffic=true;
                foreach(var line in File.ReadAllLines(Path.Combine(Folder,"doing.txt")))
                {
                    var words=line.Split(' ',StringSplitOptions.RemoveEmptyEntries);
                    if(words.Length==0)continue;
                    if(words[0]=="plain")Core120World.PlainMode=true;else todo.Enqueue(words);
                    if(words[0]=="export")Core120World.KeepMeshes=true;
                }
                began=EditorApplication.timeSinceStartup;
                Core120Studio.Explore();
                world=UnityEngine.Object.FindFirstObjectByType<Core120World>();
                target=new RenderTexture(1920,1080,24,RenderTextureFormat.ARGB32);target.Create();
                world.cam.targetTexture=target;world.cam.aspect=16f/9;world.cam.enabled=false;
                image=new Texture2D(1920,1080,TextureFormat.RGB24,false);
                Say($"ready in {EditorApplication.timeSinceStartup-began:F1} s");
                now=null;ticks=0;
                return;
            }
            if(now==null)
            {
                if(todo.Count==0){Finish("done");return;}
                now=todo.Dequeue();ticks=0;
                if(now[0]=="stroller"){world.CheckStroller();Say("stroller checked");now=null;return;}
                if(now[0]=="variants"){Say(Core120Build.KeepVariants()+" material set-ups kept");now=null;return;}
                began=EditorApplication.timeSinceStartup;
                Aim(true);
                return;
            }
            if(EditorApplication.timeSinceStartup-began>(now[0]=="clip"?400:120))throw new TimeoutException(string.Join(" ",now));
            if(world.Loading)return;
            if(now[0]=="clip"){Clip();return;}
            Aim(false);
            if(ticks==0)for(int i=0;i<60;i++)world.At(32+i/15f);
            world.At(36+ticks/15f);
            world.StreetLife();
            double t=EditorApplication.timeSinceStartup;
            world.cam.Render();
            if(now[0]=="pace")
            {
                if(ticks>20)
                {
                    var on=RenderTexture.active;RenderTexture.active=target;
                    image.ReadPixels(new Rect(9,9,1,1),0,0,false);RenderTexture.active=on;
                    spent.Add((EditorApplication.timeSinceStartup-mark)*1000);
                }
                mark=EditorApplication.timeSinceStartup;
                if(++ticks<142)return;
                spent.Sort();
                Say($"{now[1]} ride at 1920x1080: p50 {spent[spent.Count/2]:F1} ms, p95 {spent[spent.Count*95/100]:F1} ms, {1000/spent[spent.Count/2]:F0} fps in the editor");
                spent.Clear();now=null;return;
            }
            if(++ticks<14)return;
            if(now[0]=="export")
            {
                Say(world.ExportScene(Path.Combine(Core120World.Data,"street"),now[1],new Vector2(F(now[2]),F(now[3])),F(now[4])));
                now=null;return;
            }
            var old=RenderTexture.active;RenderTexture.active=target;
            image.ReadPixels(new Rect(0,0,1920,1080),0,0,false);RenderTexture.active=old;image.Apply(false);
            File.WriteAllBytes(Path.Combine(Folder,now[1]+".jpg"),image.EncodeToJPG(93));
            Say($"{now[1]} at {world.cam.transform.position} {world.Instances} objects, {world.StreetPeople} people, {world.ActiveWalkers} walkers, {(EditorApplication.timeSinceStartup-t)*1000:F0} ms");
            now=null;
        }
        catch(Exception e){Say("failed "+e);Finish("failed");}
    }
    static void Clip()
    {
        bool ride=now[2]=="ride";
        float seconds=F(now[ride?6:12]);
        int frame=ticks-20,total=Mathf.RoundToInt(seconds*30);
        float along=Mathf.Clamp01(frame/(float)total);
        if(ride){world.CameraMode(int.Parse(now[3]));world.SeekRide(F(now[4])+F(now[5])*Mathf.Max(0,frame)/30f);}
        else
        {
            float s=Mathf.SmoothStep(0,1,along),x=F(now[3])+F(now[8])*s,z=F(now[4])+F(now[9])*s;
            float from=world.Ground(F(now[3]),F(now[4])),to=world.Ground(F(now[3])+F(now[8]),F(now[4])+F(now[9]));
            world.cam.transform.SetPositionAndRotation(new Vector3(x,Mathf.Lerp(from,to,s)+F(now[5])+F(now[10])*s,z),
                Quaternion.Euler(F(now[7]),F(now[6])+F(now[11])*s,0));
            world.cam.fieldOfView=62;world.cam.nearClipPlane=.1f;
        }
        world.At(30+ticks/30f);
        if(ticks%30==0)world.StreetLife();
        world.cam.Render();
        if(++ticks<=20)return;
        var old=RenderTexture.active;RenderTexture.active=target;
        image.ReadPixels(new Rect(0,0,1920,1080),0,0,false);RenderTexture.active=old;image.Apply(false);
        string folder=Path.Combine(Folder,"clip",now[1]);Directory.CreateDirectory(folder);
        File.WriteAllBytes(Path.Combine(folder,$"{frame:D4}.jpg"),image.EncodeToJPG(94));
        if(frame<total-1)return;
        Say($"{now[1]} {total} frames");now=null;
    }
    static void Aim(bool first)
    {
        if(now[0]=="clip")
        {
            if(!first)return;
            bool ride=now[2]=="ride";
            if(ride)
            {
                world.Hour(F(now[7]));
                if(!world.Riding){world.SetView(0);world.Guide(true);world.SelectStop(0);world.StartRide();}
                world.StreetBudget(true);world.SeekRide(F(now[4]));
                return;
            }
            if(world.Riding)world.LeaveJourney();
            world.Hour(F(now[13]));world.Clouds(true);
            float cx=F(now[3]),cz=F(now[4]);
            world.cam.transform.position=new Vector3(cx,world.Ground(cx,cz)+F(now[5]),cz);world.Focus(cx,cz);
            return;
        }
        if(now[0]=="ride")
        {
            if(first)
            {
                world.Hour(now.Length>5?F(now[5]):9.25f);
                if(!world.Riding){world.SetView(0);world.Guide(true);world.SelectStop(0);world.StartRide();}
                world.StreetBudget(true);
            }
            world.LookAside(now.Length>4?F(now[4]):0);
            world.CameraMode(int.Parse(now[2]));world.SeekRide(F(now[3]));
            return;
        }
        if(now[0]=="pace")
        {
            if(F(now[2])<0)
            {
                if(first){if(world.Riding)world.LeaveJourney();world.Hour(9.25f);world.SetView(0);}
                return;
            }
            if(first){world.Hour(9.25f);if(!world.Riding){world.SetView(0);world.Guide(true);world.SelectStop(0);world.StartRide();}world.StreetBudget(true);}
            world.CameraMode(0);world.SeekRide(F(now[2])+ticks*.15f);return;
        }
        if(!first)return;
        if(now[0]=="visit")
        {
            if(world.Riding)world.LeaveJourney();
            world.Visit(int.Parse(now[2]));world.Hour(now.Length>3?F(now[3]):9.25f);return;
        }
        if(now[0]=="export")
        {
            if(world.Riding)world.LeaveJourney();
            world.Hour(9.25f);float ex=F(now[2]),ez=F(now[3]);
            world.cam.transform.SetPositionAndRotation(new Vector3(ex,world.Ground(ex,ez)+2,ez),Quaternion.identity);world.Focus(ex,ez);return;
        }
        if(world.Riding)world.LeaveJourney();
        world.Hour(now.Length>8?F(now[8]):9.25f);
        float x=F(now[2]),z=F(now[3]);
        world.cam.transform.SetPositionAndRotation(new Vector3(x,world.Ground(x,z)+F(now[4]),z),Quaternion.Euler(F(now[6]),F(now[5]),0));
        world.cam.fieldOfView=now.Length>7?F(now[7]):60;world.cam.nearClipPlane=.1f;
        world.Clouds(true);world.Focus(x,z);
    }
    static void Finish(string word)
    {
        Say(word);
        Application.logMessageReceived-=Catch;
        SessionState.SetBool(Busy,false);
        File.Delete(Path.Combine(Folder,"doing.txt"));
        if(world)world.cam.targetTexture=null;
        if(target)target.Release();
        EditorApplication.ExitPlaymode();
    }
}
