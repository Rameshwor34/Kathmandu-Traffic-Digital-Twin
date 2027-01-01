#if UNITY_EDITOR
using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;

public sealed partial class Core120World
{
    public void CheckCrowdSpacing()
    {
        float minimum=float.PositiveInfinity;
        int moving=0;
        for(int i=0;i<activeWalks.Count;i++)
        {
            if(activeWalks[i].moving)moving++;
            for(int j=0;j<i;j++)
                minimum=Mathf.Min(minimum,Vector2.Distance(activeWalks[i].pos,activeWalks[j].pos));
        }
        Debug.Log($"KTDT crossing snapshot moving {moving} minimum spacing {minimum:F3} m");
        if(minimum<.75f)throw new InvalidOperationException("Pedestrian spacing");
    }
    public void CheckArcs()
    {
        var saved=tracks;float stamp=cursor;
        int contacts=0,stalls=0,total=0;
        using var log=new StreamWriter(Path.Combine(Data,"arcs.csv"));
        log.WriteLine("radius,sign,other,offset,dt,reverse,contact,clear,time");
        try
        {
            foreach(float radius in new[]{6f,10f,14f})
            foreach(int sign in new[]{-1,1})
            foreach(string kind in new[]{"car","bus","motorcycle"})
            foreach(float offset in new[]{-3f,0f,3f})
            foreach(float dt in new[]{1/60f,1/30f,.08f})
            foreach(bool reverse in new[]{false,true})
            {
                ResetFlow();total++;tracks=new Dictionary<int,Vehicle>[19];
                float speed=radius*Mathf.PI/6;
                for(int j=0;j<tracks.Length;j++)
                {
                    float yaw=Mathf.Clamp(j-3,0,3)*30;
                    float x=radius*(1-Mathf.Cos(yaw*Mathf.Deg2Rad))+Mathf.Max(0,j-6)*speed;
                    float z=radius*Mathf.Sin(yaw*Mathf.Deg2Rad)+Mathf.Min(0,j-3)*speed;
                    tracks[j]=new()
                    {
                        {0,new Vehicle{id=0,x=sign*x,z=z,angle=sign*yaw,kind="car",speed=speed}},
                        {1,new Vehicle{id=1,x=sign*radius*.5f,z=radius*.8660254f+(5-j)*7+offset,angle=180,kind=kind,speed=7}}
                    };
                }
                var user=new Vector2(19,-8);bool hit=false,clear=false;
                for(int n=0;n*dt<17;n++)
                {
                    cursor=n*dt;PlanCrossings();PlanTurns(dt);
                    for(int k=0;k<2;k++)
                    {
                        var v=tracks[(int)cursor][reverse?1-k:k];float x=v.x,z=v.z,yaw=v.angle,s=v.speed;
                        Respond(v,n==0?0:dt,user,user,ref x,ref z,ref yaw,ref s);
                    }
                    foreach(var a in currentCars)foreach(var b in currentCars)if(a.id<b.id&&Overlap(a,b))
                    {
                        if(!hit&&!reverse)Debug.Log($"KTDT arc overlap {cursor:F2}s {a.front} {a.axis} {a.velocity} / {b.front} {b.axis} {b.velocity} turning {turning.Contains(a.id)}");
                        hit=true;
                    }
                    bool first=false,second=false;
                    foreach(var b in currentCars)
                        if(b.id==0)first=b.tail.x*sign>radius+2;else second=b.tail.y<radius*.8660254f-3;
                    clear=first&&second;
                    (previousCars,currentCars)=(currentCars,previousCars);currentCars.Clear();
                    if(clear)break;
                }
                log.WriteLine(FormattableString.Invariant($"{radius},{sign},{kind},{offset},{dt:F6},{reverse},{hit},{clear},{cursor:F4}"));
                if(hit)contacts++;if(!clear)stalls++;
            }
        }
        finally{tracks=saved;cursor=stamp;ResetFlow();}
        Debug.Log($"KTDT arcs {total} contacts {contacts} stalls {stalls}");
        if(contacts+stalls>0)throw new InvalidOperationException("Review arcs.csv");
        using var brakes=new StreamWriter(Path.Combine(Data,"braking.csv"));
        brakes.WriteLine("speed,grade,distance");
        foreach(float initial in new[]{6f,12f,16f})
        foreach(float grade in new[]{-.08f,0,.08f})
        {
            float v=initial,bar=0,distance=0;
            for(int i=0;i<500&&v>0;i++)
            {
                float old=v;BikeStep(ref v,ref bar,.01f,0,0,true,grade);
                distance+=(old+v)*.005f;
            }
            if(v!=0||Mathf.Abs(distance-initial*initial*Mathf.Sqrt(1+grade*grade)/(2*9.81f*(.82f+grade)))>.005f)
                throw new InvalidOperationException("Stopping distance");
            brakes.WriteLine(FormattableString.Invariant($"{initial},{grade},{distance:F4}"));
        }
        Debug.Log("KTDT brake model nine checks passed");
    }
}
#endif
