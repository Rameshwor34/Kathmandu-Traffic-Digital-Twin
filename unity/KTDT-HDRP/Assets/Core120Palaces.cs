using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.HighDefinition;

// Palace buildings of the two durbar squares on mapped outlines and courtyards (scripts/core120_palaces.py).
// Windows, doors, roofs and towers are generic elements placed by rule, not a survey of the monuments.
// Also: street lamps and lit windows after sunset, both illustrative.
public sealed partial class Core120World
{
    [Serializable] sealed class PalacePart {public string k;public float x,y,z,yaw,w,h;}
    [Serializable] sealed class PalaceRing {public float[] p;}
    [Serializable] sealed class Palace
    {
        public string id,name;
        public float x,z,top;
        public PalaceRing[] rings;
        public PalacePart[] parts;
        [NonSerialized] public Rect box;
        [NonSerialized] public int kind;
    }
    [Serializable] sealed class PalaceFile {public Palace[] items;}
    Palace[] palaces=Array.Empty<Palace>();
    readonly Dictionary<string,int> palaceKinds=new();
    public int Palaces=>palaces.Length;
    void ReadPalaces()
    {
        string file=Path.Combine(KitDir,"palaces.json");
        if(!File.Exists(file))return;
        var brick=Painted("brick","brick_n","brick_m",1);
        var wood=Lit(new Color(.17f,.095f,.055f),.34f);Roughen(wood,groundDetail,new(.5f,.5f));
        var lime=Lit(new Color(.80f,.77f,.69f),.22f);Roughen(lime,groundDetail,new(1,1));
        lime.SetFloat("_DetailAlbedoScale",.22f);lime.SetFloat("_DetailNormalScale",.1f);HDMaterial.ValidateMaterial(lime);
        var materials=new[]{brick,roofs[6],paving,wood,lime};
        foreach(var n in new[]{"pwin","pbay","pgold","pdoor","pstrut","pfinial","gbay","gdoor"})
        {
            palaceKinds[n]=kinds.Count;
            AddKind(ReadShape(n,Painted(n,null,n+"_m")),70,60,190,n=="pstrut"?420:900);
        }
        var all=JsonUtility.FromJson<PalaceFile>(File.ReadAllText(file)).items;
        foreach(var p in all)
        {
            float a=1e9f,b=1e9f,c=-1e9f,d=-1e9f;
            foreach(var r in p.rings)for(int i=0;i<r.p.Length;i+=2)
            {
                a=Mathf.Min(a,r.p[i]);c=Mathf.Max(c,r.p[i]);b=Mathf.Min(b,r.p[i+1]);d=Mathf.Max(d,r.p[i+1]);
            }
            p.box=Rect.MinMaxRect(a,b,c,d);p.kind=kinds.Count;
            AddKind(ReadShape("palace"+p.id,materials),520,2600);
        }
        palaces=all;
        Debug.Log("KTDT palace buildings on mapped outlines "+palaces.Length);
    }
    // Inside the solid part of a palace, or within the margin of one of its walls.
    bool InPalace(float x,float z,float margin)
    {
        foreach(var p in palaces)
        {
            if(x<p.box.xMin-margin||x>p.box.xMax+margin||z<p.box.yMin-margin||z>p.box.yMax+margin)continue;
            bool inside=false;
            var q=new Vector2(x,z);
            foreach(var r in p.rings)for(int i=0;i+3<r.p.Length;i+=2)
            {
                var a=new Vector2(r.p[i],r.p[i+1]);var b=new Vector2(r.p[i+2],r.p[i+3]);
                if(SegmentGap(q,a,b)<margin*margin)return true;
                if(a.y>z!=b.y>z&&x<a.x+(z-a.y)*(b.x-a.x)/(b.y-a.y))inside=!inside;
            }
            if(inside)return true;
        }
        return false;
    }
    void PlantPalaces(int id,BlockData data)
    {
        foreach(var p in palaces)
        {
            if(Mathf.FloorToInt((p.x-West)/480)+25*Mathf.FloorToInt((North-p.z)/480)!=id)continue;
            float sum=0;int n=0;
            var outline=p.rings[0].p;
            for(int i=0;i<outline.Length;i+=2){sum+=Ground(outline[i],outline[i+1]);n++;}
            float y=sum/n+.12f;
            data.planted.Add(new Placed{kind=p.kind,at=new Vector3(p.x,y,p.z),yaw=0,size=1});
            foreach(var part in p.parts)
                data.planted.Add(new Placed{kind=palaceKinds[part.k],at=new Vector3(part.x,y+part.y,part.z),yaw=part.yaw,size=1,
                    stretch=new Vector3(part.w,part.h,1)});
            foreach(var r in p.rings)for(int i=0;i+3<r.p.Length;i+=2)
                data.obstacles.Add((new(r.p[i],r.p[i+1]),new(r.p[i+2],r.p[i+3]),.3f));
        }
    }

    // ---- after sunset ----
    float dusk,lampScale;
    readonly Dictionary<int,Vector3[]> posts=new();
    readonly List<Light> lampPool=new();
    readonly List<(float d,Vector3 p)> nearPosts=new();
    Material lampGlow;
    Mesh lampBulb;
    readonly List<Matrix4x4> bulbs=new();
    float lampClock=-9;
    void WindowGlow(Material m,string name)
    {
        if(!Has(name+"_e"))return;
        m.SetTexture("_EmissiveColorMap",Packed(name+"_e"));m.SetTextureScale("_EmissiveColorMap",new(.5f,.25f));
        m.SetFloat("_EmissiveExposureWeight",1);
        HDMaterial.ValidateMaterial(m);
    }
    // HDRP 14's physical sky has no ozone and turns brown at sunset, so the evening uses a computed one:
    // blue overhead, orange around the sun and a pink band opposite. Colours are chosen by eye.
    Cubemap evening;
    void DuskSky(float day,float raw,float sunYaw)
    {
        if(!HasKitFiles||!profile.TryGet<VisualEnvironment>(out var air))return;
        bool on=day<.46f;
        air.skyType.Override(on?SkySettings.GetUniqueID<HDRISky>():SkySettings.GetUniqueID<PhysicallyBasedSky>());
        if(!on)return;
        if(!profile.TryGet<HDRISky>(out var dome))dome=profile.Add<HDRISky>();
        const int n=96;
        if(!evening)evening=Own(new Cubemap(n,TextureFormat.RGBAHalf,true){name="Evening sky"});
        float night=Mathf.Clamp01(.5f-raw*6),late=Mathf.Clamp01(1-day/.46f);
        var sunWay=Quaternion.Euler(0,sunYaw+180,0)*Vector3.forward;
        Vector3 C(float r,float g,float b)=>new(r,g,b);
        var zenith=Vector3.Lerp(Vector3.Lerp(C(.17f,.33f,.68f),C(.10f,.17f,.42f),late),C(.030f,.055f,.16f),night);
        var facing=Vector3.Lerp(Vector3.Lerp(C(.95f,.78f,.58f),C(1.30f,.62f,.26f),late),C(.62f,.25f,.16f),night);
        var behind=Vector3.Lerp(Vector3.Lerp(C(.50f,.62f,.84f),C(.56f,.44f,.60f),late),C(.15f,.15f,.30f),night);
        var halo=Vector3.Lerp(C(1.5f,1.0f,.55f),C(1.1f,.34f,.12f),Mathf.Max(late*.7f,night));
        var pixels=new Color[n*n];
        for(int f=0;f<6;f++)
        {
            for(int y=0;y<n;y++)for(int x=0;x<n;x++)
            {
                float u=2*(x+.5f)/n-1,v=2*(y+.5f)/n-1;
                var d=(f switch{0=>C(1,-v,-u),1=>C(-1,-v,u),2=>C(u,1,v),3=>C(u,-1,-v),4=>C(u,-v,1),_=>C(-u,-v,-1)}).normalized;
                float up=Mathf.Max(0,d.y),flat=Mathf.Max(.001f,Mathf.Sqrt(d.x*d.x+d.z*d.z));
                float near=.5f+.5f*(d.x*sunWay.x+d.z*sunWay.z)/flat;
                var rim=Vector3.Lerp(behind,facing,near*near);
                var c=Vector3.Lerp(zenith,rim,Mathf.Pow(1-up,4.2f));
                float angle=Mathf.Acos(Mathf.Clamp(Vector3.Dot(d,(sunWay+Vector3.up*.03f).normalized),-1,1));
                c+=halo*(Mathf.Exp(-angle*3.6f)*.55f);
                if(d.y<0)c*=Mathf.Lerp(1,.35f,Mathf.Clamp01(-d.y*6));
                pixels[y*n+x]=new Color(c.x,c.y,c.z,1);
            }
            evening.SetPixels(pixels,(CubemapFace)f);
        }
        evening.Apply(true);
        dome.hdriSky.Override(evening);
        dome.skyIntensityMode.Override(SkyIntensityMode.Multiplier);
        dome.multiplier.Override(lampScale*.95f);
        dome.exposure.Override(0);
        dome.updateMode.Override(EnvironmentUpdateMode.OnChanged);
        // The cubemap object stays the same, so a tiny turn makes HDRP refresh the ambient light.
        dome.rotation.Override((Time.frameCount%7)*.01f);
    }
    void NightLights()
    {
        if(!HasKit)return;
        foreach(var set in new[]{fronts,otherFronts})foreach(var m in set)
            if(m&&m.HasProperty("_EmissiveColor"))m.SetColor("_EmissiveColor",new Color(1,.80f,.58f)*(dusk*lampScale*1.1f));
        lampClock=-9;
    }
    int LampPost;
    void MakeLampPost()
    {
        var parts=new List<CombineInstance>();
        void Part(PrimitiveType type,Vector3 at,Quaternion turn,Vector3 size)
        {
            var g=GameObject.CreatePrimitive(type);
            parts.Add(new CombineInstance{mesh=g.GetComponent<MeshFilter>().sharedMesh,transform=Matrix4x4.TRS(at,turn,size)});
            DestroyImmediate(g);
        }
        Part(PrimitiveType.Cylinder,new(0,3.15f,0),Quaternion.identity,new(.13f,3.15f,.13f));
        Part(PrimitiveType.Cylinder,new(0,.3f,0),Quaternion.identity,new(.24f,.3f,.24f));
        Part(PrimitiveType.Cylinder,new(0,6.28f,.75f),Quaternion.Euler(86,0,0),new(.07f,.78f,.07f));
        Part(PrimitiveType.Cube,new(0,6.33f,1.5f),Quaternion.identity,new(.26f,.09f,.62f));
        Part(PrimitiveType.Cube,new(0,6.75f,-.1f),Quaternion.Euler(-28,0,0),new(.95f,.04f,.62f));
        var mesh=Own(new Mesh{name="Lamp post"});mesh.CombineMeshes(parts.ToArray(),true,true);
        LampPost=kinds.Count;
        AddKind(new Shape3{lods=new[]{mesh},materials=new[]{Lit(new Color(.33f,.35f,.36f),.45f)}},60,420);
    }
    readonly List<Matrix4x4> heads=new(),tails=new();
    Material headGlow,tailGlow;
    readonly List<Light> beams=new();
    void VehicleLamps(Vector3 eye)
    {
        heads.Clear();tails.Clear();
        int lit=0;
        void Beam(Vector3 at,Quaternion turn)
        {
            if(beams.Count<=lit)
            {
                var l=Node("Headlight "+lit).AddComponent<Light>();
                l.type=LightType.Spot;l.spotAngle=58;l.range=42;l.color=new Color(1,.93f,.80f);
                l.gameObject.AddComponent<HDAdditionalLightData>().EnableShadows(false);
                beams.Add(l);
            }
            var b=beams[lit++];b.enabled=true;
            b.transform.SetPositionAndRotation(at,turn*Quaternion.Euler(7,0,0));
            b.GetComponent<HDAdditionalLightData>().SetIntensity(dusk*lampScale*130,LightUnit.Candela);
        }
        void Lamps(Transform t,int type)
        {
            float wide=type==0?0:type==2?.95f:.62f,high=type==0?.95f:type==2?.85f:.68f,back=type==0?2.0f:type==2?10.6f:4.1f;
            for(int s=-1;s<=(type==0?-1:1);s+=2)
            {
                float x=type==0?0:s*wide;
                heads.Add(Matrix4x4.TRS(t.TransformPoint(new Vector3(x,high,.03f)),t.rotation,new Vector3(.19f,.15f,.07f)));
                tails.Add(Matrix4x4.TRS(t.TransformPoint(new Vector3(x,high+.08f,-back)),t.rotation,new Vector3(.20f,.10f,.06f)));
            }
        }
        for(int i=0;i<cars.Count;i++)
        {
            if(!cars[i].activeSelf)continue;
            var t=cars[i].transform;float d=(t.position-eye).sqrMagnitude;
            if(d>420*420||heads.Count>380)continue;
            var mesh=vehicleSlots[i].filter.sharedMesh;
            int type=mesh==bike.lods[0]||mesh==bike.lods[1]?0:mesh==coach.lods[0]||mesh==coach.lods[1]?2:1;
            Lamps(t,type);
            if(d<60*60&&lit<8)Beam(t.TransformPoint(new Vector3(0,.8f,.1f)),t.rotation);
        }
        if(Riding&&rider&&!walking)Beam(rider.transform.TransformPoint(new Vector3(0,1f,.1f)),rider.transform.rotation);
        for(int i=lit;i<beams.Count;i++)beams[i].enabled=false;
        if(!headGlow)
        {
            headGlow=Lit(Color.white,.5f);tailGlow=Lit(Color.red,.5f);
            foreach(var m in new[]{headGlow,tailGlow}){m.SetFloat("_EmissiveExposureWeight",1);HDMaterial.ValidateMaterial(m);}
        }
        headGlow.SetColor("_EmissiveColor",new Color(1,.93f,.78f)*(dusk*lampScale*5));
        tailGlow.SetColor("_EmissiveColor",new Color(1,.05f,.02f)*(dusk*lampScale*2.4f));
        var box=new Bounds(eye,Vector3.one*3000);
        if(heads.Count>0)Graphics.RenderMeshInstanced(new RenderParams(headGlow){worldBounds=box},lampBulb,0,heads);
        if(tails.Count>0)Graphics.RenderMeshInstanced(new RenderParams(tailGlow){worldBounds=box},lampBulb,0,tails);
    }
    // A dozen unshadowed lights follow the nearest mapped-street lamp posts.
    void StreetLamps()
    {
        if(!HasKit)return;
        var eye=cam.transform.position;
        if(dusk<.05f){foreach(var l in lampPool)l.enabled=false;foreach(var l in beams)l.enabled=false;return;}
        if(!lampGlow)
        {
            lampGlow=Lit(new Color(1,.85f,.6f),.2f);
            lampGlow.SetFloat("_EmissiveExposureWeight",1);HDMaterial.ValidateMaterial(lampGlow);
            var ball=GameObject.CreatePrimitive(PrimitiveType.Sphere);
            lampBulb=ball.GetComponent<MeshFilter>().sharedMesh;DestroyImmediate(ball);
        }
        if(Mathf.Abs(Time.realtimeSinceStartup-lampClock)>.4f)
        {
            lampClock=Time.realtimeSinceStartup;
            nearPosts.Clear();bulbs.Clear();
            foreach(var block in posts.Values)foreach(var p in block)
            {
                float d=(p-eye).sqrMagnitude;
                if(d<700*700&&bulbs.Count<1000)bulbs.Add(Matrix4x4.TRS(p+Vector3.up*6.22f,Quaternion.identity,new Vector3(.5f,.16f,.5f)));
                if(d<95*95)nearPosts.Add((d,p));
            }
            nearPosts.Sort((a,b)=>a.d.CompareTo(b.d));
            lampGlow.SetColor("_EmissiveColor",new Color(1,.72f,.40f)*(dusk*lampScale*2.6f));
            for(int i=0;i<14;i++)
            {
                if(lampPool.Count<=i)
                {
                    var l=Node("Street lamp light "+i).AddComponent<Light>();
                    l.type=LightType.Spot;l.spotAngle=150;l.range=26;l.color=new Color(1,.74f,.44f);
                    var extra=l.gameObject.AddComponent<HDAdditionalLightData>();
                    extra.EnableShadows(false);extra.affectSpecular=true;
                    l.transform.rotation=Quaternion.Euler(90,0,0);
                    lampPool.Add(l);
                }
                bool on=i<nearPosts.Count;
                lampPool[i].enabled=on;
                if(!on)continue;
                lampPool[i].transform.position=nearPosts[i].p+Vector3.up*6.0f;
                lampPool[i].GetComponent<HDAdditionalLightData>().SetIntensity(dusk*lampScale*150,LightUnit.Candela);
            }
        }
        VehicleLamps(eye);
        if(bulbs.Count>0)Graphics.RenderMeshInstanced(new RenderParams(lampGlow){shadowCastingMode=ShadowCastingMode.Off,
            worldBounds=new Bounds(eye,Vector3.one*3000)},lampBulb,0,bulbs);
    }
}
