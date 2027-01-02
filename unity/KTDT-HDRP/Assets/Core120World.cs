using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.HighDefinition;
using CesiumForUnity;
using Unity.Mathematics;

// Authoring viewer. All spatial assets stay in the sibling Explorer and local bake.
// An orthophoto shows a dated observation. Buildings and traffic are separate modes.
public sealed partial class Core120World : MonoBehaviour
{
#if UNITY_EDITOR
    public static readonly string Root=Path.GetFullPath(Path.Combine(Application.dataPath,"../../.."));
    public static readonly string Data=Path.Combine(Root,".ktdt_cache/core120");
    static readonly string Region=Path.Combine(Root,"unity/KTDT/Assets/StreamingAssets/Valley");
#else
    // The Windows app carries its own copy, made by scripts/package_core120_app.py.
    public static readonly string Root=Application.streamingAssetsPath;
    public static readonly string Data=Path.Combine(Root,"core120");
    static readonly string Region=Path.Combine(Root,"Valley");
#endif
#if UNITY_EDITOR
    static bool KeepReadable=>KeepMeshes;
#else
    const bool KeepReadable=false;
#endif
    public const float West=-5823.94f, North=3331.71f;
    public Camera cam;
    Light sun;
    VolumeProfile profile;
    Fog fog;
    Exposure exposure;
    Material land,asphalt,paint,paving;
    readonly Material[] fronts=new Material[8], roofs=new Material[12];
    readonly Dictionary<int,GameObject> tiles=new(), streets=new();
    readonly List<(int cell,int kind,long offset,int count)> index=new();
    GameObject plate;
    Texture2D surveyTexture;
    Material surveyMaterial;
    public bool HasAerial=>plate!=null;
    readonly List<UnityEngine.Object> owned=new();
    [Serializable] public class Patch {public string name;public double west,north;public float width,height;}
    [Serializable] public class Survey {public Patch[] patches;}
    public Patch[] patches;
    float[] dem;
    float x0,z0;
    int nx,nz;
    public int Resident=>tiles.Count;
    public int Batches=>streets.Count;
    public bool Interactive;
    public int radius=2;
    bool streetBudget,lightRide;
    public void LightRide(bool value)
    {
        lightRide=value;
        ApplyRideEffects();
    }
    void ApplyRideEffects()
    {
        bool fast=lightRide&&streetBudget;
        var hd=cam.GetComponent<HDAdditionalCameraData>();
        hd.antialiasing=fast?HDAdditionalCameraData.AntialiasingMode.FastApproximateAntialiasing:
            HDAdditionalCameraData.AntialiasingMode.TemporalAntialiasing;
        if(profile.TryGet<ScreenSpaceAmbientOcclusion>(out var ao))ao.intensity.Override(fast?0:HasKit?.75f:1.1f);
        if(profile.TryGet<ContactShadows>(out var contact))contact.enable.Override(!fast);
    }
    public void StreetBudget(bool street)
    {
        if(streetBudget==street||!Interactive)return;
        streetBudget=street;
        ApplyRideEffects();
        var cameraData=cam.GetComponent<HDAdditionalCameraData>();
        cameraData.customRenderingSettings=street;
        // The ride uses opaque facades, windows and vehicle glass. No decals,
        // diffusion profiles or refracting surfaces are submitted to this camera.
        if(street)
        {
            foreach(var pass in new[]{FrameSettingsField.SubsurfaceScattering,FrameSettingsField.Decals,
                FrameSettingsField.TransparentPrepass,FrameSettingsField.TransparentPostpass,
                FrameSettingsField.TransparentObjects,FrameSettingsField.Distortion,FrameSettingsField.Refraction,
                FrameSettingsField.MotionBlur,FrameSettingsField.DepthOfField,FrameSettingsField.Bloom,
                FrameSettingsField.SSR,FrameSettingsField.Volumetrics,FrameSettingsField.SSGI})
            {
                // The distant snow peaks are the one blended surface of the detailed kit.
                if(HasKit&&pass==FrameSettingsField.TransparentObjects)continue;
                cameraData.renderingPathCustomFrameSettingsOverrideMask.mask[(uint)pass]=true;
                cameraData.renderingPathCustomFrameSettings.SetEnabled(pass,false);
            }
        }
        cameraData.TAAQuality=street?HDAdditionalCameraData.TAAQualityLevel.Low:HDAdditionalCameraData.TAAQualityLevel.Medium;
        // Concentrate the directional shadow atlas near the rider. Keep the
        // authoring camera and aerial views at full range.
        sun.GetComponent<HDAdditionalLightData>().SetShadowResolution(street?2048:4096);
        if(profile.TryGet<HDShadowSettings>(out var shadows))
            shadows.maxShadowDistance.Override(street?185:750);
        // Limit screen-space samples in the street preset. Render targets stay native.
        var level=(int)(street?ScalableSettingLevelParameter.Level.Low:ScalableSettingLevelParameter.Level.Medium);
        if(profile.TryGet<ScreenSpaceAmbientOcclusion>(out var ao))ao.quality.Override(level);
        if(profile.TryGet<ContactShadows>(out var contacts))
        {
            contacts.quality.Override(level);
            contacts.maxDistance.Override(street?38:100);
        }
        fog.enableVolumetricFog.Override(!street);
        if(profile.TryGet<ScreenSpaceReflection>(out var reflections))
            reflections.enabled.Override(!street);
        cx=-100;
    }
    public float hour=15;
    public bool haze;
    public float cursor=32;
    public T Own<T>(T obj) where T:UnityEngine.Object {owned.Add(obj);return obj;}
    public GameObject Node(string label,Transform parent=null)
    {
        var obj=new GameObject(label);
        obj.transform.SetParent(parent?parent:transform,false);
        return obj;
    }

    Material Lit(Color tint,float gloss=.16f,Texture2D image=null,bool unlit=false)
    {
        var shader=Shader.Find(unlit?"HDRP/Unlit":"HDRP/Lit");
        if(!shader) throw new InvalidOperationException("Missing HDRP shader");
        var m=Own(new Material(shader){enableInstancing=true});
        m.SetColor(unlit?"_UnlitColor":"_BaseColor",tint);
        if(image) m.SetTexture(unlit?"_UnlitColorMap":"_BaseColorMap",image);
        if(!unlit) m.SetFloat("_Smoothness",gloss);
        m.SetFloat("_DoubleSidedEnable",1);
        m.SetFloat("_CullMode",0);
        m.SetFloat("_CullModeForward",0);
        m.SetFloat("_CullModeDepthOnly",0);
        HDMaterial.ValidateMaterial(m);
        return m;
    }

    Texture2D ImageFile(string path)
    {
        var tex=Own(new Texture2D(2,2,TextureFormat.RGBA32,true));
        if(!tex.LoadImage(File.ReadAllBytes(path),true)) throw new InvalidDataException(path);
        tex.wrapMode=TextureWrapMode.Clamp;
        tex.anisoLevel=8;
        return tex;
    }

    // Repeating illustrative masonry, lintels and window modules, no surveyed facades.
    Texture2D Finish(int style)
    {
        var tex=Own(new Texture2D(512,256,TextureFormat.RGBA32,true));
        var pixels=new Color32[512*256];
        var random=new System.Random(23+style);
        var tints=new[]{"A5553C","E1C6A4","B1C2BA","C78463","B5A294","95452E","E6D7B5","D5AD69"};
        ColorUtility.TryParseHtmlString("#"+tints[style],out var tint);
        for(int y=0;y<256;y++) for(int x=0;x<512;x++)
        {
            int u=x%256;
            float grain=(float)random.NextDouble();
            float edge=(u<10 || u>246)?.83f:1;
            float wear=.92f+.12f*Mathf.PerlinNoise(.09f*x,.024f*y+style);
            Color rgb=tint*((.88f+grain*.18f)*edge*wear);
            if(style==0||style==5)
            {
                int bx=(x+((y/8)%2)*11)%23;
                if(bx==0||y%8==0) rgb=Color.Lerp(rgb,new Color(.61f,.55f,.48f),.6f);
                else rgb*=.85f+.25f*Mathf.PerlinNoise((x-bx)*.18f,(y/8)*.6f);
            }
            if(y>236||u<9)rgb=Color.Lerp(rgb,new Color(.8f,.78f,.72f),style==0||style==5?.12f:.38f);
            // Streaks below the projecting floor slab, strongest near joints.
            float runoff=Mathf.PerlinNoise(.067f*x+style,.0045f*y);
            rgb*=1-Mathf.Max(0,runoff-.43f)*Mathf.SmoothStep(0,.62f,(y-130)/108f);
            if(y>219&&y<=236) rgb*=.55f+(236-y)*.022f;
            int inset=style==1?33:style==4?65:style==2?27:52;
            if(u>inset&&u<256-inset&&y>62&&y<197)
            {
                rgb=new Color(.16f,.14f,.13f);
                if(u>inset+8&&u<248-inset&&y>70&&y<188 && Mathf.Abs(u-128)>3 && Mathf.Abs(y-155)>3)
                {
                    float glow=.75f+y*.003f+.09f*Mathf.PerlinNoise(x/22f,y/21f);
                    rgb=(x>=256?new Color(.22f,.30f,.34f):new Color(.13f,.19f,.22f))*glow;
                    if(u<67 || y>177) rgb*=.59f;
                    if(y<155 && u>150 && style%2==1) rgb=Color.Lerp(rgb,tint,.18f);
                    if(style==0||style==5)
                    {
                        bool lattice=style==5&&y>157?((u+y)%19<3||(u-y+256)%19<3):(u%18<3||y%22<3);
                        if(lattice)rgb=new Color(.275f,.143f,.084f)*(.87f+grain*.23f);
                        else if(y>157)rgb=Color.Lerp(rgb,new Color(.38f,.47f,.53f),.39f);
                    }
                    if(style==6&&u>128&&y<151)rgb=new Color(.61f,.49f,.39f)*(.76f+.23f*Mathf.Sin(u*.42f));
                    if(style==1||style==2)rgb*=1.12f+.12f*Mathf.Sin(u*.3f);
                    float pane=(u-inset)/(256f-2*inset);
                    if(style!=0&&style!=5)
                    {
                        if(x>=256&&style%2==0&&y<151&&(pane<.31f||pane>.73f))
                            rgb=Color.Lerp(rgb,new Color(.72f,.58f,.41f),.48f+.21f*Mathf.Cos(u*.52f));
                        if(y>157)rgb=Color.Lerp(rgb,new Color(.51f,.59f,.64f),.24f);
                        if((style==4||style==3)&&y<151&&y%16<2)rgb*=.45f;
                        if(pane<.1f||pane>.9f||y<76)rgb*=.71f;
                    }
                }
            }
            if(u>inset-9&&u<265-inset&&(y>=197&&y<204||y>56&&y<=62))
                rgb=(style==0||style==5)?new Color(.29f,.15f,.084f):new Color(.78f,.73f,.66f);
            if(u>inset-9&&u<265-inset&&y>48&&y<=56) rgb*=.66f;
            if(y<55)
            {
                float edgeDistance=Mathf.Min(Mathf.Abs(u-inset),Mathf.Abs(u-256+inset));
                rgb*=1-.21f*Mathf.Exp(-edgeDistance*.115f)*(.45f+.55f*Mathf.PerlinNoise(x*.16f,y*.036f));
            }
            pixels[x+512*y]=rgb;
        }
        tex.SetPixels32(pixels);
        tex.anisoLevel=8;tex.Apply(true,true);
        return tex;
    }

    public void Setup()
    {
        var geo=Node("WGS84 anchor • local UTM grid remains authoritative").AddComponent<CesiumGeoreference>();
        geo.SetOriginLongitudeLatitudeHeight(85.32120160723105,27.713946496733634,1300);
        var test=new double3(427.1,17.2,-611.2);
        var roundtrip=math.distance(test,geo.TransformEarthCenteredEarthFixedPositionToUnity(
            geo.TransformUnityPositionToEarthCenteredEarthFixed(test)));
        if(!(roundtrip<.00001)) throw new InvalidDataException("Cesium origin transform");
        Debug.Log("KTDT Cesium roundtrip m "+roundtrip.ToString("G5"));
        cam=Node("Core camera").AddComponent<Camera>();
        cam.tag="MainCamera";
        cam.nearClipPlane=.45f;cam.farClipPlane=45000;cam.allowHDR=true;cam.fieldOfView=48;
        var hd=cam.gameObject.AddComponent<HDAdditionalCameraData>();
        hd.clearColorMode=HDAdditionalCameraData.ClearColorMode.Sky;
        hd.antialiasing=HDAdditionalCameraData.AntialiasingMode.TemporalAntialiasing;
        hd.volumeLayerMask=1;
        sun=Node("Sun").AddComponent<Light>();
        sun.type=LightType.Directional;
        var light=sun.gameObject.AddComponent<HDAdditionalLightData>();
        light.EnableShadows(true);
        light.SetShadowResolution(4096);
        RenderSettings.sun=sun;
        if(HasKitFiles)for(int i=0;i<5;i++)
        {
            // Four sky directions and one ground bounce stand in for baked indirect light.
            var part=sky[i]=Node(i<4?"Sky shade "+i:"Ground bounce").AddComponent<Light>();
            part.type=LightType.Directional;
            part.color=i==4?new Color(1,.90f,.76f):i%2==0?new Color(.80f,.89f,1):new Color(1,.96f,.90f);
            var extra=part.gameObject.AddComponent<HDAdditionalLightData>();
            extra.EnableShadows(false);extra.interactsWithSky=false;extra.affectSpecular=false;
        }
        // Weak sky fill approximates the missing indirect bounce in this unbaked scene.
        fill=Node("Diffuse sky approximation").AddComponent<Light>();
        fill.type=LightType.Directional;
        fill.color=new Color(.62f,.79f,1);
        var bounce=fill.gameObject.AddComponent<HDAdditionalLightData>();
        bounce.EnableShadows(false);bounce.interactsWithSky=false;
        var volume=Node("Atmosphere").AddComponent<Volume>();
        volume.isGlobal=true;volume.priority=800;
        profile=Own(ScriptableObject.CreateInstance<VolumeProfile>());
        volume.sharedProfile=profile;
        profile.Add<VisualEnvironment>().skyType.Override(SkySettings.GetUniqueID<PhysicallyBasedSky>());
        profile.Add<PhysicallyBasedSky>();
        var clouds=profile.Add<VolumetricClouds>();
        clouds.enable.Override(true);clouds.bottomAltitude.Override(2400);
        clouds.densityMultiplier.Override(.18f);
        exposure=profile.Add<Exposure>();
        exposure.mode.Override(ExposureMode.Fixed);
        profile.Add<Tonemapping>().mode.Override(TonemappingMode.ACES);
        profile.Add<WhiteBalance>().temperature.Override(-17f);
        var ao=profile.Add<ScreenSpaceAmbientOcclusion>();ao.intensity.Override(1.1f);
        var contact=profile.Add<ContactShadows>();contact.enable.Override(true);
        contact.length.Override(.32f);contact.maxDistance.Override(100);
        profile.Add<ScreenSpaceReflection>().enabled.Override(true);
        var shadows=profile.Add<HDShadowSettings>();
        shadows.maxShadowDistance.Override(750);
        if(HasKitFiles)
        {
            // Softer sky shade and a little warmth, closer to a hazy Kathmandu morning.
            if(profile.TryGet<VisualEnvironment>(out var air))air.skyAmbientMode.Override(SkyAmbientMode.Dynamic);
            softShade=profile.Add<IndirectLightingController>();
            var tone=profile.Add<ColorAdjustments>();
            tone.contrast.Override(-11);tone.saturation.Override(-2);tone.postExposure.Override(.18f);
            if(profile.TryGet<WhiteBalance>(out var balance))balance.temperature.Override(-5);
            ao.intensity.Override(.75f);
        }
        fog=profile.Add<Fog>();fog.enabled.Override(true);
        fog.enableVolumetricFog.Override(true);fog.baseHeight.Override(0);
        fog.maximumHeight.Override(1400);fog.depthExtent.Override(350);
        Lighting();
        using(var r=new BinaryReader(File.OpenRead(Path.Combine(Region,"surface.bin"))))
        {
            if(new string(r.ReadChars(4))!="KTV1") throw new InvalidDataException();
            nx=r.ReadInt32();nz=r.ReadInt32();x0=r.ReadSingle();z0=r.ReadSingle();
            if(nx!=1344||nz!=1216) throw new InvalidDataException("DEM extent");
            dem=new float[(nx+1)*(nz+1)];
            var bytes=r.ReadBytes(dem.Length*4);
            Buffer.BlockCopy(bytes,0,dem,0,dem.Length*4);
        }
        land=Lit(Color.white,.04f,ImageFile(Path.Combine(Region,"satellite.jpg")));
        asphalt=Lit(new Color(.29f,.29f,.30f),.14f,Grain(4,false));
        paint=HasKitFiles?Lit(new Color(.93f,.91f,.84f),.2f,Grain(4,false)):Lit(new Color(.86f,.84f,.76f));paving=Lit(new Color(.53f,.49f,.44f));
        for(int i=0;i<8;i++) fronts[i]=Lit(Color.white,.19f,Finish(i));
        var codes=new[]{"968D84","A9A299","8CA3A8","B16348","AE4D3A","77493A","78342D","EEEBDD","858580","527E9B","443F39","AF9050"};
        for(int i=0;i<codes.Length;i++)
        {
            ColorUtility.TryParseHtmlString("#"+codes[i],out var rgb);
            roofs[i]=Lit(rgb,i==2||i==9?.43f:.1f,Grain(i,true));
        }
        PrepareKit();
        ReadRidges();ReadDoors();LoadPhotos();ReadBridge();
        PrepareObjects();
        GroundCover();
        for(int j=0;j<nz;j+=128) for(int i=0;i<nx;i+=128)
            Grid("DEM",x0+30*i,z0-30*j,30*Math.Min(128,nx-i),30*Math.Min(128,nz-j),
                Math.Min(128,nx-i),Math.Min(128,nz-j),land,false);
        using(var r=new BinaryReader(File.OpenRead(Path.Combine(Region,"streets.bin"))))
        {
            if(new string(r.ReadChars(4))!="KTR1") throw new InvalidDataException();
            int n=r.ReadInt32();
            for(int i=0;i<n;i++)
            {
                int cell=r.ReadInt32(),kind=r.ReadInt32(),count=r.ReadInt32();
                index.Add((cell,kind,r.BaseStream.Position,count));
                r.BaseStream.Position+=count*32L;
            }
        }
        patches=JsonUtility.FromJson<Survey>(File.ReadAllText(Path.Combine(Data,"patches.json"))).patches;
        PrepareTraffic();
    }

    void SelectAerial(int number)
    {
        if(plate)
        {
            Free(plate);
            owned.Remove(surveyMaterial);
            owned.Remove(surveyTexture);
            DestroyImmediate(surveyMaterial);
            DestroyImmediate(surveyTexture);
            plate=null;
        }
        if(number>=0)
        {
            var patch=patches[number];
            surveyTexture=ImageFile(Path.Combine(Data,patch.name+".png"));
            surveyMaterial=Lit(Color.white,.05f,surveyTexture);
            surveyMaterial.SetFloat("_AlphaCutoffEnable",1);surveyMaterial.SetFloat("_AlphaCutoff",.5f);
            HDMaterial.ValidateMaterial(surveyMaterial);
            plate=Grid(patch.name,(float)(patch.west-334488.94),(float)(patch.north-3066643.29),
                patch.width,patch.height,192,192,surveyMaterial,true);
        }
    }

    Light fill;
    readonly Light[] sky=new Light[5];
    IndirectLightingController softShade;
    public void Clouds(bool enabled)
    {
        if(profile.TryGet<VolumetricClouds>(out var clouds)) clouds.enable.Override(enabled);
    }
    public void Lighting()
    {
        float arc=(hour-6)*15;
        float raw=Mathf.Sin(arc*Mathf.Deg2Rad);
        float day=Mathf.Clamp01(raw*1.35f);
        bool rich=HasKitFiles;
        // The detailed view keeps some light through sunset and lets the sky scatter a white sun.
        float key=rich?Mathf.Max(day,.10f):Mathf.Max(.001f,day);
        float low=rich?Mathf.Clamp01(1-day/.42f):0;
        dusk=rich?Mathf.SmoothStep(0,1,Mathf.Clamp01((.34f-day)/.30f)):0;
        lampScale=Mathf.Pow(2,13.02f+Mathf.Log(key,2));
        sun.transform.rotation=Quaternion.Euler(rich?Mathf.Max(-1.2f,62*raw):62*raw,-93+arc,0);
        sun.color=Color.Lerp(rich?new Color(1,.50f,.22f):new Color(1,.62f,.4f),new Color(1,.964f,.905f),day);
        sun.GetComponent<HDAdditionalLightData>().SetIntensity(rich?key*Mathf.Lerp(1,1.5f,low)*Mathf.Clamp01(1.1f+raw*9)*(haze?26000:76000):day*(haze?26000:85000),LightUnit.Lux);
        fill.transform.rotation=Quaternion.Euler(48,87+arc,0);
        fill.GetComponent<HDAdditionalLightData>().SetIntensity(Mathf.Max(3,(rich?key:day)*(haze?9800:19500)*(rich?.1f:1)),LightUnit.Lux);
        for(int i=0;i<5;i++)if(sky[i])
        {
            sky[i].transform.rotation=Quaternion.Euler(i==4?-62:34,-93+arc+50+90*i,0);
            // Towards sunset the side facing the sun turns warm and the rest of the sky blue.
            bool warm=i==0||i==3;
            var noon=i==4?new Color(1,.90f,.76f):i%2==0?new Color(.80f,.89f,1):new Color(1,.96f,.90f);
            sky[i].color=Color.Lerp(noon,i==4?new Color(.55f,.55f,.70f):warm?new Color(1,.74f,.60f):new Color(.64f,.74f,1),low);
            sky[i].GetComponent<HDAdditionalLightData>().SetIntensity(Mathf.Max(1.5f,key*Mathf.Lerp(1,.62f,low)*(i==4?8000:15500)*(haze?.6f:1)),LightUnit.Lux);
        }
        // Shop lamps take over as daylight falls; brightness is in the camera's exposure scale.
        if(stock)stock.SetColor("_EmissiveColor",new Color(1,.80f,.56f)*(Mathf.Clamp01((.62f-day)*2.4f)*.62f*lampScale));
        NightLights();DuskSky(day,raw,arc-93);
        if(softShade)softShade.indirectDiffuseLightingMultiplier.Override(Mathf.Lerp(1.1f,1.35f,day));
        fog.meanFreePath.Override(haze?1800:HasKitFiles?4300:6700);
        exposure.fixedExposure.Override(13.02f-.45f*low+Mathf.Log(key,2)-(haze?1:0));
    }

    public float Ground(float x,float z)
    {
        float u=Mathf.Clamp((x-x0)/30,0,nx-.001f),v=Mathf.Clamp((z0-z)/30,0,nz-.001f);
        int i=(int)u,j=(int)v,k=i+j*(nx+1);
        u-=i;v-=j;
        return u+v<=1 ? dem[k]*(1-u-v)+dem[k+1]*u+dem[k+nx+1]*v :
            dem[k+nx+2]*(u+v-1)+dem[k+nx+1]*(1-u)+dem[k+1]*(1-v);
    }

    GameObject Grid(string label,float west,float north,float w,float h,int cols,int rows,Material mat,bool patch)
    {
        Vector3[] p=new Vector3[(cols+1)*(rows+1)];
        Vector2[] uv=new Vector2[p.Length];
        int[] idx=new int[cols*rows*6];
        int m=0;
        for(int j=0;j<=rows;j++) for(int i=0;i<=cols;i++)
        {
            float u=i/(float)cols,v=j/(float)rows,x=west+w*u,z=north-h*v;
            int k=i+j*(cols+1);
            p[k]=new Vector3(x,Ground(x,z)+(patch?.55f:0),z);
            uv[k]=patch?new Vector2(u,1-v):new Vector2((x-x0)/(nx*30),1-(z0-z)/(nz*30));
            if(i==cols||j==rows) continue;
            idx[m++]=k;idx[m++]=k+1;idx[m++]=k+cols+1;
            idx[m++]=k+cols+1;idx[m++]=k+1;idx[m++]=k+cols+2;
        }
        var obj=Geometry(label,transform,p,uv,new[]{idx},new[]{mat});
        if(!patch&&cols%4==0&&rows%4==0)
        {
            var filter=obj.GetComponent<MeshFilter>();
            var distant=Own(new Mesh{name="Distant valley",vertices=p,uv=uv,triangles=DistantIndices(cols,rows)});
            distant.RecalculateNormals();distant.UploadMeshData(!KeepReadable);
            terrainLevels.Add((filter,filter.sharedMesh,distant));
        }
        return obj;
    }

    GameObject Geometry(string label,Transform parent,Vector3[] points,Vector2[] uv,int[][] triangles,Material[] materials,bool tangents=true,bool flat=false)
    {
        var go=Node(label,parent);
        var mesh=new Mesh {name="Core "+label,indexFormat=IndexFormat.UInt32,vertices=points,uv=uv,subMeshCount=triangles.Length};
        for(int i=0;i<triangles.Length;i++) mesh.SetTriangles(triangles[i],i,false);
        mesh.RecalculateBounds();mesh.RecalculateNormals();if(tangents)mesh.RecalculateTangents();
        if(flat&&HasKit)mesh.uv2=Array.ConvertAll(points,p=>new Vector2(p.x+p.y*.37f,p.z+p.y*.71f)/4);
        mesh.UploadMeshData(!KeepReadable);
        go.AddComponent<MeshFilter>().sharedMesh=mesh;
        go.AddComponent<MeshRenderer>().sharedMaterials=materials;
        return go;
    }

    void OnDestroy()
    {
        ReleasePhoto();
        building?.Dispose();building=null;
        foreach(var tile in terrainLevels)if(tile.filter)tile.filter.sharedMesh=tile.full;
        foreach(var f in GetComponentsInChildren<MeshFilter>(true))
            if(f.sharedMesh&&f.sharedMesh.name.StartsWith("Core ")) DestroyImmediate(f.sharedMesh);
        foreach(var o in owned) if(o) DestroyImmediate(o);
    }
}
