using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;

public sealed partial class Core120World
{
    [Serializable] sealed class WalkFile {public WalkPath[] items;}
    [Serializable] sealed class WalkPath
    {
        public long way;
        public float x,z,u,v;
        [NonSerialized] public Vector2 pos,start,end;
        [NonSerialized] public float wait,phase;
        [NonSerialized] public bool moving,reverse;
        [NonSerialized] public int rejectedRevision=-1,lane;
        public float Speed=>1.13f+.08f*((way+lane+5)%5);
        [NonSerialized] public Transform model;
        [NonSerialized] public Transform[] limbs;
        [NonSerialized] public Figure figure;
        public void Reset()
        {
            start=new Vector2(x,z);end=new Vector2(u,v);
            if(reverse)(start,end)=(end,start);
            pos=start;moving=false;wait=1.3f+(way%5)*.4f+Mathf.Abs(lane)*.62f+(lane<0?.85f:0);phase=0;
        }
    }
    WalkPath[] paths=Array.Empty<WalkPath>();
    readonly List<WalkPath> activeWalks=new();
    public int ActiveWalkers=>activeWalks.Count;
    Material jacket,jeans,skin;
    Material[] fabrics;
    static WalkPath OffsetPath(WalkPath original,int lane)
    {
        var side=new Vector2(original.v-original.z,original.x-original.u).normalized*(lane*.94f);
        var w=new WalkPath{way=original.way,lane=lane,reverse=lane<0,
            x=original.x+side.x,z=original.z+side.y,u=original.u+side.x,v=original.v+side.y};
        w.Reset();return w;
    }
    void ReadWalks()
    {
        var path=Path.Combine(Data,"crossings.json");
        if(!File.Exists(path))return;
        paths=JsonUtility.FromJson<WalkFile>(File.ReadAllText(path)).items;
        jacket=Lit(new Color(.79f,.29f,.12f));jeans=Lit(new Color(.1f,.16f,.23f));skin=Lit(new Color(.52f,.32f,.21f));
        fabrics=new[]{Lit(new Color(.08f,.33f,.32f)),jacket,Lit(new Color(.5f,.13f,.22f))};
        var group=new List<WalkPath>();
        foreach(var w in paths)
        {
            group.Add(OffsetPath(w,0));group.Add(OffsetPath(w,-1));group.Add(OffsetPath(w,1));
        }
        Debug.Log("KTDT mapped crossing candidates "+paths.Length);
        paths=group.ToArray();
    }
    void Person(WalkPath w)
    {
        if(HasKit)
        {
            w.figure=MakeFigure((int)((w.way*5+w.lane+7)%997),traffic.transform,"Illustrative walker "+w.way);
            w.model=w.figure.root;w.model.localScale=Vector3.one*(1+w.lane*.03f);
            return;
        }
        var root=w.model=Node("Illustrative walker "+w.way,traffic.transform).transform;
        var coat=fabrics[w.lane+1];
        root.localScale=Vector3.one*(1+w.lane*.048f);
        void Part(Transform parent,PrimitiveType type,Material m,Vector3 p,Vector3 size)
        {
            var obj=GameObject.CreatePrimitive(type);
            DestroyImmediate(obj.GetComponent<Collider>());
            obj.transform.SetParent(parent,false);obj.transform.localPosition=p;obj.transform.localScale=size;
            obj.GetComponent<Renderer>().sharedMaterial=m;
        }
        Part(root,PrimitiveType.Capsule,coat,new(0,1.13f,0),new(.4f,.36f,.27f));
        if(w.lane!=0)Part(root,PrimitiveType.Capsule,jeans,new(0,1.18f,-.19f),new(.32f,.245f,.18f));
        Part(root,PrimitiveType.Sphere,skin,new(0,1.58f,0),new(.235f,.29f,.24f));
        Part(root,PrimitiveType.Sphere,jeans,new(0,1.665f,-.024f),new(.255f,.17f,.26f));
        w.limbs=new Transform[4];
        for(int i=0;i<4;i++)
        {
            bool leg=i<2;
            var pivot=w.limbs[i]=Node(leg?"Hip":"Shoulder",root).transform;
            pivot.localPosition=new Vector3((i%2==0?-1:1)*(leg?.103f:.23f),leg?.83f:1.365f,0);
            Part(pivot,PrimitiveType.Capsule,leg?jeans:coat,new(0,leg?-.375f:-.27f,0),
                leg?new(.157f,.405f,.16f):new(.115f,.305f,.12f));
            Part(pivot,PrimitiveType.Sphere,leg?rubber:skin,new(0,leg?-.76f:-.58f,leg?.045f:0),
                leg?new(.17f,.125f,.273f):new(.102f,.143f,.1f));
        }
    }
    static bool UnsafeGap(WalkPath w,Body b)
    {
        float preview=1.5f+Mathf.Max(0,b.velocity)/7;
        return Capsule(w.start,w.end,b.tail,b.front+b.axis*(b.velocity*preview),b.half+.6f);
    }
    bool OpenPath(WalkPath w)
    {
        var mid=(w.start+w.end)*.5f;
        foreach(var s in bridgeStairs)
            if(Capsule(w.start,w.end,s.a,s.b,s.r+.3f))return false;
        foreach(var pair in nearWalls)
        {
            if(!CloseTile(pair.Key,mid,28))continue;
            foreach(var e in pair.Value)
                if(Capsule(w.start,w.end,new Vector2(e.x,e.z),new Vector2(e.u,e.v),.32f))return false;
            if(roadside.TryGetValue(pair.Key,out var props))
                foreach(var p in props)if(Capsule(w.start,w.end,p.a,p.b,p.r+.3f))return false;
        }
        return true;
    }
    void Walkers(bool local,float dt,Vector2 user)
    {
        activeWalks.Clear();
        foreach(var w in paths)
        {
            bool nearby=local&&illustrative&&(user-w.pos).sqrMagnitude<54*54;
            if(!nearby)
            {
                if(w.model&&w.model.gameObject.activeSelf){w.model.gameObject.SetActive(false);w.Reset();}
                continue;
            }
            if(!w.model||!w.model.gameObject.activeSelf)
            {
                if(Loading||w.rejectedRevision==wallRevision)continue;
                if(!OpenPath(w)){w.rejectedRevision=wallRevision;continue;}
                bool occupied=false;
                foreach(var o in activeWalks)if((w.pos-o.pos).sqrMagnitude<.8f*.8f)occupied=true;
                if(occupied)continue;
                if(!w.model)Person(w);
                w.model.gameObject.SetActive(true);
            }
            if(!w.moving&&(w.wait-=dt)<=0)
            {
                bool blocked=UnsafeGap(w,PlayerBody(user));
                foreach(var b in previousCars)blocked|=UnsafeGap(w,b);
                foreach(var other in activeWalks)
                    if(other.moving&&Capsule(w.start,w.end,other.pos,other.end,.8f))blocked=true;
                if(!blocked)w.moving=true;
                else w.wait=.35f;
            }
            if(w.moving)
            {
                var next=Vector2.MoveTowards(w.pos,w.end,dt*w.Speed);
                bool blocked=(next-user).sqrMagnitude<.85f*.85f&&(next-user).sqrMagnitude<(w.pos-user).sqrMagnitude;
                foreach(var b in previousCars)if(b.Gap(next)<.5f&&b.Gap(next)<b.Gap(w.pos))blocked=true;
                foreach(var other in paths)
                {
                    if(other==w||!other.model||!other.model.gameObject.activeSelf)continue;
                    float gap=(next-other.pos).sqrMagnitude;
                    if(gap<.76f*.76f&&gap<(w.pos-other.pos).sqrMagnitude){blocked=true;break;}
                }
                if(!blocked){w.phase+=(next-w.pos).magnitude*5;w.pos=next;}
                if(w.pos==w.end){w.reverse=!w.reverse;w.Reset();w.wait+=7;}
            }
            var dir=w.end-w.start;
            w.model.SetPositionAndRotation(new(w.pos.x,Ground(w.pos.x,w.pos.y)+.34f,w.pos.y),
                Quaternion.LookRotation(new(dir.x,0,dir.y)));
            if(w.figure!=null)
            {
                var clip=w.figure.who.clips[0];w.figure.clock+=dt;
                if(w.moving)Pose(w.figure,Act.Walk,w.phase/5*clip.frames/Mathf.Max(.5f,clip.stride));
                else Pose(w.figure,Act.Stand,w.figure.clock*10);
            }
            else for(int i=0;i<4;i++)w.limbs[i].localRotation=Quaternion.Euler(
                (i==0||i==3?1:-1)*Mathf.Sin(w.phase)*23,0,0);
            activeWalks.Add(w);
        }
    }
    float WalkRate(Body car,float speed=-1)
    {
        float rate=1;
        foreach(var w in activeWalks)
        {
            rate=Mathf.Min(rate,RateLimit(car.front,car.axis,car.half,speed<0?car.velocity:speed,w.pos,.48f));
            if(!w.moving)continue;
            if(turning.Contains(car.id)&&previewTimes.TryGetValue(car.id,out float clock))
            {
                float distance=0;
                var last=car.front;
                for(int j=1;j<=24;j++)
                {
                    float t=j*.125f;
                    if(!Future(car,clock+t,out var future))break;
                    distance+=Vector2.Distance(last,future.front);last=future.front;
                    var person=Vector2.MoveTowards(w.pos,w.end,t*w.Speed);
                    if(future.Gap(person)>.72f)continue;
                    rate=Mathf.Min(rate,Mathf.Clamp01(Mathf.Sqrt(7*Mathf.Max(0,distance-1.9f))/Mathf.Max(.1f,car.velocity)));
                    break;
                }
            }
            var nose=car.front+car.axis*36;
            if(Crosses(car.front,nose,w.pos,w.end,out float fraction))
                rate=Mathf.Min(rate,Mathf.Clamp01(Mathf.Sqrt(7*Mathf.Max(0,36*fraction-1.65f))/
                    Mathf.Max(1,speed<0?car.velocity:speed)));
        }
        return rate;
    }
}
