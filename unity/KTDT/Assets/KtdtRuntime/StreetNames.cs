using System.Collections.Generic;
using System.IO;
using UnityEngine;

namespace TrafficTwin.Client
{
    public sealed partial class ValleyExplorer
    {
        const float NameRadius=24;
        readonly Dictionary<Vector2Int,List<(Vector2 start,Vector2 delta,string name)>> names=new();

        static Vector2Int NameCell(Vector2 point) => Vector2Int.FloorToInt(point/128);

        void ReadNames()
        {
            using var r=new BinaryReader(Vault.Open("Valley/street-names.bin"));
            if(new string(r.ReadChars(4))!="KTN1") throw new InvalidDataException("Street name format");
            int count=r.ReadInt32(), segments=r.ReadInt32();
            if(count<1 || count>100000 || segments<count || segments>2000000)
                throw new InvalidDataException("Street name counts");
            var labels=new string[count];
            for(int i=0;i<count;i++) labels[i]=r.ReadString();
            for(int i=0;i<segments;i++)
            {
                int id=r.ReadInt32();
                var a=new Vector2(r.ReadSingle(),r.ReadSingle());
                var b=new Vector2(r.ReadSingle(),r.ReadSingle());
                if(id<0 || id>=count || !(a.sqrMagnitude<2e9f && b.sqrMagnitude<2e9f &&
                    (b-a).sqrMagnitude>.001f && (b-a).sqrMagnitude<1e6f))
                    throw new InvalidDataException("Street name segment");
                // Expand the bounding box so even a point across a cell boundary needs one lookup.
                var lo=NameCell(Vector2.Min(a,b)-Vector2.one*NameRadius);
                var hi=NameCell(Vector2.Max(a,b)+Vector2.one*NameRadius);
                for(int x=lo.x;x<=hi.x;x++)
                    for(int y=lo.y;y<=hi.y;y++)
                    {
                        var key=new Vector2Int(x,y);
                        if(!names.TryGetValue(key,out var list)) names[key]=list=new();
                        list.Add((a,b-a,labels[id]));
                    }
            }
            if(r.BaseStream.Position!=r.BaseStream.Length) throw new InvalidDataException("Street name length");
        }

        public string NearbyRoad(Vector2 point)
        {
            if(!names.TryGetValue(NameCell(point),out var list)) return null;
            string result=null;
            float best=NameRadius*NameRadius;
            foreach(var s in list)
            {
                var diff=point-s.start;
                float t=Mathf.Clamp01(Vector2.Dot(diff,s.delta)/s.delta.sqrMagnitude);
                float d=(diff-t*s.delta).sqrMagnitude;
                if(d<best) { best=d; result=s.name; }
            }
            return result;
        }

        // Nearest point and direction of a named road, for placing a car on it.
        public bool NearestRoad(Vector2 point,out Vector2 on,out Vector2 along)
        {
            on=along=default;
            float best=float.PositiveInfinity;
            var centre=NameCell(point);
            for(int reach=1;reach<=8 && float.IsPositiveInfinity(best);reach*=2)
                for(int i=-reach;i<=reach;i++)
                    for(int j=-reach;j<=reach;j++)
                    {
                        if(!names.TryGetValue(centre+new Vector2Int(i,j),out var list)) continue;
                        foreach(var s in list)
                        {
                            float t=Mathf.Clamp01(Vector2.Dot(point-s.start,s.delta)/s.delta.sqrMagnitude);
                            var q=s.start+t*s.delta;
                            float d=(q-point).sqrMagnitude;
                            if(d<best) { best=d; on=q; along=s.delta.normalized; }
                        }
                    }
            return !float.IsPositiveInfinity(best);
        }

        internal string CurrentRoad()
        {
            if(!regional || MapOpen || clearance>=55) return null;
            var p=Following ? Traffic.TrackedPosition : transform.position;
            return NearbyRoad(new Vector2(p.x,p.z));
        }

        void RoadCaption(float height)
        {
            string name=CurrentRoad();
            if(name==null) return;
            var rect=new Rect(16,height-78,Mathf.Min(820,100+title.CalcSize(new GUIContent(name)).x),36);
            Block(rect,Ink);
            GUI.Label(new Rect(28,height-71,54,23),"NEAR",caption);
            GUI.Label(new Rect(85,height-74,rect.width-70,30),name,title);
        }
    }
}
