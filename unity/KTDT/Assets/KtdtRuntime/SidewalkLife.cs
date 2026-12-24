using System.Collections.Generic;
using System.IO;
using UnityEngine;

namespace TrafficTwin.Client
{
    public sealed class SidewalkLife : MonoBehaviour
    {
        public RegionalWorld world;
        public StreetTraffic models;
        public int Visible {get; private set;}
        public float TimeOnFoot {get;private set;}
        readonly List<(Vector3[] p,float[] d,Bounds bounds)> routes=new();
        readonly List<Material> palette=new();
        readonly List<List<Matrix4x4>> bodies=new();
        readonly Matrix4x4[] batch=new Matrix4x4[1023];
        Vector3 unit;
        const int Hair=0,Pants=1,Skin=2,Shoe=3;

        void Awake()
        {
            var size=models.sphere.bounds.size;
            unit=new Vector3(1/size.x,1/size.y,1/size.z);
            foreach(string hex in new[]{"251E20","243547","AC704D","413433","B54031","388777","E1BB65","556594","DED6BE","862D53","3675A0","536641"})
            {
                ColorUtility.TryParseHtmlString("#"+hex,out var color);
                palette.Add(new Material(models.paint){color=color,enableInstancing=true});
                bodies.Add(new());
            }
            using var reader=new BinaryReader(File.OpenRead(Path.Combine(Application.streamingAssetsPath,"Valley","walks.bin")));
            if(new string(reader.ReadChars(4))!="KTW2") throw new InvalidDataException("Walk format");
            int n=reader.ReadInt32();
            if(n<1 || n>100000) throw new InvalidDataException("Walk count");
            for(int j=0;j<n;j++)
            {
                int count=reader.ReadInt32();
                if(count<2 || count>10000) throw new InvalidDataException("Walk length");
                var p=new Vector3[count];
                var d=new float[count];
                Bounds bounds=default;
                for(int i=0;i<count;i++)
                {
                    float x=reader.ReadSingle(),z=reader.ReadSingle();
                    if(!world.explorer.bounds.Contains(new Vector2(x,z))) throw new InvalidDataException("Walk bounds");
                    p[i]=new Vector3(x,world.Height(x,z)+.35f,z);
                    if(i==0) bounds=new Bounds(p[i],Vector3.zero);
                    else
                    {
                        bounds.Encapsulate(p[i]);
                        d[i]=d[i-1]+Vector3.Distance(p[i],p[i-1]);
                        if(!(d[i]>d[i-1])) throw new InvalidDataException("Walk segment");
                    }
                }
                routes.Add((p,d,bounds));
            }
            if(reader.BaseStream.Position!=reader.BaseStream.Length) throw new InvalidDataException("Walk data length");
        }

        void Shape(Matrix4x4 root,int color,Vector3 pos,Vector3 size,float pitch=0)
        {
            bodies[color].Add(root*Matrix4x4.TRS(pos,Quaternion.Euler(pitch,0,0),Vector3.Scale(size,unit)));
        }

        void Limb(Matrix4x4 root,int color,Vector3 a,Vector3 b,float width)
        {
            bodies[color].Add(root*Matrix4x4.TRS((a+b)*.5f,Quaternion.FromToRotation(Vector3.up,b-a),
                Vector3.Scale(new Vector3(width,Vector3.Distance(a,b)+.08f,width),unit)));
        }

        void Person(Vector3 pos,Vector3 forward,float phase,int id)
        {
            float stride=Mathf.Sin(phase);
            var pose=Matrix4x4.TRS(pos,Quaternion.LookRotation(forward),Vector3.one*(.93f+.024f*(id%6)));
            int shirt=4+id%8;
            float hip=.88f-.035f*stride*stride;
            Shape(pose,Pants,new(0,hip,0),new(.35f,.26f,.24f));
            Shape(pose,shirt,new(0,hip+.27f,.01f),new(.43f,.71f,.29f),5);
            Shape(pose,Skin,new(0,hip+.68f,.044f),new(.21f,.29f,.225f));
            Shape(pose,Hair,new(0,hip+.76f,.012f),new(.228f,.18f,.248f));
            if(id%3==0) Shape(pose,Hair,new(0,hip+.59f,-.074f),new(.2f,.39f,.105f));
            if(id%4==1) Shape(pose,Shoe,new(0,hip+.25f,-.15f),new(.33f,.47f,.2f));
            for(int s=-1;s<=1;s+=2)
            {
                float lift=Mathf.Max(0,s*Mathf.Cos(phase));
                var knee=new Vector3(s*.094f,.47f+lift*.07f,.15f*s*stride+.11f*lift);
                var ankle=new Vector3(s*.094f,.105f+lift*.125f,.29f*s*stride);
                Limb(pose,Pants,new(s*.094f,hip,0),knee,.16f);
                Limb(pose,Pants,knee,ankle,.12f);
                Shape(pose,Shoe,ankle+new Vector3(0,-.042f,.045f),new(.127f,.12f,.25f));
                var elbow=new Vector3(s*.23f,hip+.19f,-.12f*s*stride-.055f);
                var hand=new Vector3(s*.22f,hip-.052f,.045f-.21f*s*stride);
                Limb(pose,shirt,new(s*.174f,hip+.47f,.016f),elbow,.127f);
                Limb(pose,shirt,elbow,hand,.10f);
                Shape(pose,Skin,hand,new(.095f,.14f,.097f));
            }
        }

        void LateUpdate()
        {
            Visible=0;
            var explorer=world.explorer;
            if(!explorer.Paused && !explorer.MapOpen) TimeOnFoot+=Time.deltaTime;
            if(!explorer.roads.activeSelf) return;
            var cam=explorer.transform.position;
            foreach(var group in bodies) group.Clear();
            for(int i=0;i<routes.Count;i++)
            {
                var (p,d,bounds)=routes[i];
                if(bounds.SqrDistance(cam)>160*160) continue;
                float length=d[d.Length-1]-.9f;
                int count=Mathf.CeilToInt(length/17);
                float speed=1.13f+i%5*.082f;
                for(int k=0;k<count;k++)
                {
                    float travel=TimeOnFoot*speed+length*(i*.618034f+2f*k/count);
                    float progress=Mathf.Repeat(travel,2*length);
                    float along=.45f+Mathf.PingPong(progress,length);
                    int j=1;
                    while(j<d.Length-1 && d[j]<along) j++;
                    var pos=Vector3.Lerp(p[j-1],p[j],Mathf.InverseLerp(d[j-1],d[j],along));
                    if((pos-cam).sqrMagnitude>160*160 || world.Raised(pos.x,pos.z,3)) continue;
                    var f=p[j]-p[j-1];
                    f.y=0;
                    f=f.normalized*(progress<length ? 1 : -1);
                    pos+=Vector3.Cross(Vector3.up,f)*.22f;
                    Person(pos,f,travel*4.55f,i*17+k);
                    Visible++;
                }
            }
            for(int i=0;i<bodies.Count;i++)
                for(int start=0;start<bodies[i].Count;start+=batch.Length)
                {
                    int n=Mathf.Min(batch.Length,bodies[i].Count-start);
                    bodies[i].CopyTo(start,batch,0,n);
                    Graphics.DrawMeshInstanced(models.sphere,0,palette[i],batch,n);
                }
        }

        void OnDestroy() { foreach(var m in palette) Destroy(m); }
    }
}
