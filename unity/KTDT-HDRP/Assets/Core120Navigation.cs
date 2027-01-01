using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;

// Each graph state is a complete SUMO lane, including internal junction movements.
// Only real connection records can advance a journey. The free camera is independent.
public sealed class Core120Navigation
{
    struct Lane
    {
        public Vector2[] xy;
        public int[] next;
        public float length;
        public bool junction;
    }
    readonly Lane[] lanes;
    readonly float[] best;
    readonly int[] parent;
    public int Count=>lanes.Length;
    public Core120Navigation(string path)
    {
        using var r=new BinaryReader(File.OpenRead(path));
        if(new string(r.ReadChars(4))!="KTR2")throw new InvalidDataException("Navigation graph");
        int n=r.ReadInt32();
        if(n<1||n>1000000)throw new InvalidDataException("Navigation states");
        lanes=new Lane[n];best=new float[n];parent=new int[n];
        for(int i=0;i<n;i++)
        {
            ref var l=ref lanes[i];
            l.junction=r.ReadBoolean();
            l.xy=new Vector2[r.ReadUInt16()];l.next=new int[r.ReadUInt16()];
            if(l.xy.Length<2||l.next.Length<1)throw new InvalidDataException("Lane span");
            for(int j=0;j<l.xy.Length;j++)
            {
                l.xy[j]=new Vector2(r.ReadSingle(),r.ReadSingle());
                if(j>0)l.length+=Vector2.Distance(l.xy[j],l.xy[j-1]);
            }
            for(int j=0;j<l.next.Length;j++)
            {
                int id=r.ReadInt32();
                if(id<0||id>=n)throw new InvalidDataException("Lane successor");
                l.next[j]=id;
            }
        }
        if(r.BaseStream.Position!=r.BaseStream.Length)throw new InvalidDataException("Navigation length");
    }
    // Project a stop onto the interior of the nearest ordinary lane.
    struct Stop {public int id,segment;public Vector2 p;public float along;}
    Stop Nearest(Vector2 q)
    {
        float limit=float.MaxValue;
        Stop found=default;
        for(int i=0;i<lanes.Length;i++)
        {
            if(lanes[i].junction)continue;
            var a=lanes[i].xy;
            float d=0;
            for(int j=1;j<a.Length;j++)
            {
                var v=a[j]-a[j-1];
                float t=Mathf.Clamp01(Vector2.Dot(q-a[j-1],v)/Mathf.Max(1e-8f,v.sqrMagnitude));
                var p=a[j-1]+t*v;
                float r=(q-p).sqrMagnitude;
                float len=v.magnitude;
                if(r<limit){limit=r;found=new Stop{id=i,segment=j,p=p,along=d+t*len};}
                d+=len;
            }
        }
        return found;
    }
    public class Trip
    {
        public List<Vector2> points=new();
        public List<float> metres=new();
        public List<(float at,string text)> cues=new();
        public float Length=>metres.Count==0?0:metres[^1];
        public float startGap,endGap;
        public int links;
        public void Add(Vector2 p)
        {
            float d=points.Count==0?0:(points[^1]-p).magnitude;
            if(d<.002f&&points.Count!=0)return;
            metres.Add(Length+d);points.Add(p);
        }
        public Vector2 Sample(float d)
        {
            if(d<=0)return points[0];
            if(d>=Length)return points[^1];
            int i=metres.BinarySearch(d);
            if(i>=0)return points[i];
            i=~i;
            return Vector2.Lerp(points[i-1],points[i],(d-metres[i-1])/(metres[i]-metres[i-1]));
        }
        public float Heading(float d,float span=2)
        {
            var v=Sample(d+span)-Sample(d-span);
            return Mathf.Atan2(v.x,v.y)*Mathf.Rad2Deg;
        }
        public void Directions()
        {
            for(int i=1;i+1<points.Count;i++)
            {
                float d=metres[i];
                if(d<4||Length-d<5)continue;
                float turn=Mathf.DeltaAngle(Heading(d-5,4),Heading(d+5,4));
                if(Mathf.Abs(turn)<38||(cues.Count>0&&d-cues[^1].at<17))continue;
                cues.Add((d,Mathf.Abs(turn)>145?"U-turn":turn<0?"Turn left":"Turn right"));
            }
            cues.Add((Length,"End of ride"));
        }
    }
    public Trip Plan(Vector2 from,Vector2 to)
    {
        Stop start=Nearest(from),end=Nearest(to);
        var trip=new Trip{startGap=(from-start.p).magnitude,endGap=(end.p-to).magnitude};
        trip.Add(start.p);
        if(start.id==end.id&&end.along>=start.along)
        {
            for(int j=start.segment;j<end.segment;j++)trip.Add(lanes[start.id].xy[j]);
        }
        else
        {
            Array.Fill(best,float.PositiveInfinity);
            var open=new SortedSet<(float score,int id)>();
            // Seed successors so a destination behind the start on a one-way lane
            // requires an actual connected circuit.
            void Offer(int id,float cost,int via)
            {
                if(cost>=best[id])return;
                var p=lanes[id].xy[0];
                float h=(p-end.p).magnitude;
                if(!float.IsInfinity(best[id]))open.Remove((best[id]+h,id));
                best[id]=cost;parent[id]=via;open.Add((cost+h,id));
            }
            foreach(int next in lanes[start.id].next) Offer(next,0,-1);
            while(open.Count>0)
            {
                var top=open.Min;open.Remove(top);
                int id=top.id;
                if(id==end.id)break;
                foreach(int next in lanes[id].next)Offer(next,best[id]+lanes[id].length,id);
            }
            if(float.IsInfinity(best[end.id]))throw new InvalidDataException("No directed connection");
            var path=new Stack<int>();
            for(int id=parent[end.id];id>=0;id=parent[id])path.Push(id);
            trip.links=path.Count+1;
            for(int j=start.segment;j<lanes[start.id].xy.Length;j++)trip.Add(lanes[start.id].xy[j]);
            foreach(int id in path)foreach(var p in lanes[id].xy)trip.Add(p);
            for(int j=0;j<end.segment;j++)trip.Add(lanes[end.id].xy[j]);
        }
        trip.Add(end.p);
        trip.Directions();
        return trip;
    }
}
