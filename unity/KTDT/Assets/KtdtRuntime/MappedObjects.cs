using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;
using UnityEngine.Rendering;

namespace TrafficTwin.Client
{
    // Bridges, pools, tanks, pylons, walls and other mapped things, baked by scripts/bake_objects.py and streamed in 480 m cells.
    public sealed class MappedObjects : MonoBehaviour
    {
        public RegionalWorld world;
        public int ActiveCells => loaded.Count;
        public int Triangles {get;private set;}
        const int Columns=84, Rows=76, Size=480;
        const float Near=1500, Far=1750;
        readonly Dictionary<int,(long offset,int solid,int water)> index=new();
        readonly Dictionary<int,MeshFilter> loaded=new();
        readonly List<int> drop=new();
        BinaryReader reader;
        Texture2D palette;
        Material paint, water;
        int colours, leaf=-1;
        const int Ball=80;   // triangles of one baked crown
        readonly Dictionary<int,Matrix4x4[]> crowns=new();

        void Awake()
        {
            const string path="Valley/objects.bin";
            if(!Vault.Exists(path)) { enabled=false; return; }
            reader=new BinaryReader(Vault.Open(path));
            if(new string(reader.ReadChars(4))!="KTO1") throw new InvalidDataException("Mapped object format");
            int cells=reader.ReadInt32();
            colours=reader.ReadInt32();
            if(cells<0 || cells>Columns*Rows || colours<1 || colours>256) throw new InvalidDataException("Mapped object header");
            palette=new Texture2D(colours,1,TextureFormat.RGBA32,false) { filterMode=FilterMode.Point, wrapMode=TextureWrapMode.Clamp };
            var pixels=new Color32[colours];
            for(int i=0;i<colours;i++) pixels[i]=new Color32(reader.ReadByte(),reader.ReadByte(),reader.ReadByte(),reader.ReadByte());
            // Palette entry of leaves in scripts/bake_objects.py.
            for(int i=0;i<colours;i++) if(pixels[i].r==66 && pixels[i].g==102 && pixels[i].b==48) leaf=i;
            palette.SetPixels32(pixels);
            palette.Apply(false,true);
            for(int i=0;i<cells;i++)
            {
                int cell=reader.ReadInt32(), solid=reader.ReadInt32(), wet=reader.ReadInt32();
                if(cell<0 || cell>=Columns*Rows || solid<0 || wet<0 || solid+wet>4000000) throw new InvalidDataException("Mapped object cell");
                index.Add(cell,(reader.BaseStream.Position,solid,wet));
                reader.BaseStream.Seek(40L*(solid+wet),SeekOrigin.Current);
            }
            if(reader.BaseStream.Position!=reader.BaseStream.Length) throw new InvalidDataException("Mapped object length");
        }

        void Start()
        {
            paint=new Material(world.roadSource) { color=Color.white, mainTexture=palette };
            paint.SetFloat("_Smoothness",.12f);
            water=new Material(paint);
            water.SetFloat("_Smoothness",.8f);
        }

        MeshFilter Load(int cell)
        {
            var entry=index[cell];
            int count=entry.solid+entry.water;
            reader.BaseStream.Position=entry.offset;
            var rows=new float[count*10];
            Buffer.BlockCopy(reader.ReadBytes(count*40),0,rows,0,count*40);
            var vertices=new Vector3[count*3];
            var uv=new Vector2[count*3];
            var corners=new int[count*3];
            for(int i=0;i<count;i++)
            {
                int k=i*10;
                var tint=new Vector2((BitConverter.SingleToInt32Bits(rows[k+9])+.5f)/colours,.5f);
                for(int j=0;j<3;j++)
                {
                    vertices[i*3+j]=new Vector3(rows[k+j*3],rows[k+j*3+1],rows[k+j*3+2]);
                    uv[i*3+j]=tint;
                    corners[i*3+j]=i*3+j;
                }
            }
            int solid=Plant(cell,rows,vertices,corners,entry.solid);
            var mesh=new Mesh { name=$"Mapped objects {cell}", indexFormat=IndexFormat.UInt32, vertices=vertices, uv=uv, subMeshCount=2 };
            mesh.SetTriangles(corners,0,solid*3,0);
            mesh.SetTriangles(corners,entry.solid*3,entry.water*3,1);
            mesh.RecalculateNormals();
            var normals=mesh.normals;
            for(int i=entry.solid*3;i<normals.Length;i++) normals[i]=Vector3.up;  // still water over uneven ground
            mesh.normals=normals;
            mesh.UploadMeshData(true);
            var holder=new GameObject(mesh.name);
            holder.transform.SetParent(transform,false);
            var filter=holder.AddComponent<MeshFilter>();
            filter.sharedMesh=mesh;
            holder.AddComponent<MeshRenderer>().sharedMaterials=new[]{paint,water};
            Triangles+=count;
            return filter;
        }

        // Baked tree crowns are plain ellipsoids. With the leaf shader present they become instances of the fuller crown.
        int Plant(int cell,float[] rows,Vector3[] vertices,int[] corners,int solid)
        {
            if(leaf<0 || !world.explorer.nature || !world.explorer.nature.leafShader) return solid;
            var found=new List<Matrix4x4>();
            int kept=0;
            bool Green(int i) => BitConverter.SingleToInt32Bits(rows[i*10+9])==leaf;
            for(int i=0;i<solid;)
            {
                int n=0;
                while(n<Ball && i+n<solid && Green(i+n)) n++;
                if(n==Ball)
                {
                    var box=new Bounds(vertices[i*3],Vector3.zero);
                    for(int k=i*3;k<(i+Ball)*3;k++) box.Encapsulate(vertices[k]);
                    bool round=box.extents.x>.3f && box.extents.y>.3f && box.extents.z>.3f;
                    for(int k=i*3;k<(i+Ball)*3 && round;k++)
                    {
                        var q=vertices[k]-box.center;
                        float e=new Vector3(q.x/box.extents.x,q.y/box.extents.y,q.z/box.extents.z).magnitude;
                        round=e>.85f && e<1.15f;
                    }
                    if(round)
                    {
                        found.Add(Matrix4x4.TRS(box.center,Quaternion.Euler(0,(box.center.x*37+box.center.z*53)%360,0),box.size*1.12f));
                        i+=Ball;
                        continue;
                    }
                }
                for(int k=0;k<3;k++) corners[kept*3+k]=corners[i*3+k];
                kept++;
                i++;
            }
            crowns[cell]=found.ToArray();
            return kept;
        }

        void Crowns()
        {
            var nature=world.explorer.nature;
            foreach(var list in crowns.Values)
                for(int i=0;i<list.Length;i+=1023) nature.Draw(list,i,Mathf.Min(1023,list.Length-i));
        }

        void LateUpdate()
        {
            Crowns();
            var bounds=world.explorer.bounds;
            var p=world.explorer.transform.position;
            float Gap(int cell)
            {
                float x=bounds.xMin+(cell%Columns+.5f)*Size, z=bounds.yMax-(cell/Columns+.5f)*Size;
                return new Vector2(x-p.x,z-p.z).magnitude;
            }
            bool high=p.y-world.Height(p.x,p.z)>2200;
            drop.Clear();
            foreach(int cell in loaded.Keys) if(high || Gap(cell)>Far) drop.Add(cell);
            foreach(int cell in drop)
            {
                Triangles-=index[cell].solid+index[cell].water;
                Destroy(loaded[cell].sharedMesh);
                Destroy(loaded[cell].gameObject);
                loaded.Remove(cell);
                crowns.Remove(cell);
            }
            if(high) return;
            int column=(int)((p.x-bounds.xMin)/Size), row=(int)((bounds.yMax-p.z)/Size), best=-1;
            float nearest=Near;
            for(int j=Mathf.Max(0,row-4);j<=Mathf.Min(Rows-1,row+4);j++)
                for(int i=Mathf.Max(0,column-4);i<=Mathf.Min(Columns-1,column+4);i++)
                {
                    int cell=j*Columns+i;
                    if(loaded.ContainsKey(cell) || !index.ContainsKey(cell)) continue;
                    float gap=Gap(cell);
                    if(gap<nearest && Vault.Ready(reader,index[cell].offset)) { nearest=gap; best=cell; }
                }
            if(best>=0) loaded.Add(best,Load(best));  // one a frame, nearest first
        }

        void OnDestroy()
        {
            reader?.Dispose();
            foreach(var item in loaded.Values) if(item) Destroy(item.sharedMesh);
            Destroy(paint);
            Destroy(water);
            Destroy(palette);
        }
    }

    // Where vehicles drive: the terrain, or a mapped bridge deck that runs their way.
    public sealed partial class RegionalWorld
    {
        const int DeckCell=64;
        const float RoadTop=.23f;
        readonly List<(float half,Vector3[] points)> decks=new();
        readonly Dictionary<(int,int),List<(int deck,int part)>> deckIndex=new();
        public int Decks => decks.Count;

        void ReadDecks()
        {
            if(!Vault.Exists(Data("bridges.bin"))) return;
            using var file=new BinaryReader(Vault.Open(Data("bridges.bin")));
            if(new string(file.ReadChars(4))!="KTP1") throw new InvalidDataException("Bridge format");
            int count=file.ReadInt32();
            for(int i=0;i<count;i++)
            {
                int n=file.ReadInt32();
                float half=file.ReadSingle();
                bool walkway=file.ReadInt32()!=0;
                if(n<2 || n>100000) throw new InvalidDataException("Bridge points");
                var points=new Vector3[n];
                for(int k=0;k<n;k++) points[k]=new Vector3(file.ReadSingle(),file.ReadSingle(),file.ReadSingle());
                if(walkway) continue;
                for(int k=0;k+1<n;k++)
                {
                    var a=Vector3.Min(points[k],points[k+1]);
                    var b=Vector3.Max(points[k],points[k+1]);
                    for(int u=Mathf.FloorToInt((a.x-half-4)/DeckCell);u<=Mathf.FloorToInt((b.x+half+4)/DeckCell);u++)
                        for(int v=Mathf.FloorToInt((a.z-half-4)/DeckCell);v<=Mathf.FloorToInt((b.z+half+4)/DeckCell);v++)
                        {
                            if(!deckIndex.TryGetValue((u,v),out var list)) deckIndex.Add((u,v),list=new());
                            list.Add((decks.Count,k));
                        }
                }
                decks.Add((half,points));
            }
            gameObject.AddComponent<MappedObjects>().world=this;
        }

        // True where a bridge deck stands clear above the ground. A direction limits it to decks that run that way.
        public bool Raised(float x,float z,float margin,Vector2 along=default)
        {
            if(!deckIndex.TryGetValue((Mathf.FloorToInt(x/DeckCell),Mathf.FloorToInt(z/DeckCell)),out var list)) return false;
            foreach(var (deck,part) in list)
            {
                var (half,points)=decks[deck];
                Vector3 a=points[part], b=points[part+1];
                float ux=b.x-a.x, uz=b.z-a.z, length=Mathf.Sqrt(ux*ux+uz*uz);
                if(length<.01f) continue;
                ux/=length;
                uz/=length;
                if(along!=default && Mathf.Abs(ux*along.x+uz*along.y)<.75f*along.magnitude) continue;
                float t=(x-a.x)*ux+(z-a.z)*uz, across=Mathf.Abs((x-a.x)*uz-(z-a.z)*ux);
                if(t<-.01f || t>length+.01f || across>half+margin) continue;
                if(Mathf.Lerp(a.y,b.y,t/length)>Height(x,z)+.7f) return true;
            }
            return false;
        }

        // Road surface under a vehicle heading this way, in degrees clockwise from north.
        public float Road(float x,float z,float heading)
        {
            float ground=Height(x,z)+RoadTop;
            if(!deckIndex.TryGetValue((Mathf.FloorToInt(x/DeckCell),Mathf.FloorToInt(z/DeckCell)),out var list)) return ground;
            float dx=Mathf.Sin(heading*Mathf.Deg2Rad), dz=Mathf.Cos(heading*Mathf.Deg2Rad);
            foreach(var (deck,part) in list)
            {
                var (half,points)=decks[deck];
                Vector3 a=points[part], b=points[part+1];
                float ux=b.x-a.x, uz=b.z-a.z, length=Mathf.Sqrt(ux*ux+uz*uz);
                if(length<.01f) continue;
                ux/=length;
                uz/=length;
                if(Mathf.Abs(ux*dx+uz*dz)<.75f) continue;  // a road that passes underneath
                float along=(x-a.x)*ux+(z-a.z)*uz, across=Mathf.Abs((x-a.x)*uz-(z-a.z)*ux);
                if(along<-.01f || along>length+.01f || across>half) continue;
                return Mathf.Max(ground,Mathf.Lerp(a.y,b.y,along/length));
            }
            return ground;
        }
    }
}
