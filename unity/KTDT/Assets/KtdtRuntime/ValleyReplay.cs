using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using Newtonsoft.Json.Linq;
using TrafficTwin.Protocol;
using UnityEngine;

namespace TrafficTwin.Client
{
    public sealed class ValleyReplay : MonoBehaviour
    {
        public string controller = "actuated";
        public float rate = 1;
        public bool manual;
        public int FrameCount => frames.Count;
        string[] signalNames;
        // Recorded case and its published metrics. Shown so that synthetic demand is always labelled.
        public string Description { get; private set; } = "";
        public static bool Recorded(string name) =>
            Vault.Exists(name+".ktdt");
        public int SignalCount => signalNames?.Length ?? 0;
        public string SignalName(int i) => signalNames[i];
        public double Timestamp => frames[Current].time;
        public int Halted(int frame,int signal) => (int)frames[frame].signals["queues"][signal];
        public JObject Signals { get; private set; }
        public int Current { get; private set; } = -1;
        readonly List<(double time, JObject signals, List<VehicleState> vehicles)> frames = new();
        double start;
        ValleyVehicles layer;
        readonly List<VehicleState> blended = new();
        readonly Dictionary<string,VehicleState> following = new();
        int prepared = -1;
        readonly Dictionary<string,(string id,float metres)> tours=new();
        readonly Dictionary<string,Vector2[]> paths=new();

        public Vector2[] TourPath(string id)
        {
            if(paths.TryGetValue(id,out var path)) return path;
            path=new Vector2[frames.Count];
            for(int i=0;i<frames.Count;i++)
            {
                var v=frames[i].vehicles.Find(vehicle=>vehicle.Id==id);
                if(v==null) throw new InvalidDataException("Incomplete tour");
                path[i]=new Vector2((float)(v.EastingM-334488.94),(float)(v.NorthingM-3066643.29));
            }
            paths.Add(id,path);
            return path;
        }

        // Only use uninterrupted tracks. Never bridge departures or a replay wrap.
        public (string id,float metres) Tour(string type)
        {
            if(Live || controller!="regional" || frames.Count<2) return default;
            if(tours.Count==0)
            {
                var tracks=new Dictionary<string,(int frame,Vector2 point,float length)>();
                for(int i=0;i<frames.Count;i++)
                    foreach(var v in frames[i].vehicles)
                    {
                        var p=new Vector2((float)(v.EastingM-334488.94),(float)(v.NorthingM-3066643.29));
                        if(i==0) { tracks[v.Id]=(0,p,0); continue; }
                        if(!tracks.TryGetValue(v.Id,out var last) || last.frame!=i-1) continue;
                        float step=Vector2.Distance(last.point,p);
                        if(step>=24) continue;
                        float length=last.length+step;
                        tracks[v.Id]=(i,p,length);
                        if(i==frames.Count-1 && length>0 &&
                           (!tours.TryGetValue(v.TypeId,out var best) || length>best.metres))
                            tours[v.TypeId]=(v.Id,length);
                    }
            }
            return tours.TryGetValue(type,out var route) ? route : default;
        }

        static JObject ReadBlock(BinaryReader reader)
        {
            int size = reader.ReadInt32();
            if (size < 0 || size > 1000000) throw new InvalidDataException("Invalid JSON length");
            return JObject.Parse(Encoding.UTF8.GetString(reader.ReadBytes(size)));
        }

        public void Load()
        {
            if (!new[]{"actuated","webster","fixed_time","coordinated","max_pressure","regional","paper_actuated","paper_max_pressure"}.Contains(controller))
                throw new InvalidDataException("Unknown controller");
            layer = GetComponent<ValleyVehicles>();
            Live=false;
            early.Clear();
            var raw = Vault.Bytes(controller+".ktdt");
            using var hash = SHA256.Create();
            if (raw.Length < 44 || !hash.ComputeHash(raw,0,raw.Length-32).SequenceEqual(raw.Skip(raw.Length-32)))
                throw new InvalidDataException("Replay checksum mismatch");
            using var reader = new BinaryReader(new MemoryStream(raw,0,raw.Length-32));
            if (new string(reader.ReadChars(4)) != "KTDT" || reader.ReadInt32()!=1)
                throw new InvalidDataException("Invalid replay version");
            var meta = ReadBlock(reader);
            signalNames=meta["signals"].ToObject<string[]>();
            if ((string)meta["controller"]!=controller || (double)meta["origin"][0]!=334488.94 ||
                (double)meta["origin"][1]!=3066643.29) throw new InvalidDataException("Wrong frame of reference");
            Description=(string)meta["demand"] ?? "";
            prepared = -1;
            tours.Clear();
            paths.Clear();
            frames.Clear();
            lookup.Clear();
            Moment=-1;
            Current = -1;
            for(int i=0;i<(int)meta["frames"];i++)
            {
                double time = reader.ReadDouble();
                int count = reader.ReadInt32();
                var signals = ReadBlock(reader);
                var vehicles = new List<VehicleState>();
                for(int j=0;j<count;j++)
                    vehicles.Add(new VehicleState {
                        Id = reader.ReadUInt32().ToString(), TypeId = (string)meta["types"][(int)reader.ReadByte()],
                        EastingM = 334488.94+reader.ReadSingle(), NorthingM = 3066643.29+reader.ReadSingle(),
                        HeadingDeg = reader.ReadSingle(), SpeedMps = reader.ReadSingle()
                    });
                frames.Add((time, signals, vehicles));
            }
            if (frames.Count==0 || reader.BaseStream.Position!=reader.BaseStream.Length)
                throw new InvalidDataException("Frame count mismatch");
            Show(0);
        }

        // Traffic that arrives while it is drawn, one frame a second. The clock stays some seconds behind the newest
        // frame, so that drivers can look ahead.
        public bool Live { get; private set; }
        const int Behind=8;
        readonly List<List<VehicleState>> early=new();

        public void Push(List<VehicleState> vehicles)
        {
            if(!Live)
            {
                early.Add(vehicles);
                if(early.Count<=Behind) return;
                frames.Clear();
                foreach(var list in early) frames.Add((frames.Count,null,list));
                early.Clear();
                lookup.Clear();
                tours.Clear();
                paths.Clear();
                prepared=-1;
                Moment=Current=-1;
                Signals=null;
                Live=true;
                return;
            }
            frames.Add((frames.Count,null,vehicles));
            int old=Current-20;
            if(old>=0) frames[old]=(old,null,new List<VehicleState>());
        }

        public float LiveClock(float clock,float dt)
        {
            float newest=frames.Count-1, aim=newest-Behind+1;
            if(clock<aim-12 || clock>newest) return Mathf.Max(0,aim);  // the tab was asleep
            return Mathf.Min(newest-1.05f,clock+dt*(1+Mathf.Clamp((aim-clock)*.03f,-.1f,.1f)));
        }

        public void Show(int index)
        {
            if (index==Current) return;
            var frame = frames[index];
            Current=index;
            Signals = frame.signals;
            layer.SetVehicles(frame.vehicles);
        }

        // Clock of the last drawn sample, in frames, and the vehicles drawn for it.
        public float Moment { get; private set; } = -1;
        public List<VehicleState> Shown => prepared==Current ? blended : frames[Current].vehicles;
        public static Vector3 Local(VehicleState v) =>
            new((float)(v.EastingM-334488.94),0,(float)(v.NorthingM-3066643.29));

        // The point on a vehicle's recorded route this far from where it is now, up to eight seconds ahead.
        // A vehicle that stops sooner gives its last position. Null when it is about to leave the recording.
        public Vector3? Ahead(VehicleState now,Vector3 from,float distance)
        {
            Vector3 a=Local(now);
            Vector3? last=null;
            float Far(Vector3 p) => new Vector2(p.x-from.x,p.z-from.z).magnitude;
            int start=Mathf.FloorToInt(Moment)+1;
            for(int i=start;i<Mathf.Min(start+8,frames.Count);i++)
            {
                var v=Find(i,now.Id);
                if(v==null) break;
                var b=Local(v);
                if(Far(b)>=distance)
                {
                    float near=0, far=1;
                    for(int k=0;k<8;k++)
                    {
                        float half=(near+far)/2;
                        if(Far(Vector3.Lerp(a,b,half))<distance) near=half; else far=half;
                    }
                    return Vector3.Lerp(a,b,far);
                }
                last=a=b;
            }
            return last;
        }

        // Road covered and speed reached some seconds from now, measured along the recorded route.
        // False when the recording does not hold them.
        public bool Later(VehicleState now,float seconds,out float distance,out float speed)
        {
            float time=Moment+seconds;
            int i=Mathf.FloorToInt(time);
            distance=speed=0;
            if(i+1>=frames.Count) return false;
            var a=Find(i,now.Id);
            var b=Find(i+1,now.Id);
            if(a==null || b==null) return false;
            var p=Local(now);
            for(int k=Mathf.FloorToInt(Moment)+1;k<=i;k++)
            {
                var v=Find(k,now.Id);
                if(v==null) return false;
                distance+=Vector3.Distance(p,Local(v));
                p=Local(v);
            }
            distance+=Vector3.Distance(p,Vector3.Lerp(Local(a),Local(b),time-i));
            speed=Mathf.Lerp((float)a.SpeedMps,(float)b.SpeedMps,time-i);
            return true;
        }

        readonly Dictionary<int,Dictionary<string,VehicleState>> lookup=new();
        VehicleState Find(int frame,string id)
        {
            if(!lookup.TryGetValue(frame,out var index))
            {
                if(lookup.Count>16) lookup.Clear();
                index=new Dictionary<string,VehicleState>();
                foreach(var v in frames[frame].vehicles) index[v.Id]=v;
                lookup.Add(frame,index);
            }
            return index.TryGetValue(id,out var found) ? found : null;
        }

        // Display only. Do not interpolate IDs across departures, removals or loop boundaries.
        public void Sample(float clock)
        {
            Moment=clock;
            int index = (int)clock;
            if (index+1 >= frames.Count)
            {
                if(index==Current) layer.SetVehicles(frames[index].vehicles);
                else Show(index);
                return;
            }
            var current = frames[index];
            if (prepared != index)
            {
                following.Clear();
                foreach (var v in frames[index+1].vehicles) following.Add(v.Id,v);
                while (blended.Count < current.vehicles.Count) blended.Add(new VehicleState());
                if (blended.Count > current.vehicles.Count)
                    blended.RemoveRange(current.vehicles.Count,blended.Count-current.vehicles.Count);
                prepared=index;
            }
            float t=clock-index;
            for (int i=0;i<blended.Count;i++)
            {
                var a=current.vehicles[i];
                if (!following.TryGetValue(a.Id,out var b)) b=a;
                var v=blended[i];
                v.Id=a.Id; v.TypeId=a.TypeId;
                v.EastingM=a.EastingM+(b.EastingM-a.EastingM)*t;
                v.NorthingM=a.NorthingM+(b.NorthingM-a.NorthingM)*t;
                v.SpeedMps=a.SpeedMps+(b.SpeedMps-a.SpeedMps)*t;
                v.HeadingDeg=Mathf.LerpAngle((float)a.HeadingDeg,(float)b.HeadingDeg,t);
            }
            Signals=current.signals;
            Current=index;
            layer.SetVehicles(blended);
        }

        void Start()
        {
            if (GetComponent<TrafficTwinReceiver>().enabled) { enabled=false; return; }
            Load();
            start = Time.timeAsDouble;
        }

        void Update()
        {
            if (manual) return;
            double time = frames[0].time+(Time.timeAsDouble-start)*rate;
            while(Current+1<frames.Count && time>=frames[Current+1].time) Show(Current+1);
        }
    }
}
