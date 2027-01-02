using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering.HighDefinition;

// Things to do on foot: greet people, turn prayer wheels, light butter lamps. People walk clockwise round Boudhanath.
// The wheels, lamps and walkers are illustrative; their numbers and places are not surveyed.
public sealed partial class Core120World
{
    sealed class PrayerWheel {public Transform body;public float speed,angle;}
    readonly List<PrayerWheel> wheels=new();
    readonly List<(Vector3 at,Renderer flame)> butter=new();
    // Corners of the mapped boundary wall round Boudhanath, metres from its centre.
    static readonly Vector2[] koraWall={
        new(1.37f,49.07f),new(2.54f,48.84f),new(11.19f,47.09f),new(12.36f,46.65f),new(21.80f,43.07f),new(22.93f,42.65f),
        new(29.17f,36.34f),new(36.27f,29.17f),new(38.31f,27.11f),new(40.68f,20.33f),new(42.33f,15.80f),new(45.12f,11.35f),
        new(48.55f,6.01f),new(46.16f,-19.75f),new(45.10f,-20.98f),new(38.53f,-28.63f),new(31.96f,-36.28f),new(26.94f,-42.13f),
        new(24.71f,-42.95f),new(15.24f,-46.43f),new(6.17f,-49.55f),new(-4.26f,-48.14f),new(-14.25f,-46.78f),new(-31.49f,-38.49f),
        new(-38.64f,-31.38f),new(-40.73f,-29.31f),new(-43.40f,-22.68f),new(-47.17f,-13.33f),new(-47.64f,-12.18f),new(-47.46f,-3.34f),
        new(-47.26f,6.75f),new(-43.80f,16.22f),new(-40.34f,25.48f),new(-33.23f,32.89f),new(-28.12f,38.21f),new(-25.69f,39.40f),
        new(-16.64f,43.86f),new(-9.16f,47.55f),new(-7.44f,47.80f)};
    Transform ritual;
    AudioSource chime;
    AudioClip bell,horn;
    Light glow;
    Material flameOn;
    int litLamps;
    float greetedAt=-99,hornAt=-99,heldFor;
    Vector3 greetedPerson;
    string greeting="";
    public int WheelsTurned {get;private set;}
    public int PrayerWheels=>wheels.Count;
    public int LampsLit=>litLamps;
    Vector2 Self=>Strolling&&!Riding?Horizontal(cam.transform.position):RiderPosition;

    static AudioClip Tone(string name,float seconds,Func<float,float> wave)
    {
        const int rate=22050;
        var data=new float[(int)(seconds*rate)];
        for(int i=0;i<data.Length;i++)data[i]=Mathf.Clamp(wave(i/(float)rate),-1,1);
        var clip=AudioClip.Create(name,data.Length,1,rate,false);clip.SetData(data,0);
        return clip;
    }
    void PrepareRitual()
    {
        ritual=Node("Prayer wheels and lamps (illustrative)").transform;
        // Small bronze bell: inharmonic partials that fade at different rates.
        bell=Own(Tone("Bell",2.6f,t=>.2f*(Mathf.Sin(6.2832f*1046*t)*Mathf.Exp(-2.0f*t)+.6f*Mathf.Sin(6.2832f*2793*t)*Mathf.Exp(-3.4f*t)+
            .35f*Mathf.Sin(6.2832f*5650*t)*Mathf.Exp(-6*t))));
        horn=Own(Tone("Horn",.42f,t=>.12f*(Mathf.Sign(Mathf.Sin(6.2832f*415*t))+Mathf.Sign(Mathf.Sin(6.2832f*349*t)))*Mathf.Clamp01(t*40)*Mathf.Clamp01((.42f-t)*22)));
        chime=ritual.gameObject.AddComponent<AudioSource>();chime.playOnAwake=false;chime.spatialBlend=0;
        var wood=Lit(new Color(.30f,.10f,.07f),.3f);var dark=Lit(new Color(.045f,.03f,.028f),.1f);
        var gold=Lit(new Color(.83f,.55f,.17f),.62f);var red=Lit(new Color(.52f,.06f,.045f),.4f);
        foreach(var m in new[]{gold}){m.SetFloat("_Metallic",.75f);HDMaterial.ValidateMaterial(m);}
        flameOn=Lit(new Color(1,.62f,.2f),.1f);
        flameOn.SetColor("_EmissiveColor",new Color(9,3.9f,.9f));flameOn.SetFloat("_EmissiveExposureWeight",.35f);
        HDMaterial.ValidateMaterial(flameOn);
        var drum=Drum();
        var frames=new List<Vector3>();var tris=new[]{new List<int>(),new List<int>()};
        void Slab(int m,Vector3 c,Vector3 x,Vector3 y,Vector3 z)
        {
            foreach(var (u,v,n) in new[]{(x,y,z),(z,y,-x),(-x,y,-z),(-z,y,x),(x,-z,y)})
            {
                int k=frames.Count;
                frames.Add(c+n-u-v);frames.Add(c+n+u-v);frames.Add(c+n+u+v);frames.Add(c+n-u+v);
                bool outward=Vector3.Dot(Vector3.Cross(u,v),n)>0;
                foreach(int i in outward?new[]{0,1,2,2,3,0}:new[]{2,1,0,0,3,2})tris[m].Add(k+i);
            }
        }
        void Wheel(Vector2 p,Vector2 n)
        {
            var o=new Vector3(p.x,Ground(p.x,p.y)+.16f,p.y);
            var z=new Vector3(n.x,0,n.y);var x=Vector3.Cross(Vector3.up,z);
            Slab(1,o+Vector3.up*1.12f+z*.03f,x*.42f,Vector3.up*.52f,z*.02f);
            Slab(0,o+Vector3.up*1.70f+z*.22f,x*.52f,Vector3.up*.07f,z*.26f);
            Slab(0,o+Vector3.up*.56f+z*.20f,x*.50f,Vector3.up*.06f,z*.22f);
            Slab(0,o+Vector3.up*1.13f+x*.46f+z*.19f,x*.04f,Vector3.up*.52f,z*.19f);
            Slab(0,o+Vector3.up*1.13f-x*.46f+z*.19f,x*.04f,Vector3.up*.52f,z*.19f);
            var body=Node("Prayer wheel",ritual);
            body.AddComponent<MeshFilter>().sharedMesh=drum;
            body.AddComponent<MeshRenderer>().sharedMaterials=new[]{gold,red};
            body.transform.position=o+Vector3.up*1.13f+z*.24f;
            wheels.Add(new PrayerWheel{body=body.transform,angle=Mix(p.x,p.y)%360});
        }
        var plinth=koraWall;
        for(int j=0;j<plinth.Length;j++)
        {
            Vector2 a=plinth[j],b=plinth[(j+1)%plinth.Length],d=b-a;
            float length=d.magnitude;d/=length;
            if(length>20)continue; // the open side
            var n=new Vector2(-d.y,d.x);if(Vector2.Dot(n,(a+b)*.5f)<0)n=-n;
            int count=Mathf.FloorToInt((length-.5f)/1.45f);
            for(int i=0;i<count;i++)Wheel(BoudhaSite+a+d*(length*.5f+(i-(count-1)*.5f)*1.45f)+n*.16f,n);
        }
        for(int i=0;i<54;i++)
        {
            var n=Axis(i*360f/54);
            Wheel(SwayambhuSite+n*13.56f,n);
        }
        Geometry("Prayer wheel frames",ritual,frames.ToArray(),new Vector2[frames.Count],new[]{tris[0].ToArray(),tris[1].ToArray()},new[]{wood,dark});
        // A stepped rack of butter lamps on the open ground beside each stupa.
        var cup=Cone(.045f,.06f,.035f);var tongue=Cone(.014f,.075f,.001f);
        foreach(var (site,reach,yaw) in new[]{(BoudhaSite,57f,275f),(SwayambhuSite,16.2f,60f)})
        {
            var n=Axis(yaw);var side=new Vector2(-n.y,n.x);
            var p=site+n*reach;
            var o=new Vector3(p.x,Ground(p.x,p.y)+.16f,p.y);
            var z=new Vector3(n.x,0,n.y);var x=new Vector3(side.x,0,side.y);
            frames.Clear();tris[0].Clear();tris[1].Clear();
            for(int s=0;s<3;s++)Slab(0,o+Vector3.up*(.40f+s*.09f)+z*(.28f-s*.28f),x*1.35f,Vector3.up*(.40f+s*.09f),z*.14f);
            Geometry("Butter lamp rack",ritual,frames.ToArray(),new Vector2[frames.Count],new[]{tris[0].ToArray()},new[]{wood});
            for(int s=0;s<3;s++)for(int i=0;i<16;i++)
            {
                var at=o+Vector3.up*(.80f+s*.18f)+z*(.28f-s*.28f)+x*(-1.2f+i*.16f);
                var c=Node("Lamp",ritual);c.transform.position=at;
                c.AddComponent<MeshFilter>().sharedMesh=cup;c.AddComponent<MeshRenderer>().sharedMaterial=gold;
                var f=Node("Flame",c.transform);f.transform.localPosition=Vector3.up*.055f;
                f.AddComponent<MeshFilter>().sharedMesh=tongue;
                var r=f.AddComponent<MeshRenderer>();r.sharedMaterial=flameOn;r.shadowCastingMode=UnityEngine.Rendering.ShadowCastingMode.Off;
                r.enabled=Mix(at.x,at.z+i)%5<2;
                butter.Add((at,r));
            }
        }
        glow=Node("Lamp glow",ritual).AddComponent<Light>();
        glow.type=LightType.Point;glow.color=new Color(1,.58f,.25f);glow.range=9;
        var hd=glow.gameObject.AddComponent<HDAdditionalLightData>();hd.EnableShadows(false);glow.enabled=false;
    }
    Mesh Cone(float low,float height,float high)
    {
        const int sides=10;
        var p=new List<Vector3>();var t=new List<int>();
        for(int i=0;i<=sides;i++)
        {
            var d=new Vector3(Mathf.Sin(i*Mathf.PI*2/sides),0,Mathf.Cos(i*Mathf.PI*2/sides));
            p.Add(d*low);p.Add(d*high+Vector3.up*height);
            if(i<sides)foreach(int k in new[]{0,2,1,1,2,3})t.Add(2*i+k);
        }
        var m=Own(new Mesh{name="Cone"});m.SetVertices(p);m.SetTriangles(t,0);m.RecalculateNormals();m.RecalculateBounds();
        return m;
    }
    // A drum with gold ends and bands and a red body.
    Mesh Drum()
    {
        const int sides=20;
        var p=new List<Vector3>();var t=new[]{new List<int>(),new List<int>()};
        (float y,float r)[] line={(-.44f,0),(-.44f,.05f),(-.31f,.05f),(-.31f,.17f),(-.29f,.185f),(-.22f,.185f),(-.22f,.172f),(-.03f,.172f),(-.03f,.18f),
            (.03f,.18f),(.03f,.172f),(.22f,.172f),(.22f,.185f),(.29f,.185f),(.31f,.17f),(.37f,.05f),(.48f,.03f),(.48f,0)};
        for(int j=0;j+1<line.Length;j++)
        {
            int m=j is 6 or 10?1:0,k=p.Count;
            for(int i=0;i<=sides;i++)
            {
                var d=new Vector3(Mathf.Sin(i*Mathf.PI*2/sides),0,Mathf.Cos(i*Mathf.PI*2/sides));
                // Raised letters are suggested by a shallow ripple on the red body.
                float ripple=m==1&&i%5<2?.006f:0;
                p.Add(d*(line[j].r+ripple)+Vector3.up*line[j].y);p.Add(d*(line[j+1].r+ripple)+Vector3.up*line[j+1].y);
                if(i<sides)foreach(int q in new[]{0,2,1,1,2,3})t[m].Add(k+2*i+q);
            }
        }
        var mesh=Own(new Mesh{name="Prayer wheel"});
        mesh.SetVertices(p);mesh.subMeshCount=2;mesh.SetTriangles(t[0],0);mesh.SetTriangles(t[1],1);
        mesh.RecalculateNormals();mesh.RecalculateBounds();
        return mesh;
    }
    // Distance from the centre of a stupa to its outer wall in one compass direction.
    static float WallAt(bool boudha,float angle)
    {
        if(!boudha)return 13.4f;
        var d=Axis(angle);
        for(int j=0;j<koraWall.Length;j++)
        {
            Vector2 a=koraWall[j],e=koraWall[(j+1)%koraWall.Length]-a;
            float cross=Cross2(d,e);
            if(Mathf.Abs(cross)<1e-5f)continue;
            float r=Cross2(a,e)/cross,t=Cross2(a,d)/cross;
            if(r>0&&t>=0&&t<=1)return r;
        }
        return 50;
    }
    // Devotees walk the kora clockwise, with the stupa on their right.
    void StageKora(Vector2 focus)
    {
        foreach(var (site,ring,count) in new[]{(BoudhaSite,2.1f,72),(SwayambhuSite,2.0f,12)})
        {
            if((site-focus).sqrMagnitude>140*140)continue;
            for(int i=0;i<count;i++)
            {
                float r=ring+i%4*.5f,angle=i*360f/count+i%3*2.5f;
                var p=site+Axis(angle)*(r+WallAt(ring>2.05f,angle));
                roles.Add(new Role{at=new Vector3(p.x,Ground(p.x,p.y)+.16f,p.y),to=new Vector3(site.x,0,site.y),yaw=angle,ring=r,act=Act.Walk,pick=i*7+3});
            }
        }
    }
    int NearWheel(Vector2 at,float reach)
    {
        int best=-1;float gap=reach*reach;
        for(int i=0;i<wheels.Count;i++)
        {
            float d=(Horizontal(wheels[i].body.position)-at).sqrMagnitude;
            if(d<gap){gap=d;best=i;}
        }
        return best;
    }
    bool NearLamps(Vector2 at)
    {
        foreach(var b in butter)if((Horizontal(b.at)-at).sqrMagnitude<2.3f*2.3f)return true;
        return false;
    }
    bool NearPerson(out Role near)
    {
        near=default;float best=3.4f*3.4f;var eye=cam.transform.position;
        foreach(var r in roles)
        {
            if(r.act==Act.Walk)continue;
            float d=(Horizontal(r.at)-Horizontal(eye)).sqrMagnitude;
            if(d<best&&Vector3.Dot(r.at-eye,cam.transform.forward)>0){best=d;near=r;}
        }
        return best<3.4f*3.4f;
    }
    string footAction="";
    void RitualStep(float dt)
    {
        if(!ritual)return;
        var at=Horizontal(cam.transform.position);
        bool close=(at-BoudhaSite).sqrMagnitude<160*160||(at-SwayambhuSite).sqrMagnitude<160*160;
        if(ritual.gameObject.activeSelf!=close&&!close)chime.Stop();
        foreach(Transform t in ritual)if(t.gameObject.activeSelf!=close)t.gameObject.SetActive(close);
        footAction="";
        if(Strolling&&!mapOpen)
        {
            int wheel=close?NearWheel(at,1.6f):-1;
            bool lampsNear=close&&NearLamps(at),person=NearPerson(out var who);
            footAction=lampsNear?"Light a butter lamp":wheel>=0?"Spin the prayer wheel":person?"Say namaste":"";
            if(footAction!=""&&Input.GetKeyDown(KeyCode.N))
            {
                if(lampsNear)LightLamp(at);else if(wheel>=0)SpinWheel(wheel);
                else{greetedAt=Time.realtimeSinceStartup;greetedPerson=who.at;greeting=hellos[who.pick%hellos.Length];}
            }
        }
        if(!close)return;
        foreach(var w in wheels)
        {
            if(w.speed<.5f)continue;
            w.speed*=Mathf.Exp(-.28f*dt);w.angle+=w.speed*dt;
            w.body.rotation=Quaternion.Euler(0,w.angle,0);
        }
        bool any=false;Vector3 middle=default;int n=0;
        foreach(var b in butter)if(b.flame.enabled&&(Horizontal(b.at)-at).sqrMagnitude<60*60)
        {
            any=true;middle+=b.at;n++;
            b.flame.transform.localScale=new Vector3(1,.85f+.22f*Mathf.PerlinNoise(Time.time*3.1f,b.at.x*7+b.at.z),1);
        }
        glow.enabled=any&&(hour<6.2f||hour>17.3f);
        if(any){glow.transform.position=middle/n+Vector3.up*.35f;glow.intensity=900+200*Mathf.PerlinNoise(Time.time*4,2);}
    }
    public void SpinWheel(int i)
    {
        wheels[i].speed=Mathf.Min(900,wheels[i].speed+430);WheelsTurned++;
        if(chime)chime.PlayOneShot(bell,.8f);
    }
    public void LightLamp(Vector2 at)
    {
        int best=-1;float gap=3*3;
        for(int i=0;i<butter.Count;i++)
        {
            float d=(Horizontal(butter[i].at)-at).sqrMagnitude;
            if(!butter[i].flame.enabled&&d<gap){gap=d;best=i;}
        }
        if(best<0){Notify("Every lamp is lit");return;}
        butter[best].flame.enabled=true;litLamps++;
        if(chime)chime.PlayOneShot(bell,.35f);
    }
    // A driver held up by the visitor for a while sounds the horn.
    void HeldDriver(bool held,float dt)
    {
        heldFor=held?heldFor+dt:0;
        if(heldFor<2.2f||Time.realtimeSinceStartup-hornAt<6)return;
        hornAt=Time.realtimeSinceStartup;
        if(chime)chime.PlayOneShot(horn,.7f);
    }
#if UNITY_EDITOR
    // Put a visitor on foot in the path of moving vehicles and play ten seconds. Nobody may be touched.
    public void CheckStroller()
    {
        bool foot=Strolling,ride=Riding,act=Interactive;float clock=cursor;
        var place=cam.transform.position;
        int cases=0,raw=0,hits=0,stopped=0;float nearest=99;
        try
        {
            Riding=false;Strolling=true;Interactive=true;
            for(int f=10;f<tracks.Length-20&&cases<40;f+=7)
            {
                int taken=0;
                foreach(var pair in tracks[f])
                {
                    if(taken==2)break;
                    var v=pair.Value;
                    if(v.speed<5||!tracks[f+4].TryGetValue(v.id,out var ahead)||!tracks[f+7].TryGetValue(v.id,out var beyond)||
                        (new Vector2(ahead.x-v.x,ahead.z-v.z)).magnitude<20)continue;
                    var spot=new Vector2(ahead.x,ahead.z);
                    // Nobody can step into a place where a vehicle already stands.
                    bool free=true;
                    foreach(var o in tracks[f].Values)
                        if(Mathf.Abs(o.x-spot.x)+Mathf.Abs(o.z-spot.y)<30&&CarBody(o,new Vector2(o.x,o.z),o.angle,o.speed).Gap(spot)<1)free=false;
                    if(!free)continue;
                    taken++;cases++;
                    // Without a response this vehicle would drive over the spot.
                    if((new Vector2(beyond.x,beyond.z)-spot).magnitude>3)raw++;
                    ResetFlow();
                    cam.transform.position=new Vector3(spot.x,Ground(spot.x,spot.y)+1.85f,spot.y);
                    float gap=99;bool held=false;
                    for(float t=f;t<f+10;t+=.05f)
                    {
                        At(t);
                        foreach(var car in previousCars){float now=car.Gap(spot);gap=Mathf.Min(gap,now);held|=car.velocity<.3f&&car.Gap(spot)<4;}
                    }
                    nearest=Mathf.Min(nearest,gap);
                    if(gap<.2f)hits++;
                    if(held)stopped++;
                }
            }
        }
        finally{Strolling=foot;Riding=ride;Interactive=act;ResetFlow();cam.transform.position=place;cursor=clock;YieldEvents=0;heldFor=0;}
        Debug.Log($"KTDT visitor on foot in the road: {cases} cases, {raw} would be driven over in the plain replay, {hits} touched with response, {stopped} stopped a driver close by, nearest {nearest:F2} m");
        if(cases<20||hits>0||stopped<cases/2)throw new InvalidOperationException("Drivers do not yield to a visitor on foot");
    }
#endif
}
