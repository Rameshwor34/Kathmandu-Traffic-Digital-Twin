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
    Material[] bodies;
    Material glass,rubber,stop,go,amber;
    readonly List<GameObject> cars=new();
    readonly List<MeshRenderer> lamps=new();
    readonly Dictionary<int,Vehicle> next=new();
    int currentPatch=-1;
    int cx=-100,cz=-100;
    readonly Queue<int> pendingRoads=new();
    readonly Queue<(int key,Task<byte[]> data)> pendingBlocks=new();
    void StreamStep()
    {
        LoadLaneCell();
        if(pendingRoads.Count>0)
        {
            var id=pendingRoads.Dequeue();
            streets.Add(id,Street(id));
        }
        if(pendingBlocks.Count==0||!pendingBlocks.Peek().data.IsCompleted)return;
        var part=pendingBlocks.Dequeue();
        if(part.data.IsFaulted){Debug.LogException(part.data.Exception);return;}
        tiles.Add(part.key,Block(null,part.key,part.data.Result));
    }
    public int visible;
    public int Seconds=>replay.frames[Mathf.FloorToInt(cursor)%replay.frames.Length].time;

    static void Free(GameObject obj)
    {
        if(!obj)return;
        foreach(var f in obj.GetComponentsInChildren<MeshFilter>()) DestroyImmediate(f.sharedMesh);
        DestroyImmediate(obj);
    }

    public void Focus(float x,float z,int patch=-1)
    {
        int tx=Mathf.FloorToInt((x-West)/480),tz=Mathf.FloorToInt((North-z)/480);
        if(tx==cx&&tz==cz&&patch==currentPatch) return;
        if(patch!=currentPatch) SelectAerial(patch);
        cx=tx;cz=tz;currentPatch=patch;
        pendingRoads.Clear();pendingBlocks.Clear();
        PlanLanes(tx,tz,patch);
        traffic.SetActive(patch==-1);
        if(patch!=-1)visible=0;
        var discard=new List<int>();
        foreach(var pair in tiles)
            if(patch!=-1 || Mathf.Abs(pair.Key%25-tx)>radius || Mathf.Abs(pair.Key/25-tz)>radius)
                discard.Add(pair.Key);
        foreach(int key in discard){Free(tiles[key]);tiles.Remove(key);}
        for(int i=0;i<index.Count;i++)
        {
            var entry=index[i];
            int id=entry.cell;
            float dx=x0+(id%42+.5f)*960-x,dz=z0-(id/42+.5f)*960-z;
            bool keep=patch==-1 && Mathf.Max(Mathf.Abs(dx),Mathf.Abs(dz))<radius*480+990;
            if(streets.TryGetValue(i,out var item))
            {
                if(!keep){Free(item);streets.Remove(i);}
            }
            else if(keep)
            {
                if(Interactive)pendingRoads.Enqueue(i);
                else streets.Add(i,Street(i));
            }
        }
        if(patch!=-1) return;
        for(int j=Math.Max(0,tz-radius);j<=Math.Min(20,tz+radius);j++)
            for(int i=Math.Max(0,tx-radius);i<=Math.Min(24,tx+radius);i++)
            {
                int id=i+j*25;
                string path=Path.Combine(Data,"tiles",id+".bin");
                if(tiles.ContainsKey(id)||!File.Exists(path)) continue;
                if(Interactive)pendingBlocks.Enqueue((id,File.ReadAllBytesAsync(path)));
                else tiles.Add(id,Block(path,id));
            }
    }

    GameObject Block(string path,int id,byte[] bytes=null)
    {
        var points=new List<Vector3>();
        var uv=new List<Vector2>();
        var tris=new List<int>[20];
        for(int k=0;k<tris.Length;k++) tris[k]=new List<int>();
        using var r=new BinaryReader(bytes==null?(Stream)File.OpenRead(path):new MemoryStream(bytes,false));
        while(r.BaseStream.Position<r.BaseStream.Length)
        {
            int walls=r.ReadInt32(),tops=r.ReadInt32();
            if(walls<0||tops<0||walls+tops>250000)throw new InvalidDataException(path);
            for(int j=0;j<walls;j++)
            {
                float x=r.ReadSingle(),z=r.ReadSingle(),u=r.ReadSingle(),v=r.ReadSingle();
                float a=r.ReadSingle(),b=r.ReadSingle(),y=r.ReadSingle();
                int style=(int)r.ReadSingle(),k=points.Count;
                points.Add(new Vector3(x,a,z));points.Add(new Vector3(x,y,z));
                points.Add(new Vector3(u,b,v));points.Add(new Vector3(u,y,v));
                float width=Mathf.Max(.5f,Mathf.Round(new Vector2(u-x,v-z).magnitude/3)*.5f);
                float step=Mathf.Max(1,Mathf.Round((y-Mathf.Max(a,b)-.45f)/3));
                uv.Add(new Vector2(0,-step-.15f));uv.Add(Vector2.zero);
                uv.Add(new Vector2(width,-step-.15f));uv.Add(new Vector2(width,0));
                var t=tris[style%8];
                t.Add(k);t.Add(k+1);t.Add(k+2);t.Add(k+2);t.Add(k+1);t.Add(k+3);
            }
            for(int j=0;j<tops;j++)
            {
                var a=new Vector2(r.ReadSingle(),r.ReadSingle());
                var b=new Vector2(r.ReadSingle(),r.ReadSingle());
                var c=new Vector2(r.ReadSingle(),r.ReadSingle());
                float y=r.ReadSingle();
                int style=(int)r.ReadSingle()/8,k=points.Count;
                points.Add(new Vector3(a.x,y,a.y));points.Add(new Vector3(b.x,y,b.y));points.Add(new Vector3(c.x,y,c.y));
                uv.Add(a/9);uv.Add(b/9);uv.Add(c/9);
                var t=tris[8+style];t.Add(k);t.Add(k+1);t.Add(k+2);
            }
        }
        var groups=new List<int[]>();var mats=new List<Material>();
        for(int i=0;i<tris.Length;i++) if(tris[i].Count!=0)
        {
            groups.Add(tris[i].ToArray());mats.Add(i<8?fronts[i]:roofs[i-8]);
        }
        var obj=Geometry("Core block "+id,transform,points.ToArray(),uv.ToArray(),groups.ToArray(),mats.ToArray());
        Objects(id,obj.transform);
        return obj;
    }

    GameObject Street(int id)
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
        return Geometry("Core road "+id,transform,p,uv,new[]{t},new[]{e.kind==0?asphalt:e.kind==1?paving:paint});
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

    void PrepareTraffic()
    {
        PrepareModel();
        traffic=Node("Synthetic SUMO replay");
        replay=JsonUtility.FromJson<Replay>(File.ReadAllText(Path.Combine(Data,"traffic.json")));
        glass=Lit(new Color(.14f,.21f,.26f),.82f);
        rubber=Lit(new Color(.12f,.12f,.125f));
        bodies=new[]{Lit(new Color(.8f,.79f,.74f),.55f),Lit(new Color(.67f,.21f,.13f),.55f),
            Lit(new Color(.19f,.37f,.52f),.55f),Lit(new Color(.83f,.58f,.21f),.5f)};
        stop=Lit(Color.red);go=Lit(Color.green);amber=Lit(Color.yellow);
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
        cursor=Mathf.Repeat(seconds,replay.frames.Length);
        if(!traffic.activeSelf) return;
        int f=(int)cursor;
        float fraction=cursor-f;
        var now=replay.frames[f];
        next.Clear();
        foreach(var v in replay.frames[Math.Min(f+1,replay.frames.Length-1)].vehicles) next[v.id]=v;
        for(int i=0;i<lamps.Count;i++)
        {
            var h=replay.heads[i];
            char c=char.ToLowerInvariant(now.states[h.signal][h.link]);
            lamps[i].sharedMaterial=c=='g'?go:c=='y'?amber:stop;
        }
        int n=0;
        Halted=0;Buses=0;
        foreach(var v in now.vehicles)
        {
            if(Mathf.Abs(v.x-cam.transform.position.x)>1800||Mathf.Abs(v.z-cam.transform.position.z)>1800)continue;
            float x=v.x,z=v.z,angle=v.angle;
            if(next.TryGetValue(v.id,out var b)&&Mathf.Abs(b.x-x)+Mathf.Abs(b.z-z)<45)
            {
                x=Mathf.Lerp(x,b.x,fraction);z=Mathf.Lerp(z,b.z,fraction);
                angle=Mathf.LerpAngle(angle,b.angle,fraction);
            }
            if(n==cars.Count)
            {
                var item=Node("Scheduled vehicle",traffic.transform);
                Box(item.transform,new Vector3(0,.34f,-.5f),new Vector3(1,.40f,1),rubber);
                Box(item.transform,new Vector3(0,.69f,-.51f),new Vector3(.9f,.39f,.65f),glass);
                Box(item.transform,new Vector3(0,.91f,-.51f),new Vector3(.9f,.08f,.66f),rubber);
                Box(item.transform,new Vector3(0,.29f,-.001f),new Vector3(.54f,.14f,.022f),rubber);
                foreach(float side in new[]{-1f,1f})
                {
                    Box(item.transform,new Vector3(.37f*side,.417f,-.001f),new Vector3(.18f,.095f,.021f),paint);
                    Box(item.transform,new Vector3(.37f*side,.41f,-1),new Vector3(.21f,.116f,.022f),stop);
                    Box(item.transform,new Vector3(.451f*side,.7f,-.47f),new Vector3(.03f,.4f,.028f),rubber);
                    foreach(float along in new[]{-.2f,-.8f})
                    {
                        var wheel=GameObject.CreatePrimitive(PrimitiveType.Cylinder);
                        DestroyImmediate(wheel.GetComponent<Collider>());
                        wheel.transform.SetParent(item.transform,false);
                        wheel.transform.localRotation=Quaternion.Euler(0,0,90);
                        wheel.transform.localScale=new Vector3(.38f,.061f,.145f);
                        wheel.transform.localPosition=new Vector3(side*.456f,.19f,along);
                        wheel.GetComponent<MeshRenderer>().sharedMaterial=rubber;
                    }
                }
                cars.Add(item);
            }
            var car=cars[n++];car.SetActive(true);
            var tr=car.transform;
            tr.position=new Vector3(x,Ground(x,z)+(modelLanes?.395f:.23f),z);
            tr.rotation=Quaternion.Euler(0,angle,0);
            tr.localScale=v.kind=="bus"?new Vector3(2.45f,3.2f,10):v.kind=="motorcycle"?
                new Vector3(.58f,1.33f,1.8f):new Vector3(1.74f,1.54f,4.1f);
            if(v.speed<.1f)Halted++;
            if(v.kind=="bus")Buses++;
            var colour=SpeedColours?(v.speed<.1f?slow:v.speed<5?steady:fast):bodies[Math.Abs(v.id)%4];
            tr.GetChild(0).GetComponent<MeshRenderer>().sharedMaterial=colour;
            tr.GetChild(2).GetComponent<MeshRenderer>().sharedMaterial=colour;
        }
        visible=n;
        for(;n<cars.Count;n++)cars[n].SetActive(false);
    }

    void Update()
    {
        if(!Interactive)return;
        float dt=Mathf.Min(.08f,Time.unscaledDeltaTime);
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
        Controls(dt);
        if(currentPatch<0)Focus(cam.transform.position.x,cam.transform.position.z);
        StreamStep();
        At(cursor+(replayPaused?0:dt));
    }
}
