using System.Collections.Generic;
using UnityEngine;

public sealed partial class Core120World
{
    // Snapshot playback time before any actor advances. The original tracks
    // contain one sample per second, so preview follows the displayed bends.
    readonly Dictionary<int,float> previewTimes=new();
    readonly HashSet<int> turning=new();
    void PlanTurns(float dt)
    {
        previewTimes.Clear();turning.Clear();
        foreach(var car in previousCars)
        {
            float time=clocks.TryGetValue(car.id,out var clock)?clock.at:Mathf.Max(0,cursor-dt);
            previewTimes[car.id]=time;
            for(int i=(int)time+1;i<=Mathf.Min(tracks.Length-1,(int)time+3);i++)
            {
                if(!tracks[i].TryGetValue(car.id,out var v))break;
                if(Vector2.Dot(car.axis,Axis(v.angle))<.966f){turning.Add(car.id);break;}
            }
        }
    }
    static Vector2 TrackPoint(Vehicle a,Vehicle b,float t)
    {
        var start=new Vector2(a.x,a.z);var end=new Vector2(b.x,b.z);
        var line=Vector2.Lerp(start,end,t);
        float angle=Mathf.Abs(Mathf.DeltaAngle(a.angle,b.angle));
        if(angle<4||angle>70||t<=0||t>=1)return line;
        var delta=end-start;float length=delta.magnitude;
        if(length<.4f||length>22)return line;
        var u=Axis(a.angle);var v=Axis(b.angle);
        // Accept a bend only when its endpoint tangents straddle the chord.
        if(Cross2(u,delta)*Cross2(v,delta)>=-.001f||
            Vector2.Dot(u,delta)<.7f*length||Vector2.Dot(v,delta)<.7f*length)return line;
        float k=t*(1-t);
        var shift=k*((1-t)*(u*length-delta)-t*(v*length-delta));
        return line+Vector2.ClampMagnitude(shift,.65f);
    }
    bool Future(Body car,float at,out Body next)
    {
        next=car;
        int i=(int)at;
        if(i+1>=tracks.Length||!tracks[i].TryGetValue(car.id,out var a)||
           !tracks[i+1].TryGetValue(car.id,out var b))return false;
        var start=new Vector2(a.x,a.z);var end=new Vector2(b.x,b.z);
        if((start-end).sqrMagnitude>45*45)return false;
        next=CarBody(a,TrackPoint(a,b,at-i),Mathf.LerpAngle(a.angle,b.angle,at-i),a.speed);
        return true;
    }
    float BendRate(Body a,Body b)
    {
        if(a.id==b.id||!turning.Contains(a.id)||(a.front-b.front).sqrMagnitude>55*55||
           !previewTimes.TryGetValue(a.id,out float ta)||!previewTimes.TryGetValue(b.id,out float tb))return 1;
        if(turning.Contains(b.id)&&a.id<b.id)return 1;
        float distance=0;
        Body last=a;
        for(int j=1;j<=24;j++)
        {
            float t=j*.125f;
            if(!Future(a,ta+t,out var self)||!Future(b,tb+t,out var other))break;
            distance+=(self.front-last.front).magnitude;last=self;
            // Allow for acceleration of the local playback clock and the
            // swept tail of a long vehicle between two preview samples.
            var corridor=new Body(other.id,other.front+other.axis*(.22f*other.velocity+.2f),
                other.axis,other.length+.5f*other.velocity+.4f,other.half+.2f);
            // A long through vehicle can slow while its tail still occupies
            // the turning lane. Keep that lane reserved back to the current
            // tail until it physically clears the arc.
            if(b.length>7&&!turning.Contains(b.id)&&Vector2.Dot(other.axis,b.axis)>.99f)
            {
                // Reserve the swept approach as soon as a turn into a bus
                // lane is visible, even when the two predicted times differ.
                var front=b.front+b.axis*Mathf.Max(other.velocity,b.velocity)*3;
                float span=Vector2.Dot(front-b.tail,b.axis);
                corridor=new Body(b.id,front,b.axis,span+.45f,b.half+.25f);
            }
            if(!Overlap(self,corridor))continue;
            // Leave space at the near edge of the oncoming lane. Once already
            // blocking the lane, rolling forward can be the only way out.
            if(Overlap(a,b))return 1;
            return Mathf.Clamp01(Mathf.Sqrt(7*Mathf.Max(0,distance-2.2f))/Mathf.Max(.1f,a.velocity));
        }
        return 1;
    }
}
