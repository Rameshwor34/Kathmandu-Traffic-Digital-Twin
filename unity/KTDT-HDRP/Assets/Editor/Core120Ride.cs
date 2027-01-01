using System;
using System.IO;
using UnityEditor;
using UnityEngine;

public static partial class Core120Studio
{
    const string RideKey="KTDT.Core.Ride";
    static int sample=-20;
    static double[] cost=new double[360];
    static readonly (double idle,double prep,double stream,double details,int queue,int rebuild,int gc)[] profileFrames=new (double,double,double,double,int,int,int)[5400];
    static readonly double[] renderMs=new double[5400],readMs=new double[5400];
    const string UHDKey="KTDT.Core.Ride4K";
    static bool uhd,endurance;
    const string EnduranceKey="KTDT.Core.Endurance";
    public static void Endurance(){SessionState.SetBool(EnduranceKey,true);Ride4K();}
    public static void Ride4K(){SessionState.SetBool(UHDKey,true);Ride();}
    public static void Ride(){SessionState.SetBool(RideKey,true);Check();}
    static void RideTick()
    {
        try
        {
            if(EditorApplication.timeSinceStartup-start>600)throw new TimeoutException();
            if(!Application.isPlaying||last==Time.frameCount)return;
            last=Time.frameCount;
            if(!world)
            {
                Explore();world.scripted=true;world.Hour(9.25f);
                world.SetView(0);world.Guide(true);world.SelectStop(0);world.StartRide();
                if(Environment.GetEnvironmentVariable("KTDT_LIGHT_RIDE")=="1")
                {
                    world.LightRide(true);
                    Debug.Log("KTDT native light street effects");
                }
                uhd=SessionState.GetBool(UHDKey,false);SessionState.EraseBool(UHDKey);
                endurance=SessionState.GetBool(EnduranceKey,false);SessionState.EraseBool(EnduranceKey);
                if(uhd)cost=new double[endurance?5400:1800];
                target=new RenderTexture(uhd?3840:1280,uhd?2160:720,24,RenderTextureFormat.ARGB32);target.Create();
                Debug.Log($"KTDT ride {target.width}x{target.height} samples {cost.Length}");
                world.cam.enabled=false;world.cam.targetTexture=target;world.cam.aspect=16f/9;
                image=new Texture2D(1,1,TextureFormat.RGB24,false);
                return;
            }
            int i=Math.Max(sample,0);
            double enter=EditorApplication.timeSinceStartup;
            world.ReplayRide(285+i*.8f,32+i/15f);
            if(sample>=0)profileFrames[i]=((enter-previous)*1000,(EditorApplication.timeSinceStartup-enter)*1000,
                world.StreamMs,world.DetailMs,world.StreamWork,world.DetailWork,GC.CollectionCount(0));
            if(sample<0&&world.Loading)return;
            double beforeRender=EditorApplication.timeSinceStartup;
            world.cam.Render();
            double beforeRead=EditorApplication.timeSinceStartup;
            renderMs[i]=(beforeRead-beforeRender)*1000;
            var old=RenderTexture.active;RenderTexture.active=target;
            image.ReadPixels(new Rect(target.width/2,target.height/2,1,1),0,0,false);
            RenderTexture.active=old;
            readMs[i]=(EditorApplication.timeSinceStartup-beforeRead)*1000;
            if(sample>=0)cost[sample]=(EditorApplication.timeSinceStartup-previous)*1000;
            if(uhd&&sample%300==299)Debug.Log($"KTDT UHD {sample+1} frames, {world.Resident} cells, {world.Travelled:F1} m");
            if(++sample>=cost.Length)
            {
                double total=0;int slow=0;
                string file=endurance?"endurance-times.csv":uhd?"ride4k-times.csv":"ride-times.csv";
                using(var f=new StreamWriter(Path.Combine(Core120World.Data,file)))
                {
                    f.WriteLine("frame,ms");
                    for(int j=0;j<cost.Length;j++)
                    {
                        total+=cost[j];if(cost[j]>50)slow++;
                        f.WriteLine(FormattableString.Invariant($"{j},{cost[j]:F4}"));
                    }
                }
                using(var log=new StreamWriter(Path.Combine(Core120World.Data,"profile-"+file)))
                {
                    log.WriteLine("frame,ms,editor,prep,stream,details,queue,rebuild,gc,render,readback");
                    for(int j=0;j<cost.Length;j++)
                    {
                        var s=profileFrames[j];
                        log.WriteLine(FormattableString.Invariant($"{j},{cost[j]:F4},{s.idle:F4},{s.prep:F4},{s.stream:F4},{s.details:F4},{s.queue},{s.rebuild},{s.gc},{renderMs[j]:F4},{readMs[j]:F4}"));
                    }
                }
                if(uhd)
                {
                    // Read the last displayed frame outside the timed interval.
                    var capture=new Texture2D(3840,2160,TextureFormat.RGB24,false);
                    RenderTexture.active=target;
                    capture.ReadPixels(new Rect(0,0,3840,2160),0,0,false);capture.Apply(false);
                    RenderTexture.active=old;
                    File.WriteAllBytes(Path.Combine(Core120World.Data,endurance?"Endurance.png":"Ride4K.png"),capture.EncodeToPNG());
                    UnityEngine.Object.DestroyImmediate(capture);
                }
                Debug.Log($"KTDT local yield events {world.YieldEvents}");
                world.SeekRide(285);world.At(32);
                float from=world.Travelled;
                for(int n=1;n<=900;n++)
                {
                    world.RideAdvance(1f/30,0,false);
                    world.At(32+n/30f);
                }
                if(world.Travelled-from<25)throw new InvalidDataException("Rider failed to advance");
                Debug.Log($"KTDT unscripted pace moved {world.Travelled-from:F2} m in 30 model seconds");
                Array.Sort(cost);
                double Percent(int p)=>cost[(int)Math.Ceiling(cost.Length*p/100.0)-1];
                Debug.Log($"KTDT completed HDRP moving ride {cost.Length*1000/total:F2} fps p50 {Percent(50):F2} p95 {Percent(95):F2} p99 {Percent(99):F2} max {Percent(100):F2} over50 {slow}");
                EditorApplication.update-=RideTick; EditorApplication.Exit(0);
            }
            previous=EditorApplication.timeSinceStartup;
        }
        catch(Exception e){Debug.LogException(e);EditorApplication.update-=RideTick;EditorApplication.Exit(1);}
    }
}
