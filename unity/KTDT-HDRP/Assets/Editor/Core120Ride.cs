using System;
using System.IO;
using UnityEditor;
using UnityEngine;

public static partial class Core120Studio
{
    const string RideKey="KTDT.Core.Ride";
    static int sample=-20;
    static double[] cost=new double[360];
    public static void Ride(){SessionState.SetBool(RideKey,true);Check();}
    static void RideTick()
    {
        try
        {
            if(EditorApplication.timeSinceStartup-start>240)throw new TimeoutException();
            if(!Application.isPlaying||last==Time.frameCount)return;
            last=Time.frameCount;
            if(!world)
            {
                Explore();world.scripted=true;world.Hour(9.25f);
                world.SetView(0);world.Guide(true);world.SelectStop(0);world.StartRide();
                target=new RenderTexture(1280,720,24,RenderTextureFormat.ARGB32);target.Create();
                world.cam.enabled=false;world.cam.targetTexture=target;world.cam.aspect=16f/9;
                image=new Texture2D(1,1,TextureFormat.RGB24,false);
                return;
            }
            int i=Math.Max(sample,0);
            world.ReplayRide(285+i*.8f,32+i/15f);
            if(sample<0&&world.Loading)return;
            world.cam.Render();
            var old=RenderTexture.active;RenderTexture.active=target;
            image.ReadPixels(new Rect(640,360,1,1),0,0,false);
            RenderTexture.active=old;
            if(sample>=0)cost[sample]=(EditorApplication.timeSinceStartup-previous)*1000;
            if(++sample>=360)
            {
                double total=0;int slow=0;
                using(var f=new StreamWriter(Path.Combine(Core120World.Data,"ride-times.csv")))
                {
                    f.WriteLine("frame,ms");
                    for(int j=0;j<cost.Length;j++)
                    {
                        total+=cost[j];if(cost[j]>50)slow++;
                        f.WriteLine(FormattableString.Invariant($"{j},{cost[j]:F4}"));
                    }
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
                Debug.Log($"KTDT completed HDRP moving ride {360000/total:F2} fps p50 {cost[179]:F2} p95 {cost[341]:F2} p99 {cost[356]:F2} max {cost[359]:F2} over50 {slow}");
                EditorApplication.update-=RideTick; EditorApplication.Exit(0);
            }
            previous=EditorApplication.timeSinceStartup;
        }
        catch(Exception e){Debug.LogException(e);EditorApplication.update-=RideTick;EditorApplication.Exit(1);}
    }
}
