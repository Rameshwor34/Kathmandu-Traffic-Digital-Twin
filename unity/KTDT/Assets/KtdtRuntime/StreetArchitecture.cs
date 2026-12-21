using UnityEngine;
using System.Collections.Generic;

namespace TrafficTwin.Client
{
    public sealed partial class StreetDetails
    {
        readonly List<(Vector3 point,Vector3 normal)> poles=new();
        public int Spans {get;private set;}
        public int Balconies {get;private set;}
        readonly Light[] lamps=new Light[8];
        public int Lit {get;private set;}

        void Illuminate(Vector3 camera,float darkness)
        {
            Lit=0;
            if(darkness>.02f && roads && poles.Count>0)
            {
                for(int i=0;i<lamps.Length && i<poles.Count;i++)
                {
                    var pole=poles[i];
                    if((pole.point-camera).sqrMagnitude>160*160) break;
                    if(!lamps[i])
                    {
                        var obj=new GameObject("Warm street light");
                        obj.transform.SetParent(transform,false);
                        var light=obj.AddComponent<Light>();
                        light.type=LightType.Spot;
                        light.range=21;
                        light.spotAngle=119;
                        light.innerSpotAngle=67;
                        light.shadows=LightShadows.None;
                        light.color=new Color(1,.73f,.43f);
                        lamps[i]=light;
                    }
                    lamps[i].transform.SetPositionAndRotation(pole.point+pole.normal*1.55f+Vector3.up*6.17f,
                        Quaternion.LookRotation(Vector3.down+pole.normal*.35f,pole.normal));
                    lamps[i].intensity=64*darkness;
                    lamps[i].enabled=true;
                    Lit++;
                }
            }
            for(int i=Lit;i<lamps.Length;i++) if(lamps[i]) lamps[i].enabled=false;
        }

        void Balcony(Matrix4x4 pose,float width,int style,bool close)
        {
            Balconies++;
            float span=Mathf.Min(4.1f,width-.4f);
            float edge=(span-.12f)*.5f;
            int trim=style%2==0 ? Cream : 22;
            Part(pose,trim,new(0,3.08f,.56f),new(span,.18f,1.16f));
            Part(pose,Iron,new(0,3.18f,.57f),new(span,.045f,1.15f));
            Part(pose,Dark,new(0,4.25f,.08f),new(1.45f,2.18f,.17f));
            for(int s=-1;s<=1;s+=2)
            {
                Part(pose,Glass,new(.34f*s,4.26f,.18f),new(.61f,2.03f,.06f));
                Part(pose,Dark,new(edge*s,3.71f,1.08f),new(.075f,1.08f,.075f));
                Part(pose,Dark,new(edge*s,4.23f,.54f),new(.075f,.075f,1.14f));
                Part(pose,trim,new(edge*s,2.83f,.4f),new(.17f,.24f,.88f),0,-20);
                if(close)
                    for(int i=1;i<6;i++) Part(pose,Iron,new(edge*s,3.68f,.18f*i),new(.033f,1.02f,.033f));
            }
            for(int j=0;j<=3;j++) Part(pose,Dark,new(0,3.33f+j*.30f,1.08f),new(span,.05f,.055f));
            for(float x=-edge+.2f;x<edge;x+=close ? .19f : .5f)
                Part(pose,Dark,new(x,3.71f,1.08f),new(.032f,1.03f,.032f));
            Part(pose,trim,new(0,5.57f,.42f),new(span,.14f,.93f));
            if(!close) return;
            for(int i=0;i<3;i++)
            {
                float x=(i-1)*.39f+edge-.65f;
                Part(pose,Red,new(x,3.36f,.79f),new(.29f,.16f,.29f),1);
                Part(pose,Leaf+(style+i)%4,new(x,3.66f,.79f),new(.43f,.48f,.39f),2);
            }
            if(style%3==0)
                for(int i=0;i<2;i++) Part(pose,10+i,new(-.58f*i,3.85f,1.13f),new(.54f,.81f,.045f));
        }

        void Pole(Matrix4x4 pose,Vector3 p,Vector3 normal)
        {
            poles.Add((p,normal));
            Part(pose,Iron,new(0,4.12f,0),new(.18f,8.5f,.18f));
            Part(pose,22,new(0,.73f,0),new(.31f,1.7f,.31f));
            Part(pose,Dark,new(0,7.86f,0),new(.14f,.13f,1.7f));
            for(int line=-1;line<=1;line++)
                Part(pose,Glass,new(0,8,line*.72f),new(.13f,.11f,.13f),1);
            Part(pose,Dark,new(0,5.46f,-.12f),new(.36f,.49f,.22f));
            Part(pose,Iron,new(.12f,3.48f,0),new(.32f,.54f,.33f));
        }

        void Lines()
        {
            // Choose only the nearest aligned neighbour on the right of each pole.
            Spans=0;
            foreach(var a in poles)
            {
                Vector3 right=Vector3.Cross(Vector3.up,a.normal);
                float best=52*52;
                int next=-1;
                for(int i=0;i<poles.Count;i++)
                {
                    var b=poles[i];
                    Vector3 delta=b.point-a.point;
                    float d=delta.sqrMagnitude;
                    if(d>=best || d<9*9 || Vector3.Dot(a.normal,b.normal)<.97f ||
                       Vector3.Dot(right,delta)<0 || Mathf.Abs(Vector3.Dot(delta,a.normal))>1.75f ||
                       Mathf.Abs(Vector3.Dot(delta,b.normal))>1.75f) continue;
                    best=d;
                    next=i;
                }
                if(next<0) continue;
                var end=poles[next];
                Spans++;
                for(int line=-1;line<=2;line++)
                {
                    float h=line==2 ? 5.54f : 8.09f;
                    float lateral=line==2 ? -.1f : line*.72f;
                    Vector3 start=a.point+Vector3.up*h+a.normal*lateral;
                    Vector3 finish=end.point+Vector3.up*h+end.normal*lateral;
                    Vector3 last=start;
                    float sag=Mathf.Sqrt(best)*(line==2 ? .027f : .016f);
                    float gauge=line==2 ? .076f : .036f;
                    for(int j=1;j<=8;j++)
                    {
                        float t=j/8f;
                        var p=Vector3.Lerp(start,finish,t)-Vector3.up*(4*sag*t*(1-t));
                        var basis=Matrix4x4.TRS((last+p)*.5f,Quaternion.LookRotation(p-last),Vector3.one);
                        Part(basis,Dark,Vector3.zero,new(gauge,gauge,(p-last).magnitude+.01f));
                        last=p;
                    }
                }
            }
        }
    }
}
