using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;
using Route=Core120Navigation.Trip;

public sealed partial class Core120World
{
    [Serializable] public class Site
    {
        public string name,ne,category,osm,aliases;
        public float x,z,distance;
        public Vector2 Centre=>new Vector2(x,z);
    }
    [Serializable] class Index {public Site[] places;}
    public Site[] Places {get;private set;}
    Core120Navigation network;
    Texture2D mapArt;
    public Route itinerary {get;private set;}
    public bool Riding {get;private set;}
    public float Travelled {get;private set;}
    public float Pace {get;private set;}
    public int NearbyStop=>chosen;
    public int GuidedView {get;private set;}
    public bool GuideActive=>mapOpen;
    int chosen,cue;
    bool mapOpen,cruise,hideHUD,finished;
    string search="",recent="";
    float look,lean,readout;
    GameObject rider;
    Core120Engine engine;
    bool engineEnabled;
    Vector2 startPos,scroll;
    readonly List<int> resultIds=new();
    readonly List<int> bookmarks=new();
    static Vector2 Horizontal(Vector3 p)=>new Vector2(p.x,p.z);
    public int LaneCount=>network?.Count??0;
    public static void CheckGuideFiles()
    {
        foreach(string name in new[]{"places.json","map.png","navigation.bin","traffic.json","patches.json",
            "tiles.json","lanes.bin","dallu.png","chakupat.png"})
            if(!File.Exists(Path.Combine(Data,name)))
                throw new FileNotFoundException($"Missing {name}. Rebuild the local city data using docs/Core120Guide.md.");
        foreach(string name in new[]{"surface.bin","streets.bin","satellite.jpg","objects.bin","signs.png",
            "details.bin","landcover.bin","channels.bin"})
            if(!File.Exists(Path.Combine(Region,name)))
                throw new FileNotFoundException($"Missing regional asset {name}. Follow docs/M20-M21.md.");
        if(!Directory.Exists(Path.Combine(Data,"tiles")))
            throw new DirectoryNotFoundException("Bake the core tiles using scripts/bake_core120.py.");
    }
    public void PrepareGuide()
    {
        if(network!=null)return;
        CheckGuideFiles();
        Places=JsonUtility.FromJson<Index>(File.ReadAllText(Path.Combine(Data,"places.json")))?.places;
        if(Places==null||Places.Length<3)throw new InvalidDataException("No city guide");
        network=new Core120Navigation(Path.Combine(Data,"navigation.bin"));
        mapArt=ImageFile(Path.Combine(Data,"map.png"));
        mapArt.filterMode=FilterMode.Trilinear;
        rider=CreateRider(0);rider.SetActive(false);
        if(!FindFirstObjectByType<AudioListener>())cam.gameObject.AddComponent<AudioListener>();
        engine=cam.gameObject.AddComponent<Core120Engine>();
        Filter("");
        Debug.Log($"KTDT guide {Places.Length} destinations, {network.Count} connected SUMO lanes");
    }
    public int Filter(string value)
    {
        search=value;
        string query=value.Trim();
        resultIds.Clear();
        for(int i=0;i<Places.Length;i++)
        {
            var p=Places[i];
            if(query.Length==0||p.name.IndexOf(query,StringComparison.OrdinalIgnoreCase)>=0||
               (!string.IsNullOrEmpty(p.aliases)&&p.aliases.IndexOf(query,StringComparison.OrdinalIgnoreCase)>=0)||
               (!string.IsNullOrEmpty(p.ne)&&p.ne.Contains(query))||
               p.category.IndexOf(query,StringComparison.OrdinalIgnoreCase)>=0)resultIds.Add(i);
        }
        scroll=Vector2.zero;
        return resultIds.Count;
    }
    public void Guide(bool open)
    {
        if(network==null)return;
        mapOpen=open;
        if(open)
        {
            hideHUD=false;
            startPos=Riding?RiderPosition:Horizontal(cam.transform.position);
            Filter("");
            SelectStop(chosen);
        }
        else if(Riding)chosen=activeDestination;
    }
    int activeDestination;
    Route plan;
    public Route SelectStop(int index)
    {
        if(index<0||index>=Places.Length)throw new ArgumentOutOfRangeException(nameof(index));
        chosen=index;
        plan=network.Plan(startPos,Places[index].Centre);
        return plan;
    }
    public void LeaveJourney()
    {
        stopTrial=0;
        ResetFlow();
        StreetBudget(false);
        Riding=false;mapOpen=false;finished=false;manual=walking=false;
        if(rider)rider.SetActive(false);
        if(cam)cam.fieldOfView=48;
        if(traffic)traffic.SetActive(currentPatch<0);
        if(cam)
        {
            var a=cam.transform.eulerAngles;
            cam.transform.rotation=Quaternion.Euler(a.x,a.y,0);
        }
    }
    public void Visit(int n)
    {
        var p=Places[n];
        LeaveJourney();chosen=n;Strolling=false;
        if(!bookmarks.Contains(n))bookmarks.Add(n);
        float target=n==0?16:n==1?38:n==2?12:4;
        float distance=n==0?133:n==1?168:n==2?104:Mathf.Clamp(p.distance,65,580);
        cam.transform.rotation=Quaternion.Euler(n<=2?18:36,n==1?-27:22,0);
        cam.transform.position=new Vector3(p.x,Ground(p.x,p.z)+target,p.z)-cam.transform.forward*distance;
        cam.nearClipPlane=.22f;
        Clouds(true);Focus(p.x,p.z);
        Notify(p.name);
    }
    public void Notify(string message){recent=message;readout=Time.realtimeSinceStartup+4;}
    public void StartRide(int view=0)
    {
        if(plan==null||plan.Length<5)return;
        ResetFlow();
        StreetBudget(true);
        mapOpen=false;Riding=true;finished=false;manual=walking=false;
        activeDestination=chosen;
        stopTrial=0;itinerary=plan;Travelled=0;cue=0;lean=0;look=0;Pace=0;
        cruise=true;GuidedView=view;
        Clouds(true);cam.nearClipPlane=.095f;
        var p=itinerary.Sample(0);
        Focus(p.x,p.y);
        RidePose(0);
        Notify("Guided route   /   W accelerate    S brake    V camera");
    }
    public void LookAside(float degrees){look=degrees;}
    public void CameraMode(int mode)
    {
        GuidedView=mode%3;
        if(Riding)RidePose(0);
    }
    public void SeekRide(float distance)
    {
        stopTrial=0;
        if(Mathf.Abs(distance-Travelled)>3)ResetFlow();
        Travelled=Mathf.Clamp(distance,0,itinerary.Length);
        cue=0;
        while(cue<itinerary.cues.Count-1&&itinerary.cues[cue].at<Travelled-1)cue++;
        CheckArrival();
        RidePose(0);
    }
    public void RideAdvance(float dt,float throttle,bool handbrake)
    {
        if(!Riding||mapOpen||finished)return;
        float d=Travelled;
        if(handbrake||Mathf.Abs(throttle)>.01f)cruise=false;
        float bend=Mathf.Abs(Mathf.DeltaAngle(itinerary.Heading(d+2),itinerary.Heading(d+16)));
        float safe=Mathf.Lerp(12,3.2f,Mathf.Clamp01(bend/85));
        float requested=handbrake?0:cruise?safe:throttle>0?15:0;
        float braking=handbrake?11:throttle<0?7:cruise?4.8f:1.5f;
        requested=Mathf.Min(requested,Mathf.Sqrt(9*Mathf.Max(0,itinerary.Length-d)));
        float allowed=ClearSpeed(d,requested);
        if(allowed<requested)braking=Mathf.Max(6,braking);
        Pace=Mathf.MoveTowards(Pace,allowed,dt*(allowed>Pace?3.5f:braking));
        float advance=Mathf.Min(itinerary.Length,d+Pace*dt);
        if(RoadUserBlocked(itinerary.Sample(d),itinerary.Sample(advance),.52f))Pace=0;
        else Travelled=advance;
        while(cue<itinerary.cues.Count-1&&itinerary.cues[cue].at<Travelled-1)cue++;
        CheckArrival();
        RidePose(dt);
    }
    void CheckArrival()
    {
        if(Travelled<itinerary.Length-.05f){finished=false;return;}
        Travelled=itinerary.Length;
        Pace=0;
        if(!finished)
        {
            finished=true;
            if(!bookmarks.Contains(activeDestination))bookmarks.Add(activeDestination);
            Notify("Route complete   /   Tab to explore another place");
        }
    }
    void RidePose(float dt)
    {
        float d=Travelled;
        var p=RiderPosition;
        float yaw=manual?freeYaw:itinerary.Heading(d,1.4f);
        float curve=Mathf.DeltaAngle(itinerary.Heading(d-2),itinerary.Heading(d+2))*Mathf.Deg2Rad/4;
        float roll=Mathf.Clamp(-Mathf.Atan(Pace*Pace*curve/9.81f)*Mathf.Rad2Deg,-33,33);
        if(!manual)lean=dt==0?roll:Mathf.Lerp(lean,roll,1-Mathf.Exp(-6*dt));
        var pos=new Vector3(p.x,Ground(p.x,p.y)+(modelLanes?.405f:.25f),p.y);
        if(walking)
        {
            cam.fieldOfView=66;
            cam.transform.SetPositionAndRotation(pos+Vector3.up*1.63f,Quaternion.Euler(2,freeYaw,0));
            return;
        }
        var forward=Quaternion.Euler(0,yaw,0)*Vector3.forward;
        float pitch=Mathf.Atan2(Ground(p.x-2*forward.x,p.y-2*forward.z)-Ground(p.x,p.y),2)*Mathf.Rad2Deg;
        rider.transform.SetPositionAndRotation(pos,Quaternion.Euler(pitch,yaw,lean));
        rider.SetActive(GuidedView!=1);
        float dir=manual?freeYaw:itinerary.Heading(d,GuidedView==1?3:5);
        var t=cam.transform;
        if(GuidedView==1)
        {
            t.position=pos+Vector3.up*1.62f-forward*.55f;
            t.rotation=Quaternion.Euler(2+pitch*.6f,dir+look,lean*.3f);
            cam.fieldOfView=65;
        }
        else
        {
            bool above=GuidedView==2;
            var turn=Quaternion.Euler(0,dir+look,0);
            var back=turn*Vector3.back;
            float distance=above?17:ChaseDistance(p,Horizontal(back));
            bool tight=!above&&distance<2.55f;
            if(tight)rider.SetActive(false);
            var point=pos+back*distance;
            point.y=Mathf.Max(pos.y,Ground(point.x,point.z)+.24f)+(above?28:tight?1.62f:2.36f);
            t.position=point;
            t.rotation=Quaternion.Euler(above?54:(tight?2:10)+pitch*.45f,dir+look,0);
            cam.fieldOfView=above?48:54;
        }
    }
    public void Hour(float value)
    {
        ClearWeather();skyCycle=false;hour=value;
        Lighting();
    }
    bool GuideStep(float dt)
    {
        if(network==null)return false;
        if(Input.GetKeyDown(KeyCode.Tab))Guide(!mapOpen);
        if(Input.GetKeyDown(KeyCode.Escape))
        {
            if(mapOpen)Guide(false);
            else if(Riding)LeaveJourney();
        }
        if(mapOpen)return true;
        if(Input.GetKeyDown(KeyCode.F3))hideHUD=!hideHUD;
        if(Input.GetKeyDown(KeyCode.F4))Visit(0);
        if(Input.GetKeyDown(KeyCode.F5))Visit(1);
        if(Input.GetKeyDown(KeyCode.F6))Visit(2);
        if(!Riding)return false;
        if(Input.GetKeyDown(KeyCode.K)){engineEnabled=!engineEnabled;Notify(engineEnabled?"Engine audio on":"Engine audio off");}
        if(Input.GetKeyDown(KeyCode.B)){Responsive=!Responsive;ResetFlow();Notify(Responsive?"Local yielding on":"Original SUMO replay");}
        if(Input.GetKeyDown(KeyCode.V)&&!walking)CameraMode((GuidedView+1)%3);
        if(Input.GetKeyDown(KeyCode.E))Walk();
        if(Input.GetKeyDown(KeyCode.F)&&!walking)ManualControl();
        if(manual)
        {
            if(Input.GetKeyDown(KeyCode.R)){manual=walking=false;Pace=0;SeekRide(0);cruise=true;}
            else Steer(dt,Input.GetAxisRaw("Vertical"),Input.GetAxisRaw("Horizontal"),Input.GetKey(KeyCode.Space),
                       Input.GetMouseButton(1)?Input.GetAxis("Mouse X")*2:0);
            return true;
        }
        if(Input.GetKeyDown(KeyCode.R)){SeekRide(0);Pace=0;cruise=true;}
        if(Input.GetKeyDown(KeyCode.J))ToggleTrial();
        if(Input.GetKeyDown(KeyCode.P)&&stopTrial==0)cruise=!cruise;
        if(Input.GetKeyDown(KeyCode.LeftArrow))SeekRide(Travelled-30);
        if(Input.GetKeyDown(KeyCode.RightArrow))SeekRide(Travelled+30);
        look=Mathf.Lerp(look,Input.GetAxisRaw("Horizontal")*65,dt*7);
        RideAdvance(dt,Input.GetAxisRaw("Vertical"),Input.GetKey(KeyCode.Space));
        if(stopTrial>0)AdvanceTrial(dt,Input.GetKey(KeyCode.Space));
        return true;
    }
}
