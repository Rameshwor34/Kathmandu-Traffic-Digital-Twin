using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;

namespace TrafficTwin.Client
{
    public sealed partial class StreetTraffic
    {
        [Serializable] class Platform { public float signX,signZ,dx,dz; }
        [Serializable] class Call { public string node,vehicle; public int frame; }
        [Serializable] class Schedule { public Platform[] stops; public Call[] dwell; }
        Schedule schedule;
        readonly List<Call> visits=new();
        readonly Dictionary<(int frame,string vehicle),string> dwell=new();
        int nextCall;
        public string CurrentStop {get;private set;}

        void ReadCalls()
        {
            schedule=JsonUtility.FromJson<Schedule>(File.ReadAllText(Path.Combine(
                Application.streamingAssetsPath,"Valley","stops.json")));
            foreach(var call in schedule.dwell)
            {
                if(!dwell.ContainsKey((call.frame-1,call.vehicle))) visits.Add(call);
                dwell.Add((call.frame,call.vehicle),call.node);
            }
            if(visits.Count==0) throw new InvalidDataException("No regional bus calls");
        }

        public int NextCall()
        {
            var call=visits[nextCall];
            nextCall=(nextCall+1)%visits.Count;
            acquire=false;
            Tracking=call.vehicle;
            return call.frame;
        }

        void StopSigns(Vector3 camera)
        {
            if(!world.explorer.roads.activeSelf) return;
            foreach(var stop in schedule.stops)
            {
                if(stop.signX==0 && stop.signZ==0) continue;
                var p=new Vector3(stop.signX,world.Height(stop.signX,stop.signZ),stop.signZ);
                if((p-camera).sqrMagnitude>400*400) continue;
                var pose=Matrix4x4.TRS(p,Quaternion.LookRotation(new Vector3(stop.dz,0,-stop.dx)),Vector3.one);
                Part(pose,Pole,new(0,1.37f,0),new(.08f,2.92f,.08f));
                Part(pose,3,new(0,2.71f,0),new(.83f,.88f,.10f));
                for(int s=-1;s<=1;s+=2)
                {
                    Part(pose,0,new(0,2.74f,s*.06f),new(.57f,.52f,.03f));
                    Part(pose,Glass,new(0,2.8f,s*.085f),new(.47f,.23f,.024f));
                    for(int side=-1;side<=1;side+=2)
                    {
                        Part(pose,0,new(.18f*side,2.45f,s*.061f),new(.09f,.13f,.03f));
                        Part(pose,3,new(.18f*side,2.58f,s*.085f),new(.08f,.07f,.024f));
                    }
                }
            }
        }
    }
}
