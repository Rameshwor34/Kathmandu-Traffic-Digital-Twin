using System;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.HighDefinition;

// Enter actual Play mode and exercise the same viewer, without touching exported frames.
public static partial class Core120Studio
{
    const string CheckKey="KTDT.Core.Check";
    static int step,last=-1,settled,frames;
    static float previousCursor;
    static double[] timings=new double[120];
    static double previous;
    static Core120Studio()
    {
        EditorApplication.playModeStateChanged+=state=>{
            if(state!=PlayModeStateChange.EnteredPlayMode||!SessionState.GetBool(CheckKey,false))return;
            SessionState.EraseBool(CheckKey);
            start=EditorApplication.timeSinceStartup;
                if(SessionState.GetBool(RideKey,false))
                {
                    SessionState.EraseBool(RideKey);
                    EditorApplication.update+=RideTick;
                }
                else if(SessionState.GetBool(TourKey,false))
                {
                    SessionState.EraseBool(TourKey);
                    EditorApplication.update+=TourTick;
                }
                else if(SessionState.GetBool(CompareKey,false))
                {
                    SessionState.EraseBool(CompareKey);
                    EditorApplication.update+=CompareTick;
                }
                else EditorApplication.update+=CheckTick;
        };
    }
    public static void Check()
    {
        if(!Application.isBatchMode&&!Core120Menu.Active)throw new InvalidOperationException("Use the KTDT menu");
        EditorSceneManager.NewScene(NewSceneSetup.EmptyScene,NewSceneMode.Single);
        SessionState.SetBool(CheckKey,true);
        EditorApplication.EnterPlaymode();
    }
    static void CheckTick()
    {
        try
        {
            if(EditorApplication.timeSinceStartup-start>180)throw new TimeoutException("Play mode did not settle");
            if(!Application.isPlaying||Time.frameCount==last)return;
            last=Time.frameCount;
            if(!world)
            {
                Core120Engine.CheckMotor();
                Core120World.CheckFlow();
                Core120World.TestJunctions();
                Explore();
                world.CheckEncounter();
                world.CheckStroller();
                world.CheckConflictReplay();
                world.CheckCrowds();
                world.CheckTrial();
                world.CheckBends();
                world.CheckArcs();
                world.CheckPhotos();
                target=new RenderTexture(1280,720,24,RenderTextureFormat.ARGB32);
                target.Create();
                world.cam.targetTexture=target;
                world.cam.aspect=16f/9;
                world.cam.enabled=false;
                image=new Texture2D(1,1,TextureFormat.RGB24,false);
                world.UseForecast();
                Debug.Log("KTDT Play weather "+world.WeatherStatus);
                return;
            }
            if(world.Resident>25||world.LaneCells>25)throw new InvalidOperationException("Resident tile budget exceeded");
            if(world.Loading)return;
            // Synchronously read back one pixel. Editor updates can otherwise run
            // without submitting images in batch mode.
            world.cam.Render();
            var active=RenderTexture.active;
            RenderTexture.active=target;
            image.ReadPixels(new Rect(640,360,1,1),0,0,false);
            RenderTexture.active=active;
            if(++settled<6)return;
            if(!(RenderPipelineManager.currentPipeline is HDRenderPipeline))throw new InvalidOperationException("Pipeline");
            bool photo=step==1||step==2;
            if(world.HasAerial!=photo || (photo?(world.Resident+world.Batches+world.visible!=0):
                (world.Resident<1||world.Batches<1)))throw new InvalidOperationException("Layer switch failed");
            if(world.cam.GetComponent<HDAdditionalCameraData>().allowDynamicResolution!=(step==3))
                throw new InvalidOperationException("Resolution mode");
            if(step==4 && frames>0)
            {
                double now=EditorApplication.timeSinceStartup;
                timings[frames-1]=(now-previous)*1000;
                previous=now;
                if(++frames<=timings.Length)return;
            }
            Debug.Log($"KTDT Play step {step}: {world.Resident} tiles, {world.Batches} batches, {world.visible} vehicles, {world.LaneCells} lane tiles, aerial {photo}");
            settled=0;
            switch(step++)
            {
                case 0: world.SetView(3);break;
                case 1: world.SetView(4);break;
                case 2:
                    world.ClearWeather();world.Adaptive(true);
                    world.SpeedColours=true;world.SetModelLanes(true);world.SetView(1);break;
                case 3:
                    if(world.LaneCells==0||!world.SpeedColours||world.Halted==0)
                        throw new InvalidOperationException("No model lanes or queue at Patan");
                    var review=new Texture2D(1280,720,TextureFormat.RGB24,false);
                    RenderTexture.active=target;
                    review.ReadPixels(new Rect(0,0,1280,720),0,0,false);
                    RenderTexture.active=active;
                    System.IO.File.WriteAllBytes(System.IO.Path.Combine(Core120World.Data,"Play.png"),review.EncodeToPNG());
                    UnityEngine.Object.DestroyImmediate(review);
                    world.SpeedColours=false;world.SetModelLanes(false);
                    world.Adaptive(false);world.SetView(0);break;
                case 4:
                    if(frames==0)
                    {
                        step=4;frames=1;settled=6;
                        previousCursor=world.cursor;
                        previous=start=EditorApplication.timeSinceStartup;
                        return;
                    }
                    if(world.cursor==previousCursor||world.visible==0||world.LaneCells!=0)
                        throw new InvalidOperationException("Replay stalled or model overlay remained");
                    var elapsed=previous-start;
                    Array.Sort(timings);
                    Debug.Log($"KTDT completed HDRP Play 120 renders in {elapsed:F3}s, 1280x720 camera, {120/elapsed:F2} fps, p50 {(timings[59]+timings[60])/2:F2} ms, p95 {timings[113]:F2} ms");
                    EditorApplication.update-=CheckTick;
                    world.cam.targetTexture=null;
                    target.Release();
                    UnityEngine.Object.DestroyImmediate(image);
                    EditorApplication.Exit(0);
                    break;
            }
        }
        catch(Exception ex)
        {
            EditorApplication.update-=CheckTick;
            Debug.LogException(ex);EditorApplication.Exit(1);
        }
    }
}
