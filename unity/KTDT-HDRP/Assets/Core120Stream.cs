using System;
using System.Collections.Generic;
using System.IO;
using System.Threading.Tasks;
using UnityEngine;

public sealed partial class Core120World
{
    [Serializable] public class Vehicle {public int id; public float x,z,angle,speed; public string kind;}
    [Serializable] public class Head {public int signal,link;public float x,z,dx,dz;}
    [Serializable] public class Frame {public int time; public Vehicle[] vehicles; public string[] states; public int[] queues;}
    [Serializable] public class Replay {public Frame[] frames;public Head[] heads;}
    Replay replay;
    GameObject traffic;
    Material rubber,stop,go,amber;
    readonly List<GameObject> cars=new();
    readonly List<MeshRenderer> lamps=new();
    // Each second has a fixed lookup table, reused across interpolated frames.
    int currentPatch=-1;
    int cx=-100,cz=-100;
    sealed class StreetData
    {
        public Vector3[] points;
        public Vector2[] uv;
        public int[] triangles;
    }
    readonly Queue<(int key,Task<StreetData> data)> pendingRoads=new();
    sealed class BlockData
    {
        public List<Trim> edges=new();
        public List<(Vector2 a,Vector2 b,float r)> obstacles=new();
        public Vector3[] mappedPoints,plantPoints;
        public Vector2[] mappedUV,plantUV;
        public int[][] mappedTris,plantTris;
        public List<Vector3> points=new(),normals=new();
        public List<Vector4> tangents=new();
        public List<Vector2> uv=new();
        public List<int>[] tris=new List<int>[28]; // 8 fronts, 12 roofs, 8 more fronts
        public List<Placed> planted=new();
        public List<Vector3> posts=new();
        public void Basis(Vector3 normal,Vector4 tangent,int count)
        {
            for(int i=0;i<count;i++){normals.Add(normal);tangents.Add(tangent);}
        }
    }
    readonly Queue<(int key,Task<BlockData> data)> pendingBlocks=new();
    // Start at most one new background job per ride frame, so crossing a cell
    // boundary does not launch a whole row of mesh decoders during camera.Render.
    readonly Queue<Task> starts=new();
    Task<T> Schedule<T>(Func<T> decode)
    {
        if(!Riding)return Task.Run(decode);
        var job=new Task<T>(decode);
        starts.Enqueue(job);
        return job;
    }
    readonly Queue<GameObject> retired=new();
    void Retire(GameObject obj)
    {
        if(!Interactive||!Riding){Free(obj);return;}
        obj.SetActive(false);retired.Enqueue(obj);
    }
    void StreamStep()
    {
        if(starts.Count>0)starts.Dequeue().Start(TaskScheduler.Default);
        if(retired.Count>0&&(pendingBlocks.Count+pendingRoads.Count==0||retired.Count>32))
            Free(retired.Dequeue());
        if(pendingLanes.Count>0){LoadLaneCell();return;}
        if(pendingRoads.Count>0&&pendingRoads.Peek().data.IsCompleted)
        {
            var road=pendingRoads.Dequeue();
            if(road.data.IsFaulted){Debug.LogException(road.data.Exception);return;}
            streets.Add(road.key,Street(road.key,road.data.Result));return;
        }
        if(pendingBlocks.Count==0||!pendingBlocks.Peek().data.IsCompleted)return;
        var part=pendingBlocks.Dequeue();
        if(part.data.IsFaulted){Debug.LogException(part.data.Exception);return;}
        tiles.Add(part.key,Block(part.key,part.data.Result));
    }
    public int visible;
    public int Seconds=>replay.frames[Mathf.FloorToInt(cursor)%replay.frames.Length].time;

    static void Free(GameObject obj)
    {
        if(!obj)return;
        foreach(var f in obj.GetComponentsInChildren<MeshFilter>(true)) DestroyImmediate(f.sharedMesh);
        DestroyImmediate(obj);
    }

    public void Focus(float x,float z,int patch=-1)
    {
        int tx=Mathf.FloorToInt((x-West)/480),tz=Mathf.FloorToInt((North-z)/480);
        int reach=streetBudget?1:radius;
        if(tx==cx&&tz==cz&&patch==currentPatch) return;
        if(patch!=currentPatch) SelectAerial(patch);
        cx=tx;cz=tz;currentPatch=patch;
        TerrainRange(x,z);
        starts.Clear();pendingRoads.Clear();pendingBlocks.Clear();
        PlanLanes(tx,tz,patch);
        traffic.SetActive(patch==-1);
        if(patch!=-1)visible=0;
        var discard=new List<int>();
        foreach(var pair in tiles)
            if(patch!=-1 || Mathf.Abs(pair.Key%25-tx)>reach || Mathf.Abs(pair.Key/25-tz)>reach)
                discard.Add(pair.Key);
        foreach(int key in discard){Retire(tiles[key]);tiles.Remove(key);planted.Remove(key);posts.Remove(key);nearWalls.Remove(key);roadside.Remove(key);wallRevision++;}
        for(int i=0;i<index.Count;i++)
        {
            var entry=index[i];
            int id=entry.cell;
            float dx=x0+(id%42+.5f)*960-x,dz=z0-(id/42+.5f)*960-z;
            bool keep=patch==-1 && Mathf.Max(Mathf.Abs(dx),Mathf.Abs(dz))<reach*480+990;
            if(streets.TryGetValue(i,out var item))
            {
                if(!keep){Retire(item);streets.Remove(i);rideRoads.Remove(i);}
            }
            else if(keep)
            {
                int key=i;
                if(Interactive)pendingRoads.Enqueue((key,Schedule(()=>DecodeStreet(key))));
                else streets.Add(key,Street(key,DecodeStreet(key)));
            }
        }
        if(patch!=-1) return;
        for(int j=Math.Max(0,tz-reach);j<=Math.Min(20,tz+reach);j++)
            for(int i=Math.Max(0,tx-reach);i<=Math.Min(24,tx+reach);i++)
            {
                int id=i+j*25;
                string path=Path.Combine(Data,"tiles",id+".bin");
                if(tiles.ContainsKey(id)||!File.Exists(path)) continue;
                faceFlags??=ReadExposure();
                faceFlags.TryGetValue(id,out var flags);
                bool props=illustrative;
                if(Interactive)pendingBlocks.Enqueue((id,Schedule(()=>DecodeBlock(path,id,flags,props))));
                else tiles.Add(id,Block(id,DecodeBlock(path,id,flags,props)));
            }
    }

    BlockData DecodeBlock(string path,int id,byte[] flags,bool props)
    {
        // Pure CPU work. Unity objects and resident dictionaries stay on the main thread.
        var data=new BlockData();
        ridges.TryGetValue(id,out var ridge);
        var edges=data.edges;var points=data.points;var uv=data.uv;var tris=data.tris;
        int index=0;
        for(int k=0;k<tris.Length;k++) tris[k]=new List<int>();
        var tops2=new Dictionary<float,(float area,Vector2 at,Vector2 along)>();
        using var r=new BinaryReader(File.OpenRead(path));
        int records=checked((int)(r.BaseStream.Length/32));
        points.Capacity=uv.Capacity=data.normals.Capacity=data.tangents.Capacity=4*records;
        edges.Capacity=records;
        while(r.BaseStream.Position<r.BaseStream.Length)
        {
            int walls=r.ReadInt32(),tops=r.ReadInt32();
            if(walls<0||tops<0||walls+tops>250000)throw new InvalidDataException(path);
            for(int j=0;j<walls;j++)
            {
                float x=r.ReadSingle(),z=r.ReadSingle(),u=r.ReadSingle(),v=r.ReadSingle();
                float a=r.ReadSingle(),b=r.ReadSingle(),y=r.ReadSingle();
                int style=(int)r.ReadSingle(),k=points.Count;
                if(HasKit)style=OldStyle(x,z,y,style%8);
                byte face=flags==null?(byte)4:flags[index++];
                if(HeritageProxy(id,x,z)||InTemple((x+u)*.5f,(z+v)*.5f,.35f))continue;
                var edge=new Vector3(u-x,0,v-z).normalized;
                data.Basis(Vector3.Cross(Vector3.up,edge),new Vector4(edge.x,0,edge.z,-1),4);
                points.Add(new Vector3(x,a,z));points.Add(new Vector3(x,y,z));
                points.Add(new Vector3(u,b,v));points.Add(new Vector3(u,y,v));
                float width=Mathf.Max(.5f,Mathf.Round(new Vector2(u-x,v-z).magnitude/3)*.5f);
                float step=Mathf.Max(1,Mathf.Round((y-Mathf.Max(a,b)-.45f)/3));
                if((u-x)*(u-x)+(v-z)*(v-z)>.0001f)
                    edges.Add(new Trim{x=x,z=z,u=u,v=v,baseY=Mathf.Max(a,b),top=y,style=style%8,exposure=face,
                        pitched=ridge!=null&&ridge.edges.Contains(new Vector2((x+u)*.5f,(z+v)*.5f))});
                // One of two palettes per roof height; the window pattern starts at another bay and floor.
                int look=HasKit?Mix(y):0;
                var shift=HasKit?new Vector2(Mix(x,z)%2,-(look/2%4)):Vector2.zero;
                uv.Add(new Vector2(0,-step-.15f)+shift);uv.Add(shift);
                uv.Add(new Vector2(width,-step-.15f)+shift);uv.Add(new Vector2(width,0)+shift);
                var t=tris[look%2==0?style%8:20+style%8];
                t.Add(k);t.Add(k+1);t.Add(k+2);t.Add(k+2);t.Add(k+1);t.Add(k+3);
            }
            for(int j=0;j<tops;j++)
            {
                var a=new Vector2(r.ReadSingle(),r.ReadSingle());
                var b=new Vector2(r.ReadSingle(),r.ReadSingle());
                var c=new Vector2(r.ReadSingle(),r.ReadSingle());
                float y=r.ReadSingle();
                int style=(int)r.ReadSingle()/8,k=points.Count;
                if(HeritageProxy(id,a.x,a.y)||InTemple((a.x+b.x+c.x)/3,(a.y+b.y+c.y)/3,.1f)||ridge!=null&&ridge.flat.Contains((a+b+c)/3))continue;
                points.Add(new Vector3(a.x,y,a.y));points.Add(new Vector3(b.x,y,b.y));points.Add(new Vector3(c.x,y,c.y));
                float cross=Cross2(b-a,c-a);
                if(HasKit&&props&&y-Ground(a.x,a.y)>5)
                {
                    float size=Mathf.Abs(cross)*.5f;
                    if(!tops2.TryGetValue(y,out var best)||size>best.area)tops2[y]=(size,(a+b+c)/3,(a+b)/2-(a+b+c)/3);
                }
                float sign=cross>0?-1:1;
                data.Basis(Vector3.up*sign,new Vector4(1,0,0,-sign),3);
                uv.Add(a/9);uv.Add(b/9);uv.Add(c/9);
                var t=tris[8+style];t.Add(k);t.Add(k+1);t.Add(k+2);
            }
        }
        if(flags!=null&&index!=flags.Length)throw new InvalidDataException(path);
        if(ridge!=null)AddRidges(data,ridge);
        RoofKit(data.planted,tops2);
        if(HasKit&&props){OldRoofs(data);PlantTemples(id,data);PlantPalaces(id,data);PlantWoods(id,data);}
        DecodeObjects(id,data,props);
        return data;
    }

    GameObject Block(int id,BlockData data)
    {
        nearWalls[id]=data.edges;wallRevision++;
        var mats=new List<Material>();
        var obj=Node("Core block "+id,transform);
        var mesh=new Mesh{name="Core block "+id,indexFormat=UnityEngine.Rendering.IndexFormat.UInt32};
        mesh.SetVertices(data.points);mesh.SetUVs(0,data.uv);
        mesh.SetNormals(data.normals);mesh.SetTangents(data.tangents);
        foreach(var group in data.tris)if(group.Count>0)mats.Add(null);
        mesh.subMeshCount=mats.Count;
        int slot=0;
        for(int i=0;i<data.tris.Length;i++)if(data.tris[i].Count!=0)
        {
            mats[slot]=i<8?fronts[i]:i<20?roofs[i-8]:otherFronts[i-20];
            mesh.SetTriangles(data.tris[i],slot++,false);
        }
        mesh.RecalculateBounds();mesh.UploadMeshData(!KeepReadable);
        obj.AddComponent<MeshFilter>().sharedMesh=mesh;
        obj.AddComponent<MeshRenderer>().sharedMaterials=mats.ToArray();
        roadside[id]=data.obstacles;planted[id]=data.planted.ToArray();posts[id]=data.posts.ToArray();
        if(data.mappedPoints!=null)
            Geometry("Mapped objects",obj.transform,data.mappedPoints,data.mappedUV,data.mappedTris,new[]{mapped,water},true,true);
        if(data.plantPoints!=null)
            Geometry("Illustrative roadside",obj.transform,data.plantPoints,data.plantUV,data.plantTris,new[]{plants},false);
        AttachBridge(id,obj.transform);
        Heritage(id,obj.transform);
        return obj;
    }

    StreetData DecodeStreet(int id)
    {
        var e=index[id];
        using var r=new BinaryReader(File.OpenRead(Path.Combine(Region,"streets.bin")));
        r.BaseStream.Position=e.offset;
        var p=new Vector3[e.count*4];
        var uv=new Vector2[p.Length];
        var t=new int[e.count*6];
        float lift=e.kind==1?.34f:e.kind==2?.255f:.21f;
        for(int k=0;k<p.Length;k++)
        {
            float x=r.ReadSingle(),z=r.ReadSingle();
            p[k]=new Vector3(x,Ground(x,z)+lift,z);
            uv[k]=new Vector2(x,z)/6;
        }
        for(int i=0;i<e.count;i++)
        {
            int j=i*6,k=i*4;
            bool up=Vector3.Cross(p[k+1]-p[k],p[k+2]-p[k]).y>0;
            t[j]=k;t[j+1]=up?k+1:k+2;t[j+2]=up?k+2:k+1;
            t[j+3]=k+3;t[j+4]=t[j+2];t[j+5]=t[j+1];
        }
        if(e.kind==1&&HasKit)Kerbs(ref p,ref uv,ref t);
        return new StreetData{points=p,uv=uv,triangles=t};
    }

    // Close the sides of raised footpath quads down to the ground.
    static void Kerbs(ref Vector3[] p,ref Vector2[] uv,ref int[] t)
    {
        int quads=p.Length/4;
        var q=new List<Vector3>(p);var w=new List<Vector2>(uv);var s=new List<int>(t);
        int[] ring={0,1,3,2};
        for(int i=0;i<quads;i++)
        {
            var centre=(p[4*i]+p[4*i+3])*.5f;
            for(int k=0;k<4;k++)
            {
                var a=p[4*i+ring[k]];var b=p[4*i+ring[(k+1)%4]];
                int n=q.Count;float run=(b-a).magnitude/6;
                q.Add(a);q.Add(b);q.Add(a+Vector3.down*.42f);q.Add(b+Vector3.down*.42f);
                w.Add(new(0,.07f));w.Add(new(run,.07f));w.Add(Vector2.zero);w.Add(new(run,0));
                bool outward=Vector3.Dot(Vector3.Cross(b-a,Vector3.down),a-centre)>0;
                s.Add(n);s.Add(outward?n+1:n+2);s.Add(outward?n+2:n+1);
                s.Add(n+3);s.Add(outward?n+2:n+1);s.Add(outward?n+1:n+2);
            }
        }
        p=q.ToArray();uv=w.ToArray();t=s.ToArray();
    }

    GameObject Street(int id,StreetData data)
    {
        int kind=index[id].kind;
        if(kind==0){rideRoads[id]=data.points;wallRevision++;}
        return Geometry("Core road "+id,transform,data.points,data.uv,new[]{data.triangles},
            new[]{kind==0?asphalt:kind==1?Pavement(id):paint});
    }

    MeshRenderer Box(Transform owner,Vector3 centre,Vector3 size,Material material)
    {
        var obj=GameObject.CreatePrimitive(PrimitiveType.Cube);
        DestroyImmediate(obj.GetComponent<Collider>());
        obj.transform.SetParent(owner,false);
        obj.transform.localScale=size;
        obj.transform.localPosition=centre;
        var renderer=obj.GetComponent<MeshRenderer>();
        renderer.sharedMaterial=material;
        return renderer;
    }

    // The denser scene of scripts/core120_busy.py is for the picture; audits and checks keep the regional replay.
    public static bool BusyTraffic;
    static Frame[] ReadBusy(string path)
    {
        using var r=new BinaryReader(new BufferedStream(File.OpenRead(path),1<<20));
        if(new string(r.ReadChars(4))!="KTB1")throw new InvalidDataException(path);
        var frames=new Frame[r.ReadInt32()];
        string[] kinds={"motorcycle","car","bus"};
        for(int i=0;i<frames.Length;i++)
        {
            int time=r.ReadInt32(),text=r.ReadInt32(),count=r.ReadInt32();
            var states=System.Text.Encoding.ASCII.GetString(r.ReadBytes(text)).Split('|');
            var cars=new Vehicle[count];
            for(int k=0;k<count;k++)
                cars[k]=new Vehicle{id=r.ReadInt32(),x=r.ReadSingle(),z=r.ReadSingle(),angle=r.ReadSingle(),speed=r.ReadSingle(),kind=kinds[r.ReadInt32()]};
            frames[i]=new Frame{time=time,vehicles=cars,states=states,queues=Array.Empty<int>()};
        }
        Debug.Log("KTDT busy synthetic traffic, "+frames[0].vehicles.Length+" vehicles at the start");
        return frames;
    }

    void PrepareTraffic()
    {
        PrepareModel();ReadWalks();
        traffic=Node("Synthetic SUMO replay");
        replay=JsonUtility.FromJson<Replay>(File.ReadAllText(Path.Combine(Data,"traffic.json")));
        string busy=Path.Combine(Data,"traffic_busy.bin");
        if(BusyTraffic&&HasKit&&File.Exists(busy))replay.frames=ReadBusy(busy);
        tracks=new Dictionary<int,Vehicle>[replay.frames.Length];
        for(int i=0;i<tracks.Length;i++)
        {
            var entries=tracks[i]=new Dictionary<int,Vehicle>(replay.frames[i].vehicles.Length);
            foreach(var v in replay.frames[i].vehicles)entries[v.id]=v;
        }
        PrepareFleet();
        rubber=Lit(new Color(.12f,.12f,.125f));
        stop=Lit(Color.red);go=Lit(Color.green);amber=Lit(Color.yellow);
        if(HasKit)foreach(var (m,glow) in new[]{(stop,new Color(1.6f,.10f,.05f)),(go,new Color(.08f,1.3f,.45f)),(amber,new Color(1.5f,.75f,.08f))})
        {
            m.SetColor("_EmissiveColor",glow);m.SetFloat("_EmissiveExposureWeight",0);
            UnityEngine.Rendering.HighDefinition.HDMaterial.ValidateMaterial(m);
        }
        foreach(var head in replay.heads)
        {
            var h=Node("Signal "+head.signal,traffic.transform);
            h.transform.position=new Vector3(head.x,Ground(head.x,head.z),head.z);
            Box(h.transform,new Vector3(0,1.8f,0),new Vector3(.11f,3.6f,.11f),rubber);
            Box(h.transform,new Vector3(0,3.8f,0),new Vector3(.36f,.92f,.31f),rubber);
            lamps.Add(Box(h.transform,new Vector3(0,3.8f,0),new Vector3(.38f,.23f,.33f),stop));
        }
    }

    public void At(float seconds)
    {
        float kitStep=Mathf.Clamp(seconds-kitClock,0,.25f);kitClock=seconds;
        cursor=Mathf.Repeat(seconds,replay.frames.Length);
        KitFrame(kitStep);
        if(!traffic.activeSelf) return;
        int f=(int)cursor;
        float fraction=cursor-f;
        var now=replay.frames[f];
        var next=tracks[Math.Min(f+1,tracks.Length-1)];
        bool local=LocalRide;
        if(!local||cursor<priorTime||cursor-priorTime>.25f)ResetFlow();
        float dt=priorTime<0?0:cursor-priorTime;
        priorTime=cursor;Yielding=0;CrossingHolds=0;
        Vector2 user=local?Self:default;
        heldByVisitor=false;
        var rear=local&&Riding?user-Axis(manual?freeYaw:itinerary.Heading(Travelled,1.4f))*1.7f:user;
        var eye=cam.transform.position;
        bool street=Interactive&&Riding;
        if(lastFrame!=f)for(int i=0;i<lamps.Count;i++)
        {
            var h=replay.heads[i];
            char c=char.ToLowerInvariant(now.states[h.signal][h.link]);
            lamps[i].sharedMaterial=c=='g'?go:c=='y'?amber:stop;
        }
        lastFrame=f;
        int n=0,nearby=0;
        Halted=0;Buses=0;
        if(local){PlanCrossings();PlanTurns(dt);}
        Walkers(local,dt,user);
        foreach(var v in now.vehicles)
        {
            if(Mathf.Abs(v.x-eye.x)>1800||Mathf.Abs(v.z-eye.z)>1800)continue;
            nearby++;
            if(street&&((v.x-eye.x)*(v.x-eye.x)+(v.z-eye.z)*(v.z-eye.z)>480*480)&&!clocks.ContainsKey(v.id))
            {
                if(v.speed<.1f)Halted++;
                if(v.kind=="bus")Buses++;
                continue;
            }
            float x=v.x,z=v.z,angle=v.angle;
            if(next.TryGetValue(v.id,out var b)&&Mathf.Abs(b.x-x)+Mathf.Abs(b.z-z)<45)
            {
                x=Mathf.Lerp(x,b.x,fraction);z=Mathf.Lerp(z,b.z,fraction);
                angle=Mathf.LerpAngle(angle,b.angle,fraction);
            }
            float speed=v.speed;
            if(local)Respond(v,dt,user,rear,ref x,ref z,ref angle,ref speed);
            var car=FleetVehicle(n++,v.kind,v.id,speed,x,z);
            float y=Ground(x,z);
            float span=v.kind=="bus"?6:v.kind=="motorcycle"?1.5f:3;
            var forward=Quaternion.Euler(0,angle,0)*Vector3.forward;
            float slope=Mathf.Atan2(Ground(x-forward.x*span,z-forward.z*span)-y,span)*Mathf.Rad2Deg;
            car.transform.SetPositionAndRotation(new Vector3(x,y+(modelLanes?.395f:.23f),z),Quaternion.Euler(slope,angle,0));
            if(speed<.1f)Halted++;
            if(v.kind=="bus")Buses++;
        }
        if(local)
        {
            (previousCars,currentCars)=(currentCars,previousCars);currentCars.Clear();
            HeldDriver(heldByVisitor,dt);
        }
        visible=nearby;
        for(;n<cars.Count;n++)cars[n].SetActive(false);
    }

    public double StreamMs,DetailMs;
    public int StreamWork,DetailWork;
    public void ReplayRide(float distance,float time)
    {
        SeekRide(distance);
        var p=cam.transform.position;
        double begin=Time.realtimeSinceStartupAsDouble;
        Focus(p.x,p.z);StreamWork=pendingRoads.Count+pendingBlocks.Count;StreamStep();
        double after=Time.realtimeSinceStartupAsDouble;
        var prior=lastDetail;StreetLife(true);DetailWork=prior!=lastDetail||building!=null?1:0;
        StreamMs=(after-begin)*1000;DetailMs=(Time.realtimeSinceStartupAsDouble-after)*1000;
        At(time);
    }
    public bool scripted;
    void Update()
    {
        if(!Interactive||scripted)return;
        float dt=Mathf.Min(.08f,Time.unscaledDeltaTime);
        if(PhotoInput(dt))return;
        bool managed=GuideStep(dt);
        if(engine)engine.Drive(engineEnabled&&Riding&&!walking&&!mapOpen,Mathf.Abs(Pace));
        if(mapOpen)return;
        ExploreStep(dt);
        if(!managed&&Strolling)
            FootStep(dt,new Vector2(Input.GetAxis("Horizontal"),Input.GetAxis("Vertical")),Input.GetKey(KeyCode.LeftShift),
                Input.GetMouseButton(1)?new Vector2(Input.GetAxis("Mouse X"),Input.GetAxis("Mouse Y"))*2:Vector2.zero);
        else if(!managed)FlyCamera(dt);
        Controls(dt);
        if(currentPatch<0)Focus(cam.transform.position.x,cam.transform.position.z);
        StreamStep();
        StreetLife(true);
        At(cursor+(replayPaused?0:dt));
    }

    void FlyCamera(float dt)
    {
        if(Input.GetMouseButton(1))
        {
            var a=cam.transform.eulerAngles;
            cam.transform.rotation=Quaternion.Euler(Mathf.Clamp(Mathf.DeltaAngle(0,a.x)-Input.GetAxis("Mouse Y")*2,-75,89),
                a.y+Input.GetAxis("Mouse X")*2,0);
        }
        var p=cam.transform.position+cam.transform.TransformDirection(
            new Vector3(Input.GetAxis("Horizontal"),0,Input.GetAxis("Vertical")))*dt*(Input.GetKey(KeyCode.LeftShift)?180:24);
        p.y+=(Input.GetKey(KeyCode.E)?1:Input.GetKey(KeyCode.Q)?-1:0)*dt*44;
        p.x=Mathf.Clamp(p.x,West,West+12000);p.z=Mathf.Clamp(p.z,North-10080,North);
        p.y=Mathf.Clamp(p.y,Ground(p.x,p.z)+2,14000);
        cam.transform.position=p;
    }
}
