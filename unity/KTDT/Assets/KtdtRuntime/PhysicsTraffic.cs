using System.Collections.Generic;
using TrafficTwin.Protocol;
using UnityEngine;

namespace TrafficTwin.Client
{
    // Vehicles near the camera are moved by RoadBody physics. SUMO's recorded positions tell each driver where to go.
    // Vehicles farther away, and every vehicle of the paper case, keep SUMO's own positions.
    public sealed class PhysicsTraffic : MonoBehaviour
    {
        sealed class Entry : MonoBehaviour
        {
            public RoadBody road;
            void OnCollisionEnter(Collision hit) => road.contacts++;
        }

        public StreetTraffic street;
        public bool on=true;
        const float Take=180, Leave=220, Lost=8, Foresight=1.2f;
        const int Most=250, Layer=31;
        readonly Dictionary<string,(RoadBody body,GameObject holder)> near=new();
        readonly List<string> drop=new();
        readonly HashSet<string> seen=new();
        readonly List<float> errors=new();
        float frame=.01f;
        int taken, resets, contacts;
        float moment=-1, still, report;
        public int Count => near.Count;

        void Start()
        {
            for(int i=0;i<32;i++) Physics.IgnoreLayerCollision(Layer,i,i!=Layer);
        }

        public bool Pose(string id,out Vector3 position,out Quaternion rotation)
        {
            position=default;
            rotation=default;
            if(!near.TryGetValue(id,out var e)) return false;
            position=e.holder.transform.position;
            rotation=e.holder.transform.rotation;
            return true;
        }

        void Remove(string id)
        {
            contacts+=near[id].body.contacts;
            var holder=near[id].holder;
            if(holder)  // gone already when the scene closes
            {
                holder.SetActive(false);  // its replacement may spawn in the same step
                Destroy(holder);
            }
            near.Remove(id);
        }

        void Clear()
        {
            drop.Clear();
            drop.AddRange(near.Keys);
            foreach(var id in drop) Remove(id);
        }

        void Add(VehicleState v,Vector3 nose)
        {
            var spec=RoadBody.For(v.TypeId);
            var centre=nose-Quaternion.Euler(0,(float)v.HeadingDeg,0)*Vector3.forward*spec.front;
            centre.y=street.world.Road(centre.x,centre.z,(float)v.HeadingDeg);
            var holder=new GameObject("physics "+v.Id) { layer=Layer };
            var body=new RoadBody(spec,holder,centre,(float)v.HeadingDeg,(float)v.SpeedMps,
                (x,z)=>street.world.Road(x,z,holder.transform.eulerAngles.y));
            holder.AddComponent<Entry>().road=body;
            near.Add(v.Id,(body,holder));
            taken++;
        }

        void Update()
        {
            frame=Mathf.Lerp(frame,Time.unscaledDeltaTime,.05f);
            if(Input.GetKeyDown(KeyCode.Tab)) on=!on;
        }

        void FixedUpdate()
        {
            var replay=street.replay;
            float dt=Time.fixedDeltaTime;
            bool moved=replay.Moment!=moment;
            still=moved ? 0 : still+dt;
            bool jumped=moved && (replay.Moment<moment || replay.Moment>moment+1);
            moment=replay.Moment;
            if(!on || replay.controller!="regional" || replay.rate!=1 || still>.25f || jumped) { Clear(); return; }
            var camera=street.world.explorer.transform.position;
            seen.Clear();
            foreach(var v in replay.Shown)
            {
                var nose=ValleyReplay.Local(v);
                float x=nose.x-camera.x, z=nose.z-camera.z, distance=x*x+z*z;
                bool held=near.TryGetValue(v.Id,out var e);
                if(distance>(held ? Leave*Leave : Take*Take)) continue;
                if(!held)
                {
                    if(near.Count>=Most) continue;
                    Add(v,nose);
                    e=near[v.Id];
                }
                seen.Add(v.Id);
                var body=e.body;
                var at=body.Nose;
                var gap=new Vector3(nose.x-at.x,0,nose.z-at.z);
                float error=gap.magnitude;
                errors.Add(error);
                if(error>Lost || body.body.position.y<street.world.Height(at.x,at.z)-3)
                {
                    resets++;
                    Remove(v.Id);
                    Add(v,nose);
                    continue;
                }
                float speed=body.Speed;
                var ahead=replay.Ahead(v,body.body.position-body.body.rotation*Vector3.forward*body.spec.halfBase,
                    2*body.spec.halfBase+1+.4f*Mathf.Max(speed,0));
                float behind=Vector3.Dot(gap,Quaternion.Euler(0,(float)v.HeadingDeg,0)*Vector3.forward);
                body.Steer(ahead ?? nose,dt);
                // Look ahead as a driver does. SUMO's next positions say when it will brake.
                if(replay.Later(v,Foresight,out float road,out float then)) body.Pace(behind+road,then,Foresight);
                else body.Pace(behind+(float)v.SpeedMps*Foresight,(float)v.SpeedMps,Foresight);
                body.Step(dt);
            }
            drop.Clear();
            foreach(var id in near.Keys) if(!seen.Contains(id)) drop.Add(id);
            foreach(var id in drop) Remove(id);
            report+=dt;
            if(report<10) return;
            report=0;
            Report();
        }

        void Report()
        {
            if(errors.Count==0) return;
            errors.Sort();
            int hits=contacts;
            foreach(var e in near.Values) hits+=e.body.contacts;
            Debug.Log($"KTDT physics near={near.Count} wanted={seen.Count} taken={taken} resets={resets} contacts={hits} "+
                $"error_m median={errors[errors.Count/2]:F2} p95={errors[errors.Count*95/100]:F2} max={errors[errors.Count-1]:F2} "+
                $"fps={1/frame:F0}");
            errors.Clear();
            taken=resets=contacts=0;
            foreach(var e in near.Values) e.body.contacts=0;
        }

        void OnDestroy() => Clear();

        void OnGUI()
        {
            if(street.replay.controller!="regional" || !street.world.explorer.ShowsHud) return;
            float scale=Screen.width/1400f;
            GUI.matrix=Matrix4x4.Scale(new Vector3(scale,scale,1));
            GUI.Label(new Rect(1080,Screen.height/scale-58,310,22),
                on ? $"Tab   Unity physics on, {near.Count} vehicles near you" : "Tab   Unity physics off, SUMO positions");
        }
    }
}
