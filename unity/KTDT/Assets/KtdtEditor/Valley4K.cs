using System;
using System.Globalization;
using System.IO;
using TrafficTwin.Client;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using Object=UnityEngine.Object;

namespace Ktdt.Editor
{
    [InitializeOnLoad]
    public static class Valley4K
    {
        const string Key="KTDT.UHD";
        const int Width=3840, Height=2160;
        static int index, frames;
        static bool batch;
        static bool previousCompilation;
        static AnisotropicFiltering previousFilter;
        static float previousShadow;
        static double started;
        static string folder;
        static ValleyExplorer view;
        static Camera cam;
        static ValleyBuildings blocks;
        static RegionalWorld world;
        static UniversalRenderPipelineAsset pipeline;
        static RenderPipelineAsset previous;
        static RegionalPass regional;
        sealed class RegionalPass : ScriptableRenderPass
        {
            public ValleyDistance tiles;
            public int renders;
            public bool survey;
            public override void Execute(ScriptableRenderContext context,ref RenderingData data)
            {
                var cmd=CommandBufferPool.Get("KTDT regional geometry");
                try
                {
                    tiles.Record(cmd,survey);
                    context.ExecuteCommandBuffer(cmd);
                    renders++;
                }
                finally {CommandBufferPool.Release(cmd);}
            }
        }
        static void QueueRegion(ScriptableRenderContext context,Camera rendering)
        {
            if(rendering!=cam || regional==null || !regional.tiles) return;
            rendering.GetUniversalAdditionalCameraData().scriptableRenderer.EnqueuePass(regional);
        }
        static readonly (string name,float x,float z,float distance,float pitch,float yaw,float fov,float hour)[] Shots={
            ("01-Kathmandu", -911,-1472,440,22,-26,45,16.8f),
            ("02-Boudhanath",4031.2f,780.6f,155,22,25,49,8.1f),
            ("03-Narayanhiti",-576,-40,126,43,18,51,15.7f),
            ("04-Patan",345,-4487,265,30,200,48,10.3f),
            ("05-Bhaktapur",10558,-4182,480,24,252,48,9.6f),
            ("06-Valley",700,-1300,6300,35,20,47,8.7f),
            ("07-Street",50.35f,-6193.62f,42,16,0,54,14.5f),
            ("08-Kirtipur",-4313,-5071,670,28,18,48,16.5f),
            ("09-Regional",2600,-1900,14000,59,12,48,10.3f),
            ("10-Thimi",6193,-3259,490,27,235,49,9.5f),
            ("11-Skyline",4031.2f,780.6f,340,9,6,38,15.4f),
            ("12-Bagmati",-5,-3001,480,27,88,48,16.25f),
            ("13-North",0,1,16500,90,0,48,10.8f),
            ("14-South",0,-1,16500,90,0,48,10.8f)
        };

        static Valley4K()
        {
            EditorApplication.playModeStateChanged+=state=>{
                if(state==PlayModeStateChange.EnteredPlayMode && SessionState.GetBool(Key,false))
                {
                    SessionState.EraseBool(Key);
                    batch=true;
                    EditorApplication.update+=Tick;
                }
                if(state==PlayModeStateChange.ExitingPlayMode) Cleanup();
            };
        }

        // No -quit or -nographics. The editor must render and wait for the streaming queues.
        public static void Run()
        {
            if(!Application.isBatchMode) throw new InvalidOperationException("Use Play and KTDT > 4K in an interactive editor.");
            EditorSceneManager.OpenScene("Assets/GeneratedWorld/Explorer.unity");
            SessionState.SetBool(Key,true);
            EditorApplication.EnterPlaymode();
        }

        [MenuItem("KTDT/4K/Enable regional detail in Play mode")]
        public static void Setup()
        {
            if(!Application.isPlaying) throw new InvalidOperationException("Play the regional Explorer first.");
            if(pipeline) return;
            world=Object.FindFirstObjectByType<RegionalWorld>();
            if(!world) throw new InvalidOperationException("Open GeneratedWorld/Explorer with the regional data.");
            view=world.explorer;
            cam=view.GetComponent<Camera>();
            blocks=view.roofs.GetComponent<ValleyBuildings>();
            previousCompilation=ShaderUtil.allowAsyncCompilation;
            previousFilter=QualitySettings.anisotropicFiltering;
            previousShadow=Shader.GetGlobalFloat("_KTDTShadowReach");
            ShaderUtil.allowAsyncCompilation=false;
            previous=QualitySettings.renderPipeline;
            pipeline=Object.Instantiate((UniversalRenderPipelineAsset)view.nature.lighting);
            var config=new SerializedObject(pipeline);
            config.FindProperty("m_MainLightShadowmapResolution").intValue=4096;
            config.FindProperty("m_SoftShadowsSupported").boolValue=true;
            config.ApplyModifiedPropertiesWithoutUndo();
            pipeline.msaaSampleCount=4;
            pipeline.renderScale=1;
            pipeline.shadowDistance=520;
            pipeline.shadowCascadeCount=4;
            QualitySettings.renderPipeline=pipeline;
            QualitySettings.anisotropicFiltering=AnisotropicFiltering.ForceEnable;
            Shader.SetGlobalFloat("_KTDTShadowReach",460);
            RenderSettings.sun.shadows=LightShadows.Soft;
            RenderSettings.sun.shadowStrength=.84f;
            cam.allowMSAA=true;
            cam.allowHDR=true;
            var lod=world.gameObject.AddComponent<ValleyDistance>();
            lod.Prepare(world);
            regional=new RegionalPass {tiles=lod,renderPassEvent=RenderPassEvent.AfterRenderingOpaques};
            RenderPipelineManager.beginCameraRendering+=QueueRegion;
            folder=Path.GetFullPath(Path.Combine(Application.dataPath,"../../../.ktdt_cache/Valley4K"));
            Directory.CreateDirectory(folder);
            Debug.Log($"KTDT UHD ready {SystemInfo.graphicsDeviceName} {folder}");
        }

        static void Cleanup()
        {
            EditorApplication.update-=Tick;
            RenderPipelineManager.beginCameraRendering-=QueueRegion;
            regional=null;
            if(!pipeline) return;
            if(QualitySettings.renderPipeline==pipeline) QualitySettings.renderPipeline=previous;
            ShaderUtil.allowAsyncCompilation=previousCompilation;
            QualitySettings.anisotropicFiltering=previousFilter;
            Shader.SetGlobalFloat("_KTDTShadowReach",previousShadow);
            Object.Destroy(pipeline);
            pipeline=null;
        }

        static void Finish(int code)
        {
            Cleanup();
            if(batch) EditorApplication.Exit(code);
        }

        static int lastFrame=-1;
        static void Tick()
        {
            try
            {
                if(!EditorApplication.isPlaying || Time.frameCount==lastFrame) return;
                lastFrame=Time.frameCount;
                if(lastFrame<4) return;
                if(!pipeline)
                {
                    Setup();
                    view.external=true;
                    view.HideHud();
                    view.nature.cycle=false;
                    view.nature.weather=0;
                    view.StepFrame(-999);
                    view.StepFrame(32);
                    started=EditorApplication.timeSinceStartup;
                }
                var shot=Shots[index];
                if(frames++==0)
                {
                    Debug.Log("KTDT staging "+shot.name);
                    view.nature.hour=shot.hour;
                    view.Look(shot.yaw,shot.pitch);
                    var centre=new Vector3(shot.x,world.Height(shot.x,shot.z)+2,shot.z);
                    view.MoveTo(centre-cam.transform.forward*shot.distance);
                    cam.aspect=Width/(float)Height;
                    cam.fieldOfView=shot.fov;
                    cam.orthographic=shot.pitch==90;
                    if(cam.orthographic)
                    {
                        // Two overlapping north-up plates span the exact regional raster.
                        var area=view.bounds;
                        cam.orthographicSize=area.width/(2*cam.aspect);
                        view.MoveTo(new Vector3(area.center.x,shot.distance,
                            area.center.y+shot.z*(area.height*.5f-cam.orthographicSize)));
                        cam.transform.rotation=Quaternion.Euler(90,0,0);
                    }
                    pipeline.shadowDistance=Mathf.Clamp(shot.distance*2.1f,170,1700);
                    Shader.SetGlobalFloat("_KTDTShadowReach",Mathf.Min(1250,pipeline.shadowDistance*.92f));
                    return;
                }
                if(frames<54) return;
                if(shot.distance<2000 && (blocks.ActiveTiles<1 || world.ActiveBatches<1))
                    throw new InvalidDataException("No streamed buildings or streets at "+shot.name);
                Capture(shot.name);
                index++;frames=0;
                if(index==Shots.Length)
                {
                    var lod=regional.tiles;
                    if(lod.AtlasBlocks!=lod.BuildingTiles || lod.AtlasRoads!=lod.StreetTiles)
                        throw new InvalidDataException("Incomplete north/south atlas coverage");
                    Debug.Log($"KTDT atlas verified {lod.AtlasBlocks} unique building tiles and {lod.AtlasRoads} unique street batches");
                    Debug.Log($"KTDT UHD finished {index} in {EditorApplication.timeSinceStartup-started:F1}s");
                    Finish(0);
                }
            }
            catch(Exception ex){Debug.LogException(ex);Finish(1);}
        }

        [MenuItem("KTDT/4K/Capture current view")]
        static void Single()
        {
            if(!pipeline) throw new InvalidOperationException("Enable regional detail first and wait for tiles.");
            Capture("Frame-"+DateTime.Now.ToString("yyyyMMdd-HHmmss-fff",CultureInfo.InvariantCulture));
        }

        static void Capture(string name)
        {
            var before=RenderTexture.active;
            var old=cam.targetTexture;
            var target=RenderTexture.GetTemporary(Width,Height,24,RenderTextureFormat.ARGB32,RenderTextureReadWrite.Default,4);
            var resolved=RenderTexture.GetTemporary(Width,Height,0,RenderTextureFormat.ARGB32);
            var image=new Texture2D(Width,Height,TextureFormat.RGB24,false);
            try
            {
                cam.targetTexture=target;
                int renders=regional.renders;
                regional.survey=batch && cam.orthographic;
                cam.Render();
                regional.survey=false;
                if(regional.renders<=renders) throw new InvalidOperationException("Missing regional pass");
                Debug.Log($"KTDT far tiles {name} buildings {regional.tiles.DrawnBuildings} streets {regional.tiles.DrawnStreets}");
                Graphics.Blit(target,resolved);
                RenderTexture.active=resolved;
                image.ReadPixels(new Rect(0,0,Width,Height),0,0);
                image.Apply(false);
                var bytes=image.EncodeToPNG();
                if(bytes.Length<1000000) throw new InvalidDataException("Check blank or obstructed capture");
                File.WriteAllBytes(Path.Combine(folder,name+".png"),bytes);
                Debug.Log($"KTDT UHD {name} {Width}x{Height} {blocks.ActiveTiles} detailed blocks {world.ActiveBatches} road batches {bytes.Length} bytes");
            }
            finally
            {
                cam.targetTexture=old;
                RenderTexture.active=before;
                RenderTexture.ReleaseTemporary(target);
                RenderTexture.ReleaseTemporary(resolved);
                Object.Destroy(image);
            }
        }
    }
}
