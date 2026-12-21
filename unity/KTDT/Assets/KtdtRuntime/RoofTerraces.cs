using System.Collections.Generic;
using UnityEngine;

namespace TrafficTwin.Client
{
    public sealed partial class StreetDetails
    {
        readonly HashSet<Vector2Int> tankCells=new();
        public int Collectors {get;private set;}
        public int Stairwells {get;private set;}
        public int DryingLines {get;private set;}
        static Vector2Int Lot(float x,float z) => new(Mathf.FloorToInt(x/4),Mathf.FloorToInt(z/4));

        // Fit a conservative circular envelope wholly within one mapped roof triangle.
        public static bool TerraceCentre(Vector2 a,Vector2 b,Vector2 c,out Vector2 centre)
        {
            float u=(b-c).magnitude,v=(a-c).magnitude,w=(a-b).magnitude;
            float perimeter=u+v+w;
            var ab=b-a;
            var ac=c-a;
            float area2=Mathf.Abs(ab.x*ac.y-ab.y*ac.x);
            centre=default;
            if(perimeter<1 || area2<2.25f*perimeter) return false;
            centre=a+(ab*v+ac*w)/perimeter;
            return true;
        }

        public void Terrace(Vector2 a,Vector2 b,Vector2 c,float y,int style,Vector3 camera)
        {
            if(!TerraceCentre(a,b,c,out var centre)) return;
            var p=new Vector3(centre.x,y,centre.y);
            float distance=(camera-p).sqrMagnitude;
            if(distance>145*145 || ValleyLandmarks.Replaced(p.x,p.z)) return;
            var lot=Lot(p.x,p.z);
            for(int i=-1;i<=1;i++)
                for(int j=-1;j<=1;j++)
                    if(tankCells.Contains(new Vector2Int(lot.x+i,lot.y+j))) return;
            int seed=unchecked(lot.x*73856093 ^ lot.y*19349663 ^ style*83492791)&int.MaxValue;
            int kind=seed%11;
            if(kind>5) return;
            var pose=Matrix4x4.Translate(p);
            if(kind<=2)
            {
                Collectors++;
                // Tubes slope down to the south, with the insulated header on the high end.
                Part(pose,Iron,new(0,.68f,0),new(2.18f,.105f,2.04f),0,-29);
                Part(pose,Glass,new(0,.74f,0),new(2.05f,.045f,1.90f),0,-29);
                for(int s=-1;s<=1;s+=2)
                {
                    Part(pose,Iron,new(s*.91f,.62f,.85f),new(.075f,1.24f,.085f));
                    Part(pose,Iron,new(s*.91f,.095f,-.85f),new(.085f,.19f,.085f));
                    Part(pose,Iron,new(s*.91f,.065f,0),new(.085f,.13f,1.98f));
                }
                if(distance<65*65)
                    for(int i=-8;i<=8;i++)
                        Part(pose,11,new(i*.117f,.794f,-.04f),new(.078f,.048f,1.85f),0,-29);
                var header=pose*Matrix4x4.TRS(new(0,1.44f,.89f),Quaternion.Euler(0,0,90),Vector3.one);
                Part(header,22,Vector3.zero,new(.49f,1.12f,.49f),1);
                for(int s=-1;s<=1;s+=2) Part(header,Iron,new(0,s*1.08f,0),new(.52f,.055f,.52f),1);
            }
            else if(kind==3)
            {
                Stairwells++;
                pose*=Matrix4x4.Rotate(Quaternion.Euler(0,(seed%4)*90,0));
                Part(pose,24+style,new(0,1.14f,0),new(2.24f,2.28f,2.52f));
                Part(pose,22,new(0,2.33f,0),new(2.55f,.16f,2.88f));
                Part(pose,Dark,new(-.31f,1,1.27f),new(.97f,2,.065f));
                Part(pose,Wood,new(-.31f,.97f,1.31f),new(.84f,1.94f,.046f));
                Part(pose,Glass,new(.63f,1.57f,1.27f),new(.57f,.56f,.064f));
                Part(pose,Iron,new(-.02f,1,1.37f),new(.07f,.16f,.08f));
            }
            else
            {
                DryingLines++;
                pose*=Matrix4x4.Rotate(Quaternion.Euler(0,seed%180,0));
                for(int s=-1;s<=1;s+=2)
                {
                    Part(pose,Iron,new(1.63f*s,.88f,0),new(.055f,1.76f,.055f));
                    Part(pose,22,new(1.63f*s,.095f,0),new(.37f,.19f,.37f));
                }
                Part(pose,Dark,new(0,1.7f,0),new(3.26f,.023f,.023f));
                for(int j=0;j<4;j++)
                {
                    float length=.67f+((seed>>(j*3))&7)*.08f;
                    float x=(j-1.5f)*.76f;
                    Part(pose,Red+((style+j*3)%8),new(x,1.7f-length*.5f,0),new(.65f,length,.045f));
                    Part(pose,Cream,new(x,1.77f-length,0),new(.65f,.036f,.055f));
                }
            }
        }
    }
}
