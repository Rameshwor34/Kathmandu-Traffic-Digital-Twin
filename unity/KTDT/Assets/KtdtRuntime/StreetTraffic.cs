using System;
using System.Collections.Generic;
using System.IO;
using TrafficTwin.Protocol;
using UnityEngine;

namespace TrafficTwin.Client
{
    // Draw directly from replay poses. Leave the M15 diagnostic vehicle layer unchanged.
    public sealed partial class StreetTraffic : MonoBehaviour
    {
        [Serializable] class Head { public int signal,link; public float x,z,dx,dz; }
        [Serializable] class Inventory { public Head[] heads; }

        public RegionalWorld world;
        public ValleyReplay replay;
        public Mesh cube, cylinder, sphere;
        public Material paint;
        public int HeadCount => heads.Length;
        public string Tracking {get;private set;}
        public float Speed {get;private set;}
        public Vector3 TrackedPosition {get;private set;}
        public float TrackedHeading {get;private set;}
        bool acquire,busOnly;
        public bool TrackingBus {get;private set;}
        public bool TrackingBike {get;private set;}
        public bool OnBoard {get;private set;}
        public void ToggleSeat() { if(Tracking!=null) OnBoard=!OnBoard; }
        public void Follow(bool bus=false) { Release(); acquire=true; busOnly=bus; }
        public float TourMetres {get;private set;}
        public void StartTour(string id,float metres)
        {
            Release();
            Tracking=id;
            TourMetres=metres;
            OnBoard=true;
        }
        public void Release() { Tracking=null; acquire=false; OnBoard=false; TourMetres=0; }
        Head[] heads;
        PhysicsTraffic physics;
        public bool SignalLocation(int id,out Vector3 p)
        {
            p=Vector3.zero;
            int n=0;
            foreach(var h in heads)
                if(h.signal==id) { p+=new Vector3(h.x,0,h.z); n++; }
            if(n==0) return false;
            p/=n;
            p.y=world.Height(p.x,p.z);
            return true;
        }
        readonly List<Material> materials = new();
        readonly List<(Mesh mesh, int finish, List<Matrix4x4> instances)> groups = new();
        readonly Matrix4x4[] batch = new Matrix4x4[1023];
        const int Glass=6, Rubber=7, Lamp=8, Tail=9, Pole=10, Go=11, Amber=12;
        Mesh[] shells;
        Texture2D panels;
        Mesh board;
        int boardShape, rearFinish;
        Vector3 cylinderScale,sphereScale;

        void Awake()
        {
            ReadCalls();
            physics=gameObject.AddComponent<PhysicsTraffic>();
            physics.street=this;
            var wheel=cylinder.bounds.size;
            var round=sphere.bounds.size;
            cylinderScale=new Vector3(1/wheel.x,2/wheel.y,1/wheel.z);
            sphereScale=new Vector3(1/round.x,1/round.y,1/round.z);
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
            foreach(int m in new[]{Lamp,Tail,Go,Amber}) materials[m].EnableKeyword("_EMISSION");
            shells=new[]{
                TrafficBody.Shell("Coachwork",(.29f,.78f,-2.07f,2.06f),(.46f,.89f,-2.2f,2.2f),
                    (.78f,.88f,-2.17f,2.14f),(.91f,.84f,-2.08f,1.89f),(.98f,.82f,-1.47f,1.23f)),
                TrafficBody.Shell("Saloon glazing",(.94f,.82f,-1.54f,1.32f),(1.43f,.695f,-.96f,.65f)),
                TrafficBody.Shell("Saloon roof",(1.42f,.706f,-.985f,.67f),(1.495f,.64f,-.86f,.57f)),
                TrafficBody.Shell("Estate glazing",(.93f,.82f,-2.04f,1.32f),(1.53f,.71f,-1.76f,.65f)),
                TrafficBody.Shell("Estate roof",(1.52f,.725f,-1.81f,.69f),(1.60f,.65f,-1.69f,.58f))
            };
            var shapes=new List<Mesh>{cube,cylinder,sphere};
            shapes.AddRange(shells);
            panels=new Texture2D(2,2,TextureFormat.RGBA32,true) { wrapMode=TextureWrapMode.Clamp };
            if(!panels.LoadImage(File.ReadAllBytes(Path.Combine(Application.streamingAssetsPath,
                "Valley","bus-panels.png")),true)) throw new InvalidDataException("Bus signs");
            rearFinish=materials.Count;
            for(int i=0;i<2;i++)
            {
                var sign=new Material(paint) { enableInstancing=true, color=Color.white };
                sign.SetTexture("_BaseMap",panels);
                sign.SetTextureScale("_BaseMap",new Vector2(1,.5f));
                sign.SetTextureOffset("_BaseMap",new Vector2(0,i*.5f));
                materials.Add(sign);
            }
            boardShape=shapes.Count;
            board=new Mesh { name="Bus panel",
                vertices=new[]{new Vector3(-1,-.185f),new Vector3(-1,.185f),
                               new Vector3(1,.185f),new Vector3(1,-.185f)},
                uv=new[]{Vector2.zero,Vector2.up,Vector2.one,Vector2.right},
                triangles=new[]{0,1,2,0,2,3} };
            board.RecalculateNormals();
            shapes.Add(board);
            foreach (var mesh in shapes)
                for (int i=0;i<materials.Count;i++) groups.Add((mesh,i,new List<Matrix4x4>()));
        }

        void Part(Matrix4x4 basis, int finish, Vector3 location, Vector3 size, int shape=0, float roll=0)
        {
            if(shape==1) size=Vector3.Scale(size,cylinderScale);
            if(shape==2) size=Vector3.Scale(size,sphereScale);
            groups[shape*materials.Count+finish].instances.Add(basis*Matrix4x4.TRS(
                location,Quaternion.Euler(0,0,roll),size));
        }

        void Car(Matrix4x4 pose,int color,bool stopped)
        {
            bool estate=color==1 || color==4;
            Part(pose,color,Vector3.zero,Vector3.one,3);
            Part(pose,Glass,Vector3.zero,Vector3.one,estate ? 6 : 4);
            Part(pose,color,Vector3.zero,Vector3.one,estate ? 7 : 5);
            Part(pose,Rubber,new(0,.60f,2.185f),new(.82f,.27f,.06f));
            Part(pose,4,new(0,.68f,2.224f),new(.76f,.03f,.02f));
            for(int t=-1;t<=1;t+=2)
            {
                Part(pose,Rubber,new(0,.43f,2.183f*t),new(1.52f,.12f,.075f));
                Part(pose,2,new(0,.51f,2.23f*t),new(.47f,.14f,.025f));
            }
            for(int s=-1;s<=1;s+=2)
            {
                Part(pose,Lamp,new(.59f*s,.75f,2.14f),new(.34f,.13f,.105f));
                Part(pose,stopped || world.explorer.nature.Darkness>.5f ? Tail : 2,new(.59f*s,.72f,-2.17f),new(.35f,.18f,.10f));
                Part(pose,Rubber,new(.765f*s,estate ? 1.23f : 1.18f,-.16f),new(.046f,estate ? .63f : .53f,.1f),0,13*s);
                Part(pose,color,new(.915f*s,1.01f,.78f),new(.23f,.12f,.2f),2);
                Part(pose,4,new(.88f*s,.78f,-.24f),new(.03f,.046f,.19f));
                Part(pose,4,new(.88f*s,.78f,-1.13f),new(.03f,.046f,.19f));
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
            Part(pose,Rubber,new(0,.47f,-.1f),new(.37f,.35f,.76f));
            Part(pose,color,new(0,.69f,.19f),new(.46f,.42f,.82f),2);
            Part(pose,color,new(0,.72f,-.53f),new(.40f,.19f,.73f));
            Part(pose,Tail,new(0,.73f,-.91f),new(.2f,.09f,.05f));
            Part(pose,4,new(.22f,.36f,-.51f),new(.12f,.13f,.79f));
            Part(pose,Rubber,new(0,.83f,-.31f),new(.43f,.12f,.85f));
            Part(pose,Glass,new(0,1.04f,.57f),new(.74f,.08f,.1f));
            Part(pose,Lamp,new(0,.92f,.69f),new(.24f,.16f,.18f));
            Part(pose,color,new(0,1.15f,-.11f),new(.52f,.76f,.36f),2);
            Part(pose,Glass,new(0,1.58f,.12f),new(.345f,.155f,.13f),2);
            Part(pose,Rubber,new(0,1.61f,-.04f),new(.38f,.39f,.41f),2);
            for(int s=-1;s<=1;s+=2)
            {
                Part(pose,Glass,new(.235f*s,.73f,0),new(.16f,.58f,.31f),2);
                Part(pose,Rubber,new(.235f*s,.44f,.045f),new(.14f,.13f,.33f),2);
                Part(pose,4,new(.11f*s,.62f,.69f),new(.045f,.63f,.045f));
                Part(pose,4,new(.32f*s,1.15f,.54f),new(.026f,.28f,.026f));
                Part(pose,Rubber,new(.32f*s,1.29f,.54f),new(.14f,.09f,.055f),2);
                Part(pose,color,new(.24f*s,1.18f,.23f),new(.12f,.13f,.58f));
            }
        }

        void Bus(Matrix4x4 pose,int id,bool stopped,bool boarding)
        {
            int stripe=id%3==0 ? 2 : id%3==1 ? 1 : 3;
            Part(pose,rearFinish,new(0,2.54f,-4.31f),Vector3.one,boardShape);
            Part(pose*Matrix4x4.Rotate(Quaternion.Euler(0,180,0)),rearFinish+1,
                new(0,2.54f,-4.31f),Vector3.one,boardShape);
            Part(pose,Rubber,new(0,1.92f,4.303f),new(.055f,.87f,.02f));
            for(int i=0;i<4;i++)
                Part(pose,Pole,new(0,.97f+i*.08f,-4.31f),new(1.46f,.045f,.04f));
            Part(pose,0,new(0,1.59f,0),new(2.30f,2.32f,8.52f));
            Part(pose,stripe,new(0,.68f,0),new(2.35f,.51f,8.60f));
            Part(pose,stripe,new(0,1.34f,0),new(2.34f,.15f,8.57f));
            Part(pose,0,new(0,2.81f,0),new(2.34f,.16f,8.54f));
            Part(pose,4,new(0,2.98f,-.5f),new(1.52f,.18f,2.72f));
            for(int i=-3;i<=3;i++) Part(pose,Pole,new(0,3.08f,i*.27f-.5f),new(1.26f,.026f,.10f));
            for(int s=-1;s<=1;s+=2)
            {
                Part(pose,Glass,new(0,2.02f,s*4.27f),new(2.12f,1.09f,.044f));
                Part(pose,5,new(0,1.41f,s*4.303f),new(2.26f,.046f,.025f));
                Part(pose,5,new(s*1.18f,1.41f,0),new(.022f,.046f,8.5f));
                Part(pose,5,new(s*.99f,1.15f,-4.35f),new(.17f,.12f,.024f));
                Part(pose,0,new(s*.99f,.78f,-4.35f),new(.17f,.092f,.024f));
                Part(pose,Rubber,new(s*.81f,.32f,-3.31f),new(.58f,.39f,.06f));
                Part(pose,Rubber,new(0,.47f,s*4.31f),new(2.31f,.15f,.065f));
                Part(pose,2,new(0,.74f,s*4.318f),new(.48f,.16f,.04f));
                Part(pose,Lamp,new(s*.86f,.87f,4.305f),new(.42f,.21f,.06f));
                Part(pose,stopped || world.explorer.nature.Darkness>.5f ? Tail : 2,
                    new(s*.99f,.96f,-4.306f),new(.19f,.61f,.065f));
                Part(pose,Rubber,new(s*1.26f,2.2f,4.03f),new(.21f,.43f,.13f));
                for(int i=0;i<8;i++)
                {
                    float z=i-3.5f;
                    if(s<0 && i==7)
                    {
                        Part(pose,boarding ? Glass : Rubber,new(-1.18f,1.54f,z),new(.05f,2.21f,.96f));
                        if(boarding)
                        {
                            for(int j=0;j<3;j++)
                                Part(pose,4,new(-1.32f+j*.05f,.23f+j*.18f,z),new(.23f,.07f,.93f));
                            Part(pose,Amber,new(-1.23f,1.58f,z+.39f),new(.044f,2,.045f));
                            continue;
                        }
                        for(int j=-1;j<=1;j+=2)
                            Part(pose,Glass,new(-1.215f,1.59f,z+j*.23f),new(.03f,1.92f,.38f));
                        continue;
                    }
                    Part(pose,Glass,new(s*1.16f,2,z),new(.045f,1.06f,.92f));
                    Part(pose,Pole,new(s*1.19f,2.27f,z),new(.026f,.044f,.92f));
                }
                for(int axle=-1;axle<=1;axle+=2)
                {
                    float z=axle*2.56f-.14f;
                    Part(pose,Rubber,new(s*1.06f,.50f,z),new(1,.16f,1),1,90);
                    Part(pose,4,new(s*1.23f,.50f,z),new(.60f,.018f,.60f),1,90);
                    Part(pose,Pole,new(s*1.25f,.50f,z),new(.27f,.025f,.27f),1,90);
                }
            }
            Part(pose,Rubber,new(0,2.64f,4.28f),new(1.7f,.22f,.05f));
            Part(pose,Pole,new(0,2.02f,4.31f),new(.054f,1.09f,.04f));
        }

        public void Clear() { foreach(var g in groups) g.instances.Clear(); }

        public void SetVehicles(List<VehicleState> vehicles)
        {
            Clear();
            var camera=world.explorer.transform.position;
            bool found=false;
            float best=float.PositiveInfinity;
            foreach(var v in vehicles)
            {
                bool bike=v.TypeId=="motorcycle";
                bool bus=v.TypeId=="bus";
                var yaw=Quaternion.Euler(0,(float)v.HeadingDeg,0);
                var f=yaw*Vector3.forward;
                var p=new Vector3((float)(v.EastingM-334488.94),0,(float)(v.NorthingM-3066643.29))
                      -f*(bike ? 1.05f : bus ? 4.3f : 2.2f);
                p.y=world.Road(p.x,p.z,(float)v.HeadingDeg);
                // Near the camera the vehicle is where Unity's physics has put it.
                bool simulated=physics.Pose(v.Id,out var place,out var turn);
                if(simulated) { p=place; f=turn*Vector3.forward; yaw=turn; }
                float distance=(camera-p).sqrMagnitude;
                if ((acquire && (!busOnly || bus)) || Tracking==v.Id)
                {
                    float score=distance+(v.SpeedMps<1 ? 40000 : 0);
                    if(score<best)
                    {
                        best=score;
                        Tracking=v.Id;
                        TrackingBus=bus;
                        TrackingBike=bike;
                        TrackedPosition=p;
                        TrackedHeading=simulated ? turn.eulerAngles.y : (float)v.HeadingDeg;
                        Speed=(float)v.SpeedMps*3.6f;
                        found=true;
                    }
                }
                if(OnBoard && Tracking==v.Id) continue;
                if ((camera-p).sqrMagnitude>6000*6000) continue;
                int color=int.TryParse(v.Id,out int id) ? id%6 : 0;
                if ((camera-p).sqrMagnitude>600*600)
                {
                    Part(Matrix4x4.TRS(p,yaw,Vector3.one),color,new(0,bus ? 1.5f : .64f,0),
                         bike ? new Vector3(.65f,1.25f,2.1f) : bus ? new Vector3(2.35f,3,8.6f) : new Vector3(1.8f,1.4f,4.4f));
                    continue;
                }
                if(!simulated)
                {
                    f.y=(world.Road(p.x+f.x,p.z+f.z,(float)v.HeadingDeg)-world.Road(p.x-f.x,p.z-f.z,(float)v.HeadingDeg))*.5f;
                    turn=Quaternion.LookRotation(f);
                }
                var pose=Matrix4x4.TRS(p,turn,Vector3.one);
                if (bus) Bus(pose,id,v.SpeedMps<.1,dwell.ContainsKey((replay.Current,v.Id)));
                else if (bike) Bike(pose,color);
                else Car(pose,color,v.SpeedMps<.1);
            }
            acquire=false;
            if(!found) Release();
            CurrentStop=Tracking!=null && dwell.TryGetValue((replay.Current,Tracking),out var node) ? node : null;
            if (replay.controller!="regional" || replay.Signals==null) return;
            StopSigns(camera);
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
            float dusk=world.explorer.nature.Darkness;
            materials[Lamp].SetColor("_EmissionColor",new Color(1,.86f,.64f)*(.12f+1.5f*dusk));
            materials[Tail].SetColor("_EmissionColor",materials[Tail].color*.86f);
            materials[Go].SetColor("_EmissionColor",materials[Go].color*.86f);
            materials[Amber].SetColor("_EmissionColor",materials[Amber].color*.86f);
            foreach (var g in groups)
                for (int start=0;start<g.instances.Count;start+=batch.Length)
                {
                    int n=Math.Min(batch.Length,g.instances.Count-start);
                    g.instances.CopyTo(start,batch,0,n);
                    Graphics.DrawMeshInstanced(g.mesh,0,materials[g.finish],batch,n);
                }
        }

        void OnDestroy()
        {
            Destroy(board);
            Destroy(panels);
            foreach(var m in materials) Destroy(m);
            if(shells!=null) foreach(var mesh in shells) Destroy(mesh);
        }
    }
}
