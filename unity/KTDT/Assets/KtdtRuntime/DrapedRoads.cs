using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;

namespace TrafficTwin.Client
{
    public sealed partial class RegionalWorld
    {
        // TerrainPatch changes plane at integer grid eastings, northings and u+v diagonals.
        // Split before sampling so the road never interpolates straight across a ridge.
        readonly List<Vector3> roadPoints=new();
        readonly List<int> roadIndices=new();
        readonly List<Vector2> roadUV=new();
        readonly List<Vector3> roadNormals=new();
        public long RoadSamples {get;private set;}
        public long BuriedBefore {get;private set;}
        public float MaxRoadError {get;private set;}

        double Grid(Vector3 p,int axis)
        {
            double x=(double)p.x-west, south=(double)north-p.z;
            return axis==0 ? x : axis==1 ? south : x+south;
        }

        int Vertex(float x,float z,float lift)
        {
            int index=roadPoints.Count;
            roadPoints.Add(new Vector3(x,Height(x,z)+lift,z));
            roadUV.Add(new Vector2(x,z)*.25f);
            roadNormals.Add(Vector3.up);
            return index;
        }

        int Cut(int a,int b,double da,double db,float lift)
        {
            if(Math.Abs(da)<.002) return a;
            if(Math.Abs(db)<.002) return b;
            var p=roadPoints[a];
            var q=roadPoints[b];
            double t=da/(da-db);
            return Vertex((float)(p.x+((double)q.x-p.x)*t),(float)(p.z+((double)q.z-p.z)*t),lift);
        }

        void Drape(int a,int b,int c,float lift,int axis=0)
        {
            if(a==b || b==c || a==c) return;
            var p=roadPoints[a]; var q=roadPoints[b]; var r=roadPoints[c];
            for(;axis<3;axis++)
            {
                double x=Grid(p,axis),y=Grid(q,axis),z=Grid(r,axis);
                double lo=Math.Min(x,Math.Min(y,z)), hi=Math.Max(x,Math.Max(y,z));
                double first=Math.Floor((lo+.003)/Step)+1;
                double last=Math.Ceiling((hi-.003)/Step)-1;
                if(first>last) continue;
                double line=Math.Floor((first+last)*.5)*Step;
                x-=line; y-=line; z-=line;
                // Rotate the isolated vertex to the front, preserving winding.
                if((x<0)==(y<0)) { (a,b,c)=(c,a,b); (x,y,z)=(z,x,y); }
                else if((x<0)==(z<0)) { (a,b,c)=(b,c,a); (x,y,z)=(y,z,x); }
                int u=Cut(a,b,x,y,lift),v=Cut(a,c,x,z,lift);
                int next=first==last ? axis+1 : axis;
                Drape(a,u,v,lift,next);
                Drape(u,b,c,lift,next);
                Drape(u,c,v,lift,next);
                return;
            }
            roadIndices.Add(a); roadIndices.Add(b); roadIndices.Add(c);
#if UNITY_EDITOR
            var mid=(p+q+r)/3;
            MaxRoadError=Mathf.Max(MaxRoadError,Mathf.Abs(mid.y-Height(mid.x,mid.z)-lift));
            RoadSamples++;
#endif
        }

        Mesh RoadMesh(int id,int count,float lift)
        {
            roadPoints.Clear(); roadIndices.Clear(); roadUV.Clear(); roadNormals.Clear();
            for(int n=0;n<count;n++)
            {
                int i=roadPoints.Count;
                for(int j=0;j<4;j++) Vertex(reader.ReadSingle(),reader.ReadSingle(),lift);
#if UNITY_EDITOR
                var mid=(roadPoints[i]+roadPoints[i+1]+roadPoints[i+2])/3;
                if(mid.y<Height(mid.x,mid.z)) BuriedBefore++;
                mid=(roadPoints[i+2]+roadPoints[i+1]+roadPoints[i+3])/3;
                if(mid.y<Height(mid.x,mid.z)) BuriedBefore++;
#endif
                Drape(i,i+1,i+2,lift);
                Drape(i+2,i+1,i+3,lift);
            }
            var mesh=new Mesh {name=$"Streets {id}",indexFormat=IndexFormat.UInt32};
            mesh.SetVertices(roadPoints);
            mesh.SetNormals(roadNormals);
            mesh.SetUVs(0,roadUV);
            mesh.SetTriangles(roadIndices,0);
            mesh.UploadMeshData(true);
            return mesh;
        }
    }
}
