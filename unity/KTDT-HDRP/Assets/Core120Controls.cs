using System;
using System.IO;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.HighDefinition;

public sealed partial class Core120World
{
    [Serializable] public class Atmosphere
    {
        public string kind,status;
        public long valid_unix,expires_unix;
        public float visibility_m,rain_mm,precipitation_mm,cloud_pct,temp_c;
        public int is_day;
    }
    [Serializable] public class Feed {public Atmosphere weather;}
    Atmosphere forecast;
    bool automatic,metric,replayPaused,skyCycle;
    float quality=100f,delta;
    string status="Manual lighting";
    public string WeatherStatus=>status;
    public bool Loading=>pendingRoads.Count+pendingBlocks.Count+pendingLanes.Count!=0;
    public void Adaptive(bool on)
    {
        automatic=on;quality=100;
        cam.GetComponent<HDAdditionalCameraData>().allowDynamicResolution=automatic;
    }
    public void EnableExplorer()
    {
        PrepareGuide();ReadFound();
        Interactive=true;
        var hd=cam.GetComponent<HDAdditionalCameraData>();
        hd.allowDynamicResolution=false;
        DynamicResolutionHandler.SetDynamicResScaler(()=>automatic?quality:100f,DynamicResScalePolicyType.ReturnsPercentage);
        delta=.033f;
    }
    public void UseForecast()
    {
        ClearWeather();
        string file=Path.Combine(Data,"sync.json");
        if(!File.Exists(file)){status="Weather cache unavailable";return;}
        try
        {
            var data=JsonUtility.FromJson<Feed>(File.ReadAllText(file));
            var w=data?.weather;
            long now=DateTimeOffset.UtcNow.ToUnixTimeSeconds();
            if(w==null||w.kind!="model"||w.status!="fresh"||now<w.valid_unix||now>=w.expires_unix||
                w.expires_unix-w.valid_unix>3600||!(w.visibility_m>0)||!(w.cloud_pct>=0&&w.cloud_pct<=100))
            {status="Weather unavailable or expired";return;}
            forecast=w;skyCycle=false;
            hour=(float)DateTime.UtcNow.AddMinutes(345).TimeOfDay.TotalHours;
            haze=w.visibility_m<7000||w.precipitation_mm>0;
            Lighting();
            fog.meanFreePath.Override(Mathf.Clamp(w.visibility_m/3.912f,100f,35000f));
            if(profile.TryGet<VolumetricClouds>(out var clouds))
                clouds.densityMultiplier.Override(.06f+.6f*w.cloud_pct/100);
            asphalt.SetFloat("_Smoothness",w.precipitation_mm>0?.58f:.14f);
            asphalt.SetFloat("_SmoothnessRemapMin",w.precipitation_mm>0?.4f:0);
            status="Open-Meteo model (CC BY 4.0) / "+w.temp_c.ToString("F1")+" °C / "+(w.visibility_m/1000).ToString("F1")+" km";
        }
        catch(Exception){ClearWeather();status="Unreadable weather snapshot";}
    }
    public void ClearWeather()
    {
        if(forecast!=null)
        {
            forecast=null;haze=false;hour=10;
            asphalt.SetFloat("_Smoothness",.14f);asphalt.SetFloat("_SmoothnessRemapMin",0);
            if(profile.TryGet<VolumetricClouds>(out var clouds))clouds.densityMultiplier.Override(.18f);
            Lighting();
        }
        status="Manual lighting";
    }
    public void SetView(int n)
    {
        if(n<0||n>4)throw new ArgumentOutOfRangeException(nameof(n));
        LeaveJourney();
        int patch=n>=3?n-3:-1;
        var target=n==0?new Vector2(-576,-40):n==1?new Vector2(345,-4487):new Vector2(-5,-3001);
        if(patch>=0)
        {
            var p=patches[patch];
            target=new Vector2((float)(p.west-334488.94)+p.width/2,(float)(p.north-3066643.29)-p.height/2);
        }
        Clouds(patch<0);
        cam.transform.rotation=Quaternion.Euler(patch>=0?89:37,n==1?200:18,0);
        cam.transform.position=new Vector3(target.x,Ground(target.x,target.y)+2,target.y)-
            cam.transform.forward*(patch>=0?patches[patch].height*1.19f:310);
        Focus(target.x,target.y,patch);
    }
    void Controls(float dt)
    {
        if(forecast!=null&&DateTimeOffset.UtcNow.ToUnixTimeSeconds()>=forecast.expires_unix)
        {ClearWeather();status="Weather snapshot expired";}
        if(Input.GetKeyDown(KeyCode.M)){if(forecast==null)UseForecast();else ClearWeather();}
        if(Input.GetKeyDown(KeyCode.H)){ClearWeather();haze=!haze;Lighting();}
        if(Input.GetKeyDown(KeyCode.Y)){ClearWeather();skyCycle=!skyCycle;}
        if(Input.GetKey(KeyCode.T)||skyCycle){ClearWeather();hour=Mathf.Repeat(hour+dt*(skyCycle?.12f:1),24);Lighting();}
        if(Input.GetKeyDown(KeyCode.L))
        {
            if(Riding){StreetBudget(!streetBudget);Notify(streetBudget?"Street rendering":"Extended building and shadow range");}
            else{radius=radius==1?2:1;cx=-100;}
        }
        if(Input.GetKeyDown(KeyCode.I))
        {
            illustrative=!illustrative;
            foreach(var tile in tiles.Values)Free(tile);
            tiles.Clear();planted.Clear();ClearStage();nearWalls.Clear();roadside.Clear();wallRevision++;cx=-100;
        }
        if(Input.GetKeyDown(KeyCode.F1))metric=!metric;
        if(Input.GetKeyDown(KeyCode.G))SetModelLanes(!modelLanes);
        if(Input.GetKeyDown(KeyCode.C))SpeedColours=!SpeedColours;
        if(!Riding&&Input.GetKeyDown(KeyCode.Space))replayPaused=!replayPaused;
        if(Input.GetKeyDown(KeyCode.Comma)||Input.GetKeyDown(KeyCode.Period))
        {
            replayPaused=true;
            cursor=Mathf.Repeat(Mathf.Floor(cursor)+(Input.GetKeyDown(KeyCode.Comma)?-1:1),replay.frames.Length);
        }
        if(Input.GetKeyDown(KeyCode.F2))Adaptive(!automatic);
        if(Riding&&Input.GetKeyDown(KeyCode.F8))
        {
            if(!streetBudget)StreetBudget(true);
            LightRide(!lightRide);
            Notify(lightRide?"Light street effects   /   F8 restores detail":"Street effects restored");
        }
        delta=Mathf.Lerp(delta,dt,.08f);
        if(automatic&&Time.frameCount%15==0)
            quality=Mathf.Clamp(quality+(delta>.038f?-4:delta<.027f?2:0),65,100);
        for(int k=0;k<5;k++) if(Input.GetKeyDown((KeyCode)((int)KeyCode.Alpha1+k))) SetView(k);
    }
    void OnGUI()
    {
        if(!Interactive||hideHUD)return;
        DrawGuide();
    }
}
