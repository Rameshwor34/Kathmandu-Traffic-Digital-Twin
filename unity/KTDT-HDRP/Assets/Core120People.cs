using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;
using UnityEngine.Rendering.HighDefinition;

// Illustrative people from the Microsoft Rocketbox avatars (MIT), animated on 22 joints.
// They follow the mapped crossings or stand near mapped shop samples. They are not counts.
public sealed partial class Core120World
{
    sealed class Clip {public int frames;public float rate,stride;public Vector3[] at;public Quaternion[] turn;}
    sealed class Person3 {public string name;public Mesh[] lods;public Vector3[] rest;public Clip[] clips;public Material skin;}
    Person3[] cast=Array.Empty<Person3>();
    int joints;
    enum Act {Walk,Stand,Talk,Phone,Sit}

    void PreparePeople()
    {
        using var r=new BinaryReader(File.OpenRead(Path.Combine(KitDir,"people.bin")));
        if(new string(r.ReadChars(4))!="KPL1")throw new InvalidDataException("people.bin");
        cast=new Person3[r.ReadInt32()];joints=r.ReadInt32();
        for(int p=0;p<cast.Length;p++)
        {
            var who=cast[p]=new Person3{name=new string(r.ReadChars(r.ReadInt32())),lods=new Mesh[2],rest=new Vector3[joints]};
            for(int l=0;l<2;l++)
            {
                int n=r.ReadInt32(),t=r.ReadInt32();
                var xyz=new Vector3[n];var nrm=new Vector3[n];var uv=new Vector2[n];var w=new BoneWeight[n];
                for(int i=0;i<n;i++)xyz[i]=new(r.ReadSingle(),r.ReadSingle(),r.ReadSingle());
                for(int i=0;i<n;i++)nrm[i]=new(r.ReadSingle(),r.ReadSingle(),r.ReadSingle());
                for(int i=0;i<n;i++)uv[i]=new(r.ReadSingle(),r.ReadSingle());
                var b=r.ReadBytes(4*n);
                for(int i=0;i<n;i++)w[i]=new BoneWeight{boneIndex0=b[4*i],boneIndex1=b[4*i+1],boneIndex2=b[4*i+2],
                    boneIndex3=b[4*i+3],weight0=r.ReadSingle(),weight1=r.ReadSingle(),weight2=r.ReadSingle(),weight3=r.ReadSingle()};
                var tri=new int[3*t];
                for(int i=0;i<tri.Length;i++)tri[i]=r.ReadInt32();
                var mesh=who.lods[l]=Own(new Mesh{name=who.name+" "+l});
                mesh.vertices=xyz;mesh.normals=nrm;mesh.uv=uv;mesh.boneWeights=w;mesh.triangles=tri;
                mesh.RecalculateTangents();mesh.RecalculateBounds();
            }
            for(int k=0;k<joints;k++)who.rest[k]=new(r.ReadSingle(),r.ReadSingle(),r.ReadSingle());
            var bind=new Matrix4x4[joints];
            for(int k=0;k<joints;k++)bind[k]=Matrix4x4.Translate(-who.rest[k]);
            foreach(var mesh in who.lods){mesh.bindposes=bind;mesh.UploadMeshData(false);}
            who.clips=new Clip[5];
            for(int c=0;c<5;c++)
            {
                var clip=who.clips[c]=new Clip{frames=r.ReadInt32(),rate=r.ReadSingle(),stride=r.ReadSingle()};
                clip.at=new Vector3[clip.frames*joints];clip.turn=new Quaternion[clip.at.Length];
                for(int i=0;i<clip.at.Length;i++)
                {
                    clip.at[i]=new(r.ReadSingle(),r.ReadSingle(),r.ReadSingle());
                    clip.turn[i]=new(r.ReadSingle(),r.ReadSingle(),r.ReadSingle(),r.ReadSingle());
                }
            }
            who.skin=Painted(who.name,who.name+"_n",null,.8f);
            who.skin.SetFloat("_Smoothness",.24f);Cutout(who.skin,.42f);
        }
        riders=new Material[0];
        var set=new List<Material>();
        // The baked rider uses one avatar's layout, so clothing varies by a light tint.
        foreach(var tone in new[]{"FFFFFF","8C97B8","70806C","C9B48E","55555C"})
        {
            ColorUtility.TryParseHtmlString("#"+tone,out var c);
            var source=Array.Find(cast,a=>a.name=="Male_Adult_06").skin;
            var m=Own(new Material(source));m.SetColor("_BaseColor",c);set.Add(m);
        }
        riders=set.ToArray();PairMaterials();
    }

    sealed class Figure
    {
        public Transform root;
        public Transform[] bones;
        public readonly SkinnedMeshRenderer[] skins=new SkinnedMeshRenderer[2];
        public Person3 who;
        public int level=-1;
        public float clock;
        public Act act;
    }
    Figure MakeFigure(int pick,Transform parent,string label)
    {
        var who=cast[pick%cast.Length];
        var f=new Figure{who=who,root=Node(label,parent).transform,bones=new Transform[joints]};
        for(int k=0;k<joints;k++)f.bones[k]=Node("J"+k,f.root).transform;
        // One renderer per level of detail: changing the mesh of a skinned renderer drops frames.
        for(int l=0;l<2;l++)
        {
            var skin=f.skins[l]=Node("Level "+l,f.root).AddComponent<SkinnedMeshRenderer>();
            skin.sharedMesh=who.lods[l];
            skin.bones=f.bones;skin.rootBone=f.bones[0];
            skin.sharedMaterial=who.skin;
            skin.localBounds=new Bounds(Vector3.zero,Vector3.one*2.6f);
            skin.updateWhenOffscreen=false;skin.quality=SkinQuality.Bone4;
            skin.gameObject.SetActive(false);
        }
        f.clock=pick%97*.37f;
        return f;
    }
    void Pose(Figure f,Act act,float frame)
    {
        float d=(f.root.position-cam.transform.position).sqrMagnitude;
        int level=d<22*22?0:1;
        if(f.level!=level){f.level=level;f.skins[level].gameObject.SetActive(true);f.skins[1-level].gameObject.SetActive(false);}
        var clip=f.who.clips[(int)act];
        frame=act==Act.Walk?Mathf.Repeat(frame,clip.frames):Mathf.PingPong(frame,clip.frames-1.001f);
        int a=Mathf.Min((int)frame,clip.frames-1),b=(a+1)%clip.frames;
        float t=frame-a;
        for(int k=0;k<joints;k++)
            f.bones[k].SetLocalPositionAndRotation(Vector3.Lerp(clip.at[a*joints+k],clip.at[b*joints+k],t),
                Quaternion.Slerp(clip.turn[a*joints+k],clip.turn[b*joints+k],t));
    }

    // ---- people beside shops, rebuilt with the near-camera frontage ----
    struct Role {public Vector3 at,to;public float yaw,ring;public Act act;public int pick;}
    readonly List<Role> roles=new();
    readonly List<Figure> extras=new();
    readonly List<(Vector2 a,Vector2 b,float r)> stageBlocks=new();
    Transform crowd;
    public int StreetPeople {get;private set;}
    readonly Dictionary<(int,int),List<(Vector2 a,Vector2 b,Vector2 c)>> stageRoad=new();
    float stageReach=130;
    bool OnRoad(Vector2 p)
    {
        if(stageRoad.TryGetValue((Bin(p.x),Bin(p.y)),out var near))
            foreach(var t in near)if(TriangleGap(p,t.a,t.b,t.c)<.3f*.3f)return true;
        return false;
    }
    static int Bin(float v)=>Mathf.FloorToInt(v/8);
    void StageRoad(Vector2 focus)
    {
        stageRoad.Clear();
        if(!HasKit)return;
        void Keep(Vector2 a,Vector2 b,Vector2 c)
        {
            var lo=Vector2.Min(a,Vector2.Min(b,c))-Vector2.one;var hi=Vector2.Max(a,Vector2.Max(b,c))+Vector2.one;
            for(int i=Bin(lo.x);i<=Bin(hi.x);i++)for(int j=Bin(lo.y);j<=Bin(hi.y);j++)
            {
                if(!stageRoad.TryGetValue((i,j),out var list))stageRoad[(i,j)]=list=new();
                list.Add((a,b,c));
            }
        }
        foreach(var road in rideRoads.Values)
        for(int j=0;j<road.Length;j+=4)
        {
            var a=Horizontal(road[j]);
            if((a-focus).sqrMagnitude>stageReach*stageReach)continue;
            var b=Horizontal(road[j+1]);var c=Horizontal(road[j+2]);var d=Horizontal(road[j+3]);
            Keep(a,b,c);Keep(d,c,b);
        }
    }
    bool ClearSpot(Vector2 p,float reach)
    {
        if(stageRoad.TryGetValue((Bin(p.x),Bin(p.y)),out var near))
            foreach(var t in near)if(TriangleGap(p,t.a,t.b,t.c)<reach*reach)return false;
        foreach(var o in stageBlocks)if(SegmentGap(p,o.a,o.b)<(reach+o.r)*(reach+o.r))return false;
        foreach(var tile in roadside)
            if(CloseTile(tile.Key,p,4))foreach(var o in tile.Value)
                if(SegmentGap(p,o.a,o.b)<(reach+o.r)*(reach+o.r))return false;
        return true;
    }
    void ClearStage(){roles.Clear();staged.Clear();stageBlocks.Clear();stageRevision++;}
    void StageShop(Vector3 origin,Vector3 outward,float width,int code)
    {
        if(!HasKit)return;
        int pick=Mix(origin.x,origin.z);
        var right=Vector3.Cross(Vector3.up,outward);
        float yaw=Mathf.Atan2(outward.x,outward.z)*Mathf.Rad2Deg;
        float half=Mathf.Min(width,5.8f)*.5f;
        bool Put(int kind,float along,float away,float turn,float radius,float size=1)
        {
            var p=origin+right*along+outward*away;
            var flat=Horizontal(p);
            if(!ClearSpot(flat,radius))return false;
            foreach(var pair in nearWalls)
            {
                if(!CloseTile(pair.Key,flat,3))continue;
                foreach(var e in pair.Value)
                    if(SegmentGap(flat,new(e.x,e.z),new(e.u,e.v))<radius*radius*.55f)return false;
            }
            p.y=Ground(p.x,p.z)+.34f;
            staged.Add(new Placed{kind=kind,at=p,yaw=yaw+turn,size=size});
            stageBlocks.Add((flat,flat,radius));
            return true;
        }
        void Stand(float along,float away,float turn,Act act,int who)
        {
            var p=origin+right*along+outward*away;
            var flat=Horizontal(p);
            if(!ClearSpot(flat,.34f))return;
            roles.Add(new Role{at=new Vector3(p.x,Ground(p.x,p.z)+.34f,p.z),yaw=yaw+turn,act=act,pick=who});
            stageBlocks.Add((flat,flat,.28f));
        }
        float s=pick%2==0?1:-1;
        if(pick/9%23==0)Put(Dog,-s*half*.8f,1.5f+pick%4*.3f,pick%360,.35f);
        if(pick/9%67==1)Put(Cow,s*half*.5f,3.0f,90+pick%30,.9f);
        switch(pick/2%10)
        {
            case 0:
                if(Put(Stall,0,1.95f,180,.75f)){Stand(.55f*s,1.05f,0,Act.Stand,pick);Stand(-.5f*s,3.0f,180,Act.Talk,pick/5);}
                break;
            case 1:
                if(Put(Goods,s*half*.35f,1.0f,180,.42f))Stand(-s*.5f,1.05f,20*s,Act.Phone,pick/3);
                break;
            case 2:
                for(int i=0;i<2+pick/40%3;i++)Put(Parked+pick/(7+i)%3,(i-1)*.95f,2.15f,90+(i%2==0?-64:-70),.52f);
                break;
            case 3:
                if(Put(Tea,0,1.5f,pick%40,.62f)){Stand(s*1.35f,1.5f,-90*s,Act.Talk,pick/3);Stand(-s*1.3f,1.3f,80*s,Act.Stand,pick/7);}
                break;
            case 4:
                Put(Pots,s*half*.3f,.85f,0,.3f);
                Stand(-s*.45f,1.6f,90*s,Act.Talk,pick/5);Stand(s*.55f,1.75f,-95*s,Act.Talk,pick/9);
                break;
            case 5:
                if(Put(Cart,0,2.2f,90+s*8,.72f)){Stand(s*1.25f,2.2f,-90*s,Act.Stand,pick/3);}
                break;
            case 6:
                Stand(s*.8f,1.5f,pick%60-30,Act.Phone,pick/7);
                Put(Pots,-s*half*.3f,.85f,0,.3f);
                break;
            case 7:
                Put(Parked+pick/9%3,s*.6f,2.1f,24,.52f);Put(Goods,-s*half*.35f,.95f,180,.4f);
                break;
            case 8:
                // A car or taxi parked along the frontage where the verge is wide enough.
                var along=right*s;var nose=origin+outward*2.55f+along*2.05f;var mid=origin+outward*2.55f;
                bool room=true;
                for(int i=-2;i<=2&&room;i++)room=ClearSpot(Horizontal(mid+along*i),.98f);
                if(room)
                {
                    nose.y=Ground(nose.x,nose.z)+.25f;
                    staged.Add(new Placed{kind=ParkedCar+pick/23%3,at=nose,yaw=Mathf.Atan2(along.x,along.z)*Mathf.Rad2Deg,size=1});
                    stageBlocks.Add((Horizontal(mid-along*1.3f),Horizontal(mid+along*1.3f),.95f));
                }
                Stand(-.5f*s,1.0f,15*s,Act.Stand,pick/11);
                break;
            default:
                Stand(-.4f,1.25f,60,Act.Talk,pick/3);Stand(.5f,1.5f,-110,Act.Stand,pick/11);
                break;
        }
    }
    // Pairs of neighbouring entrances on one frontage give a short walk along the wall.
    void Strollers(List<(Vector3 p,Vector3 dir)> doors,Vector2 focus)
    {
        if(!HasKit)return;
        int made=0;
        doors.Sort((a,b)=>(Horizontal(a.p)-focus).sqrMagnitude.CompareTo((Horizontal(b.p)-focus).sqrMagnitude));
        for(int i=0;i<doors.Count&&made<30;i++)
        {
            var a=doors[i];float best=7;Vector3 end=default;
            var right=Vector3.Cross(Vector3.up,a.dir);
            foreach(var b in doors)
            {
                var gap=b.p-a.p;
                float along=Vector3.Dot(gap,right);
                if(along<best||along>34||Mathf.Abs(Vector3.Dot(gap,a.dir))>1.5f||Vector3.Dot(a.dir,b.dir)<.96f)continue;
                best=along;end=b.p;
            }
            if(best<=7)continue;
            int pick=Mix(a.p.x,a.p.z);
            float away=1.15f+pick%5*.28f;
            bool open=true;
            int steps=Mathf.CeilToInt(best/1.5f);
            for(int s=0;s<=steps&&open;s++)
            {
                var q=Horizontal(Vector3.Lerp(a.p,end,s/(float)steps)+a.dir*away);
                open=ClearSpot(q,.3f);
            }
            if(!open)continue;
            for(int k=0;k<1+pick/13%2;k++)
                roles.Add(new Role{at=a.p+a.dir*(away+.55f*k),to=end+a.dir*(away+.55f*k),act=Act.Walk,pick=pick/(3+k)+k*5});
            made++;
        }
    }
    float koraClock;
    static float KoraPace(Role r)=>.85f+r.pick%7*.05f;
    Vector3 Kora(Role r,out float angle)
    {
        bool boudha=r.to.x>0;
        angle=Mathf.Repeat(r.yaw+koraClock*KoraPace(r)/(boudha?51:16)*Mathf.Rad2Deg,360);
        var a=Axis(angle)*(r.ring+WallAt(boudha,angle));
        return new Vector3(a.x,0,a.y);
    }
    void Bystanders(float dt)
    {
        StreetPeople=0;
        if(!HasKit||!illustrative||currentPatch!=-1)
        {
            foreach(var f in extras)if(f.root.gameObject.activeSelf)f.root.gameObject.SetActive(false);
            return;
        }
        if(!crowd)crowd=Node("Illustrative people near shops").transform;
        var eye=cam.transform.position;
        int used=0;koraClock+=dt;
        foreach(var role in roles)
        {
            var stand=role.at;
            if(role.ring>0)stand=new Vector3(role.to.x,0,role.to.z)+Kora(role,out _);
            float d=(stand-new Vector3(eye.x,role.ring>0?0:eye.y,eye.z)).sqrMagnitude;
            if(d>95*95||used>=90)continue;
            Figure f=null;
            // Each slot keeps its person, so a figure is only rebuilt when the cast changes.
            for(int i=used;i<extras.Count;i++)
                if(extras[i].who==cast[role.pick%cast.Length]){(extras[i],extras[used])=(extras[used],extras[i]);f=extras[used];break;}
            if(f==null){f=MakeFigure(role.pick,crowd,"Bystander");extras.Add(f);(extras[^1],extras[used])=(extras[used],extras[^1]);}
            used++;
            if(!f.root.gameObject.activeSelf)f.root.gameObject.SetActive(true);
            f.clock+=dt;
            if(role.ring>0)
            {
                float angle;var p=new Vector3(role.to.x,0,role.to.z)+Kora(role,out angle);
                p.y=Ground(p.x,p.z)+.16f;
                f.root.SetPositionAndRotation(p,Quaternion.Euler(0,angle+90,0));
                f.act=Act.Walk;Pose(f,Act.Walk,koraClock*KoraPace(role)*f.who.clips[0].frames/Mathf.Max(.5f,f.who.clips[0].stride)+role.pick);
                continue;
            }
            if(role.act==Act.Walk)
            {
                var clip=f.who.clips[0];
                var line=role.to-role.at;line.y=0;
                float length=line.magnitude,pace=1.05f+role.pick%7*.06f;
                float walked=f.clock*pace+role.pick%100*.5f;
                float turn=walked%(2*length);
                bool back=turn>length;
                var p=role.at+line*((back?2*length-turn:turn)/length);
                p.y=Ground(p.x,p.z)+.34f;
                f.root.SetPositionAndRotation(p,Quaternion.LookRotation(back?-line:line));
                f.act=Act.Walk;Pose(f,Act.Walk,walked*clip.frames/Mathf.Max(.5f,clip.stride));
                continue;
            }
            // People turn towards a visitor who stops beside them.
            var facing=Quaternion.Euler(0,role.yaw,0);
            if(Strolling&&d<3.6f*3.6f)facing=Quaternion.LookRotation(new Vector3(eye.x-role.at.x,0,eye.z-role.at.z));
            bool same=(f.root.position-role.at).sqrMagnitude<.01f;
            f.root.SetPositionAndRotation(role.at,same?Quaternion.RotateTowards(f.root.rotation,facing,140*dt):facing);
            if(d<45*45||Time.frameCount%3==used%3||f.act!=role.act){f.act=role.act;Pose(f,role.act,f.clock*10+role.pick%50);}
        }
        for(int i=used;i<extras.Count;i++)if(extras[i].root.gameObject.activeSelf)extras[i].root.gameObject.SetActive(false);
        StreetPeople=used;
    }
}
