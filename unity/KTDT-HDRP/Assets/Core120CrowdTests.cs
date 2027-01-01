#if UNITY_EDITOR
using System;
using System.IO;
using System.Collections.Generic;
using UnityEngine;

public sealed partial class Core120World
{
    public void CheckCrowds()
    {
        var saved=tracks;float stamp=cursor;
        int failed=0,baseline=0,total=0;
        using var log=new StreamWriter(Path.Combine(Data,"crowds.csv"));
        log.WriteLine("actors,angle,offset,step,reverse,coordinated,overlap,uncleared,last_clear_s");
        try
        {
            foreach(int count in new[]{3,4,6})
            foreach(float angle in new[]{60f,90f,120f})
            foreach(float offset in new[]{-2f,0,2f})
            foreach(float dt in new[]{1/60f,1/30f,.08f})
            foreach(bool reverse in new[]{false,true})
            foreach(bool coordinated in new[]{false,true})
            {
                ResetFlow();
                tracks=new Dictionary<int,Vehicle>[23];
                for(int j=0;j<tracks.Length;j++)
                {
                    tracks[j]=new();
                    for(int k=0;k<count;k++)
                    {
                        float yaw=(k%2==0?0:angle)+(k%4>=2?180:0);
                        var axis=Axis(yaw);
                        var p=axis*(j*8-21+(k%2)*offset-(k>=4?15:0))+new Vector2(-axis.y,axis.x)*1.8f;
                        tracks[j][k]=new Vehicle{id=k,kind=k==0?"bus":k%3==2?"motorcycle":"car",x=p.x,z=p.y,angle=yaw,speed=8};
                    }
                }
                var user=new Vector2(18,19);
                bool hit=false;
                var cleared=new HashSet<int>();
                for(int n=0;n*dt<21;n++)
                {
                    cursor=n*dt;
                    if(coordinated)PlanCrossings();
                    for(int k=0;k<count;k++)
                    {
                        int id=reverse?count-1-k:k;
                        var v=tracks[(int)cursor][id];
                        float x=v.x,z=v.z,yaw=v.angle,speed=v.speed;
                        Respond(v,n==0?0:dt,user,user,ref x,ref z,ref yaw,ref speed);
                    }
                    for(int i=0;i<currentCars.Count;i++)
                    {
                        var car=currentCars[i];
                        if(Vector2.Dot(car.axis,car.tail)>7)cleared.Add(car.id);
                        for(int j=0;j<i;j++)hit|=Overlap(car,currentCars[j]);
                    }
                    (previousCars,currentCars)=(currentCars,previousCars);currentCars.Clear();
                    if(cleared.Count==count)break;
                }
                log.WriteLine(FormattableString.Invariant($"{count},{angle},{offset},{dt:F6},{reverse},{coordinated},{hit},{count-cleared.Count},{cursor:F4}"));
                if(coordinated)total++;
                if(hit||cleared.Count<count){if(coordinated)failed++;else baseline++;}
            }
        }
        finally{tracks=saved;cursor=stamp;ResetFlow();}
        Debug.Log($"KTDT crowds {total} each, pairwise failures {baseline}, coordinated failures {failed}");
        if(failed!=0)throw new InvalidOperationException("Inspect crowds.csv");
    }
}
#endif
