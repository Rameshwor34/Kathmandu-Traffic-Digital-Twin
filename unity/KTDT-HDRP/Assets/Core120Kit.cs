using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.HighDefinition;

// Detailed illustrative models and weathered surfaces made by scripts/core120_kit_*.py.
// Without the local kit the viewer keeps its plain shapes. Nothing here is surveyed.
public sealed partial class Core120World
{
    static string KitDir=>Path.Combine(Data,"kit");
    public bool HasKit {get;private set;}
    public static bool PlainMode;

    Texture2D Packed(string name,bool linear=false)
    {
        var bytes=File.ReadAllBytes(Path.Combine(KitDir,name+".ktt"));
        if(bytes[0]!='K'||bytes[1]!='T'||bytes[2]!='T'||bytes[3]!='1')throw new InvalidDataException(name);
        int kind=BitConverter.ToInt32(bytes,4);
        var format=kind==1?TextureFormat.DXT1:kind==3?TextureFormat.DXT5:TextureFormat.BC5;
        var tex=Own(new Texture2D(BitConverter.ToInt32(bytes,8),BitConverter.ToInt32(bytes,12),format,
            BitConverter.ToInt32(bytes,16),linear||kind==5){name=name,wrapMode=TextureWrapMode.Repeat,anisoLevel=12});
        var data=tex.GetRawTextureData<byte>();
        if(data.Length!=bytes.Length-20)throw new InvalidDataException($"{name}: {data.Length} for {bytes.Length-20}");
        Unity.Collections.NativeArray<byte>.Copy(bytes,20,data,0,data.Length);
        tex.Apply(false,true);
        return tex;
    }
    static bool Has(string name)=>File.Exists(Path.Combine(KitDir,name+".ktt"));
    Material Painted(string colour,string normal,string mask,float bump=1,Vector2? tiling=null)
    {
        var m=Lit(Color.white,.3f,Packed(colour));
        if(normal!=null){m.SetTexture("_NormalMap",Packed(normal,true));m.SetFloat("_NormalScale",bump);}
        if(mask!=null)
        {
            m.SetTexture("_MaskMap",Packed(mask,true));
            m.SetFloat("_SmoothnessRemapMin",0);m.SetFloat("_SmoothnessRemapMax",1);
            m.SetFloat("_MetallicRemapMin",0);m.SetFloat("_MetallicRemapMax",1);
        }
        if(tiling.HasValue)m.SetTextureScale("_BaseColorMap",tiling.Value);
        HDMaterial.ValidateMaterial(m);
        return m;
    }
    static void Cutout(Material m,float limit)
    {
        m.SetFloat("_AlphaCutoffEnable",1);m.SetFloat("_AlphaCutoff",limit);
        m.SetFloat("_DoubleSidedNormalMode",2);
        m.SetVector("_DoubleSidedConstants",new Vector4(1,1,1,0));
        HDMaterial.ValidateMaterial(m);
    }

    // ---- models ----
    sealed class Shape3 {public Mesh[] lods;public Material[] materials;}
    Shape3 ReadShape(string name,params Material[] materials)
    {
        using var r=new BinaryReader(File.OpenRead(Path.Combine(KitDir,name+".kmd")));
        if(new string(r.ReadChars(4))!="KMD1")throw new InvalidDataException(name);
        var shape=new Shape3{lods=new Mesh[r.ReadInt32()],materials=materials};
        for(int l=0;l<shape.lods.Length;l++)
        {
            int parts=r.ReadInt32(),start=0;
            var points=new List<Vector3>();var normals=new List<Vector3>();var uv=new List<Vector2>();
            var tris=new List<int[]>();
            for(int s=0;s<parts;s++)
            {
                int n=r.ReadInt32(),t=r.ReadInt32();
                for(int i=0;i<n;i++)points.Add(new(r.ReadSingle(),r.ReadSingle(),r.ReadSingle()));
                for(int i=0;i<n;i++)normals.Add(new(r.ReadSingle(),r.ReadSingle(),r.ReadSingle()));
                for(int i=0;i<n;i++)uv.Add(new(r.ReadSingle(),r.ReadSingle()));
                var index=new int[t*3];
                for(int i=0;i<index.Length;i++)index[i]=r.ReadInt32()+start;
                tris.Add(index);start+=n;
            }
            var mesh=Own(new Mesh{name=name+" "+l,indexFormat=IndexFormat.UInt32});
            mesh.SetVertices(points);mesh.SetNormals(normals);mesh.SetUVs(0,uv);
            mesh.subMeshCount=parts;
            for(int s=0;s<parts;s++)mesh.SetTriangles(tris[s],s,false);
            mesh.RecalculateBounds();mesh.RecalculateTangents();mesh.UploadMeshData(!KeepReadable);
            shape.lods[l]=mesh;
        }
        return shape;
    }

    // ---- repeated objects, drawn as instances from each resident block ----
    struct Placed {public int kind;public Vector3 at,stretch;public float yaw,size;}
    sealed class Kind {public Shape3 shape;public float[] range;public float shadow;public List<Matrix4x4>[] near,far;}
    readonly List<Kind> kinds=new();
    readonly Dictionary<int,Placed[]> planted=new();
    readonly List<Placed> staged=new();
    Vector3 sortedAt=new(1e9f,0,0);
    int sortedRevision=-1,stageRevision,instanceCount;
    public int Instances=>instanceCount;
    const int Trees=0,Tank=6,Solar=7,Stall=8,Cart=9,Pots=10,Tea=11,Goods=12,Parked=13,ParkedCar=16,Dog=19,Cow=20,Pigeon=21;

    void AddKind(Shape3 shape,float shadow,params float[] range)
    {
        var k=new Kind{shape=shape,range=range,shadow=shadow,near=new List<Matrix4x4>[range.Length],
            far=new List<Matrix4x4>[range.Length]};
        for(int i=0;i<range.Length;i++){k.near[i]=new();k.far[i]=new();}
        kinds.Add(k);
    }
    float kitClock;
    int kitFrame=-1;
    Vector3 kitEye;
    // Called with every traffic step; objects are submitted once per frame and camera place.
    void KitFrame(float dt)
    {
        if(!HasKit)return;
        Bystanders(dt);FollowSkyline();
        if(kitFrame==Time.frameCount&&kitEye==cam.transform.position)return;
        kitFrame=Time.frameCount;kitEye=cam.transform.position;
        StreetLamps();
        DrawInstances();
    }
    void DrawInstances()
    {
        if(!illustrative||currentPatch!=-1)return;
        var eye=cam.transform.position;
        int stamp=wallRevision*31+stageRevision*7+planted.Count+(streetBudget?1:0);
        if(stamp!=sortedRevision||(eye-sortedAt).sqrMagnitude>(eye.y-Ground(eye.x,eye.z)>90?400:16))
        {
            sortedRevision=stamp;sortedAt=eye;instanceCount=0;
            foreach(var k in kinds)for(int i=0;i<k.range.Length;i++){k.near[i].Clear();k.far[i].Clear();}
            foreach(var block in planted.Values)foreach(var p in block)Sort(p,eye);
            foreach(var p in staged)Sort(p,eye);
        }
        foreach(var k in kinds)
        for(int i=0;i<k.range.Length;i++)
        {
            Submit(k,i,k.near[i],ShadowCastingMode.On);
            Submit(k,i,k.far[i],ShadowCastingMode.Off);
        }
    }
    void Sort(Placed p,Vector3 eye)
    {
        var k=kinds[p.kind];
        float d=(p.at-eye).magnitude;
        for(int i=0;i<k.range.Length;i++)
            if(d<k.range[i])
            {
                (d<k.shadow?k.near:k.far)[i].Add(Matrix4x4.TRS(p.at,Quaternion.Euler(0,p.yaw,0),
                    p.stretch.y>0?p.stretch:Vector3.one*p.size));
                instanceCount++;
                return;
            }
    }
    void Submit(Kind k,int level,List<Matrix4x4> list,ShadowCastingMode shadow)
    {
        if(list.Count==0)return;
        var mesh=k.shape.lods[Math.Min(level,k.shape.lods.Length-1)];
        for(int s=0;s<mesh.subMeshCount;s++)
        {
            var rp=new RenderParams(k.shape.materials[s]){shadowCastingMode=shadow,receiveShadows=true,
                worldBounds=new Bounds(sortedAt,Vector3.one*5000)};
            for(int i=0;i<list.Count;i+=450)
                Graphics.RenderMeshInstanced(rp,mesh,s,list,Math.Min(450,list.Count-i),i);
        }
    }

    // ---- vehicles ----
    Shape3 bike,parkedBike,hatch,cab,coach;
    Material[] bikePaint,carPaint,busPaint,riders;
    Material cabPaint;
    void PrepareKit()
    {
        HasKit=HasKitFiles;
        if(!HasKit){Debug.Log("KTDT plain shapes; run scripts/core120_kit_*.py for the detailed kit");return;}
        double begin=Time.realtimeSinceStartupAsDouble;
        for(int i=0;i<8;i++)
        {
            fronts[i]=Painted("front"+i,$"front{i}_n",$"front{i}_m",1.1f,new(.5f,.25f));
            otherFronts[i]=Painted("front"+(i+8),$"front{i+8}_n",$"front{i+8}_m",1.1f,new(.5f,.25f));
        }
        for(int i=0;i<12;i++)roofs[i]=Painted("roof"+i,$"roof{i}_n",$"roof{i}_m");
        for(int i=0;i<8;i++){WindowGlow(fronts[i],"front"+i);WindowGlow(otherFronts[i],"front"+(i+8));}
        asphalt=Painted("asphalt","asphalt_n","asphalt_m",1.2f,new(.5f,.5f));
        paving=Painted("paving","paving_n","paving_m",1.2f);
        setts=Painted("setts","setts_n","setts_m",1.1f,new(1.5f,1.5f));
        var detail=Packed("ground_d",true);
        groundDetail=detail;
        Roughen(land,detail,new(nx*30/5f,nz*30/5f));
        Material[] Set(string name,int count,Texture2D mask)
        {
            var set=new Material[count];
            for(int i=0;i<count;i++)
            {
                set[i]=Lit(Color.white,.5f,Packed(name+"_"+i));
                set[i].SetTexture("_MaskMap",mask);
                set[i].SetFloat("_SmoothnessRemapMax",1);set[i].SetFloat("_MetallicRemapMax",1);
                HDMaterial.ValidateMaterial(set[i]);
            }
            return set;
        }
        bikePaint=Set("bike",11,Packed("bike_m",true));
        carPaint=Set("car",11,Packed("car_m",true));
        busPaint=Set("bus",11,Packed("bus_m",true));
        cabPaint=Set("taxi",1,Packed("taxi_m",true))[0];
        PreparePeople();
        bike=ReadShape("bike");hatch=ReadShape("car");cab=ReadShape("taxi");coach=ReadShape("bus");

        var leaves=Lit(new Color(.86f,.84f,.74f),.12f,Packed("trees"));Cutout(leaves,.38f);
        for(int i=0;i<6;i++)AddKind(ReadShape("tree"+i,leaves),430,52,175,2600);
        Material Plain(string name,string variant=null)
        {
            var m=Lit(Color.white,.4f,Packed(variant??name));
            m.SetTexture("_MaskMap",Packed(name+"_m",true));
            m.SetFloat("_SmoothnessRemapMax",1);m.SetFloat("_MetallicRemapMax",1);
            HDMaterial.ValidateMaterial(m);return m;
        }
        AddKind(ReadShape("tank",Plain("tank")),320,70,900);
        AddKind(ReadShape("solar",Plain("solar")),320,70,800);
        AddKind(ReadShape("stall",Plain("stall")),150,34,220);
        AddKind(ReadShape("cart",Plain("cart")),150,34,220);
        AddKind(ReadShape("pots",Plain("pots")),90,30,160);
        AddKind(ReadShape("tea",Plain("tea")),90,30,160);
        AddKind(ReadShape("goods",Plain("goods")),90,30,160);
        for(int i=0;i<3;i++)AddKind(ReadShape("parked",Plain("parked","parked_"+i)),120,26,190);
        // Parked cars reuse the traffic models; the origin is the front bumper.
        AddKind(new Shape3{lods=hatch.lods,materials=new[]{carPaint[3]}},170,40,320);
        AddKind(new Shape3{lods=hatch.lods,materials=new[]{carPaint[5]}},170,40,320);
        AddKind(new Shape3{lods=cab.lods,materials=new[]{cabPaint}},170,40,320);
        Material Coat(string name)=>Lit(Color.white,.22f,Packed(name));
        AddKind(ReadShape("dog",Coat("dog")),90,24,140);
        AddKind(ReadShape("cow",Coat("cow")),140,30,260);
        AddKind(ReadShape("pigeon",Coat("pigeon")),40,14,70);
        ReadTemples();ReadPalaces();PrepareRitual();MakeLampPost();OldSquares();Skyline();
        Debug.Log($"KTDT detailed kit loaded in {Time.realtimeSinceStartupAsDouble-begin:F1} s");
    }
    // Grain in the second texture channel for palette-coloured geometry.
    void OverDetail(Material m,float tone,float relief)
    {
        m.SetTexture("_DetailMap",groundDetail);m.SetFloat("_LinkDetailsWithBase",0);
        m.SetFloat("_UVDetail",1);m.SetColor("_UVDetailsMappingMask",new Color(0,1,0,0));
        m.SetFloat("_DetailAlbedoScale",tone);m.SetFloat("_DetailNormalScale",relief);m.SetFloat("_DetailSmoothnessScale",0);
        HDMaterial.ValidateMaterial(m);
    }
    static bool HasKitFiles=>!PlainMode&&File.Exists(Path.Combine(KitDir,"people.bin"))&&Has("front15")&&Has("trees");
    readonly Material[] otherFronts=new Material[8];
    Material setts;
    Texture2D groundDetail;
    static void Roughen(Material m,Texture2D detail,Vector2 repeat)
    {
        if(!detail)return;
        m.SetTexture("_DetailMap",detail);m.SetFloat("_LinkDetailsWithBase",0);
        m.SetTextureScale("_DetailMap",repeat);
        m.SetFloat("_DetailAlbedoScale",.9f);m.SetFloat("_DetailNormalScale",.45f);m.SetFloat("_DetailSmoothnessScale",0);
        HDMaterial.ValidateMaterial(m);
    }
    // Basantapur and Patan squares: paved lanes of the old cities use brick setts.
    Material Pavement(int id)
    {
        if(!HasKit)return paving;
        int cell=index[id].cell;
        float x=x0+(cell%42+.5f)*960,z=z0-(cell/42+.5f)*960;
        bool old=(x+1370)*(x+1370)+(z+1050)*(z+1050)<900*900||(x-400)*(x-400)+(z+4480)*(z+4480)<900*900;
        return old?setts:paving;
    }

    bool KitVehicle((MeshFilter filter,MeshRenderer renderer) part,int type,int id,bool near,int speedColour)
    {
        if(!HasKit)return false;
        int level=near?0:1;
        bool taxi=type==1&&speedColour<0&&id%4==1;
        var mesh=(type==0?bike:type==2?coach:taxi?cab:hatch).lods[level];
        if(part.filter.sharedMesh!=mesh)part.filter.sharedMesh=mesh;
        int tone=speedColour<0?(id&0x7fffffff)%8:speedColour;
        var want=type==0?riderSets[tone,(id&0x7fffffff)/8%riders.Length]:taxi?cabSet:type==1?carSets[tone]:busSets[tone];
        if(!ReferenceEquals(lastSet.GetValueOrDefault(part.renderer),want))
        {
            part.renderer.sharedMaterials=want;lastSet[part.renderer]=want;
        }
        return true;
    }
    readonly Dictionary<MeshRenderer,Material[]> lastSet=new();
    Material[,][] riderSets;
    Material[][] carSets,busSets;
    Material[] cabSet;
    void PairMaterials()
    {
        riderSets=new Material[11,riders.Length][];
        for(int i=0;i<11;i++)for(int j=0;j<riders.Length;j++)riderSets[i,j]=new[]{bikePaint[i],riders[j]};
        carSets=Array.ConvertAll(carPaint,m=>new[]{m});
        busSets=Array.ConvertAll(busPaint,m=>new[]{m});
        cabSet=new[]{cabPaint};
    }

    // ---- roof equipment and trees from one decoded block (worker thread, no Unity objects) ----
    static int Mix(float a,float b=0)
    {
        unchecked
        {
            int h=(int)(a*97)*73856093^(int)(b*89)*19349663;
            h^=h>>13;h*=1274126177;
            return (h^h>>16)&0x7fffffff;
        }
    }
    static void RoofKit(List<Placed> list,Dictionary<float,(float area,Vector2 at,Vector2 along)> tops)
    {
        foreach(var pair in tops)
        {
            if(pair.Value.area<7)continue;
            var p=pair.Value.at;int pick=Mix(p.x,p.y);
            if(pick%10<7)list.Add(new Placed{kind=Tank,at=new Vector3(p.x,pair.Key,p.y),yaw=pick%360,size=.85f+pick/7%4*.08f});
            if(pick/11%10<4&&pair.Value.area>12)
            {
                var side=p+pair.Value.along.normalized*1.9f;
                list.Add(new Placed{kind=Solar,at=new Vector3(side.x,pair.Key,side.y),yaw=180+pick%24-12,size=1});
            }
        }
    }
    static Placed Tree(Vector3 at,float w,int style,int seed)
    {
        int pick=Mix(at.x,at.z)+seed*7;
        int kind=new[]{0,0,1,2,1,0,5,1,2,0,5,4}[pick%12];
        float h=Mathf.Clamp(w*(5.2f+.34f*style),4.4f,9.4f)*(kind==2?1.12f:kind==4?1.35f:1.08f)*(.9f+pick/10%5*.06f);
        return new Placed{kind=kind,at=at+Vector3.up*.1f,yaw=pick/50%360,size=h};
    }
}
