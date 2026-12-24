using System.Collections.Generic;
using UnityEngine;

namespace TrafficTwin.Client
{
    // Local centres of the mapped structures in the pinned building inventory.
    public sealed class ValleyLandmarks : MonoBehaviour
    {
        public static readonly Vector2 Stupa=new(4031.2f,780.6f), Tower=new(-911.1f,-1472.5f), Swayambhu=new(-3036.6f,150.9f);
        public static bool Replaced(float x,float z)
        {
            float dx=x-Stupa.x,dz=z-Stupa.y;
            return Mathf.Abs(dx)<43.7f && Mathf.Abs(dz)<43.1f && dx*dx+dz*dz<49*49
                || (x-Tower.x)*(x-Tower.x)+(z-Tower.y)*(z-Tower.y)<8*8
                || (x-Swayambhu.x)*(x-Swayambhu.x)+(z-Swayambhu.y)*(z-Swayambhu.y)<14*14;
        }

        readonly List<Material> palette=new();
        readonly Dictionary<(Mesh,int),List<Matrix4x4>> parts=new();
        Mesh box, cylinder, ball;
        Vector3 origin;
        Quaternion angle;
        float scale=1;
        const int White=0,Gold=1,Ink=2,Red=3,Blue=4,Green=5,Stone=6;

        public void Build(ValleyNature nature)
        {
            box=nature.models.cube;
            cylinder=nature.models.cylinder;
            ball=nature.models.sphere;
            foreach(string hex in new[]{"F8F3DE","ECA735","272535","BD392B","2757AA","238460","AF9478"})
            {
                ColorUtility.TryParseHtmlString("#"+hex,out var tint);
                var mat=new Material(nature.models.paint){color=tint,enableInstancing=true};
                mat.SetFloat("_Smoothness",hex=="ECA735" ? .52f : .09f);
                palette.Add(mat);
            }
            origin=new Vector3(Stupa.x,nature.world.Height(Stupa.x,Stupa.y),Stupa.y);
            Boudhanath();
            origin=new Vector3(Tower.x,nature.world.Height(Tower.x,Tower.y),Tower.y);
            Dharahara();
            // The dome is 26.7 m across in the map. The profile is Boudhanath's, scaled to it.
            scale=26.7f/42;
            origin=new Vector3(Swayambhu.x,nature.world.Height(Swayambhu.x,Swayambhu.y)-5.5f*scale,Swayambhu.y);
            Dome(false);
        }

        void Part(Mesh mesh,int color,Vector3 p,Vector3 size,float roll=0)
        {
            var key=(mesh,color);
            if(!parts.TryGetValue(key,out var group)) parts.Add(key,group=new());
            var bounds=mesh.bounds.size;
            var stretch=new Vector3(size.x/bounds.x,size.y/bounds.y,size.z/bounds.z)*scale;
            group.Add(Matrix4x4.TRS(origin+angle*p*scale,angle*Quaternion.Euler(0,0,roll),stretch));
        }

        void Drum(int color,float y,float diameter,float height) =>
            Part(cylinder,color,new(0,y,0),new(diameter,height,diameter));

        void Boudhanath()
        {
            angle=Quaternion.identity;
            for(int i=0;i<4;i++)
            {
                float w=67-6*i;
                float y=i*1.65f;
                Part(box,White,new(0,y-1.6f,0),new(w,5,w));
                for(int j=0;j<4;j++)
                {
                    angle=Quaternion.Euler(0,90*j,0);
                    Part(box,White,new(0,y-1.6f,w/2+4),new(23-i*3,5,9));
                    Part(box,Stone,new(0,y+.65f,w/2+8.55f),new(23-i*3,.22f,.18f));
                }
            }
            Dome(true);
        }

        void Dome(bool flags)
        {
            angle=Quaternion.identity;
            Drum(Stone,6,46,1);
            Drum(White,7,45,1.4f);
            Part(ball,White,new(0,7,0),new(42,30,42));
            Drum(Gold,21,15,.8f);
            Part(box,Gold,new(0,24,0),new(11,6,11));
            for(int j=0;j<4;j++)
            {
                angle=Quaternion.Euler(0,j*90,0);
                Part(box,Red,new(0,26.9f,0),new(12,.42f,12));
                for(int s=-1;s<=1;s+=2)
                {
                    Part(ball,Ink,new(s*2.63f,24.3f,5.51f),new(4.2f,1.94f,.26f),s*9);
                    Part(ball,White,new(s*2.63f,24.3f,5.60f),new(3.8f,1.56f,.22f),s*9);
                    Part(ball,Ink,new(s*2.44f,24.3f,5.72f),new(1.35f,1.35f,.22f));
                    Part(box,Blue,new(s*2.52f,25.65f,5.56f),new(4.6f,.34f,.18f),s*7);
                }
                Part(ball,Red,new(0,25.6f,5.6f),new(.68f,.68f,.22f));
                Part(box,Blue,new(0,23.15f,5.6f),new(.28f,1.4f,.2f),-23);
                Part(box,Blue,new(.15f,22.45f,5.6f),new(.28f,1.14f,.2f),42);
            }
            for(int i=0;i<13;i++)
            {
                Drum(Gold,27.5f+i*.85f,10-i*.65f,.86f);
                Drum(Red,27.15f+i*.85f,10.2f-i*.65f,.12f);
            }
            Drum(Gold,38.6f,5,.58f);
            Part(ball,Gold,new(0,39.3f,0),new(2,2,2));
            Drum(Gold,40.7f,.35f,2);
            if(!flags) return;
            for(int j=0;j<20;j++)
            {
                angle=Quaternion.Euler(0,j*18,0);
                for(int i=0;i<37;i++)
                {
                    float t=(i+.5f)/37;
                    float y=38-32*t-4*Mathf.Sin(t*Mathf.PI);
                    Part(box,(i+j)%6,new(0,y,1+31*t),new(.13f,1.12f,.78f));
                }
            }
        }

        void Dharahara()
        {
            angle=Quaternion.identity;
            Drum(Stone,0,20,3);
            Drum(White,2,18,2);
            for(int i=0;i<10;i++)
            {
                float d=15.6f-i*.47f, y=3+5.2f*i;
                Drum(White,y+2.6f,d,5.22f);
                Drum(Stone,y,d+.44f,.38f);
                Drum(White,y+.32f,d+.64f,.32f);
                for(int j=0;j<12;j++)
                {
                    angle=Quaternion.Euler(0,j*30,0);
                    Part(box,Ink,new(0,y+2.54f,d*.496f),new(1.1f,1.92f,.27f));
                    Part(ball,Ink,new(0,y+3.49f,d*.496f),new(1.1f,1.12f,.32f));
                    Part(box,Stone,new(0,y+1.54f,d*.50f),new(1.53f,.16f,.36f));
                }
            }
            Drum(Stone,55,15,.6f);
            Drum(White,55.6f,17,.62f);
            Drum(Ink,58,10,5);
            Drum(White,60.4f,15,1);
            for(int j=0;j<32;j++)
            {
                angle=Quaternion.Euler(0,j*11.25f,0);
                Part(box,White,new(0,58,6.8f),new(.38f,4.6f,.4f));
                Part(box,Ink,new(0,56.6f,8.1f),new(1.63f,.15f,.14f));
                Part(box,Ink,new(0,56,8.1f),new(.09f,1.3f,.09f));
            }
            Drum(White,61.5f,11,2);
            Part(ball,White,new(0,62,0),new(10,10,10));
            Drum(Gold,67,3,.65f);
            Drum(Gold,69,.38f,4);
            Part(ball,Gold,new(0,68,0),Vector3.one*1.5f);
        }

        void LateUpdate()
        {
            foreach(var group in parts)
                Graphics.DrawMeshInstanced(group.Key.Item1,0,palette[group.Key.Item2],group.Value);
        }

        void OnDestroy()
        {
            foreach(var m in palette) Destroy(m);
        }
    }
}
