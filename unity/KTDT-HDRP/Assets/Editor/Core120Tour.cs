using System;
using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.HighDefinition;

public static partial class Core120Studio
{
    const string LaunchKey="KTDT.Core.Launch",TourKey="KTDT.Core.Tour";
    static int view,ticks;
    static readonly string[] names={"Boudhanath","Dharahara","Swayambhu","Ride","Rider","Overhead","Shops","Sunset","Ridges","Crossing"};
    static readonly int[] distanceAt={0,0,0,346,372,376,1930,0,0,1748};
    [InitializeOnLoadMethod]
    static void Listen()
    {
        EditorApplication.playModeStateChanged+=state=>{
            if(state!=PlayModeStateChange.EnteredPlayMode||!SessionState.GetBool(LaunchKey,false))return;
            SessionState.EraseBool(LaunchKey);
            EditorApplication.delayCall+=()=>{
                Application.runInBackground=false;
                Application.targetFrameRate=45;
                Core120World.BusyTraffic=true;
                Explore();
                world.Hour(9);
                world.Visit(0);
                var game=EditorWindow.GetWindow(typeof(EditorWindow).Assembly.GetType("UnityEditor.GameView"));
                game.Show();game.Focus();game.maximized=true;
            };
        };
    }
    [MenuItem("KTDT/Core/Start city guide")]
    public static void Launch()
    {
        try{Core120World.CheckGuideFiles();}
        catch(IOException e)
        {
            Debug.LogError(e.Message);
            EditorUtility.DisplayDialog("Kathmandu city guide",e.Message,"Close");
            return;
        }
        if(Application.isPlaying){Explore();world.Visit(0);return;}
        if(!EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo())return;
        EditorSceneManager.NewScene(NewSceneSetup.EmptyScene,NewSceneMode.Single);
        SessionState.SetBool(LaunchKey,true);
        EditorApplication.EnterPlaymode();
    }
    public static void Tour(){SessionState.SetBool(TourKey,true);Check();}
    static void SelectCamera()
    {
        if(view<3){world.Hour(view==2?8.4f:10.1f);world.Visit(view);return;}
        if(view==3)
        {
            world.SetView(0);world.Hour(9.25f);world.Guide(true);
            if(world.Filter("Boudha")==0||world.Filter("Dharahara")==0||world.Filter("zzz no match")!=0)
                throw new InvalidDataException("Place search");
            var route=world.SelectStop(0);
            if(route.Length<4000||route.Length>25000)throw new InvalidDataException("Unexpected itinerary "+route.Length);
            Debug.Log($"KTDT route {route.Length:F1} m, {route.links} links, {route.startGap:F1} + {route.endGap:F1} m access");
            using(var line=new StreamWriter(Path.Combine(Core120World.Data,"tour-route.csv")))
            {
                line.WriteLine("m,x,z,yaw");
                for(int i=0;i<route.Length;i+=2)
                {
                    var p=route.Sample(i);
                    line.WriteLine(FormattableString.Invariant($"{i},{p.x:F3},{p.y:F3},{route.Heading(i):F3}"));
                }
            }
            world.StartRide();
            world.SeekRide(45);world.RideAdvance(.03f,1,false);
            if(!world.Riding||world.Travelled<=45||world.Pace<=0)throw new InvalidDataException("No rider movement");
            world.SeekRide(route.Length+30);
            if(world.Travelled!=route.Length||world.Pace!=0)throw new InvalidDataException("Seek beyond arrival");
            world.SeekRide(45);world.RideAdvance(.03f,1,false);
            if(world.Pace<=0)throw new InvalidDataException("Seeking back from arrival");
            Debug.Log("KTDT arrival and resume passed");
        }
        if(view==4)
        {
            if(!world.ManualControl()||!world.ManualRide)throw new InvalidDataException("Manual mode");
            var begin=world.RiderPosition;
            for(int i=0;i<30;i++)world.Steer(1f/60,1,.08f,false);
            if((world.RiderPosition-begin).magnitude<.25f)throw new InvalidDataException("No motion along street");
            world.Steer(.05f,0,0,true);
            if(!world.Walk()||!world.OnFoot)throw new InvalidDataException("Dismount");
            world.Steer(.04f,.2f,0,false,2);
            if(!world.Walk()||world.OnFoot||!world.ManualControl()||world.ManualRide)
                throw new InvalidDataException("Remount and replan");
            Debug.Log("KTDT manual ride, brake, walk and remount passed");
            world.SetView(0);world.Guide(true);world.SelectStop(0);world.StartRide();
        }
        if(view>=3&&view<=6)
        {
            world.StreetBudget(false);
            world.CameraMode((view-3)%3);world.SeekRide(distanceAt[view]);
        }
        if(view==8)
        {
            world.Hour(9.35f);
            var p=new Vector3(1230,world.Ground(1230,-90),-90);
            world.cam.transform.position=p+new Vector3(-35,48,-42);
            world.cam.transform.LookAt(p+Vector3.up*6);
            world.cam.fieldOfView=54;
            world.Focus(p.x,p.z);
        }
        if(view==9)
        {
            world.SetView(0);world.Guide(true);world.SelectStop(0);world.StartRide();
            world.CrosswalkView();
        }
        if(view==7)
        {
            world.SeekRide(world.itinerary.Length);world.LeaveJourney();
            world.Visit(0);world.Hour(16.85f);
            if(world.Riding||world.GuideActive)throw new InvalidDataException("Exit ride");
        }
    }
    static void TourTick()
    {
        try
        {
            if(EditorApplication.timeSinceStartup-start>360)throw new TimeoutException("Tour");
            if(!Application.isPlaying||Time.frameCount==last)return;
            last=Time.frameCount;
            if(!world)
            {
                Explore();
                target=new RenderTexture(3840,2160,24,RenderTextureFormat.ARGB32);
                target.Create();
                world.cam.targetTexture=target;
                world.cam.aspect=16f/9;
                world.cam.enabled=false;
                image=new Texture2D(3840,2160,TextureFormat.RGB24,false);
                output=Path.Combine(Core120World.Data,"tour");
                Directory.CreateDirectory(output);
                SelectCamera();
                return;
            }
            if(world.Loading)return;
            if(world.Resident>25||world.Resident==0)throw new InvalidDataException("Tile budget");
            if(view==9&&ticks==0)
            {
                for(int i=0;i<141;i++)world.At(32+i/15f);
                Debug.Log("KTDT walkers at mapped crossing "+world.ActiveWalkers);
                world.CheckCrowdSpacing();
            }
            else if(view!=9)world.At(32);
            if(world.Riding&&view!=9)world.SeekRide(distanceAt[view]);
            world.StreetLife();
            world.cam.Render();
            if(++ticks<10)return;
            if(!(RenderPipelineManager.currentPipeline is HDRenderPipeline))throw new InvalidOperationException("Pipeline");
            var old=RenderTexture.active;
            RenderTexture.active=target;
            image.ReadPixels(new Rect(0,0,3840,2160),0,0,false);
            RenderTexture.active=old;
            image.Apply(false);
            byte[] bytes=image.EncodeToPNG();
            File.WriteAllBytes(Path.Combine(output,names[view]+".png"),bytes);
            Debug.Log($"KTDT tour {names[view]} {world.Resident} tiles {world.cam.transform.position} {bytes.Length} bytes");
            ticks=0;
            if(++view<names.Length){SelectCamera();return;}
            Debug.Log("KTDT completed HDRP tour");
            EditorApplication.update-=TourTick;
            EditorApplication.Exit(0);
        }
        catch(Exception e)
        {
            Debug.LogException(e);
            EditorApplication.update-=TourTick;
            EditorApplication.Exit(1);
        }
    }
}
