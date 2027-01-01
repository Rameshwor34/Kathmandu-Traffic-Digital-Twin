using System;
using System.Collections.Generic;
using UnityEngine;

public sealed partial class Core120World
{
    // One immutable ordering per approach episode. Conflicting pairs can share
    // a leader without forcing compatible vehicles into an all-way stop.
    readonly Dictionary<int,float> admission=new();
    readonly Dictionary<int,float> nextAdmission=new();
    readonly HashSet<int> entrants=new(),heldBefore=new();
    readonly HashSet<int> grouped=new();
    readonly List<(int a,int b)> crossings=new();
    static bool NearCrossing(Body a,Body b,out float da,out float db)
    {
        da=db=0;
        float sin=Cross2(a.axis,b.axis);
        var delta=b.front-a.front;
        if(Mathf.Abs(sin)<.39f||delta.sqrMagnitude>75*75)return false;
        da=Cross2(delta,b.axis)/sin;db=Cross2(delta,a.axis)/sin;
        return da>=-a.length-5&&db>=-b.length-5&&da<30&&db<30;
    }
    void PlanCrossings()
    {
        entrants.Clear();grouped.Clear();crossings.Clear();nextAdmission.Clear();heldBefore.Clear();
        foreach(int id in clocks.Keys)heldBefore.Add(id);
        for(int i=0;i<previousCars.Count;i++)
        for(int j=i+1;j<previousCars.Count;j++)
        {
            var a=previousCars[i];var b=previousCars[j];
            if(!NearCrossing(a,b,out float da,out float db))continue;
            crossings.Add((a.id,b.id));
            if(!entrants.Add(a.id))grouped.Add(a.id);
            if(!entrants.Add(b.id))grouped.Add(b.id);
            Register(a,da);Register(b,db);
        }
        foreach(var pair in crossings)
            if(grouped.Contains(pair.a)||grouped.Contains(pair.b))
            {grouped.Add(pair.a);grouped.Add(pair.b);}
        admission.Clear();
        foreach(int id in grouped)admission[id]=nextAdmission[id];
    }
    void Register(Body car,float distance)
    {
        if(admission.TryGetValue(car.id,out float prior))
        {nextAdmission[car.id]=prior;return;}
        float eta=cursor+Mathf.Max(0,distance)/Mathf.Max(.5f,car.velocity);
        if(!nextAdmission.TryGetValue(car.id,out float old)||eta<old)nextAdmission[car.id]=eta;
    }
    float CoordinatedRate(Body a,Body b)
    {
        if(!admission.TryGetValue(a.id,out float ta)||!admission.TryGetValue(b.id,out float tb)||
           !NearCrossing(a,b,out float da,out float db))return Approach(a,b);
        float cos=Mathf.Abs(Vector2.Dot(a.axis,b.axis)),sin=Mathf.Abs(Cross2(a.axis,b.axis));
        float pad=(b.half+cos*a.half+.35f)/sin;
        float otherPad=(a.half+cos*b.half+.35f)/sin;
        if(da<=pad||db+b.length+otherPad<=0)return 1;
        // Occupancy always wins. A stationary vehicle outside the crossing
        // relinquishes its turn unless we are actively holding it.
        if(db>otherPad)
        {
            if(b.velocity<.1f&&!heldBefore.Contains(b.id))return 1;
            if(ta<tb||ta==tb&&a.id<b.id)return 1;
        }
        return Mathf.Clamp01(Mathf.Sqrt(8*Mathf.Max(0,da-pad-.85f))/Mathf.Max(.1f,a.velocity));
    }
}
