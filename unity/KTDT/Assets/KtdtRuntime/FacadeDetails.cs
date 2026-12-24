using UnityEngine;
using System.Collections.Generic;

namespace TrafficTwin.Client
{
    public sealed partial class ValleyBuildings
    {
        readonly HashSet<Vector4> educationEdges=new();
        void ReadEducation()
        {
            using var file=new System.IO.BinaryReader(System.IO.File.OpenRead(
                System.IO.Path.Combine(Application.streamingAssetsPath,"Valley","education.bin")));
            while(file.BaseStream.Position<file.BaseStream.Length)
                educationEdges.Add(new(file.ReadSingle(),file.ReadSingle(),file.ReadSingle(),file.ReadSingle()));
        }
        // Reuse the existing footprint index. Only inspect tiles touching the local detail radius.
        public void Facades(Vector3 camera,StreetDetails details)
        {
            var bounds=explorer.bounds;
            int x0=Mathf.FloorToInt(camera.x-bounds.xMin);
            int z0=Mathf.FloorToInt(bounds.yMax-camera.z);
            const int margin=240;
            for(int j=Mathf.Max(0,(z0-margin)/Size);j<=Mathf.Min(Rows-1,(z0+margin)/Size);j++)
                for(int i=Mathf.Max(0,(x0-margin)/Size);i<=Mathf.Min(Columns-1,(x0+margin)/Size);i++)
                {
                    if(!index.TryGetValue(j*Columns+i,out var tile)) continue;
                    reader.BaseStream.Position=tile.offset;
                    for(int k=0;k<tile.walls;k++)
                    {
                        float x=reader.ReadSingle(),z=reader.ReadSingle();
                        float u=reader.ReadSingle(),v=reader.ReadSingle();
                        float a=reader.ReadSingle(),b=reader.ReadSingle();
                        float top=reader.ReadSingle();
                        int style=(int)reader.ReadSingle();
                        if(greenhouseEdges.Contains(new Vector4(x,z,u,v))) continue;
                        var mid=new Vector3((x+u)*.5f,top,(z+v)*.5f);
                        float d=(camera-mid).sqrMagnitude;
                        if((camera.x-mid.x)*(camera.x-mid.x)+(camera.z-mid.z)*(camera.z-mid.z)>175*175 ||
                           (ValleyLandmarks.Replaced(x,z) && ValleyLandmarks.Replaced(u,v))) continue;
                        var normal=new Vector3(v-z,0,x-u);
                        float length=normal.magnitude;
                        if(length<.18f) continue;
                        details.Facade(mid,normal,length,top-Mathf.Max(a,b)-.45f,style&15,Terraced(x,z,style,length,top-Mathf.Max(a,b)-.45f),d,
                            pitchedEdges.Contains(new Vector2(mid.x,mid.z)),
                            educationEdges.Contains(new Vector4(x,z,u,v)));
                    }
                    for(int k=0;k<tile.roofs;k++)
                    {
                        var a=new Vector2(reader.ReadSingle(),reader.ReadSingle());
                        var b=new Vector2(reader.ReadSingle(),reader.ReadSingle());
                        var c=new Vector2(reader.ReadSingle(),reader.ReadSingle());
                        float y=reader.ReadSingle();
                        int style=(int)reader.ReadSingle() & 7;
                        if(!Pitched((a+b+c)/3)) details.Terrace(a,b,c,y,style,camera);
                    }
                }
        }
    }

    public sealed partial class StreetDetails
    {
        public int TrimmedWalls {get;private set;}
        public int WindowCount {get;private set;}
        public int SchoolBays {get;private set;}
        readonly Dictionary<Vector2,(Matrix4x4 wall,float width,int style,bool close)> entries=new();

        public void Facade(Vector3 top,Vector3 normal,float width,float height,int style,bool terraced,float distance2,bool pitched,bool education)
        {
            Vector2 entry=default;
            var key=new Vector2(top.x,top.z);
            if(entries.TryGetValue(key,out var front))
            {
                entries.Remove(key);
                entry=Frontage(front.wall,education ? -Mathf.Abs(front.width) : front.width,
                    front.style,top.y,front.close,education,terraced);
            }
            if(distance2>148*148) return;
            TrimmedWalls++;
            var pose=Matrix4x4.TRS(top,Quaternion.LookRotation(normal),Vector3.one);
            int trim=style switch {0 or 5=>Wood, 2 or 8 or 14=>Iron, 7=>21, _=>22};
            int wall=24+style;
            // Parapets sit inside the footprint. Stepped coping casts a separate shadow.
            float parapet=height<4 ? .32f : .54f+style%3*.09f;
            if(!pitched)
            {
                Part(pose,wall,new(0,parapet*.5f-.025f,-.06f),new(width+.08f,parapet+.05f,.18f));
                Part(pose,trim,new(0,parapet,-.05f),new(width+.16f,.085f,.275f));
            }
            Part(pose,trim,new(0,-.09f,.06f),new(width+.18f,.18f,.27f));
            if(distance2>85*85 || width<1.8f || height<2.3f) return;

            int floors=Mathf.Max(1,Mathf.RoundToInt(height/3));
            float pitch=Mathf.Max(1,height/floors);
            int bays=Mathf.Clamp(Mathf.RoundToInt(width/3),1,7);
            float bay=width/bays;
            bool timber=style==0 || style==5;
            for(int level=0;level<Mathf.Min(12,floors);level++)
            {
                float y=-pitch*level;
                if(level>0) Part(pose,trim,new(0,y,.043f),new(width+.09f,.13f,.175f));
                if(terraced && level<floors-1)
                {
                    // Handrail and, close by, balusters above the solid parapet.
                    Part(pose,Dark,new(0,y-pitch+1.12f,.93f),new(width-.1f,.06f,.06f));
                    if(distance2<45*45)
                        for(float rail=-width*.5f+.2f;rail<width*.5f-.1f;rail+=.45f)
                            Part(pose,Dark,new(rail,y-pitch+.92f,.93f),new(.035f,.4f,.035f));
                }
                if(style==8) continue;  // bare party wall
                if(distance2>60*60 || bay>6) continue;
                for(int i=0;i<bays;i++)
                {
                    float x=(i+.5f)*bay-width*.5f;
                    float span=.64f*bay;
                    int storey=floors-level;
                    float reserved=storey==1 ? entry.x : 4.1f;
                    if(storey<=entry.y && Mathf.Abs(x)<(span+reserved)*.5f+.25f) continue;
                    WindowCount++;
                    if(education)
                    {
                        SchoolBays++;
                        float centre=y-.48f*pitch;
                        Part(pose,Glass,new(x,centre,.046f),new(span,.55f*pitch,.10f));
                        Part(pose,22,new(x,y-.76f*pitch,.10f),new(span+.18f,.12f,.28f));
                        Part(pose,22,new(x,y-.18f*pitch,.23f),new(span+.38f,.12f,.54f));
                        Part(pose,11,new(x,y-.36f*pitch,.12f),new(span,.06f,.07f));
                        for(int bar=-2;bar<=2;bar++)
                            Part(pose,11,new(x+bar*span*.25f,centre,.12f),new(.055f,.55f*pitch,.07f));
                        continue;
                    }
                    Part(pose,trim,new(x,y-.78f*pitch,.09f),new(span+.18f,.11f,.23f));
                    Part(pose,trim,new(x,y-.17f*pitch,.145f),new(span+.29f,.10f,.36f));
                    if(distance2>37*37) continue;
                    for(int side=-1;side<=1;side+=2)
                        Part(pose,timber ? Wood : wall,new(x+side*span*.5f,y-.475f*pitch,.035f),
                            new(.09f,pitch*.59f,.115f));
                    if(timber)
                    {
                        if(style==0) Part(pose,Red,new(x,y-.125f*pitch,.24f),new(span+.45f,.085f,.59f),0,14);
                        else Part(pose,Wood,new(x,y-.47f*pitch,.10f),new(span*.9f,.07f,.09f));
                        for(int bar=-2;bar<=2;bar++)
                            Part(pose,Wood,new(x+bar*span*.16f,y-.47f*pitch,.055f),new(.046f,pitch*.56f,.074f));
                    }
                }
            }
            if(width>=5 && distance2<65*65)
            {
                float x=width*.5f-.21f;
                Part(pose,Iron,new(x,-height*.5f,.18f),new(.095f,height+.22f,.095f));
                for(int level=0;level<Mathf.Min(12,floors);level++)
                    Part(pose,Dark,new(x,-level*pitch-.47f,.12f),new(.14f,.055f,.25f));
            }
        }
    }
}
