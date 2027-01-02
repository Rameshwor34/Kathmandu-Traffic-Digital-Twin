using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;
using UnityEngine.Rendering;

// Tiered temples on OpenStreetMap footprints (scripts/core120_temples.py). The place, size and
// direction are mapped. The architecture is a generic Newar model, not a survey of the monument;
// tier counts of a few famous temples were entered by hand from general knowledge.
public sealed partial class Core120World
{
    [Serializable] sealed class Temple
    {
        public float x,z,w,d,yaw,area,fill,height;
        public int levels;
        public string faith,name,osm;
        [NonSerialized] public Vector2 u,v;
    }
    [Serializable] sealed class TempleFile {public Temple[] items;}
    readonly Dictionary<(int,int),List<Temple>> templeGrid=new();
    readonly List<Temple> temples=new();
    public int Temples=>temples.Count;
    static readonly Dictionary<string,int> knownModel=new()
    {
        {"Maju Dega Mandir",2},{"Taleju Temple",2},{"Trailokya Mohan Mandir",1},{"Kasthamandap",1},{"Gopinath Temple",1},
        {"Jagan Nath Temple",0},{"Pashupatinath Temple",3},{"Krishna Mandir",4},{"Chyasim Deval",4},
        {"Bhimsenthan Temple",1},{"Hari Shankar Temple",1},{"Narayan Mandir",1},{"Shiva Parvati Temple",-1},
    };
    static (int,int) TempleBin(float x,float z)=>(Mathf.FloorToInt(x/60),Mathf.FloorToInt(z/60));
    void ReadTemples()
    {
        string file=Path.Combine(Data,"temples.json");
        if(!HasKit||!File.Exists(file)||!File.Exists(Path.Combine(KitDir,"pagoda3.kmd")))return;
        foreach(var t in JsonUtility.FromJson<TempleFile>(File.ReadAllText(file)).items)
        {
            if(ModelFor(t)<0)continue;
            float a=t.yaw*Mathf.Deg2Rad;
            t.u=new(Mathf.Sin(a),Mathf.Cos(a));t.v=new(-t.u.y,t.u.x);
            temples.Add(t);
            var c=TempleBin(t.x,t.z);
            for(int i=-1;i<=1;i++)for(int j=-1;j<=1;j++)
            {
                var key=(c.Item1+i,c.Item2+j);
                if(!templeGrid.TryGetValue(key,out var list))templeGrid[key]=list=new();
                list.Add(t);
            }
        }
        var bricks=Painted("brick","brick_n","brick_m",1);
        var tiles6=roofs[6];var stone=paving;
        string[] names={"pagoda2","pagoda3","pagoda3high","pagodagilt","spire","shrine","chaitya"};
        firstTemple=kinds.Count;
        foreach(var n in names)
        {
            var rest=Painted(n,null,n+"_m");
            AddKind(ReadShape(n,bricks,tiles6,stone,rest),520,110,2600);
        }
        Debug.Log("KTDT mapped temples "+temples.Count);
    }
    int firstTemple;
    static readonly Vector2[] squares={new(-1420,-1030),new(318,-4490)};
    // Distance to the nearest durbar square. Old-city houses there are mostly exposed brick.
    static float SquareGap(float x,float z)
    {
        float best=1e9f;
        foreach(var s in squares)best=Mathf.Min(best,(new Vector2(x,z)-s).magnitude);
        return best;
    }
    static int OldStyle(float x,float z,float y,int style)
    {
        float gap=SquareGap(x,z);
        int pick=Mix(y,gap>0?Mathf.Floor(gap/400):0)%10;
        if(gap<260)return pick<7?5:pick<9?0:1;
        if(gap<620)return pick<4?5:pick<6?0:style;
        return style;
    }
    // Brick paving under the open parts of the two squares; the edge lies below the houses.
    void OldSquares()
    {
        const float reach=190,cell=6;
        int n=(int)(2*reach/cell);
        foreach(var s in squares)
        {
            var p=new List<Vector3>();var uv=new List<Vector2>();var t=new List<int>();
            for(int j=0;j<=n;j++)for(int i=0;i<=n;i++)
            {
                float x=s.x-reach+i*cell,z=s.y-reach+j*cell;
                p.Add(new Vector3(x,Ground(x,z)+.135f,z));uv.Add(new Vector2(x,z)/6);
                if(i==n||j==n)continue;
                float d=new Vector2(x+cell/2-s.x,z+cell/2-s.y).magnitude;
                if(d>reach-10-Mix(x,z)%18)continue;
                int k=j*(n+1)+i;
                t.Add(k);t.Add(k+n+1);t.Add(k+1);t.Add(k+1);t.Add(k+n+1);t.Add(k+n+2);
            }
            Geometry("Durbar square paving (illustrative)",transform,p.ToArray(),uv.ToArray(),new[]{t.ToArray()},new[]{s.y>-2000?paving:setts});
        }
    }
    // Visitors, walkers and pigeons around nearby temples.
    void StageTemples(Vector2 focus)
    {
        foreach(var t in temples)
        {
            var o=new Vector2(t.x,t.z);
            if((o-focus).sqrMagnitude>95*95||t.w<4)continue;
            int pick=Mix(t.x,t.z);
            bool Free(Vector2 q)=>ClearSpot(q,.3f)&&!InTemple(q.x,q.y,.2f)&&!InsideBlock(q);
            Vector3 On(Vector2 q)=>new(q.x,Ground(q.x,q.y)+.16f,q.y);
            for(int i=0;i<4;i++)
            {
                var n=i%2==0?t.u:t.v;var along=i%2==0?t.v:t.u;if(i>1)n=-n;
                float outer=(i%2==0?t.w:t.d)*.5f,wide=(i%2==0?t.d:t.w)*.5f;
                int seed=pick/(3+i)+i*7;
                var a=o+n*(outer+2.6f)+along*(wide+1.5f);var b=o+n*(outer+2.6f)-along*(wide+1.5f);
                if(Free(a)&&Free(b)&&Free((a+b)*.5f))roles.Add(new Role{at=On(a),to=On(b),act=Act.Walk,pick=seed});
                var q=o+n*(outer+1.4f+seed%3*.5f)+along*(wide*(seed%9/9f-.5f));
                if(!Free(q))continue;
                float yaw=Mathf.Atan2(n.x,n.y)*Mathf.Rad2Deg;
                roles.Add(new Role{at=On(q),yaw=yaw+(seed%2==0?180:seed%50),act=seed%3==0?Act.Talk:Act.Stand,pick=seed*3});
                var r=q+along*1.05f;
                if(seed%3==0&&Free(r))roles.Add(new Role{at=On(r),yaw=Mathf.Atan2(-along.x,-along.y)*Mathf.Rad2Deg,act=Act.Talk,pick=seed*3+5});
            }
            if(t.w<8)continue;
            var flock=o+t.u*(t.w*.5f+6.5f);
            for(int i=0;i<26;i++)
            {
                int s=Mix(t.x+i*3.1f,t.z-i*1.7f);
                var q=flock+new Vector2(s%100*.07f-3.5f,s/100%100*.07f-3.5f);
                if(ClearSpot(q,.1f)&&!InTemple(q.x,q.y,.1f)&&!InsideBlock(q))
                    staged.Add(new Placed{kind=Pigeon,at=On(q)+Vector3.down*.02f,yaw=s%360,size=.9f+s%5*.05f});
            }
        }
    }
    // Market stalls on the open parts of the two squares, on a fixed 6.5 m grid.
    void StageMarket(Vector2 focus)
    {
        foreach(var s in squares)
        {
            if((s-focus).sqrMagnitude>210*210)continue;
            for(int i=-20;i<=20;i++)for(int j=-20;j<=20;j++)
            {
                int pick=Mix(s.x+i*6.5f,s.y+j*6.5f);
                var q=s+new Vector2(i*6.5f+pick%20*.1f,j*6.5f+pick/20%20*.1f);
                if(pick/400%100>=34||(q-focus).sqrMagnitude>85*85)continue;
                if(!ClearSpot(q,1.25f)||InTemple(q.x,q.y,2.2f)||InsideBlock(q))continue;
                bool tight=false;
                foreach(var pair in nearWalls)
                {
                    if(!CloseTile(pair.Key,q,4))continue;
                    foreach(var e in pair.Value)if(SegmentGap(q,new(e.x,e.z),new(e.u,e.v))<1.7f*1.7f){tight=true;break;}
                }
                if(tight)continue;
                int kind=new[]{Stall,Stall,Cart,Stall,Goods,Tea,Pots,Stall}[pick/3%8];
                float yaw=pick/11%4*90+pick%20;
                Vector3 On(Vector2 v)=>new(v.x,Ground(v.x,v.y)+.15f,v.y);
                staged.Add(new Placed{kind=kind,at=On(q),yaw=yaw,size=1});
                stageBlocks.Add((q,q,.8f));
                var turn=Quaternion.Euler(0,yaw,0);
                var seller=q+Horizontal(turn*new Vector3(.45f,0,-1.05f));
                var buyer=q+Horizontal(turn*new Vector3(-.35f,0,1.15f));
                roles.Add(new Role{at=On(seller),yaw=yaw,act=Act.Stand,pick=pick/5});
                if(pick%3!=0)roles.Add(new Role{at=On(buyer),yaw=yaw+180,act=pick%2==0?Act.Talk:Act.Stand,pick=pick/9});
            }
        }
    }
    // Two-sided tile roofs on four-walled old houses near the squares; roof shape is illustrative.
    void OldRoofs(BlockData data)
    {
        var homes=new Dictionary<float,List<int>>();
        for(int i=0;i<data.edges.Count;i++)
        {
            var e=data.edges[i];
            if(SquareGap(e.x,e.z)>430)continue;
            if(!homes.TryGetValue(e.top,out var list))homes[e.top]=list=new();
            list.Add(i);
        }
        foreach(var home in homes)
        {
            if(home.Value.Count!=4)continue;
            var corners=new List<Vector2>();
            foreach(int i in home.Value)
            {
                var e=data.edges[i];
                foreach(var c in new[]{new Vector2(e.x,e.z),new Vector2(e.u,e.v)})
                    if(!corners.Exists(o=>(o-c).sqrMagnitude<.04f))corners.Add(c);
            }
            if(corners.Count!=4)continue;
            var mid=(corners[0]+corners[1]+corners[2]+corners[3])*.25f;
            corners.Sort((p,q)=>Mathf.Atan2(p.y-mid.y,p.x-mid.x).CompareTo(Mathf.Atan2(q.y-mid.y,q.x-mid.x)));
            // Corners run around the house; start them on a long side.
            float a01=(corners[1]-corners[0]).magnitude,a12=(corners[2]-corners[1]).magnitude;
            if(a01<a12){corners.Add(corners[0]);corners.RemoveAt(0);(a01,a12)=(a12,a01);}
            if(a12<2.5f||a12>14||a01>34)continue;
            float y=home.Key,rise=a12*.36f;
            var end0=(corners[0]+corners[3])*.5f;var end1=(corners[1]+corners[2])*.5f;
            var run=(end1-end0).normalized;
            end0-=run*.35f;end1+=run*.35f;
            void Quad(Vector3 p,Vector3 q,Vector3 r,Vector3 s,int slot)
            {
                if(Vector3.Cross(q-p,r-p).y<0){(p,q)=(q,p);(r,s)=(s,r);}
                var n=Vector3.Cross(q-p,r-p).normalized;
                var t=(q-p).normalized;var down=Vector3.Cross(n,t);
                int k=data.points.Count;
                data.points.Add(p);data.points.Add(q);data.points.Add(r);data.points.Add(s);
                data.Basis(n,new Vector4(t.x,t.y,t.z,-1),4);
                foreach(var v in new[]{p,q,r,s})data.uv.Add(new Vector2(Vector3.Dot(v,t),Vector3.Dot(v,down))/9);
                var l=data.tris[slot];
                l.Add(k);l.Add(k+1);l.Add(k+2);l.Add(k);l.Add(k+2);l.Add(k+3);
            }
            Vector3 Up(Vector2 v,float h)=>new(v.x,h,v.y);
            int cover=8+(Mix(y)%3==0?5:6);
            for(int side=0;side<2;side++)
            {
                var c0=side==0?corners[0]:corners[3];var c1=side==0?corners[1]:corners[2];
                var outward=((c0+c1)*.5f-(end0+end1)*.5f).normalized;
                float half=Mathf.Max(.5f,a12*.5f),over=.75f,drop=over*rise/half;
                Quad(Up(c0+outward*over-run*.35f,y+.12f-drop),Up(c1+outward*over+run*.35f,y+.12f-drop),
                    Up(end1,y+.12f+rise),Up(end0,y+.12f+rise),cover);
            }
            for(int e=0;e<2;e++)
            {
                var p=e==0?corners[0]:corners[1];var q=e==0?corners[3]:corners[2];var top=(p+q)*.5f;
                int k=data.points.Count;
                data.points.Add(Up(p,y));data.points.Add(Up(q,y));data.points.Add(Up(top,y+rise));
                var n=Up(e==0?-run:run,0);var t=Vector3.Cross(Vector3.up,n);
                data.Basis(n,new Vector4(t.x,0,t.z,-1),3);
                // The blank strip between floors of the brick texture avoids half windows.
                data.uv.Add(new(0,.02f));data.uv.Add(new(.02f,.02f));data.uv.Add(new(.01f,.06f));
                bool faces=Vector3.Dot(Vector3.Cross(Up(q,y)-Up(p,y),Up(top,y+rise)-Up(p,y)),n)>0;
                var l=data.tris[5];l.Add(k);l.Add(faces?k+1:k+2);l.Add(faces?k+2:k+1);
            }
            foreach(int i in home.Value){var e=data.edges[i];e.pitched=true;data.edges[i]=e;}
            data.planted.RemoveAll(p=>(p.kind==Tank||p.kind==Solar)&&Mathf.Abs(p.at.y-y)<.01f);
        }
    }
    // Even-odd test against wall outlines of resident blocks.
    bool InsideBlock(Vector2 q)
    {
        bool inside=false;
        foreach(var pair in nearWalls)
        {
            if(!CloseTile(pair.Key,q,40))continue;
            foreach(var e in pair.Value)
            {
                if((e.z>q.y)==(e.v>q.y))continue;
                if(q.x<e.x+(q.y-e.z)*(e.u-e.x)/(e.v-e.z))inside=!inside;
            }
        }
        return inside;
    }
    static int ModelFor(Temple t)
    {
        if(knownModel.TryGetValue(t.name??"",out int known))return known;
        float side=Mathf.Min(t.w,t.d),longer=Mathf.Max(t.w,t.d);
        if(t.fill<.74f||side<1.6f||longer>side*1.75f||side>24)return -1;
        bool buddhist=t.faith!=null&&t.faith.StartsWith("buddhist");
        if(buddhist)return side<9?6:-1;
        if(side<5)return 5;
        int pick=Mix(t.x,t.z)%10;
        return side<8?(pick<7?0:4):pick<6?1:pick<8?0:4;
    }
    // True for a wall or roof piece that belongs to a footprint replaced by a temple model.
    bool InTemple(float x,float z,float margin)
    {
        if(InPalace(x,z,margin))return true;
        if(!templeGrid.TryGetValue(TempleBin(x,z),out var list))return false;
        foreach(var t in list)
        {
            var p=new Vector2(x-t.x,z-t.z);
            if(Mathf.Abs(Vector2.Dot(p,t.u))<t.w*.5f+margin&&Mathf.Abs(Vector2.Dot(p,t.v))<t.d*.5f+margin)return true;
        }
        return false;
    }
    void PlantTemples(int id,BlockData data)
    {
        foreach(var t in temples)
        {
            int cell=Mathf.FloorToInt((t.x-West)/480)+25*Mathf.FloorToInt((North-t.z)/480);
            if(cell!=id)continue;
            float low=Ground(t.x,t.z);
            for(int i=0;i<4;i++)
            {
                var c=new Vector2(t.x,t.z)+t.u*(t.w*(i<2?.5f:-.5f))+t.v*(t.d*(i%2==0?.5f:-.5f));
                low=Mathf.Min(low,Ground(c.x,c.y));
            }
            // The model's width lies across its front; u is the mapped long edge.
            float yaw=t.yaw-90;
            float high=(t.w+t.d)*.05f;
            if(t.name=="Taleju Temple"&&t.w>40)high=3.4f;
            data.planted.Add(new Placed{kind=firstTemple+ModelFor(t),at=new Vector3(t.x,low+.12f,t.z),yaw=yaw,size=1,
                stretch=new Vector3(t.w*.1f,high,t.d*.1f)});
            var o=new Vector2(t.x,t.z);
            var a=o+t.u*t.w*.5f+t.v*t.d*.5f;var b=o+t.u*t.w*.5f-t.v*t.d*.5f;
            var c2=o-t.u*t.w*.5f-t.v*t.d*.5f;var d2=o-t.u*t.w*.5f+t.v*t.d*.5f;
            data.obstacles.Add((a,b,.2f));data.obstacles.Add((b,c2,.2f));data.obstacles.Add((c2,d2,.2f));data.obstacles.Add((d2,a,.2f));
        }
    }
    // Trees on mapped woodland, a jittered 12 m grid; sparser on mapped grass.
    byte[] landuse;
    const int CoverW=2400,CoverH=2016;
    void PlantWoods(int id,BlockData data)
    {
        if(landuse==null)return;
        float west=West+id%25*480,north=North-id/25*480;
        for(int i=0;i<40;i++)for(int j=0;j<40;j++)
        {
            int pick=Mix(west+i*12+3.7f,north-j*12-1.3f);
            float x=west+i*12+pick%90*.1f,z=north-j*12-pick/90%90*.1f;
            int c=(int)((x-West)/5),r=(int)((North-z)/5);
            if(c<0||r<0||c>=CoverW||r>=CoverH)continue;
            int use=landuse[r*CoverW+c];
            if(use!=130&&!(use==129&&pick/7%23==0))continue;
            var at=new Vector2(x,z);bool clear=true;
            foreach(var e in data.edges)
                if(Mathf.Abs(e.x-x)<14&&Mathf.Abs(e.z-z)<14&&SegmentGap(at,new(e.x,e.z),new(e.u,e.v))<9){clear=false;break;}
            if(!clear)continue;
            int kind=new[]{0,0,1,5,0,4,0,1,0,1}[pick/11%10];
            data.planted.Add(new Placed{kind=kind,at=new Vector3(x,Ground(x,z)-.1f,z),yaw=pick%360,size=7.5f+pick/17%7});
        }
    }
}
