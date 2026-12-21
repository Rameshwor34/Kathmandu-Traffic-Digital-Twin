using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;
using UnityEngine.Rendering;

namespace TrafficTwin.Client
{
    // Full regional inventory, streamed in 480 m cells. UVs repeat once per storey.
    public sealed partial class ValleyBuildings : MonoBehaviour
    {
        public Material source;
        public ValleyExplorer explorer;
        public int ActiveTiles => loaded.Count;
        public int MappedTriangles {get;private set;}
        readonly Dictionary<int,int> mappedCounts=new();
        readonly Dictionary<int, (long offset, int walls, int roofs)> index = new();
        readonly Dictionary<int, MeshFilter> loaded = new();
        readonly List<(float distance, int cell)> queue = new();
        readonly List<int> evict = new();
        Material finish;
        Texture2D atlas, lights;
        public void Night(float darkness)
        {
            if (finish) finish.SetColor("_EmissionColor",new Color(1,.74f,.42f)*darkness);
        }
        BinaryReader reader;
        const int Columns=84, Rows=76, Size=480;

        void Awake()
        {
            reader = new BinaryReader(File.OpenRead(Path.Combine(Application.streamingAssetsPath,"Valley","buildings.bin")));
            if (new string(reader.ReadChars(4))!="KTB1") throw new InvalidDataException("Building format");
            int tiles=reader.ReadInt32();
            if (tiles<1 || tiles>Columns*Rows) throw new InvalidDataException("Building tile count");
            for (int i=0;i<tiles;i++)
            {
                int key=reader.ReadInt32(), walls=reader.ReadInt32(), roofs=reader.ReadInt32();
                if (key<0 || key>=Columns*Rows || walls<1 || roofs<1 || walls>200000 || roofs>200000)
                    throw new InvalidDataException("Building tile header");
                index.Add(key,(reader.BaseStream.Position,walls,roofs));
                reader.BaseStream.Seek(32L*(walls+roofs),SeekOrigin.Current);
            }
            if (reader.BaseStream.Position!=reader.BaseStream.Length)
                throw new InvalidDataException("Building file length");
            ReadGables();
            ReadGreenhouses();
            ReadEducation();
            MakeSheets();
            atlas=MakeAtlas();
            finish=new Material(source) { color=Color.white, mainTexture=atlas };
            finish.SetFloat("_Smoothness",.06f);
            finish.SetTexture("_EmissionMap",lights);
            finish.EnableKeyword("_EMISSION");
        }

        // Eight illustrative finishes. Last column holds flat roof samples.
        Texture2D MakeAtlas()
        {
            Color32[] palette={
                new(180,104,78,255),new(213,184,147,255),new(173,183,170,255),new(202,148,106,255),
                new(194,179,163,255),new(151,89,67,255),new(224,209,175,255),new(188,151,133,255)
            };
            const int width=8192, height=128;
            Color32[] mapped={
                new(154,150,140,255),new(129,150,161,255),new(175,88,60,255),
                new(168,56,43,255),new(109,72,52,255),new(110,41,45,255),
                new(226,224,214,255),new(110,116,120,255),new(53,112,160,255),
                new(49,47,45,255),new(204,157,61,255)
            };
            var tex=new Texture2D(width,height,TextureFormat.RGB24,true) { wrapMode=TextureWrapMode.Repeat, anisoLevel=4 };
            var pixels=new Color32[width*height];
            var rng=new System.Random(2304);
            for (int row=0;row<height;row++)
                for(int col=0;col<width;col++)
                {
                    int x=col/2,y=row/2;
                    int style=x/512, u=x%64;
                    Color c=palette[style];
                    if (x%512>=448)
                    {
                        c=Color.Lerp(c,new Color(.43f,.43f,.42f),.58f);
                        if (style==2) c=new Color(.35f,.48f,.54f);
                        int swatch=style*2+y/32;
                        if(u>=32 && swatch<mapped.Length) c=mapped[swatch];
                    }
                    else
                    {
                        if (style==0 || style==5)
                        {
                            int bond=col+(row/4%2)*5;
                            float kiln=Mathf.PerlinNoise(bond/10*2.7f,row/4*1.3f);
                            c*=.73f+.48f*kiln;
                            if(row%4==0 || bond%10==0)
                                c=Color.Lerp(c,new Color(.48f,.39f,.32f),.63f);
                        }
                        else
                        {
                            float stain=Mathf.PerlinNoise(col*.19f,row*.022f);
                            float runoff=(1-Mathf.Abs(u-32)/32f)*Mathf.Clamp01((18-y)/14f);
                            c*=(.82f+.26f*stain)*(1-.23f*runoff);
                            if (style==2 && u%16==0) c*=.84f;
                        }
                        if (y<4 || y>60) c*=.71f;
                        if (y==4 || y==60) c*=1.15f;
                        if (u>=10 && u<54 && y<14) c*=1-.3f*Mathf.Pow(y/14f,4);
                        if (u>=13 && u<51 && y>14 && y<52)
                        {
                            c=new Color(.19f,.16f,.15f);
                            if (u>15 && u<48 && y>17 && y<49 && u!=31 && u!=32 && y!=39)
                            {
                                float glare=Mathf.Clamp01((y-17)/36f+.09f*Mathf.Sin(col*.17f+row*.04f));
                                c=Color.Lerp(new Color(.095f,.14f,.16f),new Color(.40f,.52f,.57f),glare);
                                if((col+row/3)%71<4) c*=1.19f;
                                if ((x/64+style)%3==0 && (u<23 || u>40))
                                    c=new Color(.66f,.57f,.48f)*(.73f+.18f*Mathf.Sin(u*2));
                                if (style==1 || style==4 || style==6)
                                    if (u%7==0 || y==26) c*=.43f;
                            }
                        }
                        if (u>=10 && u<54 && (y==14 || y==52 || y==53)) c=new Color(.83f,.79f,.69f);
                    }
                    pixels[col+row*width]=c*(.92f+.16f*(float)rng.NextDouble());
                }
            tex.SetPixels32(pixels);
            tex.Apply(true,true);
            lights=new Texture2D(width,height,TextureFormat.RGB24,true);
            for(int i=0;i<pixels.Length;i++)
            {
                int x=i%width/2, y=i/width/2, u=x%64;
                bool lit=x%512<448 && (x/64*7%13)<5 && u>15 && u<48 && y>17 && y<49 && u!=31 && u!=32 && y!=39;
                pixels[i]=lit ? Color.white : Color.black;
            }
            lights.SetPixels32(pixels);
            lights.Apply(true,true);
            return tex;
        }

        MeshFilter Load(int cell)
        {
            var entry=index[cell];
            reader.BaseStream.Position=entry.offset;
            pitchedTiles.TryGetValue(cell,out var gables);
            int extra=gables.points?.Length ?? 0;
            bool farms=greenhouseTiles.TryGetValue(cell,out var tunnels);
            int frames=tunnels.points?.Length ?? 0;
            var vertices=new Vector3[entry.walls*4+entry.roofs*3+extra+frames];
            var uv=new Vector2[vertices.Length];
            var triangles=new int[entry.walls*6+entry.roofs*3+extra+frames];
            int v=0,t=0,mapped=0;
            for(int j=0;j<entry.walls;j++)
            {
                float x=reader.ReadSingle(),z=reader.ReadSingle(),x2=reader.ReadSingle(),z2=reader.ReadSingle();
                float a=reader.ReadSingle(),b=reader.ReadSingle(),top=reader.ReadSingle(),style=reader.ReadSingle();
                if(farms && greenhouseEdges.Contains(new Vector4(x,z,x2,z2))) continue;
                if (ValleyLandmarks.Replaced(x,z) && ValleyLandmarks.Replaced(x2,z2)) continue;
                vertices[v]=new Vector3(x,a,z);
                vertices[v+1]=new Vector3(x,top,z);
                vertices[v+2]=new Vector3(x2,b,z2);
                vertices[v+3]=new Vector3(x2,top,z2);
                float length=Vector3.Distance(vertices[v+1],vertices[v+3]);
                float left=style/8f, right=left+Mathf.Clamp(Mathf.Round(length/3),1,7)/64;
                float storeys=Mathf.Max(1,Mathf.Round((top-Mathf.Max(a,b)-.45f)/3));
                float floorHeight=(top-Mathf.Max(a,b)-.45f)/storeys;
                floorHeight=Mathf.Max(1,floorHeight);
                uv[v]=new Vector2(left,(a-top)/floorHeight);
                uv[v+1]=new Vector2(left,0);
                uv[v+2]=new Vector2(right,(b-top)/floorHeight);
                uv[v+3]=new Vector2(right,0);
                triangles[t++]=v; triangles[t++]=v+1; triangles[t++]=v+2;
                triangles[t++]=v+2; triangles[t++]=v+1; triangles[t++]=v+3;
                v+=4;
            }
            for(int j=0;j<entry.roofs;j++)
            {
                for(int k=0;k<3;k++) vertices[v+k]=new Vector3(reader.ReadSingle(),0,reader.ReadSingle());
                float y=reader.ReadSingle();
                int code=(int)reader.ReadSingle();
                if(farms)
                {
                    var centre=(vertices[v]+vertices[v+1]+vertices[v+2])/3;
                    if(greenhouseCentres.Contains(new Vector2(centre.x,centre.z))) continue;
                }
                if (ValleyLandmarks.Replaced(vertices[v].x,vertices[v].z) &&
                    ValleyLandmarks.Replaced(vertices[v+1].x,vertices[v+1].z) &&
                    ValleyLandmarks.Replaced(vertices[v+2].x,vertices[v+2].z)) continue;
                if(code>=8) mapped++;
                var sample=RoofSample(code);
                for(int k=0;k<3;k++)
                {
                    vertices[v].y=y;
                    uv[v]=sample;
                    triangles[t++]=v++;
                }
            }
            for(int j=0;j<extra;j++)
            {
                vertices[v]=gables.points[j];
                uv[v]=gables.uv[j];
                triangles[t++]=v++;
            }
            ActiveGableFaces+=extra/3;
            for(int j=0;j<frames;j++)
            {
                vertices[v]=tunnels.points[j];
                uv[v]=tunnels.uv[j];
                triangles[t++]=v++;
            }
            ActiveGreenhouseFaces+=frames/3;
            Array.Resize(ref vertices,v);
            Array.Resize(ref uv,v);
            sheetVertices.TryGetValue(cell,out int sheets);
            ActiveSheetFaces+=sheets/3;
            int main=t-sheets-frames;
            var mesh=new Mesh { name=$"Buildings {cell}", indexFormat=IndexFormat.UInt32,
                                vertices=vertices, uv=uv, subMeshCount=1+(sheets>0 ? 1 : 0)+(farms ? 1 : 0) };
            mesh.SetTriangles(triangles,0,main,0);
            if(sheets>0) mesh.SetTriangles(triangles,main,sheets,1);
            if(farms) mesh.SetTriangles(triangles,main+sheets,frames,mesh.subMeshCount-1);
            mesh.RecalculateNormals();
            mesh.UploadMeshData(true);
            var obj=new GameObject(mesh.name);
            obj.transform.SetParent(transform,false);
            var filter=obj.AddComponent<MeshFilter>();
            filter.sharedMesh=mesh;
            var renderer=obj.AddComponent<MeshRenderer>();
            if(farms) renderer.sharedMaterials=sheets>0 ? new[]{finish,sheetMaterial,film} : new[]{finish,film};
            else if(sheets>0) renderer.sharedMaterials=new[]{finish,sheetMaterial};
            else renderer.sharedMaterial=finish;
            mappedCounts[cell]=mapped;
            MappedTriangles+=mapped;
            return filter;
        }

        void LateUpdate()
        {
            Rect bounds=explorer.bounds;
            var p=explorer.transform.position;
            var here=new Vector2((p.x-bounds.xMin)/Size,(bounds.yMax-p.z)/Size);
            var focus=here;
            var f=explorer.transform.forward;
            if (f.y<-.05f)
                focus+=new Vector2(f.x,-f.z)*Mathf.Clamp((p.y-40)/-f.y,0,4000)/Size;
            queue.Clear();
            evict.Clear();
            foreach(var pair in loaded)
            {
                var centre=new Vector2(pair.Key%Columns+.5f,pair.Key/Columns+.5f);
                if (p.y>7000 || Vector2.Distance(centre,focus)>7.5f) evict.Add(pair.Key);
            }
            foreach(int key in evict)
            {
                Destroy(loaded[key].sharedMesh);
                Destroy(loaded[key].gameObject);
                loaded.Remove(key);
                if(pitchedTiles.TryGetValue(key,out var slopes)) ActiveGableFaces-=slopes.points.Length/3;
                if(sheetVertices.TryGetValue(key,out int sheets)) ActiveSheetFaces-=sheets/3;
                if(greenhouseTiles.TryGetValue(key,out var tunnels)) ActiveGreenhouseFaces-=tunnels.points.Length/3;
                MappedTriangles-=mappedCounts[key];
                mappedCounts.Remove(key);
            }
            if (p.y>6500) return;
            int col=Mathf.FloorToInt(focus.x), row=Mathf.FloorToInt(focus.y);
            for(int j=Mathf.Max(0,row-7);j<=Mathf.Min(Rows-1,row+7);j++)
                for(int i=Mathf.Max(0,col-7);i<=Mathf.Min(Columns-1,col+7);i++)
                {
                    int cell=j*Columns+i;
                    if (!index.ContainsKey(cell) || loaded.ContainsKey(cell)) continue;
                    float d=Vector2.Distance(focus,new Vector2(i+.5f,j+.5f));
                    if (d<6.5f) queue.Add((d,cell));
                }
            queue.Sort();
            for(int i=0;i<Math.Min(4,queue.Count);i++)
                loaded.Add(queue[i].cell,Load(queue[i].cell));
        }

        void OnDestroy()
        {
            reader?.Dispose();
            foreach(var item in loaded.Values) if(item) Destroy(item.sharedMesh);
            Destroy(finish);
            Destroy(sheetMaterial);
            Destroy(sheetTexture);
            Destroy(film);
            Destroy(filmTexture);
            Destroy(atlas);
            Destroy(lights);
        }
    }
}
