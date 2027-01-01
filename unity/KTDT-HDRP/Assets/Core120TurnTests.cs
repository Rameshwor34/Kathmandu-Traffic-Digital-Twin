#if UNITY_EDITOR
using System;
using System.IO;
using System.Collections.Generic;
using UnityEngine;

public sealed partial class Core120World
{
    public void CrosswalkView()
    {
        manual=true;freePos=new Vector2(-380,-1629.4f);freeYaw=90;
        CameraMode(1);Focus(freePos.x,freePos.y);
    }
    void WalkingTurns()
    {
        int tested=0,contacts=0,stalls=0;
        using var log=new StreamWriter(Path.Combine(Data,"walking-turns.csv"));
        log.WriteLine("direction,pace_index,step,start,hit,cleared,time");
        foreach(int sign in new[]{-1,1})
        foreach(int pace in new[]{0,2,4})
        foreach(float dt in new[]{1/60f,1/30f,.08f})
        foreach(float start in new[]{3f,4.5f,6f})
        {
            ResetFlow();activeWalks.Clear();tested++;
            var w=new WalkPath{x=4,u=4,z=-sign*start,v=sign*9,way=pace};
            w.Reset();w.moving=true;activeWalks.Add(w);
            tracks=new Dictionary<int,Vehicle>[16];
            for(int j=0;j<tracks.Length;j++)
                tracks[j]=new(){{0,new Vehicle{id=0,kind="car",x=Mathf.Max(0,(j-3)*6),
                    z=Mathf.Min(0,(j-3)*6),angle=j<3?0:j==3?45:90,speed=6}}};
            bool hit=false,clear=false;
            for(int n=0;n*dt<14;n++)
            {
                cursor=n*dt;PlanTurns(dt);
                w.pos=Vector2.MoveTowards(w.start,w.end,cursor*(1.13f+.08f*pace));
                var v=tracks[(int)cursor][0];var user=new Vector2(-23,-21);
                float x=v.x,z=v.z,yaw=v.angle,speed=v.speed;
                Respond(v,n==0?0:dt,user,user,ref x,ref z,ref yaw,ref speed);
                var body=currentCars[0];hit|=body.Gap(w.pos)<.32f;
                (previousCars,currentCars)=(currentCars,previousCars);currentCars.Clear();
                clear=body.tail.x>8;
                if(clear)break;
            }
            if(hit)contacts++;if(!clear)stalls++;
            log.WriteLine(FormattableString.Invariant($"{sign},{pace},{dt:F6},{start},{hit},{clear},{cursor:F4}"));
        }
        Debug.Log($"KTDT moving pedestrian turns {tested} contacts {contacts} stalls {stalls}");
        if(stalls+contacts>0)throw new InvalidOperationException("Review walking-turns.csv");
    }
    public void CheckBends()
    {
        var saved=tracks;float stamp=cursor;
        int hits=0,stalls=0,tests=0,oldHits=0,oldStalls=0;
        using var log=new StreamWriter(Path.Combine(Data,"turns.csv"));
        log.WriteLine("preview,sign,kind,offset,step,reverse,hit,cleared,time,approach,heading");
        try
        {
            foreach(bool preview in new[]{false,true})
            foreach(float approach in new[]{6f,10f})
            foreach(float heading in new[]{0f,45f,90f})
            foreach(int sign in new[]{-1,1})
            foreach(string kind in new[]{"car","motorcycle","bus"})
            foreach(float offset in new[]{-3f,0,3f})
            foreach(float dt in new[]{1/60f,1/30f,.08f})
            foreach(bool reverse in new[]{false,true})
            {
                ResetFlow();tracks=new Dictionary<int,Vehicle>[17];
                for(int j=0;j<tracks.Length;j++)
                {
                    tracks[j]=new();
                    tracks[j][0]=new Vehicle{id=0,kind="car",x=sign*Mathf.Max(0,(j-3)*6),
                        z=Mathf.Min(0,(j-3)*6),angle=sign*(j<3?0:j==3?heading:90),speed=6};
                    tracks[j][1]=new Vehicle{id=1,kind=kind,x=sign*4,z=(3+4f/6-j)*approach+offset,angle=180,speed=approach};
                }
                bool hit=false,clear=false;var user=new Vector2(-24,-20);
                for(int frame=0;frame*dt<14;frame++)
                {
                    cursor=frame*dt;
                    PlanCrossings();if(preview)PlanTurns(dt);
                    for(int k=0;k<2;k++)
                    {
                        int id=reverse?1-k:k;var v=tracks[(int)cursor][id];
                        float x=v.x,z=v.z,yaw=v.angle,speed=v.speed;
                        Respond(v,frame==0?0:dt,user,user,ref x,ref z,ref yaw,ref speed);
                    }
                    if(currentCars.Count==2)
                    {
                        var a=currentCars[reverse?1:0];var b=currentCars[reverse?0:1];
                        hit|=Overlap(a,b);clear=a.tail.x*sign>8&&b.tail.y< -6;
                    }
                    (previousCars,currentCars)=(currentCars,previousCars);currentCars.Clear();
                    if(clear)break;
                }
                log.WriteLine(FormattableString.Invariant($"{preview},{sign},{kind},{offset},{dt:F6},{reverse},{hit},{clear},{cursor:F4},{approach},{heading}"));
                if(preview){tests++;if(hit)hits++;if(!clear)stalls++;}
                else {if(hit)oldHits++;if(!clear)oldStalls++;}
            }
            Debug.Log($"KTDT turns {tests} per policy overlaps {oldHits} to {hits} stalled {oldStalls} to {stalls}");
            if(hits+stalls>0)throw new InvalidOperationException("Review turns.csv");
            var w=new WalkPath{x=-5,z=0,u=5,v=0};w.Reset();
            if(!UnsafeGap(w,new Body(0,new(0,-8),Vector2.up,4,1,8))||
                UnsafeGap(w,new Body(0,new(0,8),Vector2.up,4,1,8)))throw new InvalidOperationException("Walk gap");
            w.moving=true;activeWalks.Add(w);
            float distance=-18;
            for(int i=0;i<180;i++)distance+=.05f*7*WalkRate(new Body(0,new(0,distance),Vector2.up,4,1,7));
            if(distance> -1||distance< -2.5f)throw new InvalidOperationException("Pedestrian hold "+distance);
            w.pos=new(4,0);
            if(WalkRate(new Body(0,new(0,distance),Vector2.up,4,1,7))<1)throw new InvalidOperationException("Pedestrian release");
            Debug.Log("KTDT crossing gap, hold and release passed");
            WalkingTurns();
        }
        finally{activeWalks.Clear();tracks=saved;cursor=stamp;ResetFlow();}
    }
}
#endif
