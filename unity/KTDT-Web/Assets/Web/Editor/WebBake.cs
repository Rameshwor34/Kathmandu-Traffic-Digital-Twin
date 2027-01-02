using System;
using System.IO;
using TrafficTwin.Client;
using UnityEditor;
using UnityEditor.Build;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace TrafficTwin.Web
{
    // Makes the two scenes of the browser version from code and builds it. Commands come from the project's Pack folder.
    public static class WebBake
    {
        const string Folder="Assets/Made";
        static double polled;

        [InitializeOnLoadMethod]
        static void Listen() { EditorApplication.update-=Poll; EditorApplication.update+=Poll; }

        static void Poll()
        {
            if(EditorApplication.timeSinceStartup<polled+1) return;
            polled=EditorApplication.timeSinceStartup;
            string path=Path.Combine(Application.dataPath,"../Pack/command.txt");
            if(!File.Exists(path)) return;
            string word=File.ReadAllText(path).Trim();
            File.Delete(path);
            Debug.Log("KTDT web command "+word);
            switch(word)
            {
                case "refresh": UnityEditor.PackageManager.Client.Resolve(); AssetDatabase.Refresh(); break;
                case "scenes": Scenes(); break;
                case "build": Scenes(); Build(); break;
                case "play": EditorSceneManager.OpenScene(Folder+"/Start.unity"); EditorApplication.isPlaying=true; break;
                case "serve": WebServe.Run(); break;
                case "stop": EditorApplication.isPlaying=false; break;
            }
        }

        static Material Paint(string name,Color colour,bool glow=false)
        {
            string path=$"{Folder}/{name}.mat";
            var m=AssetDatabase.LoadAssetAtPath<Material>(path);
            if(!m) { m=new Material(Shader.Find("Universal Render Pipeline/Lit")); AssetDatabase.CreateAsset(m,path); }
            m.color=colour;
            m.enableInstancing=true;
            m.SetFloat("_Smoothness",.12f);
            if(glow)
            {
                m.EnableKeyword("_EMISSION");
                m.globalIlluminationFlags=MaterialGlobalIlluminationFlags.RealtimeIndirectEmission;
                m.SetColor("_EmissionColor",Color.white*.01f);
            }
            EditorUtility.SetDirty(m);
            return m;
        }

        // scripts/pack_web_fronts.py makes this sheet of four by four pictures.
        static Texture2DArray Fronts()
        {
            const string path=Folder+"/fronts.png";
            var load=AssetImporter.GetAtPath(path) as TextureImporter;
            if(!load) throw new InvalidOperationException("Run scripts/pack_web_fronts.py first");
            var settings=new TextureImporterSettings();
            load.ReadTextureSettings(settings);
            settings.textureShape=TextureImporterShape.Texture2DArray;
            settings.flipbookColumns=4;
            settings.flipbookRows=4;
            settings.wrapMode=TextureWrapMode.Repeat;
            settings.filterMode=FilterMode.Trilinear;
            settings.aniso=8;
            settings.mipmapEnabled=true;
            settings.alphaSource=TextureImporterAlphaSource.FromInput;
            settings.alphaIsTransparency=false;
            load.SetTextureSettings(settings);
            load.maxTextureSize=4096;
            load.textureCompression=TextureImporterCompression.Compressed;
            load.SaveAndReimport();
            return AssetDatabase.LoadAssetAtPath<Texture2DArray>(path) ?? throw new InvalidOperationException("Fronts are not an array");
        }

        [MenuItem("KTDT/Make web scenes")]
        public static void Scenes()
        {
            Directory.CreateDirectory(Folder);
            var road=Paint("Road",new Color(.19f,.2f,.215f));
            var body=Paint("Body",Color.white);
            var glow=Paint("Glow",Color.white,true);
            var leafShader=Shader.Find("KTDT/ValleyLeaf");
            var leaf=AssetDatabase.LoadAssetAtPath<Material>(Folder+"/Leaf.mat");
            if(!leaf) { leaf=new Material(leafShader); AssetDatabase.CreateAsset(leaf,Folder+"/Leaf.mat"); }
            leaf.enableInstancing=true;   // trees are drawn as instances, and the build keeps only variants in use
            EditorUtility.SetDirty(leaf);
            var profile=AssetDatabase.LoadAssetAtPath<UniversalRenderPipelineAsset>("Assets/KtdtWorld/ValleyURP.asset");
            if(!profile) throw new InvalidOperationException("Missing render settings");
            profile.shadowDistance=170;
            profile.shadowCascadeCount=2;
            profile.msaaSampleCount=2;
            EditorUtility.SetDirty(profile);
            GraphicsSettings.defaultRenderPipeline=profile;

            var scene=EditorSceneManager.NewScene(NewSceneSetup.EmptyScene,NewSceneMode.Single);
            var sun=new GameObject("Sun").AddComponent<Light>();
            sun.type=LightType.Directional;
            sun.shadows=LightShadows.Hard;
            sun.shadowStrength=.8f;
            RenderSettings.sun=sun;
            RenderSettings.ambientMode=AmbientMode.Flat;
            RenderSettings.fog=true;
            RenderSettings.fogMode=FogMode.Linear;
            var eye=new GameObject("Camera") { tag="MainCamera" };
            var camera=eye.AddComponent<Camera>();
            camera.fieldOfView=60;
            camera.farClipPlane=65000;
            camera.allowHDR=false;
            eye.AddComponent<AudioListener>();
            eye.AddComponent<UniversalAdditionalCameraData>();
            var explorer=eye.AddComponent<ValleyExplorer>();

            var traffic=new GameObject("Traffic");
            var receiver=traffic.AddComponent<TrafficTwinReceiver>();
            receiver.enabled=false;
            var layer=traffic.AddComponent<ValleyVehicles>();
            Mesh Shape(string name) => Resources.GetBuiltinResource<Mesh>(name+".fbx");
            layer.cube=Shape("Cube");
            layer.moving=body;
            layer.halted=body;
            layer.glass=body;
            var replay=traffic.AddComponent<ValleyReplay>();
            replay.controller="regional";
            explorer.replay=replay;

            var region=new GameObject("Kathmandu region");
            var world=region.AddComponent<RegionalWorld>();
            world.terrainSource=road;
            world.roadSource=road;
            world.explorer=explorer;
            explorer.roofs=new GameObject("Regional buildings");
            var houses=explorer.roofs.AddComponent<ValleyBuildings>();
            houses.explorer=explorer;
            houses.source=road;
            explorer.roads=new GameObject("Regional streets");
            var street=traffic.AddComponent<StreetTraffic>();
            street.world=world;
            street.replay=replay;
            street.cube=layer.cube;
            street.cylinder=Shape("Cylinder");
            street.sphere=Shape("Sphere");
            street.paint=body;
            layer.street=street;
            var details=region.AddComponent<StreetDetails>();
            details.world=world;
            details.models=street;
            var people=region.AddComponent<SidewalkLife>();
            people.models=street;
            people.world=world;
            var nature=region.AddComponent<ValleyNature>();
            nature.models=street;
            nature.lighting=profile;
            nature.world=world;
            Shader Own(string name) => Shader.Find("KTDT/"+name) ?? throw new InvalidOperationException("Missing shader "+name);
            nature.skyShader=Own("ValleySky");
            nature.landShader=Own("ValleyLand");
            nature.leafShader=Own("ValleyLeaf");
            houses.frontShader=Own("ValleyFronts");
            houses.fronts=Fronts();
            explorer.mapShader=Own("ValleyMap");
            explorer.nature=nature;
            explorer.regional=true;
            region.AddComponent<WebAssets>().kept=new[]{road,body,glow,leaf};
            EditorSceneManager.SaveScene(scene,Folder+"/City.unity");

            var first=EditorSceneManager.NewScene(NewSceneSetup.EmptyScene,NewSceneMode.Single);
            new GameObject("Web").AddComponent<WebCity>();
            var blank=new GameObject("Blank").AddComponent<Camera>();
            blank.clearFlags=CameraClearFlags.SolidColor;
            blank.backgroundColor=new Color(.62f,.74f,.83f);
            EditorSceneManager.SaveScene(first,Folder+"/Start.unity");
            EditorBuildSettings.scenes=new[]{new EditorBuildSettingsScene(Folder+"/Start.unity",true),
                new EditorBuildSettingsScene(Folder+"/City.unity",true)};
            AssetDatabase.SaveAssets();
            Debug.Log("KTDT web scenes made");
        }

        [MenuItem("KTDT/Build web version")]
        public static void Build()
        {
            PlayerSettings.productName="Kathmandu";
            PlayerSettings.companyName="Rameshwor Poudel";
            PlayerSettings.WebGL.compressionFormat=WebGLCompressionFormat.Gzip;
            PlayerSettings.WebGL.decompressionFallback=true;   // GitHub Pages cannot send the content encoding
            PlayerSettings.WebGL.dataCaching=true;
            PlayerSettings.WebGL.exceptionSupport=WebGLExceptionSupport.ExplicitlyThrownExceptionsOnly;
            PlayerSettings.WebGL.initialMemorySize=256;
            PlayerSettings.WebGL.maximumMemorySize=2048;
            PlayerSettings.WebGL.powerPreference=WebGLPowerPreference.HighPerformance;
            PlayerSettings.colorSpace=ColorSpace.Linear;
            PlayerSettings.stripEngineCode=true;
            PlayerSettings.SetManagedStrippingLevel(NamedBuildTarget.WebGL,ManagedStrippingLevel.Low);
            PlayerSettings.SetIl2CppCodeGeneration(NamedBuildTarget.WebGL,Il2CppCodeGeneration.OptimizeSpeed);
            string target=Path.GetFullPath(Path.Combine(Application.dataPath,"../Site/unity"));
            var result=BuildPipeline.BuildPlayer(new BuildPlayerOptions {
                scenes=new[]{Folder+"/Start.unity",Folder+"/City.unity"}, locationPathName=target,
                target=BuildTarget.WebGL, options=BuildOptions.None });
            Debug.Log($"KTDT web build {result.summary.result} errors={result.summary.totalErrors} bytes={result.summary.totalSize} time={result.summary.totalTime}");
        }
    }
}
