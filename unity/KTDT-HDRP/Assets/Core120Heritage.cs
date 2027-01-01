using System;
using System.Collections.Generic;
using UnityEngine;

// Five replacements in the presentation mesh only. Source footprints, SUMO
// lanes, heights and the survey ledger are not changed. See Core120Heritage.md.
public sealed partial class Core120World
{
    // Coordinates in metres relative to the same pinned origin as the regional viewer.
    static readonly Vector2 BoudhaSite=new(4031.2f,780.6f), DharaharaSite=new(-911.1f,-1472.5f),
        SwayambhuSite=new(-3036.6f,150.9f), NorthShrine=new(-3017.932f,156.596f),
        SouthShrine=new(-3027.641f,131.610f);
    Material[] monumentPalette;

    // The binary format lacks area IDs. All corners of each replacement are inside
    // its gate. Neighbouring structures start outside these gates in the pinned bake.
    static bool HeritageProxy(int id,float x,float z)
    {
        var p=new Vector2(x,z);
        return id==145&&(p-BoudhaSite).sqrMagnitude<49.2f*49.2f ||
               id==260&&(p-DharaharaSite).sqrMagnitude<8*8 ||
               id==155&&((p-SwayambhuSite).sqrMagnitude<14*14 ||
                         (p-NorthShrine).sqrMagnitude<4.4f*4.4f ||
                         (p-SouthShrine).sqrMagnitude<4.64f*4.64f);
    }

    void Heritage(int id,Transform parent)
    {
        if(id!=145&&id!=260&&id!=155)return;
        if(monumentPalette==null)
        {
            string[] colours={"F3EFE1","E5A631","151C2A","9A332C","1645A2","16836B","BAA48D",
                              "E5BD43","69382B","E1D3B8","3188B7","DD4234","415665","8E7661"};
            monumentPalette=new Material[colours.Length];
            for(int i=0;i<colours.Length;i++)
            {
                ColorUtility.TryParseHtmlString("#"+colours[i],out var tint);
                var m=Lit(tint,i==1?.54f:i==12?.65f:.15f);
                if(i==1)
                {
                    m.SetFloat("_Metallic",.44f);
                    UnityEngine.Rendering.HighDefinition.HDMaterial.ValidateMaterial(m);
                }
                monumentPalette[i]=m;
            }
        }
        var centre=id==145?BoudhaSite:id==260?DharaharaSite:SwayambhuSite;
        var mesh=new MonumentMesh(monumentPalette.Length);
        if(id==260)mesh.Tower();
        else mesh.Stupa(id==145);
        if(id==155)
        {
            // Use the highest perimeter vertex of each mapped building as in the bake.
            var origin=new Vector3(centre.x,Ground(centre.x,centre.y),centre.y);
            mesh.Shikhara(new Vector3(NorthShrine.x,102.333f,NorthShrine.y)-origin,3.95f);
            mesh.Shikhara(new Vector3(SouthShrine.x,100.072f,SouthShrine.y)-origin,4.40f);
        }
        string site=id==145?"Boudhanath":id==260?"Dharahara":"Swayambhu";
        // The GLO-30 sample at the centre of Boudhanath includes the dome.
        float datum=id==145?-2.95f:0;
        var groups=new List<int[]>();
        var paints=new List<Material>();
        for(int i=0;i<monumentPalette.Length;i++)if(mesh.indices[i].Count>0)
        {
            groups.Add(mesh.indices[i].ToArray());
            paints.Add(monumentPalette[i]);
        }
        var g=Geometry(site+" • interpreted landmark",parent,mesh.p.ToArray(),mesh.uv.ToArray(),
            groups.ToArray(),paints.ToArray());
        g.transform.localPosition=new Vector3(centre.x,Ground(centre.x,centre.y)+datum,centre.y);
    }

    // One static mesh per monument with a submesh per finish. Small ornaments and
    // flag panels are vertices of that same mesh, never individual GameObjects.
    sealed class MonumentMesh
    {
        const int Lime=0,Gold=1,Ink=2,Red=3,Blue=4,Green=5,Stone=6,Yellow=7,
            Wood=8,Cream=9,Sky=10,Scarlet=11,Glass=12,Shadow=13;
        const float Tau=2*Mathf.PI;
        public readonly List<Vector3> p=new();
        public readonly List<Vector2> uv=new();
        public readonly List<int>[] indices;
        public MonumentMesh(int count)
        {
            indices=new List<int>[count];
            for(int i=0;i<count;i++)indices[i]=new();
        }
        static Vector3 Radial(float angle)=>new(Mathf.Sin(angle),0,Mathf.Cos(angle));
        static Vector3 High(float y)=>Vector3.up*y;
        int V(Vector3 v,float x,float y)
        {
            int k=p.Count;p.Add(v);uv.Add(new Vector2(x,y));return k;
        }
        void Tri(int m,int a,int b,int c)
        {
            var t=indices[m];t.Add(a);t.Add(b);t.Add(c);
        }
        void Face(int m,Vector3 a,Vector3 b,Vector3 c,Vector3 d)
        {
            int k=V(a,0,0);V(b,1,0);V(c,1,1);V(d,0,1);
            Tri(m,k,k+1,k+2);Tri(m,k+2,k+3,k);
        }
        void Box(int m,Vector3 c,Vector3 halfWidth,Vector3 halfHeight,Vector3 halfDepth)
        {
            void End(Vector3 u,Vector3 v,Vector3 n)
            {
                Face(m,c+n-u-v,c+n+u-v,c+n+u+v,c+n-u+v);
                Face(m,c-n+u-v,c-n-u-v,c-n-u+v,c-n+u+v);
            }
            End(halfWidth,halfHeight,halfDepth);End(halfHeight,halfDepth,halfWidth);
            End(halfDepth,halfWidth,halfHeight);
        }
        // Profile travels up the outer wall then toward the pole across the top.
        void Spin(int m,params (float y,float radius)[] profile)
        {
            const int sides=88;
            int start=p.Count;
            for(int j=0;j<profile.Length;j++)
            {
                var (y,r)=profile[j];
                for(int i=0;i<sides;i++)
                {
                    V(Radial(Tau*i/sides)*r+High(y),i/(float)sides,j/(float)profile.Length);
                    if(j==0)continue;
                    int k=start+(j-1)*sides+i,l=start+(j-1)*sides+(i+1)%sides;
                    if(profile[j-1].radius>0)Tri(m,k,l,k+sides);
                    if(r>0)Tri(m,l,l+sides,k+sides);
                }
            }
        }
        void Band(int m,float y,float r,float thick)
        {
            Spin(m,(y,r*.90f),(y,r));
            Spin(m,(y,r),(y+thick,r));
            Spin(m,(y+thick,r),(y+thick,r*.90f));
        }
        void Dome(int m,float y,float radius,float height)
        {
            const int count=21;
            var profile=new (float,float)[count+1];
            for(int i=0;i<=count;i++)
            {
                float a=Mathf.PI*.5f*i/count;
                profile[i]=(y+height*Mathf.Sin(a),i==count?0:radius*Mathf.Cos(a));
            }
            Spin(m,profile);
        }

        // Mapped 20-corner base of OSM area 113376590. Each terrace follows
        // the same orientation. Upper setbacks are an architectural interpretation.
        static readonly Vector2[] Plinth={
            new(-43.282f,-14.761f),new(-36.158f,-15.975f),new(-38.460f,-28.910f),
            new(-26.923f,-30.415f),new(-27.682f,-35.625f),new(13.336f,-42.731f),
            new(13.915f,-38.516f),new(26.740f,-41.036f),new(28.386f,-28.481f),
            new(35.953f,-29.778f),new(43.303f,10.539f),new(35.866f,11.901f),
            new(37.620f,24.389f),new(25.911f,27.116f),new(27.212f,35.243f),
            new(-13.377f,42.698f),new(-15.025f,33.666f),new(-26.495f,35.803f),
            new(-28.813f,23.910f),new(-36.882f,25.269f)
        };
        void Terrace(float y,float h,float scale)
        {
            for(int j=0;j<Plinth.Length;j++)
            {
                Vector2 a=Plinth[j]*scale,b=Plinth[(j+1)%Plinth.Length]*scale;
                var u=new Vector3(a.x,0,a.y);var v=new Vector3(b.x,0,b.y);
                Face(Lime,u+High(y),u+High(h),v+High(h),v+High(y));
                var lip=Vector3.Cross(Vector3.up,v-u).normalized*.10f;
                Box(Stone,(u+v)*.5f+High(h-.12f),(u-v)*.5f,High(.12f),lip);
                Box(Red,(u+v)*.5f+High(h-.30f),(u-v)*.5f,High(.042f),lip*.54f);
                var k=V(High(h),.5f,.5f);
                V(v+High(h),v.x/100+.5f,v.z/100+.5f);V(u+High(h),u.x/100+.5f,u.z/100+.5f);
                Tri(Cream,k,k+1,k+2);
            }
        }

        // Painted details on the four harmika faces. Curved ribbons avoid
        // a separate texture asset or font dependency.
        void Wisdom(float baseY,float half)
        {
            Box(Gold,High(baseY+half*.50f),Vector3.right*half,High(half*.5f),Vector3.forward*half);
            Box(Red,High(baseY+half*.99f),Vector3.right*half*1.09f,High(.14f),Vector3.forward*half*1.09f);
            Box(Gold,High(baseY+half*1.04f),Vector3.right*half*1.12f,High(.085f),Vector3.forward*half*1.12f);
            for(int face=0;face<4;face++)
            {
                Vector3 forward=Radial(face*Tau/4),right=Vector3.Cross(Vector3.up,forward);
                Vector3 P(float x,float y,float depth)=>High(baseY+y*half)+right*x*half+forward*(half+depth);
                void Dot(int m,float x,float y,float r,float depth)
                {
                    int k=V(P(x,y,depth),.5f,.5f);
                    for(int n=0;n<=22;n++)
                    {
                        float a=Tau*n/22;
                        V(P(x+Mathf.Cos(a)*r,y+Mathf.Sin(a)*r,depth),.5f+.5f*Mathf.Cos(a),.5f+.5f*Mathf.Sin(a));
                        if(n>0)Tri(m,k,k+n,k+n+1);
                    }
                }
                void Stroke(int m,float w,Vector2 a,Vector2 b,float depth)
                {
                    var t=Vector2.Perpendicular(b-a).normalized*w;
                    Face(m,P(a.x-t.x,a.y-t.y,depth),P(b.x-t.x,b.y-t.y,depth),
                        P(b.x+t.x,b.y+t.y,depth),P(a.x+t.x,a.y+t.y,depth));
                }
                for(int s=-1;s<=1;s+=2)
                {
                    Vector2 Brow(float t)=>new(s*(.055f+.89f*t),.747f+.127f*Mathf.Sin(Mathf.PI*t)+.064f*t);
                    for(int i=0;i<21;i++)
                    {
                        float a=i/21f,b=(i+1)/21f;
                        Stroke(Blue,.045f-.016f*a,Brow(a),Brow(b),.022f);
                        Vector3 Lid(float t,float size,float sign,float depth)
                        {
                            float u=.071f+.85f*t;
                            float y=.492f+t*.127f+Mathf.Pow(Mathf.Clamp01(Mathf.Sin(Mathf.PI*t)),.76f)*size*sign;
                            return P(s*u,y,depth);
                        }
                        void Eye(int colour,float depth,float size)
                        {
                            Vector3 lo=Lid(a,size,-1,depth),next=Lid(b,size,-1,depth),
                                hi=Lid(a,size,1,depth),last=Lid(b,size,1,depth);
                            if(s>0)Face(colour,lo,next,last,hi);else Face(colour,next,lo,hi,last);
                        }
                        Eye(Scarlet,.028f,.224f);Eye(Ink,.045f,.204f);Eye(Lime,.064f,.164f);
                    }
                    Dot(Blue,.462f*s,.55f,.163f,.081f);
                    Dot(Ink,.462f*s,.55f,.124f,.098f);
                    Dot(Lime,.462f*s+.04f,.59f,.033f,.117f);
                }
                Dot(Ink,0,.843f,.082f,.019f);Dot(Scarlet,0,.843f,.066f,.042f);
                Dot(Yellow,0,.843f,.024f,.068f);
                var mark=new Vector2[]{new(.085f,.352f),new(.03f,.392f),new(-.05f,.37f),new(-.08f,.32f),
                    new(-.06f,.255f),new(.042f,.215f),new(.08f,.166f),new(.059f,.113f),new(-.058f,.044f)};
                for(int j=1;j<mark.Length;j++)Stroke(Blue,.035f,mark[j-1],mark[j],.036f);
            }
        }
        void Flags(float y,float reach,float ground,int count,int panels)
        {
            int[] colours={Blue,Lime,Scarlet,Green,Yellow};
            for(int i=0;i<count;i++)
            {
                float a=(i+.5f)*Tau/count;
                var ray=Radial(a);var sideways=Vector3.Cross(Vector3.up,ray);
                Vector3 Cord(float t)=>ray*Mathf.Lerp(.46f,reach,t)+
                    High(Mathf.Lerp(y,ground,t)-(reach>20?2.4f:.65f)*Mathf.Sin(t*Mathf.PI));
                for(int j=0;j<panels;j++)
                {
                    Vector3 start=Cord(j/(float)panels),end=Cord((j+1f)/panels);
                    Face(Ink,start,end,end+High(.026f),start+High(.026f));
                    Vector3 l=Vector3.Lerp(start,end,.03f),r=Vector3.Lerp(start,end,.95f);
                    var drop=High(reach>20?-1.15f:-.9f)+new Vector3(.59f,.04f,.33f);
                    float fold=.105f*Mathf.Sin(1.7f*j+i);
                    var mid=(l+r)*.5f+sideways*fold;
                    var fringe=mid+drop+sideways*fold-High(.06f);
                    var fabric=colours[(i+j)%5];
                    Face(fabric,l,mid,fringe,l+drop);Face(fabric,mid,r,r+drop,fringe);
                }
                if(reach>20)Box(Wood,ray*reach+High(2.37f),sideways*.055f,High(1.01f),ray*.055f);
            }
        }
        void Petals(float baseY,float radius,float height)
        {
            Vector3 At(float u,float v)
            {
                float t=.035f+.455f*Mathf.Abs(Mathf.Sin(u*9))+.033f*v;
                return Radial(u)*((radius+.037f)*Mathf.Cos(t))+High(baseY+(height+.037f)*Mathf.Sin(t));
            }
            for(int i=0;i<432;i++)
            {
                float a=Tau*i/432,b=Tau*(i+1)/432;
                Face(Yellow,At(a,0),At(b,0),At(b,1),At(a,1));
            }
        }
        void Niches()
        {
            // Rhythmic niches at the foot of the dome. The reliefs are abstracted.
            for(int i=0;i<108;i++)
            {
                var d=Radial(i*Tau/108);var e=Vector3.Cross(Vector3.up,d);
                Box(Red,d*19.69f+High(5.46f),e*.413f,High(.59f),d*.081f);
                Box(Wood,d*19.77f+High(5.46f),e*.335f,High(.518f),d*.065f);
                Box(Gold,d*19.83f+High(5.43f),e*.105f,High(.264f),d*.048f);
                Box(Gold,d*19.85f+High(5.16f),e*.23f,High(.075f),d*.055f);
            }
        }
        void Pyramid(float bottom,float top,float r,float upper,int m)
        {
            for(int i=0;i<4;i++)
            {
                var d=Radial(i*Tau/4);var e=Vector3.Cross(Vector3.up,d);
                Face(m,(d-e)*r+High(bottom),(d+e)*r+High(bottom),(d+e)*upper+High(top),(d-e)*upper+High(top));
            }
        }
        // These two mapped 17 m structures flank the eastern approach.
        // The stepped profile and ornament are interpretations.
        public void Shikhara(Vector3 centre,float radius)
        {
            int first=p.Count;
            void PlinthLevel(int colour,float from,float to,float fraction)
            {
                float side=radius*.68f*fraction;
                Box(colour,High((from+to)*.5f),Vector3.right*side,High((to-from)*.5f),Vector3.forward*side);
            }
            PlinthLevel(Stone,-2,.32f,1);
            PlinthLevel(Lime,.32f,1,.95f);
            PlinthLevel(Cream,1,1.24f,1);
            PlinthLevel(Lime,1.24f,5.3f,.81f);
            for(int side=0;side<4;side++)
            {
                var n=Radial(side*Tau/4);var across=Vector3.Cross(Vector3.up,n);
                Box(Wood,n*radius*.561f+High(2.62f),across*.67f,High(1.35f),n*.064f);
                Box(Gold,n*radius*.59f+High(4.15f),across*.84f,High(.07f),n*.12f);
                for(int j=-1;j<=1;j+=2)
                    Box(Cream,n*radius*.58f+across*(j*1.54f)+High(3.27f),across*.18f,High(2.06f),n*.21f);
            }
            PlinthLevel(Stone,5.3f,5.47f,.97f);
            PlinthLevel(Lime,5.47f,5.86f,1);
            float R(float t)=>radius*(.55f-.12f*t-.32f*t*t);
            for(int level=0;level<16;level++)
            {
                float bottom=5.86f+.54f*level;
                float w=R(level/16f);
                Pyramid(bottom,bottom+.54f,w,R((level+1)/16f),Lime);
                PlinthLevel(level%4==0?Cream:Lime,bottom,bottom+.085f,(w+.08f)/(.68f*radius));
            }
            Spin(Gold,(14.45f,.52f),(14.62f,.85f),(14.82f,.85f),(15.1f,.49f),
                (15.41f,.66f),(15.93f,.34f),(16.13f,.12f),(17f,0));
            var turn=Quaternion.Euler(0,22,0);
            for(int i=first;i<p.Count;i++)p[i]=centre+turn*p[i];
        }
        public void Stupa(bool boudha)
        {
            if(boudha)
            {
                Terrace(-1.8f,1.55f,1);Terrace(1.55f,3.04f,.82f);Terrace(3.04f,4.57f,.673f);
                var d=Radial(.177f);var across=Vector3.Cross(Vector3.up,d);
                for(int i=0;i<25;i++)
                {
                    var top=1.68f+i*.126f;
                    Box(Stone,d*(34.2f-i*.345f)+High((1.50f+top)/2),across*1.8f,
                        High((top-1.50f)/2),d*.173f);
                }
                Spin(Lime,(4.5f,19.72f),(6.42f,19.72f),(6.42f,17.8f));
                Band(Stone,4.57f,20.05f,.18f);Band(Red,6.11f,19.92f,.16f);Band(Gold,6.29f,20.05f,.16f);
                Niches();
                Dome(Lime,6.36f,18,12.4f);Petals(6.36f,18,12.4f);
            }
            else
            {
                // The smaller hilltop dome occupies the mapped 26.7 m circle.
                Spin(Stone,(-4,13.36f),(1.28f,13.36f),(1.4f,13.1f));
                Band(Red,1.36f,13.39f,.143f);Band(Gold,1.5f,13.31f,.18f);
                Dome(Lime,1.57f,13.05f,10.55f);
            }
            float baseY=boudha?17.62f:11.22f,half=boudha?5.53f:3.69f;
            Spin(Gold,(baseY-.65f,half*1.62f),(baseY,half*1.52f),(baseY,0));
            Band(Red,baseY-.51f,half*1.66f,.14f);
            Wisdom(baseY,half);
            float rise=boudha?.726f:.797f;
            for(int j=0;j<13;j++)
            {
                float r=Mathf.Lerp(half*.98f,.75f,j/13f),next=Mathf.Lerp(half*.98f,.75f,(j+1)/13f);
                float y=baseY+half*1.046f+j*rise;
                if(boudha)
                {
                    Pyramid(y-.095f,y+rise+.02f,r,next,Gold);
                    Box(Red,High(y+.04f),Vector3.right*(r+.09f),High(.054f),Vector3.forward*(r+.09f));
                    Box(Gold,High(y+.138f),Vector3.right*(r+.16f),High(.053f),Vector3.forward*(r+.16f));
                }
                else
                {
                    Spin(Gold,(y-.12f,r),(y+rise,next));
                    Band(Red,y,r+.12f,.12f);Band(Gold,y+.12f,r+.19f,.126f);
                }
            }
            float summit=baseY+half*1.046f+13*rise;
            Spin(Gold,(summit-.15f,.78f),(summit+.17f,2.15f),(summit+.33f,2.25f),
                (summit+.67f,1.24f),(summit+.94f,.41f),(summit+1.19f,.37f),
                (summit+1.46f,.58f),(summit+1.82f,.35f),(boudha?36:summit+2.86f,0));
            Band(Red,summit+.18f,2.25f,.081f);
            if(boudha)Flags(summit+.51f,36.15f,3.34f,24,39);
            else Flags(summit+.47f,13.16f,2,16,23);
        }

        void Window(Vector3 d,float radius,float y,float w,float height)
        {
            var e=Vector3.Cross(Vector3.up,d);
            Vector3 P(float u,float v,float depth)=>d*(radius+depth)+e*u+High(y+v);
            // Framed arched openings wrap around the tapered white shaft.
            Box(Shadow,P(0,height*.5f,0),e*(w+.11f),High(height*.5f),d*.086f);
            Box(Glass,P(0,height*.5f,.084f),e*w,High(height*.5f),d*.058f);
            Box(Stone,P(0,-.076f,.065f),e*(w+.23f),High(.075f),d*.21f);
            Box(Ink,P(0,height*.5f,.15f),e*.037f,High(height*.5f),d*.021f);
            Box(Ink,P(0,height-.02f,.147f),e*w,High(.027f),d*.027f);
            Vector3 Arc(float t,float size,float depth)=>P(size*Mathf.Cos(t),height+size*Mathf.Sin(t),depth);
            for(int k=0;k<12;k++)
            {
                float a=Mathf.PI*k/12,b=Mathf.PI*(k+1)/12;
                int v=V(P(0,height,.142f),.5f,0);
                V(Arc(a,w,.142f),Mathf.Cos(a),Mathf.Sin(a));
                V(Arc(b,w,.142f),Mathf.Cos(b),Mathf.Sin(b));
                Tri(Glass,v,v+1,v+2);
                Face(Shadow,Arc(a,w,.143f),Arc(a,w+.11f,.144f),Arc(b,w+.11f,.144f),Arc(b,w,.143f));
            }
        }
        public void Tower()
        {
            Spin(Stone,(-1.6f,9.06f),(.52f,9.06f),(.66f,8.89f),(.66f,0));
            Spin(Lime,(.55f,8.56f),(1.57f,8.56f),(1.93f,7.75f));
            Band(Cream,1.69f,8.56f,.2f);
            for(int i=0;i<9;i++)
            {
                float y=1.86f+i*6.63f,r=7.65f-i*.24f;
                Spin(Lime,(y-.07f,r),(y+6.66f,r-.24f));
                Band(Shadow,y+.06f,r+.15f,.15f);Band(Cream,y+.21f,r+.30f,.25f);
                Band(Lime,y+.46f,r+.22f,.23f);
                Band(Stone,y+5.96f,r-.05f,.09f);
                for(int j=0;j<12;j++)
                {
                    var d=Radial(j*Tau/12);
                    bool entrance=i==0&&j%3==0;
                    Window(d,r-.064f,y+(entrance?.72f:2.19f),entrance?.85f:.54f,entrance?3.33f:1.95f);
                }
            }
            // Balcony ledge, cornice, rails and columns. The model reaches 82 m
            // including its finial, measured above the centre's local terrain.
            Spin(Cream,(61.21f,5.58f),(61.7f,6.14f),(62.31f,7.06f),(62.5f,7.98f),
                (62.93f,7.98f),(62.93f,0));
            Band(Shadow,62.42f,8.03f,.14f);Band(Lime,62.75f,8.16f,.25f);
            Spin(Glass,(62.9f,5.48f),(68.78f,5.48f));
            for(int i=0;i<40;i++)
            {
                var d=Radial(i*Tau/40);var e=Vector3.Cross(Vector3.up,d);
                Box(Lime,d*6.24f+High(65.86f),e*.14f,High(2.87f),d*.155f);
                Box(Cream,d*6.24f+High(68.33f),e*.25f,High(.19f),d*.25f);
                Box(Ink,d*7.88f+High(63.61f),e*.04f,High(.69f),d*.04f);
            }
            foreach(float y in new[]{63.34f,63.75f,64.26f})Spin(Ink,(y,7.91f),(y+.077f,7.91f));
            Spin(Lime,(68.56f,5.41f),(68.64f,7.83f),(69.16f,7.83f),(69.40f,5.92f),(70.13f,5.92f),(70.13f,0));
            Band(Cream,69.03f,7.99f,.24f);Band(Stone,69.87f,6.12f,.145f);
            Dome(Lime,70,5.72f,6.32f);
            Spin(Gold,(76.1f,1.5f),(76.57f,1.5f),(76.85f,.61f),(77.51f,1.03f),
                (78.12f,.66f),(78.25f,.23f),(81.36f,.15f),(82,0));
        }
    }
}
