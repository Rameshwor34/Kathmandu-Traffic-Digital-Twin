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
//   plain                                         use the shapes without the detailed kit
//   ride  <name> <mode 0-2> <distance> [turn] [hour]
//   visit <name> <place index> [hour]
//   pace  <name> <distance>                     120 ride frames (negative: overview) with a one-pixel readback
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
                Core120World.PlainMode=false;
                foreach(var line in File.ReadAllLines(Path.Combine(Folder,"doing.txt")))
                {
                    var words=line.Split(' ',StringSplitOptions.RemoveEmptyEntries);
                    if(words.Length==0)continue;
                    if(words[0]=="plain")Core120World.PlainMode=true;else todo.Enqueue(words);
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
                now=todo.Dequeue();ticks=0;began=EditorApplication.timeSinceStartup;
                Aim(true);
                return;
            }
            if(EditorApplication.timeSinceStartup-began>120)throw new TimeoutException(string.Join(" ",now));
            if(world.Loading)return;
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
            var old=RenderTexture.active;RenderTexture.active=target;
            image.ReadPixels(new Rect(0,0,1920,1080),0,0,false);RenderTexture.active=old;image.Apply(false);
            File.WriteAllBytes(Path.Combine(Folder,now[1]+".jpg"),image.EncodeToJPG(93));
            Say($"{now[1]} at {world.cam.transform.position} {world.Instances} objects, {world.StreetPeople} people, {world.ActiveWalkers} walkers, {(EditorApplication.timeSinceStartup-t)*1000:F0} ms");
            now=null;
        }
        catch(Exception e){Say("failed "+e);Finish("failed");}
    }
    static void Aim(bool first)
    {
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
