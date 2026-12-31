using System;
using System.IO;
using System.Reflection;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.HighDefinition;
using UnityEngine.SceneManagement;
using Object=UnityEngine.Object;

[InitializeOnLoad]
public static partial class Core120Studio
{
    static Core120World world;
    static string output;
    static int frame=-1,shot;
    static bool film;
    const int SequenceFrames=216;
    static readonly int[] Sequence={1,6,3,0};
    static RenderTexture target;
    static Texture2D image;
    static double start;
    static readonly (string title,float x,float z,float pitch,float yaw,float distance,float hour,int patch)[] shots={
        ("Narayanhiti",-576,-40,40,18,236,9.8f,-1),
        ("Patan",345,-4487,29,200,260,14.6f,-1),
        ("Corridor",-576,-40,17,12,63,11.4f,-1),
        ("Dallu",0,0,89.99f,0,490,11,1),
        ("Chakupat",0,0,89.99f,0,114,11,0),
        ("Central",0,-1100,48,-15,738,10.5f,-1),
        ("Bagmati",-5,-3001,32,88,430,13.4f,-1),
        ("Extent",176,-1708,90,0,12200,10.4f,-2),
        ("Street",-576,-40,4,5,40,10.6f,-1)
    };

    static void Pipeline()
    {
        const string path="Assets/Core120.asset";
        var asset=AssetDatabase.LoadAssetAtPath<HDRenderPipelineAsset>(path);
        if(!asset)
        {
            asset=ScriptableObject.CreateInstance<HDRenderPipelineAsset>();
            AssetDatabase.CreateAsset(asset,path);
        }
        var config=new SerializedObject(asset);
        var features=config.FindProperty("m_RenderPipelineSettings");
        features.FindPropertyRelative("supportSSR").boolValue=true;
        features.FindPropertyRelative("supportVolumetricClouds").boolValue=true;
        var scaling=features.FindPropertyRelative("dynamicResolutionSettings");
        scaling.FindPropertyRelative("enabled").boolValue=Application.isPlaying;
        scaling.FindPropertyRelative("minPercentage").floatValue=65f;
        scaling.FindPropertyRelative("maxPercentage").floatValue=100f;
        scaling.FindPropertyRelative("dynResType").intValue=(int)DynamicResolutionType.Software;
        config.ApplyModifiedPropertiesWithoutUndo();
        typeof(HDRenderPipelineAsset).Assembly.GetType("UnityEngine.Rendering.HighDefinition.HDRenderPipelineGlobalSettings",true)
            .GetMethod("Ensure",BindingFlags.Static|BindingFlags.NonPublic)
            .Invoke(null,new object[]{true});
        GraphicsSettings.defaultRenderPipeline=asset;
        QualitySettings.renderPipeline=asset;
        AssetDatabase.SaveAssets();
        ShaderUtil.allowAsyncCompilation=false;
        QualitySettings.anisotropicFiltering=AnisotropicFiltering.ForceEnable;
    }

    [MenuItem("KTDT/Core/Explore in Play mode")]
    public static void Explore()
    {
        if(!Application.isPlaying) throw new InvalidOperationException("Enter Play in an empty scene first.");
        if(world) return;
        Pipeline();
        foreach(var c in Object.FindObjectsByType<Camera>(FindObjectsSortMode.None)) c.enabled=false;
        foreach(var l in Object.FindObjectsByType<Light>(FindObjectsSortMode.None)) l.enabled=false;
        world=new GameObject("Kathmandu • 120.96 km²").AddComponent<Core120World>();
        world.Setup();
        Place(0);
        world.EnableExplorer();
    }
    public static void Render(){Begin(false);}
    public static void Fly(){Begin(true);}
    static void Begin(bool video)
    {
        if(!Application.isBatchMode) throw new InvalidOperationException("Use the Play menu in an interactive session.");
        EditorSceneManager.NewScene(NewSceneSetup.EmptyScene,NewSceneMode.Single);
        Pipeline();
        output=Path.Combine(Core120World.Data,video?"frames":"renders");
        Directory.CreateDirectory(output);
        world=new GameObject("Kathmandu").AddComponent<Core120World>();
        world.Setup();
        film=video;
        target=new RenderTexture(3840,2160,24,RenderTextureFormat.ARGB32);
        target.Create();
        image=new Texture2D(3840,2160,TextureFormat.RGB24,false);
        world.cam.targetTexture=target;
        world.cam.aspect=16f/9;
        world.cam.enabled=false;
        start=EditorApplication.timeSinceStartup;
        EditorApplication.update+=Tick;
        Debug.Log("KTDT core ready "+SystemInfo.graphicsDeviceName);
    }
    static void Place(int n)
    {
        var s=shots[n];
        world.hour=s.hour;
        world.Lighting();
        world.Clouds(s.patch==-1);
        float x=s.x,z=s.z;
        if(s.patch>=0)
        {
            var a=world.patches[s.patch];
            x=(float)(a.west-334488.94)+a.width/2;
            z=(float)(a.north-3066643.29)-a.height/2;
        }
        world.Focus(x,z,s.patch);
        Move(x,z,s.pitch,s.yaw,s.distance);
        world.At(32);
        Debug.Log($"KTDT focus {s.title} {world.Resident} blocks {world.Batches} road batches");
    }
    static void Move(float x,float z,float pitch,float yaw,float distance)
    {
        var t=world.cam.transform;
        t.rotation=Quaternion.Euler(pitch,yaw,0);
        t.position=new Vector3(x,world.Ground(x,z)+2,z)-t.forward*distance;
        world.cam.nearClipPlane=Mathf.Clamp(distance*.002f,.15f,16);
    }
    static void Tick()
    {
        try
        {
            if(frame<0){Place(film?Sequence[shot]:shot);frame=0;}
            if(film)
            {
                float u=Mathf.Clamp01((frame-8)/(float)(SequenceFrames-1));
                float b=.5f*u+.5f*u*u*(3-2*u);
                switch(shot)
                {
                    case 0: Move(345+115*b,-4487+28*b,34-10*b,177+35*b,380-169*b);break;
                    case 1: Move(-92+230*b,-3001,37-8*b,76+24*b,444-140*b);break;
                    case 2:
                        var d=world.patches[1];
                        Move((float)(d.west-334488.94)+d.width*.5f,(float)(d.north-3066643.29)-d.height*(.59f-.18f*b),
                            88-4*b,5-11*b,210-73*b);
                        break;
                    default: Move(-576+30*b,-40+42*b,46-24*b,-27+48*b,382-308*b);break;
                }
                world.At(32+shot*9+Mathf.Max(0,frame-8)/24f);
            }
            world.cam.Render();
            if(++frame<9)return;
            if(!(RenderPipelineManager.currentPipeline is HDRenderPipeline))
                throw new InvalidOperationException("HDRP inactive");
            var old=RenderTexture.active;
            RenderTexture.active=target;
            image.ReadPixels(new Rect(0,0,3840,2160),0,0,false);
            RenderTexture.active=old;
            image.Apply(false);
            string name=film?$"Flight-{shot*SequenceFrames+frame-9:D4}.jpg":shots[shot].title+".png";
            var bytes=film?image.EncodeToJPG(96):image.EncodeToPNG();
            File.WriteAllBytes(Path.Combine(output,name),bytes);
            if(!film||frame%24==9)Debug.Log($"KTDT native HDRP {name} {bytes.Length} bytes {EditorApplication.timeSinceStartup-start:F1}s");
            if(film)
            {
                if(frame<SequenceFrames+8)return;
                if(++shot<Sequence.Length){frame=-1;return;}
            }
            else if(++shot<shots.Length){frame=-1;return;}
            Debug.Log("KTDT completed HDRP");
            End(0);
        }
        catch(Exception ex){Debug.LogException(ex);End(1);}
    }
    static void End(int code)
    {
        EditorApplication.update-=Tick;
        world.cam.targetTexture=null;
        target.Release();
        Object.DestroyImmediate(image);
        Object.DestroyImmediate(world.gameObject);
        EditorApplication.Exit(code);
    }
}
