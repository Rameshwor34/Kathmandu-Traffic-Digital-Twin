using System;
using System.Collections.Generic;
using UnityEngine;

// Walking freely through the city, greeting people and finding landmarks.
public sealed partial class Core120World
{
    public bool Strolling {get;private set;}
    float stride,footYaw,footPitch;
    sealed class Sight
    {
        public string name,note;public Vector2 at;public float reach;
        public Sight(string n,string t,float x,float z,float r){name=n;note=t;at=new(x,z);reach=r;}
    }
    static readonly Sight[] sights={
        new("Gaddi Baithak","White neoclassical palace wing, 1908",-1436,-1100,24),
        new("Kumari House","Home of the living goddess",-1457,-1110,22),
        new("Basantapur Tower","Nine-storey tower of the old palace",-1351,-1112,24),
        new("Maju Dega","Shiva temple on a high stepped base",-1497,-1053,26),
        new("Kasthamandap","Wooden pavilion, rebuilt after the 2015 earthquake",-1536,-1089,24),
        new("Jagannath Temple","Known for its carved roof struts",-1393,-1011,20),
        new("Taleju Temple","Temple of the Malla kings' goddess",-1320,-984,34),
        new("Dharahara","Tower rebuilt after the 2015 earthquake",-911,-1472,45),
        new("Rani Pokhari","The queen's pond, 17th century",-543,-672,75),
        new("Garden of Dreams","Walled garden from the 1920s",-630,28,50),
        new("Narayanhiti Palace","Former royal palace, now a museum",-107,184,110),
        new("Krishna Mandir, Patan","Stone temple of 1637",310,-4473,22),
        new("Mani Keshar Chowk, Patan","Palace court of the Patan Museum",332,-4491,22),
        new("Taleju Temple, Patan","Tall palace temple beside the square",330,-4521,22),
        new("Swayambhu","Hilltop stupa above the valley",-3036,152,60),
        new("Pashupatinath","Shiva temple beside the Bagmati",2648,-400,80),
        new("Boudhanath","One of the largest stupas in Nepal",4031,778,90)};
    readonly HashSet<string> found=new();
    Sight justFound;
    float foundAt=-99;
    public int Found=>found.Count;
    void ReadFound()
    {
        foreach(var n in PlayerPrefs.GetString("ktdt.found","").Split('|'))if(Array.Exists(sights,s=>s.name==n))found.Add(n);
    }
    // Step out of the flying view at the nearest clear ground, or return to it.
    public void Foot(bool on)
    {
        if(on==Strolling||Riding&&on)return;
        Strolling=on;
        if(!on)return;
        var t=cam.transform;footYaw=t.eulerAngles.y;footPitch=0;
        var p=Horizontal(t.position);
        for(int i=0;i<220&&Blocked(p);i++)
        {
            float a=i*2.4f,r=.9f*Mathf.Sqrt(i);
            p=Horizontal(t.position)+new Vector2(Mathf.Cos(a),Mathf.Sin(a))*r;
        }
        t.position=new Vector3(p.x,Ground(p.x,p.y)+1.85f,p.y);
        cam.nearClipPlane=.12f;cam.fieldOfView=64;
        Notify("On foot");
    }
    bool Blocked(Vector2 p)
    {
        foreach(var car in previousCars)if(car.Gap(p)<.32f&&car.Gap(p)<car.Gap(Horizontal(cam.transform.position)))return true;
        if(InPalace(p.x,p.y,.55f)||InTemple(p.x,p.y,.35f)||InsideBlock(p))return true;
        foreach(var pair in nearWalls)
            if(CloseTile(pair.Key,p,3))foreach(var e in pair.Value)
                if(SegmentGap(p,new(e.x,e.z),new(e.u,e.v))<.45f*.45f)return true;
        return false;
    }
    void FootStep(float dt,Vector2 push,bool run,Vector2 turn)
    {
        footYaw+=turn.x;footPitch=Mathf.Clamp(footPitch-turn.y,-70,70);
        var t=cam.transform;var p=Horizontal(t.position);
        float pace=push.sqrMagnitude<.01f?0:run?5.2f:1.9f;
        if(pace>0)
        {
            var way=Quaternion.Euler(0,footYaw,0)*new Vector3(push.x,0,push.y).normalized;
            var step=Horizontal(way)*pace*dt;
            bool stuck=Blocked(p);
            if(stuck||!Blocked(p+step))p+=step;
            else if(!Blocked(p+new Vector2(step.x,0)))p.x+=step.x;
            else if(!Blocked(p+new Vector2(0,step.y)))p.y+=step.y;
            p.x=Mathf.Clamp(p.x,West+5,West+11995);p.y=Mathf.Clamp(p.y,North-10075,North-5);
            stride+=pace*dt;
        }
        float bob=Mathf.Sin(stride*4.3f)*(run?.045f:.022f)*(pace>0?1:0);
        float y=Mathf.Lerp(t.position.y,Ground(p.x,p.y)+1.85f+bob,Mathf.Clamp01(dt*12));
        t.SetPositionAndRotation(new Vector3(p.x,y,p.y),Quaternion.Euler(footPitch,footYaw,0));
    }
    void ExploreStep(float dt)
    {
        if(Riding)Strolling=false;
        if(!Riding&&!mapOpen&&Input.GetKeyDown(KeyCode.X))Foot(!Strolling);
        RitualStep(dt);
        var at=Horizontal(cam.transform.position);
        if(cam.transform.position.y-Ground(at.x,at.y)>30)return;
        foreach(var s in sights)
        {
            if((s.at-at).sqrMagnitude>s.reach*s.reach||!found.Add(s.name))continue;
            justFound=s;foundAt=Time.realtimeSinceStartup;
            PlayerPrefs.SetString("ktdt.found",string.Join("|",found));PlayerPrefs.Save();
        }
    }
    static readonly string[] hellos={"नमस्ते!","नमस्कार!","नमस्ते, कता जाने?","चिया खानु भयो?","स्वागत छ!"};
    void ExploreHud(float w,float h,float factor)
    {
        if(currentPatch>=0)return;
        float since=Time.realtimeSinceStartup-foundAt;
        if(justFound!=null&&since<6)
        {
            float fade=Mathf.Clamp01(Mathf.Min(since*3,(6-since)*2));
            Fill(new Rect(w/2-250,150,500,92),new Color(ink.r,ink.g,ink.b,.93f*fade),12);
            Caption(new Rect(w/2-240,157,480,22),"PLACE FOUND   "+found.Count+" of "+sights.Length,new Color(mint.r,mint.g,mint.b,fade),12,true,TextAnchor.MiddleCenter);
            Caption(new Rect(w/2-240,179,480,32),justFound.name,new Color(1,1,.95f,fade),24,true,TextAnchor.MiddleCenter);
            Caption(new Rect(w/2-240,211,480,24),justFound.note,new Color(pale.r,pale.g,pale.b,fade),14,false,TextAnchor.MiddleCenter);
        }
        if(Riding)return;
        Sight next=null;float gap=1e9f;
        var at=Horizontal(cam.transform.position);
        foreach(var s in sights){float d=(s.at-at).magnitude;if(!found.Contains(s.name)&&d<gap){gap=d;next=s;}}
        Fill(new Rect(18,104,324,30),ink,8);
        if(next!=null)
        {
            float turn=Mathf.DeltaAngle(cam.transform.eulerAngles.y,Mathf.Atan2(next.at.x-at.x,next.at.y-at.y)*Mathf.Rad2Deg);
            string arrow="↑↗→↘↓↙←↖".Substring(Mathf.RoundToInt(Mathf.Repeat(turn,360)/45)%8,1);
            Caption(new Rect(34,105,300,27),found.Count+"/"+sights.Length+"   "+arrow+"  "+next.name+"   "+DistanceLabel(gap),ember,13,true);
        }
        else Caption(new Rect(34,105,300,27),"All "+sights.Length+" places found",ember,13,true);
        if(ActionButton(new Rect(w-205,120,187,40),Strolling?"Fly    X":"Walk here    X",Strolling))Foot(!Strolling);
        if(!Strolling)return;
        if(footAction!="")
        {
            Fill(new Rect(w/2-130,h-118,260,38),ink,10);
            Caption(new Rect(w/2-130,h-118,260,38),"N   "+footAction,ember,16,true,TextAnchor.MiddleCenter);
        }
        if(Time.realtimeSinceStartup-greetedAt>4)return;
        var spot=cam.WorldToScreenPoint(greetedPerson+Vector3.up*2.05f);
        if(spot.z<0)return;
        var bubble=new Rect(spot.x/factor-95,(Screen.height-spot.y)/factor-34,190,32);
        Fill(bubble,new Color(.97f,.96f,.91f,.95f),14);
        Caption(bubble,greeting,ink,16,true,TextAnchor.MiddleCenter);
    }
}
