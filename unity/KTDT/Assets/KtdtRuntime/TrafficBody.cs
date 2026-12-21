using System.Collections.Generic;
using UnityEngine;

namespace TrafficTwin.Client
{
    // Horizontal sections, in metres from the axle centreline.
    internal static class TrafficBody
    {
        public static Mesh Shell(string label,params (float y,float halfWidth,float rear,float front)[] sections)
        {
            var vertices=new List<Vector3>();
            var indices=new List<int>();
            void Triangle(Vector3 a,Vector3 b,Vector3 c)
            {
                int k=vertices.Count;
                vertices.Add(a); vertices.Add(b); vertices.Add(c);
                indices.Add(k); indices.Add(k+1); indices.Add(k+2);
            }
            Vector3[] last=null;
            foreach(var (y,w,r,f) in sections)
            {
                Vector3[] ring={
                    new(-w+.14f,y,r),new(w-.14f,y,r),new(w,y,r+.19f),new(w,y,f-.19f),
                    new(w-.14f,y,f),new(-w+.14f,y,f),new(-w,y,f-.19f),new(-w,y,r+.19f)
                };
                if(last==null)
                {
                    for(int j=1;j<7;j++) Triangle(ring[0],ring[j],ring[j+1]);
                }
                else
                {
                    for(int j=0;j<8;j++)
                    {
                        int next=(j+1)%8;
                        Triangle(last[j],ring[j],last[next]);
                        Triangle(last[next],ring[j],ring[next]);
                    }
                }
                last=ring;
            }
            for(int j=1;j<7;j++) Triangle(last[0],last[j+1],last[j]);
            var mesh=new Mesh{name=label,vertices=vertices.ToArray(),triangles=indices.ToArray()};
            mesh.RecalculateNormals();
            mesh.UploadMeshData(true);
            return mesh;
        }
    }
}
