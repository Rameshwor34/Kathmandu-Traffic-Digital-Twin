using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;

public sealed partial class Core120World
{
    Material localFinish,lettering;
    GameObject streetscape;
    struct Trim {public float x,z,u,v,baseY,top;public int style;public byte exposure;public bool pitched;}
    readonly DetailBatch batch=new();
    readonly List<List<Trim>> wallSnapshot=new();
    IEnumerator<int> building;
    Mesh facadeMesh;
    readonly List<Vector2> surfaceUV=new();
    Material stock;
    readonly Dictionary<int,List<Trim>> nearWalls=new();
    bool awaitingBlocks;
    Vector2 lastDetail=new(90000,90000);
    public int StreetFronts {get;private set;}
    // The regional roadside bake supplies candidate wall points and outward normals.
    // This near-camera layer is illustrative and can be disabled with I.
    public void StreetLife(bool incremental=false)
    {
        Vector3 eye=cam.transform.position;
        var focus=new Vector2(eye.x,eye.z);
        if(!illustrative||currentPatch!=-1||eye.y-Ground(eye.x,eye.z)>170)
        {
            building?.Dispose();building=null;
            if(streetscape)streetscape.SetActive(false);
            StreetFronts=0;lastDetail=new Vector2(90000,90000);return;
        }
        if(building!=null&&(!incremental||(focus-lastDetail).sqrMagnitude>60*60))
        {
            building.Dispose();building=null;lastDetail=new(90000,90000);
        }
        if(building==null)
        {
            if((focus-lastDetail).sqrMagnitude<30*30&&(!awaitingBlocks||Loading))return;
            building=BuildFronts(eye,focus);
        }
        while(building.MoveNext())if(incremental&&streetscape)return;
        building.Dispose();building=null;
    }
    void PrepareFinish()
    {
        if(!localFinish)
        {
            string[] hues={"352C2A","B66A46","283B42","E7D8BD","282828","95704B","416D56","DCAB4D",
                           "A34439","235C56","315084","BE5C39","54744C","635482","903658","2D766C"};
            var tex=Own(new Texture2D(hues.Length,1,TextureFormat.RGB24,false));
            tex.filterMode=FilterMode.Point;tex.wrapMode=TextureWrapMode.Clamp;
            for(int i=0;i<hues.Length;i++)
            {
                ColorUtility.TryParseHtmlString("#"+hues[i],out var tone);tex.SetPixel(i,0,tone);
            }
            tex.Apply(false,true);
            localFinish=Lit(Color.white,.25f,tex);
            if(HasKit)
            {
                stock=Painted("shops","shops_n","shops_m",.9f);
                stock.SetTexture("_EmissiveColorMap",stock.GetTexture("_BaseColorMap"));
                stock.SetFloat("_EmissiveExposureWeight",1);
                UnityEngine.Rendering.HighDefinition.HDMaterial.ValidateMaterial(stock);
                Lighting();
            }
            if(HasKit)OverDetail(localFinish,.5f,.10f);
            lettering=Lit(Color.white,.16f,ImageFile(Path.Combine(Region,"signs.png")));
        }
    }
    IEnumerator<int> BuildFronts(Vector3 eye,Vector2 focus)
    {
        awaitingBlocks=Loading;
        lastDetail=focus;
        int budget=16000;
        PrepareFinish();
        StreetFronts=0;
        var mesh=batch;
        mesh.xyz.Clear();mesh.uv.Clear();mesh.tri.Clear();mesh.letters.Clear();mesh.goods.Clear();mesh.normals.Clear();
        StageRoad(focus);
        int ix=Mathf.FloorToInt((eye.x-x0)/240),iz=Mathf.FloorToInt((z0-eye.z)/240);
        var poles=new List<(Vector3 p,Vector3 dir)>();
        var fronted=new List<(Vector3 p,Vector3 dir)>();
        var shops=new List<(Vector3 p,Vector3 dir,float width,int code)>();
        using var file=new BinaryReader(File.OpenRead(Path.Combine(Region,"details.bin")));
        for(int col=ix-1;col<=ix+1;col++)for(int row=iz-1;row<=iz+1;row++)
        {
            if(!details.TryGetValue(row*168+col,out var cell))continue;
            file.BaseStream.Position=cell.offset;
            for(int i=0;i<cell.count;i++)
            {
                int kind=(int)file.ReadSingle();
                float x=file.ReadSingle(),z=file.ReadSingle(),dx=file.ReadSingle(),dz=file.ReadSingle();
                float width=file.ReadSingle();file.ReadSingle();
                int code=Math.Abs((int)file.ReadSingle())%8;
                var at=new Vector2(x,z);
                float d=(focus-at).sqrMagnitude;
                if(d>180*180||kind<1||kind>3||at.x<West||at.x>West+12000||at.y>North||at.y<North-10080)continue;
                if(HeritageProxy(145,x,z)||HeritageProxy(155,x,z)||HeritageProxy(260,x,z))continue;
                var dir=new Vector3(dx,0,dz).normalized;
                if(dir.sqrMagnitude<.9f)continue;
                var origin=new Vector3(x,Ground(x,z)+.28f,z);
                mesh.Basis(origin,dir);
                if(kind==1)
                {
                    mesh.Box(4,0,4,0,.15f,8,.15f);
                    mesh.Box(4,0,7.8f,0,1.8f,.11f,.1f);
                    mesh.Box(2,0,5.2f,.12f,.38f,.6f,.2f);
                    for(int j=-1;j<=1;j++)mesh.Box(3,.72f*j,7.96f,0,.105f,.19f,.105f);
                    poles.Add((origin,dir));
                }
                if(kind==2)
                {
                    mesh.Box(5,0,.5f,0,1.7f,.1f,.5f);
                    mesh.Box(5,0,.82f,-.23f,1.7f,.47f,.1f);
                    for(int j=-1;j<=1;j+=2)mesh.Box(4,j*.68f,.24f,0,.13f,.48f,.42f);
                }
                if(kind!=3||Mathf.Abs(width)<2.3f||OverDoor(at,Mathf.Min(Mathf.Abs(width),5.8f)))continue;
                StreetFronts++;
                if(d<100*100)fronted.Add((origin,dir));
                if(width>0&&d<100*100)shops.Add((origin,dir,width,code));
                if(HasKit&&width>0)mesh.Bay(Mathf.Min(width,5.8f),Mix(x,z),d<60*60);
                else mesh.Front(width,code,d<92*92);
                if(mesh.xyz.Count>=budget){budget=mesh.xyz.Count+16000;yield return 0;}
            }
        }
        DrawDoors(mesh,focus);
        wallSnapshot.Clear();
        foreach(var block in nearWalls)
            if(CloseTile(block.Key,focus,154))wallSnapshot.Add(block.Value);
        foreach(var walls in wallSnapshot)
        foreach(var e in walls)
        {
            if(e.exposure==3||e.exposure==0)continue;
            if(mesh.xyz.Count>=budget){budget=mesh.xyz.Count+16000;yield return 0;}
            var middle=new Vector3((e.x+e.u)*.5f,e.top,(e.z+e.v)*.5f);
            float range=(Horizontal(middle)-focus).sqrMagnitude;
            if(range>113*113)continue;
            var edge=new Vector3(e.u-e.x,0,e.v-e.z);
            mesh.Basis(middle,Vector3.Cross(Vector3.up,edge).normalized*(e.exposure==2?-1:1));
            float width=edge.magnitude;
            if(width<2)continue;
            int tint=e.style==0||e.style==5?0:3;
            mesh.Box(tint,0,-.11f,0,width+.13f,.2f,.4f);
            if(range>72*72)
            {
                GroundFloor(mesh,e,edge,width,range,fronted,shops);continue;
            }
            GroundFloor(mesh,e,edge,width,range,fronted,shops);
            mesh.Basis(middle,Vector3.Cross(Vector3.up,edge).normalized*(e.exposure==2?-1:1));
            int floors=Mathf.Clamp(Mathf.RoundToInt((e.top-e.baseY-.45f)/3),1,15);
            float step=(e.top-e.baseY)/(floors+.15f);
            for(int level=1;level<floors;level++)
            {
                mesh.Box(tint,0,-level*step,0,width,.14f,.32f);
                if(tint==0)mesh.Box(5,0,-level*step-.12f,0,width,.07f,.46f);
            }
            if(range>42*42)continue;
            int seed=Math.Abs((int)(e.x*23+e.z*71));
            if(floors>=2&&width>3.6f&&width<24)
            {
                if(tint==0&&!(HasKit&&e.pitched))mesh.Eaves(width,seed,e.exposure==4);
                else if(!e.pitched)mesh.Parapet(width,seed);
            }
            if(width>3.6f&&floors>=2)
            {
                float height=e.top-e.baseY;
                float sx=(seed%2==0?-1:1)*(width*.5f-.24f);
                mesh.Box(4,sx,-height*.5f,0,.09f,height,.24f);
                for(int m=1;m<floors;m++)mesh.Box(0,sx,-m*step+.22f,0,.16f,.085f,.32f);
                if(seed%3==1&&height>5)
                {
                    float ay=-1.1f*step;
                    mesh.Box(3,sx*.73f,ay,0,.89f,.53f,.72f);
                    for(int m=-2;m<=2;m++)mesh.Box(4,sx*.73f,ay+m*.072f,0,.65f,.029f,.748f);
                }
            }
            int bays=Mathf.Max(1,Mathf.RoundToInt(width/3));
            float unit=width/bays;
            for(int k=0;k<bays;k++)
            {
                float x=unit*(.5f+k)-width/2;
                for(int j=0;j<Math.Min(5,HasKit&&streetWall?floors-1:floors);j++)
                {
                    mesh.Box(tint,x,-(j+(HasKit?.186f:.21f))*step,0,(HasKit?.7f:.8f)*unit,.082f,HasKit?.62f:.42f);
                    mesh.Box(tint,x,-(j+(HasKit?.752f:.794f))*step,0,(HasKit?.6f:.72f)*unit,.07f,.27f);
                    if(range<32*32&&unit>1.6f)
                    {
                        float inset=(e.style==1?95:e.style==4?63:e.style==2?101:76)/256f*unit;
                        if(!HasKit)for(int side=-1;side<=1;side+=2)
                            mesh.Box(0,x+side*inset,-(j+.5f)*step,0,.068f,.53f*step,.16f);
                        if(tint==0&&!HasKit)mesh.Box(5,x,-(j+.248f)*step,0,.79f*unit,.064f,.49f);
                        if(unit>=2.1f&&j<floors-1&&j<3&&step>=2.3f)
                        {
                            if(tint==0&&j==0&&k==bays/2)
                                mesh.TimberBay(x,-(j+.5f)*step,unit,step);
                            else if(!HasKit&&tint!=0&&(seed+k+3*j)%4==1)
                                mesh.Shutters(x,-(j+.5f)*step,inset,step);
                        }
                    }
                }
            }
        }
        foreach(var a in poles)
        {
            float reach=48*48;
            Vector3 end=default;
            var right=Vector3.Cross(Vector3.up,a.dir);
            foreach(var b in poles)
            {
                var delta=b.p-a.p;
                if(delta.sqrMagnitude>=reach||delta.sqrMagnitude<81||Vector3.Dot(a.dir,b.dir)<.97f||
                    Vector3.Dot(right,delta)<0||Mathf.Abs(Vector3.Dot(delta,a.dir))>1.8f)continue;
                reach=delta.sqrMagnitude;end=b.p;
            }
            if(reach<48*48)mesh.Wires(a.p,end,a.dir);
        }
        yield return 0;
        ClearStage();
        foreach(var s in shops)StageShop(s.p,s.dir,s.width,s.code);
        if(HasKit){StageTemples(focus);StageMarket(focus);StageKora(focus);}
        Strollers(fronted,focus);
        roles.Sort((a,b)=>(Horizontal(a.at)-focus).sqrMagnitude.CompareTo((Horizontal(b.at)-focus).sqrMagnitude));
        wallRevision++;
        if(!streetscape)
        {
            streetscape=Node("Illustrative shopfronts and utility lines",transform);
            facadeMesh=new Mesh{name="Core frontage",indexFormat=UnityEngine.Rendering.IndexFormat.UInt32};
            facadeMesh.MarkDynamic();
            streetscape.AddComponent<MeshFilter>().sharedMesh=facadeMesh;
            streetscape.AddComponent<MeshRenderer>().sharedMaterials=HasKit?new[]{localFinish,lettering,stock}:new[]{localFinish,lettering};
        }
        streetscape.SetActive(mesh.xyz.Count>0);
        facadeMesh.Clear();
        facadeMesh.SetVertices(mesh.xyz);facadeMesh.SetUVs(0,mesh.uv);facadeMesh.SetNormals(mesh.normals);
        if(HasKit)
        {
            surfaceUV.Clear();
            for(int i=0;i<mesh.xyz.Count;i++)
            {
                var p=mesh.xyz[i];var n=mesh.normals[i];
                surfaceUV.Add(Mathf.Abs(n.y)>.7f?new Vector2(p.x,p.z)*.6f:new Vector2(p.x+p.z,p.y)*.6f);
            }
            facadeMesh.SetUVs(1,surfaceUV);
        }
        facadeMesh.subMeshCount=HasKit?3:2;
        facadeMesh.SetTriangles(mesh.tri,0,false);facadeMesh.SetTriangles(mesh.letters,1,false);
        if(HasKit)facadeMesh.SetTriangles(mesh.goods,2,false);
        if(HasKit)facadeMesh.RecalculateTangents();
        facadeMesh.RecalculateBounds();
    }

    bool streetWall;
    // Most ground floors on Kathmandu streets hold shops. Road-facing walls get illustrative
    // bays; their trade, stock and signs are invented and do not describe the real premises.
    void GroundFloor(DetailBatch mesh,Trim e,Vector3 edge,float width,float range,
        List<(Vector3 p,Vector3 dir)> fronted,List<(Vector3 p,Vector3 dir,float width,int code)> shops)
    {
        streetWall=false;
        if(!HasKit||width<3.4f||width>60||e.top-e.baseY<3.2f)return;
        var normal=Vector3.Cross(Vector3.up,edge).normalized*(e.exposure==2?-1:1);
        var centre=new Vector2((e.x+e.u)*.5f,(e.z+e.v)*.5f);
        bool road=false;
        for(float reach=2.5f;reach<9&&!road;reach+=2)road=!ClearOfRoad(centre+Horizontal(normal)*reach,1.1f);
        if(!road||OverDoor(centre,width))return;
        int bays=Mathf.Max(1,Mathf.RoundToInt((width-.3f)/3.6f));
        float unit=(width-.3f)/bays;
        var right=Vector3.Cross(Vector3.up,normal);
        for(int i=0;i<bays;i++)
        {
            var p=new Vector3(centre.x,0,centre.y)+right*((i+.5f)*unit-(width-.3f)*.5f);
            int pick=Mix(p.x,p.z);
            if(pick%9==0)continue;
            p.y=Mathf.Max(Ground(p.x,p.z)+.25f,e.baseY-.2f);
            if(p.y>Ground(p.x,p.z)+1.2f)continue;
            streetWall=true;
            mesh.Basis(p,normal);mesh.Bay(unit-.12f,pick,range<45*45);StreetFronts++;
            fronted.Add((p,normal));
            shops.Add((p,normal,unit,pick%8));
        }
    }
    bool ClearOfRoad(Vector2 p,float reach)
    {
        if(stageRoad.TryGetValue((Bin(p.x),Bin(p.y)),out var near))
            foreach(var t in near)if(TriangleGap(p,t.a,t.b,t.c)<reach*reach)return false;
        return true;
    }

    sealed partial class DetailBatch
    {
        public readonly List<int> goods=new();
        void Stock(Vector3 p,Vector3 a,Vector3 b,int cell)
        {
            int k=xyz.Count;
            var normal=Vector3.Cross(a,b).normalized;
            for(int i=0;i<4;i++)normals.Add(normal);
            xyz.Add(p-a-b);xyz.Add(p+a-b);xyz.Add(p-a+b);xyz.Add(p+a+b);
            float u=cell%4*.25f+.002f,v=.75f-cell/4*.25f+.002f;
            uv.Add(new(u+.246f,v));uv.Add(new(u,v));uv.Add(new(u+.246f,v+.246f));uv.Add(new(u,v+.246f));
            goods.Add(k);goods.Add(k+1);goods.Add(k+2);goods.Add(k+2);goods.Add(k+1);goods.Add(k+3);
        }
        // One shop bay: stocked or shuttered recess, plinth, sloped awning, sign and side posts.
        public void Bay(float w,int pick,bool close)
        {
            int cell=pick%16;
            bool shut=cell==2||cell==7||cell==12;
            Stock(Point(0,1.38f,.075f),right*(w*.5f),Vector3.up*1.32f,cell);
            Box(3,0,-.06f,.20f,w+.10f,.26f,.46f);
            for(int s=-1;s<=1;s+=2)Box(pick/16%3==0?5:3,s*(w*.5f+.02f),1.38f,.09f,.13f,2.70f,.22f);
            int sign=pick/5%8;
            Box(0,0,3.02f,.15f,w*.98f,.60f,.10f);
            Quad(Point(0,3.02f,.206f),right*(w*.475f),Vector3.up*.27f,-1-sign);
            if(shut&&pick%2==0)return;
            int tone=new[]{8,9,10,11,13,14,15,1}[pick/7%8];
            float reach=.75f+pick/11%3*.16f;
            var fall=forward*(reach*.5f)-Vector3.up*(reach*.20f);
            int strips=close?8:1;
            if(pick/3%4!=0)for(int i=0;i<strips;i++)
            {
                float x=w*((i+.5f)/strips-.5f);
                int shade=i%2==0||pick/13%2==0?tone:3;
                Quad(Point(x,2.66f-reach*.20f,.12f+reach*.5f),right*(w*.5f/strips),-fall,shade);
                if(close)Quad(Point(x,2.66f-reach*.40f-.07f,.12f+reach),right*(w*.5f/strips),Vector3.up*.075f,shade);
            }
            if(close&&!shut)for(int s=-1;s<=1;s+=2)Box(4,s*w*.47f,2.45f,.12f+reach*.5f,.025f,.03f,reach);
        }
        public readonly List<Vector3> xyz=new(),normals=new();
        public readonly List<Vector2> uv=new();
        public readonly List<int> tri=new(),letters=new();
        Vector3 origin,forward,right;
        public void Basis(Vector3 p,Vector3 normal){origin=p;forward=normal;right=Vector3.Cross(Vector3.up,normal);}
        Vector3 Point(float x,float y,float z)=>origin+right*x+Vector3.up*y+forward*z;
        void Quad(Vector3 p,Vector3 a,Vector3 b,int shade)
        {
            int k=xyz.Count;
            var normal=Vector3.Cross(a,b).normalized;
            for(int i=0;i<4;i++)normals.Add(normal);
            xyz.Add(p-a-b);xyz.Add(p+a-b);xyz.Add(p-a+b);xyz.Add(p+a+b);
            if(shade>=0)
            {
                var u=new Vector2((shade+.5f)/16,.5f);
                for(int j=0;j<4;j++)uv.Add(u);
            }
            else
            {
                float v=1-(-shade-1)*.125f;
                uv.Add(new(1,v-.1245f));uv.Add(new(0,v-.1245f));uv.Add(new(1,v-.0005f));uv.Add(new(0,v-.0005f));
            }
            var t=shade<0?letters:tri;
            t.Add(k);t.Add(k+1);t.Add(k+2);t.Add(k+2);t.Add(k+1);t.Add(k+3);
        }
        public void Box(int shade,float x,float y,float z,float w,float h,float depth)
        {
            var p=Point(x,y,z);var a=right*w*.5f;var b=Vector3.up*h*.5f;var c=forward*depth*.5f;
            Quad(p+c,a,b,shade);Quad(p-c,-a,b,shade);Quad(p+a,-c,b,shade);
            Quad(p-a,c,b,shade);Quad(p+b,a,-c,shade);Quad(p-b,a,c,shade);
        }
        // Only legacy caches without roof probes need both orientations.
        public void Eaves(float width,int seed,bool both)
        {
            float depth=.45f+.055f*(seed%4);
            Box(0,0,-.27f,0,width+.18f,.16f,.61f);
            for(int sign=both?-1:1;sign<=1;sign+=2)
            {
                var fall=forward*(sign*depth*.5f)-Vector3.up*.135f;
                var centre=Point(0,-.15f,sign*depth*.5f);
                Quad(centre,right*(.13f+width*.5f),fall,1);
                Box(0,0,-.32f,sign*depth,width+.28f,.085f,.083f);
                Box(5,0,-.365f,sign*depth,width+.23f,.035f,.092f);
                int count=Mathf.Clamp((int)(width/.34f),4,46);
                for(int j=0;j<count;j++)
                {
                    float x=width*((j+.5f)/count-.5f);
                    Quad(centre+right*x+Vector3.up*.012f,right*.027f,fall,8);
                }
            }
            int braces=Mathf.Clamp((int)(width/1.2f),2,14);
            for(int j=0;j<braces;j++)
                Box(0,width*((j+.5f)/braces-.5f),-.4f,0,.105f,.135f,depth*1.62f);
        }
        public void Parapet(float width,int seed)
        {
            if(seed%3==1)return;
            float height=.39f+.11f*(seed%3);
            Box(3,0,height*.5f,0,width,.5f*height+.19f,.19f);
            Box(0,0,height,0,width+.09f,.063f,.29f);
            int n=Mathf.Clamp((int)(width/3),1,7);
            for(int i=0;i<=n;i++)Box(3,width*(i/(float)n-.5f),height*.5f,0,.22f,height+.13f,.29f);
        }
        public void Shutters(float x,float y,float h,float step)
        {
            float w=Mathf.Min(.23f,h*.32f);
            for(int side=-1;side<=1;side+=2)
            {
                float a=x+side*(h+w*.54f);
                Box(0,a,y,0,w,.53f*step,.144f);
                for(int j=-4;j<=4;j++)Box(9,a,y+j*.051f*step,0,w*.86f,.038f*step,.18f);
            }
        }
        public void TimberBay(float x,float y,float unit,float step)
        {
            float w=unit*.73f,h=step*.56f;
            Box(0,x,y,0,w,h,.42f);
            Box(2,x,y,0,w*.93f,h*.91f,.433f);
            for(int j=-1;j<=1;j++)
            {
                Box(0,x+j*w*.31f,y-h*.59f,0,.118f,.26f,.55f);
                Box(5,x+j*w*.31f,y-h*.69f,0,.085f,.09f,.37f);
                for(int k=-2;k<=2;k++)Box(0,x+(j*.31f+.054f*k)*w,y,0,.021f,h*.92f,.47f);
            }
            for(int i=-3;i<=3;i++)Box(0,x,y+h*i*.116f,0,w*.94f,.027f,.48f);
            for(int s=-1;s<=1;s+=2)
            {
                Box(0,x+s*w*.154f,y,0,.071f,h,.51f);
                Box(0,x+s*w*.46f,y,0,.087f,h,.52f);
                Box(0,x,y+s*h*.49f,0,w+.15f,.11f,.61f);
                Box(5,x,y+s*h*.54f,0,w+.25f,.047f,.68f);
            }
        }
        public void Front(float size,int style,bool close)
        {
            bool shop=size>0;
            float w=shop?Mathf.Min(size,5.8f):1.76f;
            Box(0,0,1.42f,.028f,w,2.84f,.11f);
            Box(2,0,1.32f,.099f,w-.19f,2.52f,.06f);
            Box(3,0,-.12f,.3f,w+.12f,.32f,.75f);
            Box(4,0,1.23f,.14f,.062f,2.43f,.06f);
            if(shop)
            {
                Box(5,0,.42f,.16f,w-.18f,.8f,.32f);
                for(int side=-1;side<=1;side+=2)
                {
                    Box(0,w*.23f*side,1.22f,.14f,.08f,2.43f,.06f);
                    if(close)for(int j=0;j<4;j++)
                        Box(7+(j+style)%8,side*(.5f+j*.16f),.91f,.25f,.13f,.17f,.12f);
                }
                if(close)
                {
                    // Side racks, produce bins and a fabric valance at selected shop bays.
                    float side=style%2==0?1:-1;
                    float centre=side*(w*.5f-.39f);
                    for(int row=0;row<3;row++)
                    {
                        float h=.19f+row*.25f;
                        Box(5,centre,h,.57f,.64f,.19f,.44f);
                        Box(0,centre,h,.794f,.61f,.042f,.025f);
                        for(int l=-2;l<=2;l++)
                            Box(6+(style+row+l+2)%4,centre+l*.11f,h+.12f,.62f,.104f,.094f,.17f);
                    }
                    for(int j=0;j<5;j++)Box(7+(style+j)%8,-centre,1.23f+j*.07f,.25f,.44f,.064f,.14f);
                    for(int end=-1;end<=1;end+=2)
                        Box(4,end*(w*.5f-.09f),2.14f,.52f,.034f,.055f,1);
                }
                for(int j=0;j<10;j++)
                    Box(j%2==0?8+style:3,(j-4.5f)*w/10,2.28f,.56f,w*.101f,.07f,1.04f);
                Box(8+style,0,2.19f,1.07f,w,.17f,.06f);
                Quad(Point(0,2.65f,.154f),right*(w*.5f),Vector3.up*.326f,-1-style);
            }
            else
            {
                Box(5,0,1.08f,.17f,w-.22f,1.98f,.08f);
                Box(0,0,1.04f,.22f,.05f,2,.08f);
                Box(7,.16f,.98f,.27f,.04f,.24f,.08f);
            }
            if(style%3==0)return;
            float span=Mathf.Min(Mathf.Abs(size)-.23f,4.0f);
            Box(3,0,3.06f,.38f,span,.2f,.92f);
            Box(4,0,4.12f,.84f,span,.052f,.055f);
            Box(4,0,3.36f,.84f,span,.048f,.055f);
            int n=close?12:5;
            for(int j=0;j<=n;j++)Box(4,(j/(float)n-.5f)*(span-.095f),3.65f,.84f,.039f,.98f,.04f);
            for(int j=-1;j<=1;j+=2)Box(4,(span-.055f)*.5f*j,4.12f,.42f,.05f,.06f,.89f);
            Box(1,0,5.74f,.39f,span+.14f,.14f,.99f);
            if(close)
                for(int j=0;j<3;j++)
                {
                    float x=span*.45f-j*.34f;
                    Box(1,x,3.31f,.61f,.26f,.27f,.26f);
                    Box(6,x,3.54f,.61f,.33f,.23f,.33f);
                }
        }
        public void Wires(Vector3 a,Vector3 b,Vector3 normal)
        {
            for(int line=0;line<4;line++)
            {
                Vector3 previous=default;
                for(int i=0;i<=8;i++)
                {
                    float t=i/8f;
                    var p=Vector3.Lerp(a,b,t)+Vector3.Cross(Vector3.up,normal)*(line==3?0:(line-1)*.72f)
                        +Vector3.up*((line==3?5.41f:8.01f)-4*t*(1-t)*(b-a).magnitude*.025f);
                    if(i!=0)
                    {
                        var axis=(p-previous)*.5f;
                        var mid=(p+previous)*.5f;
                        float r=line==3?.033f:.017f;
                        Quad(mid,axis,Vector3.up*r,4);Quad(mid,axis,normal*r,4);
                    }
                    previous=p;
                }
            }
        }
    }
}
