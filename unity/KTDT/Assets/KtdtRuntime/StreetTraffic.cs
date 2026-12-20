using System;
using System.Collections.Generic;
using System.IO;
using TrafficTwin.Protocol;
using UnityEngine;

namespace TrafficTwin.Client
{
    // Draw directly from replay poses. Leave the M15 diagnostic vehicle layer unchanged.
    public sealed class StreetTraffic : MonoBehaviour
    {
        [Serializable] class Head { public int signal,link; public float x,z,dx,dz; }
        [Serializable] class Inventory { public Head[] heads; }

        public RegionalWorld world;
        public ValleyReplay replay;
        public Mesh cube, cylinder, sphere;
        public Material paint;
        public int HeadCount => heads.Length;
        Head[] heads;
        readonly List<Material> materials = new();
        readonly List<(Mesh mesh, int finish, List<Matrix4x4> instances)> groups = new();
        readonly Matrix4x4[] batch = new Matrix4x4[1023];
        const int Glass=6, Rubber=7, Lamp=8, Tail=9, Pole=10, Go=11, Amber=12;

        void Awake()
        {
            heads = JsonUtility.FromJson<Inventory>(File.ReadAllText(Path.Combine(
                Application.streamingAssetsPath,"Valley","heads.json"))).heads;
            foreach (string hex in new[]{"E9E5DB","477D8A","A94433","426095","A7AFB2","C59145",
                                         "273D4A","252729","FFE8A8","F42F27","545755","26DB87","FFB536"})
            {
                ColorUtility.TryParseHtmlString("#"+hex,out var color);
                var m = new Material(paint) { color=color, enableInstancing=true };
                m.SetFloat("_Smoothness",materials.Count==Glass ? .68f : .26f);
                materials.Add(m);
            }
            foreach (var mesh in new[]{cube,cylinder,sphere})
                for (int i=0;i<materials.Count;i++) groups.Add((mesh,i,new List<Matrix4x4>()));
        }

        void Part(Matrix4x4 basis, int finish, Vector3 location, Vector3 size, int shape=0, float roll=0)
        {
            groups[shape*materials.Count+finish].instances.Add(basis*Matrix4x4.TRS(
                location,Quaternion.Euler(0,0,roll),size));
        }

        void Car(Matrix4x4 pose,int color,bool stopped)
        {
            Part(pose,color,new(0,.62f,0),new(1.78f,.67f,4.4f));
            Part(pose,Glass,new(0,1.14f,-.15f),new(1.58f,.44f,2.59f));
            Part(pose,color,new(0,1.39f,-.15f),new(1.63f,.10f,2.55f));
            Part(pose,color,new(0,1.13f,-.21f),new(1.6f,.46f,.11f));
            Part(pose,Rubber,new(0,.50f,2.21f),new(.9f,.22f,.04f));
            for(int s=-1;s<=1;s+=2)
            {
                Part(pose,Lamp,new(.61f*s,.75f,2.21f),new(.38f,.15f,.04f));
                Part(pose,stopped ? Tail : 2,new(.61f*s,.72f,-2.21f),new(.41f,.18f,.04f));
                for(int t=-1;t<=1;t+=2)
                {
                    Part(pose,Rubber,new(.82f*s,.33f,1.36f*t),new(.66f,.12f,.66f),1,90);
                    Part(pose,4,new(.945f*s,.33f,1.36f*t),new(.33f,.01f,.33f),1,90);
                }
            }
        }

        void Bike(Matrix4x4 pose,int color)
        {
            for(int t=-1;t<=1;t+=2)
            {
                Part(pose,Rubber,new(0,.31f,.72f*t),new(.62f,.08f,.62f),1,90);
                Part(pose,4,new(0,.31f,.72f*t),new(.36f,.09f,.36f),1,90);
            }
            Part(pose,color,new(0,.62f,0),new(.44f,.37f,1.48f));
            Part(pose,Rubber,new(0,.83f,-.31f),new(.43f,.12f,.85f));
            Part(pose,Glass,new(0,1.04f,.57f),new(.74f,.08f,.1f));
            Part(pose,Lamp,new(0,.92f,.69f),new(.24f,.16f,.18f));
            Part(pose,color,new(0,1.15f,-.11f),new(.49f,.64f,.34f));
            Part(pose,Rubber,new(0,1.61f,-.04f),new(.38f,.39f,.41f),2);
            for(int s=-1;s<=1;s+=2)
            {
                Part(pose,Glass,new(.235f*s,.73f,0),new(.13f,.55f,.26f));
                Part(pose,color,new(.24f*s,1.18f,.23f),new(.12f,.13f,.58f));
            }
        }

        public void Clear() { foreach(var g in groups) g.instances.Clear(); }

        public void SetVehicles(List<VehicleState> vehicles)
        {
            Clear();
            var camera=world.explorer.transform.position;
            foreach(var v in vehicles)
            {
                bool bike=v.TypeId=="motorcycle";
                var yaw=Quaternion.Euler(0,(float)v.HeadingDeg,0);
                var f=yaw*Vector3.forward;
                var p=new Vector3((float)(v.EastingM-334488.94),0,(float)(v.NorthingM-3066643.29))
                      -f*(bike ? 1.05f : 2.2f);
                p.y=world.Height(p.x,p.z)+.23f;
                if ((camera-p).sqrMagnitude>6000*6000) continue;
                int color=int.TryParse(v.Id,out int id) ? id%6 : 0;
                if ((camera-p).sqrMagnitude>600*600)
                {
                    Part(Matrix4x4.TRS(p,yaw,Vector3.one),color,new(0,.64f,0),
                         bike ? new Vector3(.65f,1.25f,2.1f) : new Vector3(1.8f,1.4f,4.4f));
                    continue;
                }
                f.y=(world.Height(p.x+f.x,p.z+f.z)-world.Height(p.x-f.x,p.z-f.z))*.5f;
                var pose=Matrix4x4.TRS(p,Quaternion.LookRotation(f),Vector3.one);
                if (bike) Bike(pose,color);
                else Car(pose,color,v.SpeedMps<.1);
            }
            if (replay.controller!="regional" || replay.Signals==null) return;
            foreach (var h in heads)
            {
                var p=new Vector3(h.x,world.Height(h.x,h.z)+.23f,h.z);
                if ((camera-p).sqrMagnitude>900*900) continue;
                var pose=Matrix4x4.TRS(p,Quaternion.LookRotation(new Vector3(h.dx,0,h.dz)),Vector3.one);
                Part(pose,Pole,new(0,1.7f,0),new(.13f,1.7f,.13f),1);
                Part(pose,Rubber,new(0,3.55f,0),new(.56f,1.48f,.34f));
                char state=((string)replay.Signals["states"][h.signal])[h.link];
                for (int i=0;i<3;i++)
                {
                    int lens=i==0 && "rR".Contains(state) ? Tail : i==1 && "yY".Contains(state) ? Amber :
                             i==2 && "gG".Contains(state) ? Go : Glass;
                    Part(pose,lens,new(0,4.01f-.46f*i,-.18f),new(.35f,.35f,.10f),2);
                }
            }
        }

        void LateUpdate()
        {
            foreach (var g in groups)
                for (int start=0;start<g.instances.Count;start+=batch.Length)
                {
                    int n=Math.Min(batch.Length,g.instances.Count-start);
                    g.instances.CopyTo(start,batch,0,n);
                    Graphics.DrawMeshInstanced(g.mesh,0,materials[g.finish],batch,n);
                }
        }

        void OnDestroy() { foreach(var m in materials) Destroy(m); }
    }
}
