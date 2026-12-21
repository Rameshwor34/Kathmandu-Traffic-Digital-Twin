using System.Collections.Generic;
using UnityEngine;

namespace TrafficTwin.Client
{
    public sealed partial class StreetDetails
    {
        int foliageMesh;
        public int DetailedTrees {get;private set;}

        // A reusable spray of folded leaf pairs. Duplicate the backs for shaded undersides.
        static Mesh Spray()
        {
            var points=new List<Vector3>();
            var faces=new List<int>();
            var random=new System.Random(470);
            float Rand() => (float)random.NextDouble();
            for(int i=0;i<120;i++)
            {
                float theta=i*2.399963f;
                var dir=new Vector3(Mathf.Cos(theta),0,Mathf.Sin(theta));
                var side=Vector3.Cross(dir,Vector3.up);
                float radius=.48f*Mathf.Sqrt(Rand());
                float height=(Rand()-.45f)*.58f-.53f*radius*radius;
                var stem=dir*radius+Vector3.up*height;
                float length=.16f+.12f*Rand();
                for(int sign=-1;sign<=1;sign+=2)
                {
                    var axis=(dir+side*(.75f*sign)+Vector3.up*(Rand()-.6f)).normalized;
                    var edge=Vector3.Cross(axis,Vector3.up).normalized*(length*.27f);
                    var centre=stem+axis*(length*.46f);
                    var tip=stem+axis*length-Vector3.up*.055f;
                    for(int face=-1;face<=1;face+=2)
                    {
                        int k=points.Count;
                        points.Add(stem); points.Add(centre+edge*face);
                        points.Add(tip); points.Add(centre-edge*face);
                        faces.Add(k); faces.Add(k+1); faces.Add(k+2);
                        faces.Add(k); faces.Add(k+2); faces.Add(k+3);
                    }
                }
            }
            var mesh=new Mesh {name="Street tree foliage",vertices=points.ToArray(),triangles=faces.ToArray()};
            mesh.RecalculateNormals();
            mesh.UploadMeshData(true);
            return mesh;
        }

        void Tree(Matrix4x4 pose,float size,int style,float distance2)
        {
            bool near=distance2<115*115;
            if(distance2>=270*270)
            {
                Part(pose,Wood,new(0,1.65f*size,0),new(.29f,1.95f*size,.29f),1);
                Part(pose,Leaf+style%4,new(0,4.35f*size,0),new Vector3(4,4.65f,3.85f)*size,2);
                return;
            }
            if(near) DetailedTrees++;
            if(foliageMesh==0) { foliageMesh=shapes.Count; shapes.Add(Spray()); }
            var basis=pose*Matrix4x4.Scale(Vector3.one*size);
            void Limb(Vector3 a,Vector3 b,float thickness)
            {
                var rotation=Quaternion.FromToRotation(Vector3.up,b-a);
                Part(basis*Matrix4x4.TRS((a+b)*.5f,rotation,Vector3.one),Wood,
                     Vector3.zero,new(thickness,(a-b).magnitude*.52f,thickness),1);
            }
            var elbow=new Vector3(.11f,2.1f,.04f);
            Limb(Vector3.down*.25f,elbow,.30f);
            Limb(elbow,new Vector3(0,4.78f,0),.17f);
            float breadth=style%3==0 ? .76f : 1;
            for(int i=0;i<12;i++)
            {
                float angle=style*1.71f+i*2.399963f;
                var dir=new Vector3(Mathf.Cos(angle),0,Mathf.Sin(angle));
                var start=Vector3.Lerp(elbow,new Vector3(0,4.7f,0),i/13f);
                var fork=start+dir*(.57f*breadth)+Vector3.up*.56f;
                var end=fork+dir*((.76f-i*.059f)*breadth)+Vector3.up*(.36f+.12f*(i%4));
                if(near)
                {
                    Limb(start,fork,.106f-i*.004f);
                    Limb(fork,end,.065f);
                }
                else Limb(start,end,.078f);
                int tint=Leaf+(style+i%3)%4;
                Part(basis,tint,end,new Vector3(1.35f,1.47f,1.34f)*breadth,2);
                if(!near) continue;
                var spray=basis*Matrix4x4.TRS(end,Quaternion.Euler(i%3*12,angle*Mathf.Rad2Deg,0),Vector3.one);
                Part(spray,tint,new(0,.16f,0),new(1.58f*breadth,1.86f,1.57f*breadth),foliageMesh);
            }
        }
    }
}
