using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;

namespace TrafficTwin.Client
{
    // Small props are grouped by mesh/material and rebuilt only when the camera moves.
    public sealed partial class StreetDetails : MonoBehaviour
    {
        public RegionalWorld world;
        public StreetTraffic models;
        public int VisibleProps { get; private set; }
        public int ShopCount { get; private set; }
        public int ShutterCount { get; private set; }
        // Illustrative hours in sign atlas order, from tea shops to pharmacies.
        static readonly int[] Opens={5,6,6,10,7,9,10,6}, Closes={20,21,21,22,19,18,20,23};
        int openMask;
        public int Landings {get;private set;}
        public float MaxThresholdLift {get;private set;}
        const int Wood=0, Dark=1, Iron=2, Cream=3, Glass=4, Leaf=5, Red=9, Sign=17;
        readonly Dictionary<int,(long offset,int count)> cells=new();
        readonly List<Material> finishes=new();
        readonly List<Mesh> shapes=new();
        readonly Dictionary<int,List<Matrix4x4>> groups=new();
        readonly Matrix4x4[] batch=new Matrix4x4[1023];
        BinaryReader reader;
        Texture2D signs;
        float retry;
        Vector3 anchor=new Vector3(0,100000,0);
        bool roads, buildings;
        ValleyBuildings inventory;
        static string Data(string file) => "Valley/"+file;
        bool partial;

        void Awake()
        {
            reader=new BinaryReader(Vault.Open(Data("details.bin")));
            if (new string(reader.ReadChars(4))!="KTD1") throw new InvalidDataException("Street detail format");
            int n=reader.ReadInt32();
            if (n<1 || n>168*152) throw new InvalidDataException("Street detail grid");
            for (int i=0;i<n;i++)
            {
                int id=reader.ReadInt32(), count=reader.ReadInt32();
                if (id<0 || id>=168*152 || count<1 || count>10000)
                    throw new InvalidDataException("Street detail cell");
                cells.Add(id,(reader.BaseStream.Position,count));
                reader.BaseStream.Seek(count*32L,SeekOrigin.Current);
            }
            if (reader.BaseStream.Position!=reader.BaseStream.Length) throw new InvalidDataException("Street detail length");
            foreach(string hex in new[]{"653823","28272A","565F64","F5DCAB","27414B",
                "427145","759142","315D46","5B803F","95392B","23695D","346994","C76A2D",
                "59813A","624982","A74762","218579","FFFFFF","EF9227","B93724","9AA939","D5AC63","D4D7C9"})
            {
                ColorUtility.TryParseHtmlString("#"+hex,out var color);
                var mat=new Material(models.paint) {color=color,enableInstancing=true};
                mat.SetFloat("_Smoothness",.05f);
                finishes.Add(mat);
            }
            var leaf=world.explorer.nature ? world.explorer.nature.leafShader : null;
            if(leaf) for(int i=Leaf;i<Leaf+4;i++) finishes[i]=new Material(leaf){color=finishes[i].color*.72f,enableInstancing=true};
            finishes.Add(new Material(finishes[Cream]));
            finishes[23].EnableKeyword("_EMISSION");
            foreach(string hex in new[]{"AC6149","C7AC87","9BA89C","BD8861","B4A797","8D5140","D6C5A4","AE8C79",
                "A2583F","D9A79C","A9BE9E","E0C46C","9DB7C6","E6E2D6","9C978E","DDA57C"})
            {
                ColorUtility.TryParseHtmlString("#"+hex,out var tint);
                finishes.Add(new Material(finishes[Wood]){color=tint});
            }
            signs=new Texture2D(2,2,TextureFormat.RGB24,true);
            if (!signs.LoadImage(Vault.Bytes(Data("signs.png")),true)) throw new InvalidDataException("Shop signs");
            signs.wrapMode=TextureWrapMode.Clamp;
            signs.anisoLevel=4;
            finishes[Sign].mainTexture=signs;
            finishes[Sign].SetColor("_BaseColor",Color.white*1.34f);
            shapes.Add(models.cube);
            shapes.Add(models.cylinder);
            shapes.Add(Crown());
            for(int i=0;i<8;i++)
            {
                float v=1-i/8f;
                var mesh=new Mesh { name="Shop sign "+i,
                    vertices=new[]{new Vector3(-.5f,-.5f,0),new Vector3(.5f,-.5f,0),
                                   new Vector3(-.5f,.5f,0),new Vector3(.5f,.5f,0)},
                    uv=new[]{new Vector2(1,v-.125f),new Vector2(0,v-.125f),new Vector2(1,v),new Vector2(0,v)},
                    triangles=new[]{0,1,2,2,1,3} };
                mesh.RecalculateNormals();
                shapes.Add(mesh);
            }
        }

        // A crown of overlapping clumps, so that no side looks like a ball. It fills a unit cube like the old shape did.
        internal static Mesh Crown()
        {
            var vertices=new List<Vector3>();
            var normals=new List<Vector3>();
            var indices=new List<int>();
            var rng=new System.Random(222);
            float Rand() => (float)rng.NextDouble();
            const int sides=8, rings=5;
            for(int clump=0;clump<8;clump++)
            {
                float turn=clump*2.399963f;
                bool top=clump==0;
                var centre=top ? new Vector3(0,.20f,0) : new Vector3(Mathf.Cos(turn)*.27f,-.20f+.085f*clump*.62f+.06f*Rand(),Mathf.Sin(turn)*.27f);
                float size=top ? .29f : .20f+.07f*Rand();
                int start=vertices.Count;
                for(int j=0;j<=rings;j++)
                    for(int i=0;i<=sides;i++)
                    {
                        float a=i%sides*Mathf.PI*2/sides+j*.4f, h=Mathf.PI*j/rings;
                        var d=new Vector3(Mathf.Cos(a)*Mathf.Sin(h),-Mathf.Cos(h),Mathf.Sin(a)*Mathf.Sin(h));
                        float bump=1+.16f*Mathf.Sin(i%sides*2.7f+j*1.9f+clump);
                        vertices.Add(centre+Vector3.Scale(d,new Vector3(1,.86f,1))*(size*bump));
                        normals.Add((d+centre*1.3f).normalized);
                        if(j==0 || i==sides) continue;
                        int u=start+(j-1)*(sides+1)+i, v=u+sides+1;
                        indices.AddRange(new[]{u,v,u+1,u+1,v,v+1});
                    }
            }
            return new Mesh { name="Tree crown",vertices=vertices.ToArray(),normals=normals.ToArray(),triangles=indices.ToArray() };
        }

        void Part(Matrix4x4 pose,int color,Vector3 position,Vector3 size,int mesh=0,float pitch=0)
        {
            int key=mesh*64+color;
            if (!groups.TryGetValue(key,out var list)) groups[key]=list=new List<Matrix4x4>();
            list.Add(pose*Matrix4x4.TRS(position,Quaternion.Euler(pitch,0,0),size));
        }

        void Display(Matrix4x4 pose,float width,int style)
        {
            // Keep a central aisle and fit merchandise under the awning.
            for(int side=-1;side<=1;side+=2)
            {
                float x=side*width*.31f;
                float span=width*.315f;
                Part(pose,Wood,new(x,.54f,.61f),new(span,.72f,.62f));
                Part(pose,21,new(x,.91f,.62f),new(span+.06f,.08f,.69f));
                for(int j=0;j<4;j++)
                    Part(pose,21,new(x,.34f+j*.14f,.93f),new(span-.1f,.048f,.03f));
                if (style==4 || style==2)
                {
                    for(int box=-1;box<=1;box++)
                    {
                        float centre=x+box*span/3;
                        Part(pose,Wood,new(centre,1,.62f),new(span*.31f,.12f,.57f));
                        for(int row=0;row<3;row++)
                            for(int col=0;col<3;col++)
                                Part(pose,18+(box+side+3)%3,
                                    new(centre+(col-1)*span*.092f,1.125f+(row==1 && col==1 ? .08f : 0),.45f+row*.165f),
                                    new(.145f,.16f,.145f),2);
                    }
                }
                else
                {
                    for(int j=0;j<3;j++)
                    {
                        Part(pose,Wood,new(x,1.0f+j*.32f,.4f),new(span,.05f,.28f));
                        for(int k=0;k<6;k++)
                            Part(pose,18+(style+k+j)%5,new(x+(k-2.5f)*span/6,1.14f+.32f*j,.41f),
                                 new(span*.12f,.22f,.17f));
                    }
                }
            }
        }

        Vector2 Frontage(Matrix4x4 wall,float width,int style,float roof,bool close,bool education,bool terraced)
        {
            // Baked wall bases extend below the terrain. Sample the full landing
            // including the outer corners and allow for the raised sidewalk.
            float span=width>0 ? width : 1.86f;
            float low=float.PositiveInfinity,high=float.NegativeInfinity;
            for(int i=-2;i<=2;i++)
                for(int j=0;j<=2;j++)
                {
                    var p=wall.MultiplyPoint3x4(new(i*span*.25f,0,j*.52f));
                    float ground=world.Height(p.x,p.z);
                    low=Mathf.Min(low,ground);
                    high=Mathf.Max(high,ground);
                }
            float lift=high+.29f-wall.m13;
            float clearance=roof-high-.29f-.17f;
            if(clearance<2.42f) return default;
            bool upper=!education && !terraced && clearance>=5.12f;
            Landings++;
            MaxThresholdLift=Mathf.Max(MaxThresholdLift,lift);
            var landing=wall*Matrix4x4.Translate(Vector3.up*lift);
            float depth=high-low+.39f;
            Part(landing,Iron,new(0,-depth*.5f,.49f),new(span,depth,1.04f));
            Part(landing,28,new(0,.025f,.50f),new(span+.05f,.065f,1.08f));
            if(close)
            {
                float bottom=Mathf.Min(low,world.Height(landing.m03+landing.m02*1.3f,
                                                        landing.m23+landing.m22*1.3f));
                float rise=high-bottom+.31f;
                Part(landing,Iron,new(0,-.10f-rise*.5f,1.16f),new(1.5f,rise,.27f));
                Part(landing,22,new(0,-.10f,1.16f),new(1.54f,.04f,.29f));
            }
            // Fit both storeys together so the projecting bay clears the sign.
            float scale=Mathf.Min(1,clearance/(upper ? 5.83f : 2.95f));
            var pose=landing*Matrix4x4.Scale(new Vector3(1,scale,1));
            if(education)
            {
                Part(pose,Iron,new(0,1.24f,.08f),new(1.82f,2.48f,.16f));
                for(int side=-1;side<=1;side+=2)
                {
                    Part(pose,11,new(side*.42f,1.22f,.18f),new(.80f,2.29f,.09f));
                    Part(pose,Glass,new(side*.42f,1.80f,.24f),new(.63f,.86f,.05f));
                    Part(pose,22,new(side*.11f,1.14f,.27f),new(.035f,.25f,.08f));
                }
                Part(pose,22,new(0,2.55f,.46f),new(2.35f,.14f,1.06f));
            }
            else if (width>0)
            {
                ShopCount++;
                Part(pose,Wood,new(0,1.42f,.06f),new(width,3,.16f));
                Part(pose,Iron,new(0,.105f,.53f),new(width,.12f,.98f));
                if((openMask & (1<<style))==0)
                {
                    ShutterCount++;
                    Part(pose,Iron,new(0,1.16f,.19f),new(width-.12f,2,.10f));
                    if(close)
                    {
                        for(int i=0;i<22;i++)
                            Part(pose,Red+style,new(0,.26f+i*.088f,.26f),new(width-.20f,.069f,.047f),0,-12);
                        Part(pose,Dark,new(0,.205f,.26f),new(width-.12f,.08f,.09f));
                        Part(pose,22,new(0,.32f,.29f),new(.15f,.18f,.04f));
                        Part(pose,Iron,new(0,.30f,.34f),new(.09f,.085f,.07f));
                        for(int side=-1;side<=1;side+=2)
                            Part(pose,Iron,new(side*(width*.5f-.09f),1.16f,.26f),new(.09f,2,.08f));
                    }
                }
                else
                {
                    Part(pose,Glass,new(0,1.1f,.16f),new(width-.24f,2.15f,.08f));
                    for(int j=-1;j<=1;j++) Part(pose,Cream,new(j*width*.26f,1.08f,.22f),new(.07f,2.16f,.08f));
                    Part(pose,23,new(0,2.04f,.68f),new(width*.6f,.05f,.08f));
                    if(close)
                    {
                        Display(pose,width,style);
                        Part(pose,Wood,new(0,1.1f,.22f),new(.065f,2.15f,.08f));
                        for(int side=-1;side<=1;side+=2)
                            Part(pose,22,new(side*.10f,1.05f,.29f),new(.035f,.35f,.07f));
                    }
                }
                if(close)
                    for(int side=-1;side<=1;side+=2)
                        Part(pose,Iron,new(side*(width*.5f-.13f),1.68f,.56f),
                             new(.045f,.045f,1.04f),0,-34);
                Part(pose,Sign,terraced ? new(0,3.32f,1.02f) : new(0,2.60f,.20f),new(width,.68f,1),3+style);
                for(int i=0;i<11;i++)
                    Part(pose,i%2==0 ? Red+style : Cream,new((i-5)*width/11,2.15f,.64f),
                         new(width/11+.005f,.07f,1.04f),0,12);
                Part(pose,Red+style,new(0,1.97f,1.14f),new(width,.18f,.07f));
            }
            else
            {
                Part(pose,Dark,new(0,1.13f,.10f),new(1.6f,2.4f,.22f));
                for(int i=-1;i<=1;i++) Part(pose,Wood,new(i*.46f,1.08f,.23f),new(.43f,2.16f,.06f));
                Part(pose,Wood,new(0,2.41f,.24f),new(2.1f,.20f,.62f));
                Part(pose,Red,new(0,2.58f,.34f),new(2.4f,.11f,.88f),0,14);
                Part(pose,Iron,new(0,.08f,.43f),new(1.82f,.18f,.86f));
            }
            var reserved=new Vector2(width>0 ? width : 2.4f,upper ? 2 : 1);
            if (!upper) return reserved;
            if (style%3!=1)
            {
                Balcony(pose,Mathf.Abs(width),style,close);
                return reserved;
            }
            // Projecting timber bay with a gridded screen and a shallow roof.
            Part(pose,Wood,new(0,4.36f,.32f),new(3.2f,2.1f,.68f));
            Part(pose,Dark,new(0,4.4f,.69f),new(3,1.68f,.07f));
            for (int i=-6;i<=6;i++) Part(pose,Wood,new(i*.24f,4.4f,.75f),new(.072f,1.85f,.10f));
            for (int i=-2;i<=2;i++) Part(pose,Wood,new(0,4.4f+i*.34f,.75f),new(3.05f,.07f,.10f));
            Part(pose,Red,new(0,5.55f,.57f),new(3.72f,.14f,1.26f),0,12);
            return reserved;
        }

        void Cell(int id,Vector3 camera)
        {
            if (!cells.TryGetValue(id,out var cell)) return;
            if (!Vault.Ready(reader,cell.offset)) { partial=true; return; }
            reader.BaseStream.Position=cell.offset;
            for(int i=0;i<cell.count;i++)
            {
                int kind=(int)reader.ReadSingle();
                float x=reader.ReadSingle(),z=reader.ReadSingle(),dx=reader.ReadSingle(),dz=reader.ReadSingle();
                float w=reader.ReadSingle(),y=reader.ReadSingle();
                int style=(int)reader.ReadSingle();
                float d=(x-camera.x)*(x-camera.x)+(z-camera.z)*(z-camera.z);
                float limit=kind switch {0=>630,1=>340,2=>165,3=>175,4=>420,_=>450};
                if (ValleyLandmarks.Replaced(x,z)) continue;
                if (d>limit*limit || ((kind==3 || kind==4) ? !buildings : !roads)) continue;
                if((kind<3 || kind==5) && world.Raised(x,z,3)) continue;
                if(kind==4 && inventory.Pitched(new Vector2(x,z))) continue;
                if (kind!=3 && kind!=4) y=world.Height(x,z);
                var pose=Matrix4x4.TRS(new Vector3(x,y,z),Quaternion.LookRotation(new Vector3(dx,0,dz)),Vector3.one);
                VisibleProps++;
                switch(kind)
                {
                    case 0:
                        Tree(pose,w,style,d);
                        break;
                    case 1:
                        Pole(pose,new(x,y,z),new(dx,0,dz));
                        Part(pose,Iron,new(0,6.21f,.75f),new(.11f,.11f,1.6f),0,-10);
                        Part(pose,23,new(0,6.29f,1.55f),new(.42f,.16f,.88f));
                        break;
                    case 2:
                        Part(pose,Wood,new(0,.56f,0),new(1.72f,.12f,.52f));
                        Part(pose,Wood,new(0,.93f,-.24f),new(1.72f,.42f,.10f));
                        for(int s=-1;s<=1;s+=2) Part(pose,Iron,new(.67f*s,.28f,0),new(.12f,.70f,.48f));
                        break;
                    case 3:
                        entries[new Vector2(x,z)]=(pose,w,style,d<85*85);
                        break;
                    case 4:
                        tankCells.Add(Lot(x,z));
                        Part(pose,Dark,new(0,.67f,0),new(1.28f,.67f,1.28f),1);
                        Part(pose,Iron,new(0,1.4f,0),new(.7f,.07f,.7f),1);
                        for(int j=0;j<4;j++) Part(pose,Dark,new(0,.22f+.29f*j,0),new(1.34f,.036f,1.34f),1);
                        Part(pose,Iron,new(.68f,.67f,0),new(.054f,1.48f,.054f));
                        Part(pose,Iron,new(.51f,1.39f,0),new(.38f,.054f,.054f));
                        break;
                    case 5:
                        for(float a=-w*.5f+.36f;a<w*.5f-.18f;a+=.83f)
                        {
                            float px=x+dz*a,pz=z-dx*a;
                            float dy=world.Height(px,pz)-y+.28f;
                            float tilt=Mathf.Atan((world.Height(px-dx,pz-dz)-world.Height(px+dx,pz+dz))*.5f)*Mathf.Rad2Deg;
                            Part(pose,Cream,new(a,dy,0),new(.42f,.024f,1.94f),0,tilt);
                        }
                        break;
                }
            }
        }

        void LateUpdate()
        {
            finishes[23].SetColor("_EmissionColor",new Color(1,.78f,.41f)*world.explorer.nature.Darkness);
            var view=world.explorer;
            var p=view.transform.position;
            int mask=0;
            for(int i=0;i<Opens.Length;i++)
                if(view.nature.hour>=Opens[i] && view.nature.hour<Closes[i]) mask|=1<<i;
            retry-=Time.unscaledDeltaTime;
            if ((anchor-p).sqrMagnitude>24*24 || (partial && retry<0) || roads!=view.roads.activeSelf || buildings!=view.roofs.activeSelf || mask!=openMask)
            {
                openMask=mask;
                partial=false;
                retry=1;  // look again for blocks still on their way
                ShutterCount=0;
                anchor=p; roads=view.roads.activeSelf; buildings=view.roofs.activeSelf;
                if(!inventory) inventory=view.roofs.GetComponent<ValleyBuildings>();
                VisibleProps=ShopCount=Landings=0;
                MaxThresholdLift=0;
                DetailedTrees=SchoolBays=Balconies=Spans=WindowCount=TrimmedWalls=0;
                poles.Clear();
                entries.Clear();
                tankCells.Clear();
                Collectors=Stairwells=DryingLines=0;
                foreach(var list in groups.Values) list.Clear();
                if (p.y-world.Height(p.x,p.z)<720)
                {
                    int x=Mathf.FloorToInt((p.x-view.bounds.xMin)/240);
                    int z=Mathf.FloorToInt((view.bounds.yMax-p.z)/240);
                    for(int j=Math.Max(0,z-3);j<=Math.Min(151,z+3);j++)
                        for(int i=Math.Max(0,x-3);i<=Math.Min(167,x+3);i++) Cell(j*168+i,p);
                    Lines();
                    if(buildings && p.y-world.Height(p.x,p.z)<210)
                        view.roofs.GetComponent<ValleyBuildings>().Facades(p,this);
                    poles.Sort((a,b)=>(a.point-p).sqrMagnitude.CompareTo((b.point-p).sqrMagnitude));
                }
            }
            Illuminate(p,view.nature.Darkness);
            foreach(var pair in groups)
                for(int i=0;i<pair.Value.Count;i+=batch.Length)
                {
                    int count=Math.Min(batch.Length,pair.Value.Count-i);
                    pair.Value.CopyTo(i,batch,0,count);
                    Graphics.DrawMeshInstanced(shapes[pair.Key/64],0,finishes[pair.Key%64],batch,count);
                }
        }

        void OnDestroy()
        {
            reader?.Dispose();
            foreach(var material in finishes) Destroy(material);
            for(int i=2;i<shapes.Count;i++) Destroy(shapes[i]);
            Destroy(signs);
        }
    }
}
