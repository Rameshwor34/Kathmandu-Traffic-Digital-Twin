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
            status="Open-Meteo model (CC BY 4.0) / "+w.temp_c.ToString("F1")+" °C / "+(w.visibility_m/1000).ToString("F1")+" km";
        }
        catch(Exception){ClearWeather();status="Unreadable weather snapshot";}
    }
    public void ClearWeather()
    {
        if(forecast!=null)
        {
            forecast=null;haze=false;hour=10;
            asphalt.SetFloat("_Smoothness",.14f);
            if(profile.TryGet<VolumetricClouds>(out var clouds))clouds.densityMultiplier.Override(.18f);
            Lighting();
        }
        status="Manual lighting";
    }
    public void SetView(int n)
    {
        if(n<0||n>4)throw new ArgumentOutOfRangeException(nameof(n));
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
        if(Input.GetKeyDown(KeyCode.L)){radius=radius==1?2:1;cx=-100;}
        if(Input.GetKeyDown(KeyCode.I)){illustrative=!illustrative;foreach(var tile in tiles.Values) Free(tile);tiles.Clear();cx=-100;}
        if(Input.GetKeyDown(KeyCode.F1))metric=!metric;
        if(Input.GetKeyDown(KeyCode.G))SetModelLanes(!modelLanes);
        if(Input.GetKeyDown(KeyCode.C))SpeedColours=!SpeedColours;
        if(Input.GetKeyDown(KeyCode.Space))replayPaused=!replayPaused;
        if(Input.GetKeyDown(KeyCode.Comma)||Input.GetKeyDown(KeyCode.Period))
        {
            replayPaused=true;
            cursor=Mathf.Repeat(Mathf.Floor(cursor)+(Input.GetKeyDown(KeyCode.Comma)?-1:1),replay.frames.Length);
        }
        if(Input.GetKeyDown(KeyCode.F2))Adaptive(!automatic);
        delta=Mathf.Lerp(delta,dt,.08f);
        if(automatic&&Time.frameCount%15==0)
            quality=Mathf.Clamp(quality+(delta>.038f?-4:delta<.027f?2:0),65,100);
        for(int k=0;k<5;k++) if(Input.GetKeyDown((KeyCode)((int)KeyCode.Alpha1+k))) SetView(k);
    }
    void OnGUI()
    {
        if(!Interactive)return;
        var pos=cam.transform.position;
        string layer=currentPatch<0?"Synthetic SUMO replay  /  "+Seconds+" s  /  "+visible+" nearby vehicles":
            currentPatch==0?"Chakupat  ·  March 2026  ·  Rabi Shrestha / OpenAerialMap CC BY 4.0":
                            "Dallu  ·  November 2020  ·  Raj / OpenAerialMap CC BY 4.0";
        GUI.Box(new Rect(12,12,Mathf.Min(730,Screen.width-24),metric?186:119),"");
        GUI.Label(new Rect(23,18,740,22),layer);
        GUI.Label(new Rect(23,39,740,22),status+"   |   "+(automatic?"Adaptive target "+quality+"%":"Native camera")+"   |   F1 details");
        GUI.Label(new Rect(23,60,740,22),"© OpenStreetMap contributors  ·  Copernicus Sentinel / WorldDEM-30  ·  Inferred architecture");
        if(currentPatch<0)
        {
            string lanes=laneIndex.Count==0?"Lane layer unavailable":modelLanes?"Blue surface = modelled SUMO lanes":"Mapped road surface";
            GUI.Label(new Rect(23,81,730,22),$"G  {lanes}   |   {Halted} halted   ·   {Buses} buses nearby");
            GUI.Label(new Rect(23,102,730,22),SpeedColours?"C  Red < 0.1 m/s   ·   Yellow 0.1 to < 5 m/s   ·   Cyan ≥ 5 m/s":"C  Colour vehicles by simulated speed");
        }
        if(!metric)return;
        GUI.Label(new Rect(23,123,710,22),$"UTM 45N  {pos.x+334488.94:F1} E  {pos.z+3066643.29:F1} N   |   {Resident} building tiles, {Batches} road batches");
        GUI.Label(new Rect(23,144,710,22),"1–3 City    4–5 UAV    L Detail    I Roadside props    F2 Adaptive resolution    Space Pause");
        GUI.Label(new Rect(23,165,710,22),"M Weather model    H Haze    T Sun    Y Day cycle    Q / E Altitude    Shift Fast");
    }
}
