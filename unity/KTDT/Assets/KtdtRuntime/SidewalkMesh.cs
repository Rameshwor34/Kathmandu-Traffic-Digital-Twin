using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;

namespace TrafficTwin.Client
{
    // The first two vertices are the carriageway edge of each 1.4 m sidewalk ribbon.
    internal static class SidewalkMesh
    {
        public static Mesh Build(Vector3[] ribbon,System.Func<Vector3,Vector3,bool> skip)
        {
            var v=new List<Vector3>();
            var normals=new List<Vector3>();
            var uv=new List<Vector2>();
            var faces=new[]{new List<int>(),new List<int>(),new List<int>()};
            float phase=0;
            void Panel(int material,Vector3 a,Vector3 b,Vector3 c,Vector3 d,Vector3 normal)
            {
                int k=v.Count;
                v.Add(a); v.Add(b); v.Add(c); v.Add(d);
                for(int i=0;i<4;i++) normals.Add(normal);
                if(material==0)
                {
                    // Keep paving courses perpendicular to the path, even around bends.
                    float length=((b-a).magnitude+(d-c).magnitude)*.5f;
                    float end=phase+length/2.56f;
                    uv.Add(new Vector2(0,phase)); uv.Add(new Vector2(0,end));
                    uv.Add(new Vector2(1,phase)); uv.Add(new Vector2(1,end));
                    phase=Mathf.Repeat(end,1);
                }
                else
                    foreach(var p in new[]{a,b,c,d}) uv.Add(new Vector2(p.x,p.z)*.25f);
                var f=faces[material];
                f.Add(k); f.Add(k+1); f.Add(k+2);
                f.Add(k+2); f.Add(k+1); f.Add(k+3);
            }
            var up=Vector3.up;
            for(int i=0;i<ribbon.Length;i+=4)
            {
                var a=ribbon[i]; var b=ribbon[i+1];
                var c=ribbon[i+2]; var d=ribbon[i+3];
                if(skip((a+d)*.5f,b-a)) continue;
                if(i==0 || (a-ribbon[i-3]).sqrMagnitude>.001f || (c-ribbon[i-1]).sqrMagnitude>.001f)
                    phase=0;
                var outward=Vector3.ProjectOnPlane(c-a,up).normalized;
                var left=Vector3.Lerp(a,c,.12f);
                var right=Vector3.Lerp(b,d,.12f);
                Panel(0,left,right,c,d,up);
                Panel(1,a,b,left,right,up);
                Panel(1,a,b,a-up*.21f,b-up*.21f,-outward);
                Panel(1,c,d,c-up*.42f,d-up*.42f,outward);
                if(i==0 || (a-ribbon[i-3]).sqrMagnitude>.001f)
                    Panel(1,a,c,a-up*.42f,c-up*.42f,(a-b).normalized);
                if(i+4==ribbon.Length || (b-ribbon[i+4]).sqrMagnitude>.001f)
                    Panel(1,b,d,b-up*.42f,d-up*.42f,(b-a).normalized);
                // Occasional inset iron grates, kept within the sidewalk width.
                if((b-a).sqrMagnitude<4 || Mathf.Abs(Mathf.FloorToInt(a.x*7+a.z*11))%6!=0) continue;
                float reach=.34f/Vector3.Distance(a,b);
                Vector3 At(float t,float w,float height) =>
                    Vector3.Lerp(Vector3.Lerp(a,b,t),Vector3.Lerp(c,d,t),w)+up*height;
                float lo=.5f-reach,hi=.5f+reach;
                Panel(2,At(lo,.13f,.014f),At(hi,.13f,.014f),At(lo,.4f,.014f),At(hi,.4f,.014f),up);
                for(int j=0;j<=9;j++)
                {
                    float t=lo+j*reach*.21f;
                    Panel(1,At(t,.14f,.022f),At(t+reach*.08f,.14f,.022f),
                        At(t,.39f,.022f),At(t+reach*.08f,.39f,.022f),up);
                }
            }
            var mesh=new Mesh{name="Sidewalks and drains",indexFormat=IndexFormat.UInt32};
            mesh.SetVertices(v);
            mesh.SetNormals(normals);
            mesh.SetUVs(0,uv);
            mesh.subMeshCount=faces.Length;
            for(int i=0;i<faces.Length;i++) mesh.SetTriangles(faces[i],i);
            mesh.UploadMeshData(true);
            return mesh;
        }
    }
}
