using System;
using System.Collections.Generic;
using UnityEngine;

public sealed partial class Core120World
{
    // Local conflict test in the ground plane. Only intended for short approaches.
    // Each actor sees the previous displayed positions, independent of mesh slot order.
    public int CrossingHolds {get;private set;}
    const float PreviewSeconds=3.0f;
    static bool Conflict(Body a,Body b,out float stopLine)
    {
        stopLine=0;
        float sin=Cross2(a.axis,b.axis);
        if(a.id==b.id||Mathf.Abs(sin)<.39f)return false;
        var delta=b.front-a.front;
        if(delta.sqrMagnitude>75*75)return false;
        float da=Cross2(delta,b.axis)/sin,db=Cross2(delta,a.axis)/sin;
        float cos=Mathf.Abs(Vector2.Dot(a.axis,b.axis));
        float padA=(b.half+cos*a.half+.35f)/Mathf.Abs(sin);
        float padB=(a.half+cos*b.half+.35f)/Mathf.Abs(sin);
        float entryA=da-padA,entryB=db-padB;
        float exitA=da+a.length+padA,exitB=db+b.length+padB;
        // Once committed, clear the conflict zone. Never order both parties to wait.
        if(entryA<=0||exitA<=0||exitB<=0||a.velocity<.05f)return false;
        if(entryA>a.velocity*PreviewSeconds+1)return false;
        stopLine=entryA;
        if(entryB<=0)return true;
        if(b.velocity<.15f||entryB>b.velocity*PreviewSeconds+1)return false;
        float arrivalA=entryA/a.velocity,arrivalB=entryB/b.velocity;
        if(arrivalA>exitB/b.velocity+.45f||arrivalB>exitA/a.velocity+.45f)return false;
        // Deterministic tie break for simultaneous arrivals. This is a display
        // rule, not a statement about right of way in Kathmandu.
        return Mathf.Abs(arrivalA-arrivalB)<.18f?a.id>b.id:arrivalA>arrivalB;
    }
    static float Approach(Body self,Body other)
    {
        if(!Conflict(self,other,out float metres))return 1;
        float speed=Mathf.Sqrt(8*Mathf.Max(0,metres-.85f));
        return Mathf.Clamp01(speed/Mathf.Max(.1f,self.velocity));
    }
    Body PlayerBody(Vector2 front)
    {
        if(Strolling&&!Riding)return new Body(int.MinValue,front,Axis(footYaw),.45f,.31f,0);
        var axis=Axis(manual?freeYaw:itinerary.Heading(Travelled,1.4f));
        return new Body(int.MinValue,front,axis,walking?.45f:2,walking?.31f:.47f,walking?0:Mathf.Max(0,Pace));
    }
    float IntersectionSpeed(float proposed)
    {
        if(!LocalRide||previousCars.Count==0)return proposed;
        var self=PlayerBody(RiderPosition);
        foreach(var other in previousCars)
            if(Conflict(self,other,out float metres))
                proposed=Mathf.Min(proposed,Mathf.Sqrt(8*Mathf.Max(0,metres-.85f)));
        return proposed;
    }

    static bool Overlap(Body a,Body b)
    {
        // Test four separating axes independently of the approach calculation.
        var delta=(a.front+a.tail-b.front-b.tail)*.5f;
        bool Separated(Vector2 u)
        {
            float r1=Mathf.Abs(Vector2.Dot(u,a.axis))*a.length*.5f+Mathf.Abs(Cross2(u,a.axis))*a.half;
            float r2=Mathf.Abs(Vector2.Dot(u,b.axis))*b.length*.5f+Mathf.Abs(Cross2(u,b.axis))*b.half;
            return Mathf.Abs(Vector2.Dot(u,delta))>=r1+r2;
        }
        return !Separated(a.axis)&&!Separated(b.axis)&&!Separated(new Vector2(-a.axis.y,a.axis.x))&&
               !Separated(new Vector2(-b.axis.y,b.axis.x));
    }
#if UNITY_EDITOR
    public void CheckConflictReplay()
    {
        var saved=tracks;float savedTime=cursor;
        int conflicts=0,reference=0,count=0;
        try
        {
            foreach(float angle in new[]{45f,60f,90f,120f,135f})
            foreach(float dt in new[]{1/60f,1/30f,.08f})
            foreach(float offset in new[]{-2f,0,2f})
            foreach(bool reverse in new[]{false,true})
            {
                ResetFlow();
                tracks=new Dictionary<int,Vehicle>[9];
                for(int j=0;j<tracks.Length;j++)
                {
                    tracks[j]=new();
                    for(int k=0;k<2;k++)
                    {
                        float yaw=k==0?0:angle;
                        var p=Axis(yaw)*(j*8-17+(k==0?0:offset));
                        tracks[j][k]=new Vehicle{id=k,kind="car",x=p.x,z=p.y,angle=yaw,speed=8};
                    }
                }
                var user=new Vector2(-30,3);
                bool hit=false,rawHit=false;
                for(int n=0;n*dt<6;n++)
                {
                    cursor=n*dt;
                    var a=CarBody(tracks[0][0],Axis(0)*(cursor*8-17),0,8);
                    var b=CarBody(tracks[0][1],Axis(angle)*(cursor*8-17+offset),angle,8);
                    rawHit|=Overlap(a,b);
                    for(int k=0;k<2;k++)
                    {
                        int id=reverse?1-k:k;
                        var v=tracks[(int)cursor][id];
                        float x=v.x,z=v.z,yaw=v.angle,speed=v.speed;
                        Respond(v,n==0?0:dt,user,user,ref x,ref z,ref yaw,ref speed);
                    }
                    if(currentCars.Count==2)hit|=Overlap(currentCars[0],currentCars[1]);
                    (previousCars,currentCars)=(currentCars,previousCars);currentCars.Clear();
                    if(cursor>5.75f)
                        foreach(var car in previousCars)
                            if(Vector2.Dot(car.axis,car.front)<6)throw new InvalidOperationException("Crossing stalled");
                }
                if(hit)conflicts++;
                if(rawHit)reference++;
                count++;
            }
            Debug.Log($"KTDT replay crossing tests {count}, overlaps without response {reference}, with response {conflicts}");
            if(reference==0||conflicts>0)throw new InvalidOperationException("Check crossing conflict results");
        }
        finally{ResetFlow();tracks=saved;cursor=savedTime;YieldEvents=0;}
    }
    public static void TestJunctions()
    {
        Body Across(int id,float x,float speed,float length=4)=>new Body(id,new Vector2(x,0),Vector2.right,length,.95f,speed);
        Body Up(int id,float y,float speed)=>new Body(id,new Vector2(0,y),Vector2.up,4,.95f,speed);
        bool Wait(Body a,Body b)=>Conflict(a,b,out _);
        var west=Across(9,-8,8);
        var south=Up(4,-8,8);
        if(!Wait(west,south)||Wait(south,west)||Wait(west,Up(1,-25,2))||
           !Wait(west,Up(1,2,0))||Wait(west,Up(1,9,0))||Wait(west,Up(1,-6,0))||
           !Wait(south,Across(7,8,3,10))||Wait(south,Across(7,8,3,4))||
           Wait(west,Across(2,-5,4))||Wait(west,west))
            throw new InvalidOperationException("Junction priority or clearance");
        // Repeated moving perpendicular approaches. The lead actor must clear
        // before the yielding actor enters, and both must make progress.
        int prevented=0;
        foreach(float step in new[]{1f/60,1f/30,.08f})
        foreach(float offset in new[]{-2f,0,2f})
        {
            float x=-17,y=-17+offset;
            bool held=false;
            for(int frame=0;frame<Mathf.CeilToInt(8/step);frame++)
            {
                var a=Across(9,x,8);var b=Up(4,y,8);
                float u=Approach(a,b),v=Approach(b,a);
                if(u<1||v<1)held=true;
                x+=8*step*u;y+=8*step*v;
                if(x>-.95f&&x<4.95f&&y>-.95f&&y<4.95f)
                    throw new InvalidOperationException("Crossing overlap");
            }
            if(!held||x<10||y<10)throw new InvalidOperationException("Stalled or untested junction");
            prevented++;
        }
        Debug.Log($"KTDT {prevented} perpendicular crossings passed with clearance and progress");
    }
#endif
}
