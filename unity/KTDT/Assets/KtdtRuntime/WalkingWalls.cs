using System.Collections.Generic;
using UnityEngine;

namespace TrafficTwin.Client
{
    // Local planar wall cache for walking. No collider uploads for distant building tiles.
    public sealed partial class ValleyBuildings
    {
        readonly List<(Vector2 a,Vector2 b)> barriers=new();
        Vector2 centre=new(100000,100000);

        void Refresh(Vector2 start)
        {
            if((centre-start).sqrMagnitude<24*24) return;
            centre=start;
            barriers.Clear();
            var bounds=explorer.bounds;
            int col=Mathf.FloorToInt((start.x-bounds.xMin)/Size);
            int row=Mathf.FloorToInt((bounds.yMax-start.y)/Size);
            for(int j=Mathf.Max(0,row-1);j<=Mathf.Min(Rows-1,row+1);j++)
                for(int i=Mathf.Max(0,col-1);i<=Mathf.Min(Columns-1,col+1);i++)
                {
                    if(!index.TryGetValue(j*Columns+i,out var tile) || !Vault.Ready(reader,tile.offset)) continue;
                    reader.BaseStream.Position=tile.offset;
                    for(int k=0;k<tile.walls;k++)
                    {
                        var a=new Vector2(reader.ReadSingle(),reader.ReadSingle());
                        var b=new Vector2(reader.ReadSingle(),reader.ReadSingle());
                        reader.BaseStream.Position+=16; // base heights, roof and style
                        if(Mathf.Min(a.x,b.x)>start.x+40 || Mathf.Max(a.x,b.x)<start.x-40 ||
                           Mathf.Min(a.y,b.y)>start.y+40 || Mathf.Max(a.y,b.y)<start.y-40) continue;
                        if(ValleyLandmarks.Replaced(a.x,a.y) && ValleyLandmarks.Replaced(b.x,b.y)) continue;
                        barriers.Add((a,b));
                    }
                }
        }

        public static Vector2 Slide(Vector2 position,Vector2 next,Vector2 a,Vector2 b)
        {
            const float radius=.38f;
            Vector2 wall=b-a;
            float len2=wall.sqrMagnitude;
            if(len2<.0001f) return next;
            Vector2 nearest=a+wall*Mathf.Clamp01(Vector2.Dot(next-a,wall)/len2);
            Vector2 delta=next-nearest;
            if(delta.sqrMagnitude>=radius*radius) return next;
            if(Vector2.Dot(delta,position-nearest)<=0) return position;
            return nearest+delta.normalized*radius;
        }

        public Vector3 Walk(Vector3 from,Vector3 target)
        {
            var position=new Vector2(from.x,from.z);
            Refresh(position);
            Vector2 motion=Vector2.ClampMagnitude(new Vector2(target.x,target.z)-position,1);
            int steps=Mathf.Max(1,Mathf.CeilToInt(motion.magnitude/.15f));
            for(int i=0;i<steps;i++)
            {
                var next=position+motion/steps;
                foreach(var (a,b) in barriers) next=Slide(position,next,a,b);
                next=Exclude(next,ValleyLandmarks.Stupa,43);
                next=Exclude(next,ValleyLandmarks.Tower,10);
                position=next;
            }
            return new Vector3(position.x,target.y,position.y);
        }

        static Vector2 Exclude(Vector2 p,Vector2 center,float radius)
        {
            Vector2 delta=p-center;
            if(delta.sqrMagnitude>=radius*radius) return p;
            return center+(delta.sqrMagnitude>.001f ? delta.normalized : Vector2.right)*radius;
        }
    }
}
