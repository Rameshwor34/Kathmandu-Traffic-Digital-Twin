using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;
using UnityEngine.Rendering;

namespace TrafficTwin.Client
{
    // Terrain must be ready for the camera and the first replay raycasts.
    [DefaultExecutionOrder(-200)]
    public sealed partial class RegionalWorld : MonoBehaviour
    {
        public Material terrainSource, roadSource;
        public ValleyExplorer explorer;
        public int ActiveBatches => active.Count;
        public int TotalBatches => entries.Count;
        const int Tile = 960;
        const int Step = 30;
        int nx, nz;
        float west, north;
        float[] heights;
        Material surface;
        Texture2D satellite, asphalt, paving;
        public Texture2D Imagery => satellite;
        readonly Material[] roadMaterials = new Material[3];
        Material[] sidewalkMaterials;
        Color dry;
        float wetness;
        BinaryReader reader;
        readonly List<(Vector2 centre, int kind, int count, long offset)> entries = new();
        readonly Dictionary<int, MeshFilter> active = new();
        readonly List<(float distance, int index)> queue = new();
        static string Data(string name) => "Valley/"+name;

        void Awake()
        {
            using (var input = new BinaryReader(Vault.Open(Data("surface.bin"))))
            {
                if (new string(input.ReadChars(4)) != "KTV1") throw new InvalidDataException("Terrain version");
                nx = input.ReadInt32();
                nz = input.ReadInt32();
                west = input.ReadSingle();
                north = input.ReadSingle();
                if (nx != 1344 || nz != 1216) throw new InvalidDataException("Unexpected terrain size");
                heights = new float[(nx+1)*(nz+1)];
                for (int i=0; i<heights.Length; i++) heights[i] = input.ReadSingle();
            }
            ReadDecks();
            explorer.bounds = new Rect(west, north-nz*Step, nx*Step, nz*Step);
            explorer.overviewHeight = 34000;
            satellite = new Texture2D(2,2,TextureFormat.RGB24,true);
            if (!satellite.LoadImage(Vault.Bytes(Data("satellite.jpg")), true))
                throw new InvalidDataException("Sentinel RGB");
            satellite.wrapMode = TextureWrapMode.Clamp;
            satellite.anisoLevel = 8;
            var nature=GetComponent<ValleyNature>();
            surface = new Material(nature.landShader) { mainTexture = satellite };
            nature.Prepare(surface);
            for (int j=0; j<nz; j+=64)
                for (int i=0; i<nx; i+=64) TerrainPatch(i,j);
            Physics.SyncTransforms();

            asphalt = Paving(false);
            paving = Paving(true);
            roadMaterials[0] = new Material(roadSource) { mainTexture=asphalt };
            roadMaterials[1] = new Material(roadSource) { color = new Color(.75f,.72f,.67f), mainTexture=paving };
            roadMaterials[2] = new Material(roadSource) { color = new Color(.83f,.80f,.69f), mainTexture=asphalt };
            dry=roadMaterials[0].color;
            PrepareSurfaces();
            sidewalkMaterials=new[]{roadMaterials[1],
                new Material(roadSource){color=new Color(.71f,.69f,.63f),mainTexture=asphalt},
                new Material(roadSource){color=new Color(.105f,.125f,.145f)}};
            reader = new BinaryReader(Vault.Open(Data("streets.bin")));
            if (new string(reader.ReadChars(4)) != "KTR1") throw new InvalidDataException("Road version");
            int batches = reader.ReadInt32();
            if (batches < 1 || batches > nx*nz/1024*3) throw new InvalidDataException("Road count");
            int offset=0;
            for (int i=0; i<batches; i++)
            {
                int cell = reader.ReadInt32(), kind = reader.ReadInt32(), n = reader.ReadInt32();
                if (cell<0 || cell>=42*38 || kind<0 || kind>2 || n<1 || n>500000)
                    throw new InvalidDataException("Invalid road batch");
                var centre = new Vector2(west+(cell%42+.5f)*Tile,north-(cell/42+.5f)*Tile);
                entries.Add((centre, kind, n, reader.BaseStream.Position));
                surfaceOffsets.Add(offset);
                if(kind==0) offset+=n;
                reader.BaseStream.Seek(n*32L, SeekOrigin.Current);
            }
            if (reader.BaseStream.Position != reader.BaseStream.Length || offset!=surfaces.Length)
                throw new InvalidDataException("Road length mismatch");
        }

        static Texture2D Paving(bool sidewalk)
        {
            var tex=new Texture2D(256,256,TextureFormat.RGB24,true) { anisoLevel=8 };
            var pixels=new Color32[256*256];
            var rng=new System.Random(721);
            for (int i=0;i<pixels.Length;i++)
            {
                int x=i%256, y=i/256;
                float speck=rng.Next(0,64)/255f;
                if(sidewalk)
                {
                    // 1.232 m across the clear paving. Keep the guide course beyond the grates.
                    bool guide=x>=96 && x<160;
                    int course=guide ? 32 : 16;
                    int joint=guide ? x-96 : x%32;
                    int row=y/course;
                    float slab=Mathf.PerlinNoise((guide ? 3 : x/32)*1.3f,row*2.7f);
                    float value=.64f+.28f*slab+speck*.52f;
                    if(y%course==0 || joint<2) value*=.54f;
                    else if(y%course==1 || joint<4) value*=1.11f;
                    if(guide)
                    {
                        int ridge=(joint+8)%16;
                        if(y%32>3 && y%32<30)
                            value*=ridge<3 ? .69f : ridge<6 ? 1.13f : 1;
                    }
                    bool brick=x<32 || x>=224 || (x/32+row)%4==0;
                    Color tint=guide ? new Color(1.27f,.98f,.36f) :
                        brick ? new Color(.95f,.58f,.45f) : new Color(.88f,.87f,.84f);
                    pixels[i]=tint*value;
                }
                else
                {
                    float patch=Mathf.PerlinNoise(x*.037f,y*.061f);
                    float side=Mathf.Min(x,255-x)/256f;
                    float dust=Mathf.Clamp01(1-side*15+patch*.40f);
                    float wear=Mathf.Exp(-Mathf.Pow((side-.135f)*29,2))+Mathf.Exp(-Mathf.Pow((side-.36f)*27,2));
                    float value=.55f+.23f*patch+speck-.095f*wear;
                    pixels[i]=new Color(value+.28f*dust,value+.16f*dust,value+.045f*dust);
                }
            }
            tex.SetPixels32(pixels);
            tex.Apply(true,true);
            return tex;
        }

        static MeshFilter Spawn(Transform parent, Mesh mesh, Material material)
        {
            var obj = new GameObject(mesh.name);
            obj.transform.SetParent(parent, false);
            var filter = obj.AddComponent<MeshFilter>();
            filter.sharedMesh = mesh;
            var renderer = obj.AddComponent<MeshRenderer>();
            renderer.sharedMaterial = material;
            renderer.shadowCastingMode = ShadowCastingMode.Off;
            return filter;
        }

        void TerrainPatch(int x, int z)
        {
            var points = new Vector3[65*65];
            var uv = new Vector2[points.Length];
            var triangles = new int[64*64*6];
            int t = 0;
            for (int row=0; row<=64; row++)
                for (int col=0; col<=64; col++)
                {
                    int i=x+col, j=z+row, k=row*65+col;
                    points[k]=new Vector3(west+i*Step, heights[j*(nx+1)+i], north-j*Step);
                    uv[k]=new Vector2((float)i/nx,1-(float)j/nz);
                    if (row==64 || col==64) continue;
                    triangles[t++]=k; triangles[t++]=k+1; triangles[t++]=k+65;
                    triangles[t++]=k+65; triangles[t++]=k+1; triangles[t++]=k+66;
                }
            var mesh = new Mesh { name=$"Terrain {x} {z}", vertices=points, uv=uv, triangles=triangles };
            mesh.RecalculateNormals();
            Spawn(transform, mesh, surface).gameObject.AddComponent<MeshCollider>().sharedMesh=mesh;
            mesh.UploadMeshData(true);
        }

        public float Height(float x, float z)
        {
            float u=(x-west)/Step, v=(north-z)/Step;
            int i=Mathf.Clamp(Mathf.FloorToInt(u),0,nx-1), j=Mathf.Clamp(Mathf.FloorToInt(v),0,nz-1);
            int k=j*(nx+1)+i;
            float a=u-i, b=v-j;
            return a+b<=1 ? heights[k]*(1-a-b)+heights[k+1]*a+heights[k+nx+1]*b
                : heights[k+nx+2]*(a+b-1)+heights[k+nx+1]*(1-a)+heights[k+1]*(1-b);
        }

        MeshFilter LoadBatch(int id)
        {
            var entry=entries[id];
            reader.BaseStream.Position=entry.offset;
            if(entry.kind!=1)
            {
                var mesh=RoadMesh(id,entry.count,entry.kind==0 ? .21f : .25f);
                var pavement=Spawn(explorer.roads.transform,mesh,batchFinishes[0]);
                if(batchFinishes.Count>1) pavement.GetComponent<MeshRenderer>().sharedMaterials=batchFinishes.ToArray();
                return pavement;
            }
            var points=new Vector3[4*entry.count];
            for (int i=0;i<points.Length;i++)
            {
                float x=reader.ReadSingle(), z=reader.ReadSingle();
                points[i]=new Vector3(x,Height(x,z)+.34f,z);
            }
            var filter=Spawn(explorer.roads.transform,SidewalkMesh.Build(points,(p,along)=>Raised(p.x,p.z,3,new Vector2(along.x,along.z))),roadMaterials[1]);
            filter.GetComponent<MeshRenderer>().sharedMaterials=sidewalkMaterials;
            return filter;
        }

        void LateUpdate()
        {
            float next=Mathf.MoveTowards(wetness,explorer.nature.weather==2 ? 1 : 0,Time.deltaTime*.65f);
            if(next!=wetness)
            {
                wetness=next;
                WetSurfaces();
                roadMaterials[0].color=Color.Lerp(dry,new Color(dry.r*.46f,dry.g*.54f,dry.b*.68f),wetness);
                roadMaterials[0].SetFloat("_Smoothness",Mathf.Lerp(.12f,.82f,wetness));
                roadMaterials[1].SetFloat("_Smoothness",Mathf.Lerp(.12f,.57f,wetness));
            }
            var p=explorer.transform.position;
            var here=new Vector2(p.x,p.z);
            float altitude=p.y-Height(p.x,p.z);
            queue.Clear();
            for (int i=0;i<entries.Count;i++)
            {
                float distance=Vector2.Distance(here,entries[i].centre);
                float limit=entries[i].kind==0 ? 3400 : 1800;
                if (active.TryGetValue(i,out var filter))
                {
                    if (distance<limit+500 && altitude<5500) continue;
                    Destroy(filter.sharedMesh);
                    Destroy(filter.gameObject);
                    active.Remove(i);
                }
                else if (distance<limit && altitude<5000 && explorer.roads.activeSelf)
                    queue.Add((distance,i));
            }
            queue.Sort();
            int fresh=0;
            for (int i=0;i<queue.Count && fresh<(Vault.Packed ? 1 : 4);i++)
            {
                if(!Vault.Ready(reader,entries[queue[i].index].offset)) continue;
                active.Add(queue[i].index, LoadBatch(queue[i].index));
                fresh++;
            }
        }

        // Exercise the packaged player without opening an interactive window in CI.
        System.Collections.IEnumerator Start()
        {
            if (Application.isEditor) yield break;
            var args=Environment.GetCommandLineArgs();
            bool capture=Array.Exists(args,a=>a=="-ktdt-map-check");
            if (!capture && (!Application.isBatchMode || !Array.Exists(args,a=>a=="-ktdt-check"))) yield break;
            for (int i=0; i<ValleyExplorer.Places.Length; i++)
            {
                explorer.Visit(i);
                for (int frame=0; frame<24; frame++) yield return null;
                if(i==27)
                {
                    string name=explorer.CurrentRoad();
                    if(name!="Kanti Path")
                    {
                        Debug.LogError("Street caption mismatch: "+name);
                        Application.Quit(1);
                        yield break;
                    }
                    Debug.Log("KTDT road name "+name);
                }
                int vehicles=explorer.replay.GetComponent<ValleyVehicles>().Count;
                int blocks=explorer.roofs.GetComponent<ValleyBuildings>().ActiveTiles;
                var details=GetComponent<StreetDetails>();
                if(i==9)
                {
                    explorer.nature.hour=23;
                    for(int frame=0;frame<3;frame++) yield return null;
                    int closed=details.ShutterCount;
                    explorer.nature.hour=14;
                    for(int frame=0;frame<3;frame++) yield return null;
                    if(closed==0 || closed!=details.ShopCount || details.ShutterCount!=0)
                    {
                        Application.Quit(1);
                        yield break;
                    }
                    Debug.Log($"KTDT shutters {closed} reopened");
                }
                int signals=explorer.replay.GetComponent<StreetTraffic>().HeadCount;
                Debug.Log($"KTDT player {ValleyExplorer.Places[i]}: {vehicles} vehicles, {ActiveBatches} road batches, {blocks} building tiles, {signals} heads, {details.VisibleProps} details, {details.ShopCount} shops");
                if (vehicles==0 || signals==0 || (i>=7 && i<=9 && details.ShopCount==0) ||
                    (i==23 && !SurfaceVisible(1)) || (i==24 && !SurfaceVisible(4)) ||
                    (i==25 && details.SchoolBays<1) ||
                    (i==7 && details.DetailedTrees==0) ||
                    (i==20 && explorer.roofs.GetComponent<ValleyBuildings>().ActiveSheetFaces<100) ||
                    (i==21 && explorer.roofs.GetComponent<ValleyBuildings>().ActiveGreenhouseFaces<500) ||
                    (i==15 && (details.Balconies==0 || details.Spans==0)) ||
                    (i==17 && (details.TrimmedWalls==0 || details.WindowCount==0)) ||
                    (i==18 && (details.Collectors==0 || details.Stairwells==0 || details.DryingLines==0)) ||
                    (i==16 && GetComponent<SidewalkLife>().Visible==0) || (i>0 && (ActiveBatches==0 || blocks==0)))
                {
                    Application.Quit(1);
                    yield break;
                }
            }
            explorer.ToggleMap();
            for(int frame=0;frame<5;frame++) yield return null;
            if(capture)
            {
                try
                {
                    var folder=Path.GetFullPath(Path.Combine(Application.dataPath,"../../../renders"));
                    explorer.CaptureMap(Path.Combine(folder,"Valley-Map.png"));
                    explorer.ToggleQueues();
                    explorer.CheckMapSelection();
                    explorer.CaptureMap(Path.Combine(folder,"Valley-QueueMap.png"));
                    Debug.Log("KTDT queue map rendered");
                }
                catch(Exception ex) { Debug.LogException(ex); Application.Quit(1); yield break; }
            }
            explorer.FlyToMap(explorer.bounds.center);
            if(explorer.MapOpen || !Imagery) { Application.Quit(1); yield break; }
            explorer.Visit(7);
            explorer.Follow();
            for(int frame=0;frame<12;frame++) yield return null;
            if(!explorer.Following) { Application.Quit(1); yield break; }
            explorer.Follow(true);
            for(int frame=0;frame<12;frame++) yield return null;
            if(!explorer.Following || !explorer.nature.models.TrackingBus) { Application.Quit(1); yield break; }
            Debug.Log("KTDT bus tracking verified");
            explorer.VisitCall();
            for(int frame=0;frame<12;frame++) yield return null;
            if(!explorer.Following || explorer.nature.models.CurrentStop==null) { Application.Quit(1); yield break; }
            Debug.Log("KTDT scheduled stop verified");
            string passenger=explorer.nature.models.Tracking;
            explorer.ToggleSeat();
            for(int frame=0;frame<3;frame++) yield return null;
            var seat=explorer.transform.position;
            if(!explorer.Riding || explorer.nature.models.Tracking!=passenger ||
               Mathf.Abs(seat.y-Height(seat.x,seat.z)-2.26f)>.01f) { Application.Quit(1); yield break; }
            explorer.ToggleSeat();
            yield return null;
            if(explorer.Riding || explorer.nature.models.Tracking!=passenger) { Application.Quit(1); yield break; }
            Debug.Log("KTDT ride verified");
            explorer.StepFrame(-999);
            explorer.InspectQueue();
            for(int frame=0;frame<12;frame++) yield return null;
            if(!explorer.Paused || explorer.Queue!=9 || explorer.replay.Timestamp!=181)
            { Application.Quit(1); yield break; }
            Debug.Log("KTDT queue inspector verified");
            for(int i=0;i<3;i++)
            {
                explorer.NextTour();
                string id=explorer.nature.models.Tracking;
                explorer.StepFrame(999);
                yield return null;
                if(!explorer.Riding || !explorer.Touring || explorer.nature.models.Tracking!=id ||
                   explorer.replay.Timestamp!=301) { Application.Quit(1); yield break; }
                explorer.StepFrame(-120);
                yield return null;
                if(!explorer.Riding || explorer.nature.models.Tracking!=id ||
                   explorer.replay.Timestamp!=181) { Application.Quit(1); yield break; }
            }
            Debug.Log("KTDT tours verified");
            if(capture)
            {
                try
                {
                    explorer.ToggleMap();
                    explorer.CycleMapTour();
                    explorer.StepFrame(60);
                    var path=Path.GetFullPath(Path.Combine(Application.dataPath,"../../../renders/Valley-TourMap.png"));
                    explorer.CaptureMap(path);
                    explorer.CheckRoute();
                }
                catch(Exception ex) { Debug.LogException(ex); Application.Quit(1); yield break; }
            }
            Debug.Log("KTDT packaged explorer verified");
            Application.Quit(0);
        }

        void OnDestroy()
        {
            reader?.Dispose();
            foreach (var filter in active.Values) if (filter) Destroy(filter.sharedMesh);
            foreach (var filter in GetComponentsInChildren<MeshFilter>()) Destroy(filter.sharedMesh);
            Destroy(satellite);
            Destroy(surface);
            Destroy(asphalt);
            Destroy(paving);
            Destroy(roadMaterials[0]);
            Destroy(roadMaterials[1]);
            Destroy(roadMaterials[2]);
            for(int i=1;i<5;i++) { Destroy(surfaceMaterials[i]); Destroy(surfaceMaps[i]); }
            if(sidewalkMaterials!=null) { Destroy(sidewalkMaterials[1]); Destroy(sidewalkMaterials[2]); }
        }
    }
}
