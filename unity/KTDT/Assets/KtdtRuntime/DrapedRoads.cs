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
        List<int> roadIndices;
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
            int cut=Vertex((float)(p.x+((double)q.x-p.x)*t),(float)(p.z+((double)q.z-p.z)*t),lift);
            roadUV[cut]=Vector2.Lerp(roadUV[a],roadUV[b],(float)t);
            return cut;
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
            roadPoints.Clear(); roadUV.Clear(); roadNormals.Clear();
            batchFinishes.Clear();
            foreach(var faces in surfaceFaces) faces.Clear();
            Vector2 previous=Vector2.positiveInfinity;
            float run=0;
            for(int n=0;n<count;n++)
            {
                roadIndices=surfaceFaces[lift<.24f ? surfaces[surfaceOffsets[id]+n] : 0];
                int i=roadPoints.Count;
                for(int j=0;j<4;j++) Vertex(reader.ReadSingle(),reader.ReadSingle(),lift);
                if(lift<.24f)
                {
                    Vector2 a=roadUV[i]*4,b=roadUV[i+1]*4,c=roadUV[i+2]*4,d=roadUV[i+3]*4;
                    // Junction fans have two equal radii and a short outer chord.
                    bool fan=Mathf.Abs((b-a).sqrMagnitude-(c-a).sqrMagnitude)<.025f &&
                             Mathf.Abs((b-a).sqrMagnitude-(d-a).sqrMagnitude)<.025f;
                    if(fan)
                    {
                        for(int j=i;j<i+4;j++)
                            roadUV[j]=new Vector2(.49f+.015f*Mathf.Sin(roadUV[j].x),roadUV[j].y);
                    }
                    else
                    {
                        var start=(a+c)*.5f;
                        var end=(b+d)*.5f;
                        if((previous-start).sqrMagnitude>.01f) run=Mathf.Repeat(start.x+start.y,.97f);
                        float next=run+Vector2.Distance(start,end)/12;
                        roadUV[i]=new Vector2(0,run); roadUV[i+1]=new Vector2(0,next);
                        roadUV[i+2]=new Vector2(1,run); roadUV[i+3]=new Vector2(1,next);
                        previous=end;
                        run=Mathf.Repeat(next,1);
                    }
                }
#if UNITY_EDITOR
                var mid=(roadPoints[i]+roadPoints[i+1]+roadPoints[i+2])/3;
                if(mid.y<Height(mid.x,mid.z)) BuriedBefore++;
                mid=(roadPoints[i+2]+roadPoints[i+1]+roadPoints[i+3])/3;
                if(mid.y<Height(mid.x,mid.z)) BuriedBefore++;
#endif
                // The strip that the map runs along the ground below its own bridge.
                var middle=(roadPoints[i]+roadPoints[i+1]+roadPoints[i+2]+roadPoints[i+3])*.25f;
                var course=roadPoints[i+1]+roadPoints[i+3]-roadPoints[i]-roadPoints[i+2];
                if(Raised(middle.x,middle.z,3,new Vector2(course.x,course.z))) continue;
                Drape(i,i+1,i+2,lift);
                Drape(i+2,i+1,i+3,lift);
            }
            var mesh=new Mesh {name=$"Streets {id}",indexFormat=IndexFormat.UInt32};
            mesh.SetVertices(roadPoints);
            mesh.SetNormals(roadNormals);
            mesh.SetUVs(0,roadUV);
            for(int k=0;k<surfaceFaces.Length;k++)
                if(surfaceFaces[k].Count>0)
                    batchFinishes.Add(lift<.24f ? surfaceMaterials[k] : roadMaterials[2]);
            mesh.subMeshCount=batchFinishes.Count;
            int part=0;
            foreach(var faces in surfaceFaces)
                if(faces.Count>0) mesh.SetTriangles(faces,part++);
            mesh.UploadMeshData(true);
            return mesh;
        }
    }
}
