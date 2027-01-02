using System;
using System.Collections.Generic;
using UnityEngine;

public sealed partial class Core120World
{
    // Local playback clocks never modify a SUMO sample. Only interactive rides use them.
    readonly struct Body
    {
        public readonly int id;
        public readonly Vector2 front,tail,axis;
        public readonly float half,length,velocity;
        public Body(int key,Vector2 p,Vector2 direction,float length,float width,float speed=0)
        {
            id=key;front=p;axis=direction;tail=p-direction*length;half=width;
            this.length=length;velocity=speed;
        }
        public float Gap(Vector2 p)
        {
            var v=p-front;
            return Mathf.Max(Mathf.Abs(Cross2(axis,v))-half,Mathf.Max(Vector2.Dot(v,axis),Vector2.Dot(tail-p,axis)));
        }
    }
    struct Clock { public float at,rate; }
    Dictionary<int,Vehicle>[] tracks;
    readonly Dictionary<int,Clock> clocks=new();
    List<Body> previousCars=new(),currentCars=new();
    float priorTime=-1;
    int lastFrame=-1;
    public bool Responsive=true;
    bool heldByVisitor;
    public int Yielding {get;private set;}
    public int YieldEvents {get;private set;}
    bool LocalRide=>Interactive&&(Riding||Strolling)&&Responsive;
    static Vector2 Axis(float yaw)=>new Vector2(Mathf.Sin(yaw*Mathf.Deg2Rad),Mathf.Cos(yaw*Mathf.Deg2Rad));
    void ResetFlow()
    {
        turning.Clear();previewTimes.Clear();admission.Clear();clocks.Clear();previousCars.Clear();currentCars.Clear();priorTime=-1;Yielding=0;CrossingHolds=0;
    }
    static float RateLimit(Vector2 p,Vector2 axis,float half,float speed,Vector2 obstacle,float clearance)
    {
        var delta=obstacle-p;
        float ahead=Vector2.Dot(delta,axis);
        if(ahead<-.15f||Mathf.Abs(Cross2(axis,delta))>half+clearance)return 1;
        float gap=Mathf.Max(0,ahead-clearance-.9f);
        return Mathf.Clamp01(Mathf.Sqrt(7*gap)/Mathf.Max(1,speed));
    }
    static float FollowRate(Body car,Body leader,float speed)
    {
        if(car.id==leader.id||Vector2.Dot(car.axis,leader.axis)<.75f)return 1;
        return RateLimit(car.front,car.axis,car.half,speed,leader.tail,leader.half);
    }
    static Body CarBody(Vehicle v,Vector2 p,float yaw,float speed)
    {
        bool bus=v.kind=="bus",bike=v.kind=="motorcycle";
        return new Body(v.id,p,Axis(yaw),bus?10:bike?2:4.2f,bus?1.28f:bike?.42f:.91f,speed);
    }
    void Respond(Vehicle v,float dt,Vector2 user,Vector2 rear,ref float x,ref float z,ref float yaw,ref float speed)
    {
        Vector2 pos=new(x,z);
        bool tracked=clocks.TryGetValue(v.id,out var time);
        if(!tracked&&(pos-user).sqrMagnitude>65*65)return;
        if(!tracked)time=new Clock{at=Mathf.Max(0,cursor-dt),rate=1};
        // Sample the actual polyline in time, including bends through junctions.
        int frame=(int)time.at;
        if(!tracks[frame].TryGetValue(v.id,out var a)){clocks.Remove(v.id);return;}
        int j=Math.Min(frame+1,tracks.Length-1);
        if(!tracks[j].TryGetValue(v.id,out var b))b=a;
        var start=new Vector2(a.x,a.z);var end=new Vector2(b.x,b.z);
        if((end-start).sqrMagnitude>45*45){clocks.Remove(v.id);return;}
        float velocity=Mathf.Max(a.speed,(end-start).magnitude);
        var car=CarBody(v,TrackPoint(a,b,time.at-frame),Mathf.LerpAngle(a.angle,b.angle,time.at-frame),velocity);
        float limit=RateLimit(car.front,car.axis,car.half,velocity,user,.52f);
        if(Strolling&&limit<.15f)heldByVisitor=true;
        if(!walking&&!Strolling)limit=Mathf.Min(limit,RateLimit(car.front,car.axis,car.half,velocity,rear,.52f));
        float crossing=Riding?Approach(car,PlayerBody(user)):1;
        crossing=Mathf.Min(crossing,WalkRate(car));
        foreach(var other in previousCars)
        {
            limit=Mathf.Min(limit,FollowRate(car,other,velocity));
            if(!turning.Contains(other.id)||turning.Contains(car.id)||
               other.Gap(car.front)<car.half+2||NearCrossing(car,other,out _,out float db)&&db<=other.half+car.half)
                crossing=Mathf.Min(crossing,CoordinatedRate(car,other));
            crossing=Mathf.Min(crossing,BendRate(car,other));
        }
        if(crossing<limit){limit=crossing;CrossingHolds++;}
        if(limit<.999f)
        {
            if(time.rate>=.999f)YieldEvents++;
            Yielding++;
        }
        float desired=limit<1?limit:Mathf.Min(1.15f,1+(cursor-time.at-dt)*.25f);
        time.rate=desired<time.rate?desired:Mathf.MoveTowards(time.rate,desired,dt*2);
        time.at=Mathf.Min(cursor,time.at+dt*time.rate);
        if(time.at>=frame+1&&j+1<tracks.Length&&tracks[j+1].TryGetValue(v.id,out var c))
        {
            frame=j;a=b;b=c;
        }
        float t=time.at-frame;
        pos=TrackPoint(a,b,t);x=pos.x;z=pos.y;yaw=Mathf.LerpAngle(a.angle,b.angle,t);
        speed=Mathf.Lerp(a.speed,b.speed,t)*time.rate;
        pos=new Vector2(x,z);
        if((pos-user).sqrMagnitude<=65*65)currentCars.Add(CarBody(v,pos,yaw,speed));
        if((pos-user).sqrMagnitude>90*90||time.at>=cursor&&time.rate>=1)clocks.Remove(v.id);
        else clocks[v.id]=time;
    }
    bool RoadUserBlocked(Vector2 from,Vector2 to,float radius)
    {
        if(!LocalRide)return false;
        foreach(var w in activeWalks)if(SegmentGap(w.pos,from,to)<(radius+.34f)*(radius+.34f)&&
            (to-w.pos).sqrMagnitude<(from-w.pos).sqrMagnitude)return true;
        foreach(var other in previousCars)
        {
            float gap=other.Gap(to);
            if(gap<radius&&gap<other.Gap(from))return true;
        }
        return false;
    }
    float ClearSpeed(float distance,float requested)
    {
        if(!LocalRide)return requested;
        if(activeWalks.Count>0)requested*=WalkRate(PlayerBody(RiderPosition),requested);
        if(previousCars.Count==0)return requested;
        requested=IntersectionSpeed(requested);
        for(float m=.4f;m<26&&m<itinerary.Length-distance;m+=.6f)
        {
            var point=itinerary.Sample(distance+m);
            foreach(var other in previousCars)
                if(other.Gap(point)<.56f)return Mathf.Min(requested,Mathf.Sqrt(8*Mathf.Max(0,m-1.45f)));
        }
        return requested;
    }
#if UNITY_EDITOR
    public void CheckEncounter()
    {
        var saved=tracks;float clock=cursor;
        try
        {
            tracks=new Dictionary<int,Vehicle>[10];
            for(int frame=0;frame<tracks.Length;frame++)
                tracks[frame]=new Dictionary<int,Vehicle>{{17,new Vehicle{id=17,kind="car",speed=6,z=6*frame}}};
            float stopAt=0,after=0,speed=0;
            for(int i=0;i<=120;i++)
            {
                cursor=i*.05f;float x=0,z=cursor*6,angle=0;
                var at=i<=80?new Vector2(0,12):new Vector2(5,12);
                Respond(tracks[(int)cursor][17],i==0?0:.05f,at,at,ref x,ref z,ref angle,ref speed);
                if(i==80)
                {
                    stopAt=z;
                    if(speed>.01f||z>=12||z<9)throw new InvalidOperationException($"Yield failed {z} {speed}");
                }
                if(i==120)after=z;
            }
            if(after<stopAt+5||tracks[4][17].z!=24)throw new InvalidOperationException("Resume or sample integrity");
            Debug.Log($"KTDT braking test stopped {12-stopAt:F2} m before pedestrian, advanced {after-stopAt:F2} m in 2 s after clearance");
        }
        finally{ResetFlow();tracks=saved;cursor=clock;YieldEvents=0;}
    }
#endif
    public static void CheckFlow()
    {
        var lead=new Body(1,new Vector2(0,5),Vector2.up,4,1);
        var car=new Body(2,Vector2.zero,Vector2.up,4,1);
        if(FollowRate(car,lead,10)!=0||FollowRate(car,car,10)!=1||
           RateLimit(Vector2.zero,Vector2.up,1,10,new Vector2(3,1),.5f)!=1||
           RateLimit(Vector2.zero,Vector2.up,1,10,new Vector2(0,-1),.5f)!=1||
           lead.Gap(new Vector2(0,3))>=0||lead.Gap(new Vector2(2,3))<=0)
            throw new InvalidOperationException("Local lane response");
        if(!Capsule(Vector2.zero,Vector2.up*2,new Vector2(-1,1),new Vector2(1,1),.39f)||
           !Capsule(Vector2.zero,Vector2.up*2,new Vector2(.31f,1),new Vector2(.31f,2),.39f)||
           Capsule(Vector2.zero,Vector2.up*2,new Vector2(.5f,1),new Vector2(.5f,2),.39f))
            throw new InvalidOperationException("Swept collision tests");
        Debug.Log("KTDT following, lateral separation, rear clearance and swept body checks passed");
    }
}
