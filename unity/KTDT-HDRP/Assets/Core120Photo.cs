using System;
using System.IO;
using System.Security.Cryptography;
using UnityEngine;

public sealed partial class Core120World
{
    [Serializable] sealed class PhotoStop
    {
        public double east,north,model_east,model_north;
        public float shift_m,road_gap_m;
        public string id,date,author,sha256;
        public float heading,model_heading;
        public bool bridge_reference;
        public float target_yaw;
    }
    [Serializable] sealed class PhotoList { public PhotoStop[] items; }
    PhotoStop[] stops;
    int photoIndex;
    bool photoMode,comparePhoto;
    Material projection;
    Texture2D panorama;
    RenderTexture photoView;
    float panYaw,panTilt,panFov;
    bool projectionDirty;
    Vector4 lastSight;
    Vector3 savedEye;
    Quaternion savedLook;
    float savedFov,savedNear;
    static string PhotoDir=>Path.Combine(Data,"panoramax");
    void LoadPhotos()
    {
        string file=Path.Combine(PhotoDir,"manifest.json");
        if(File.Exists(file))stops=JsonUtility.FromJson<PhotoList>(File.ReadAllText(file)).items;
    }
    void ReleasePhoto()
    {
        if(panorama)DestroyImmediate(panorama);
        if(photoView){photoView.Release();DestroyImmediate(photoView);}
    }
    void ClosePhoto()
    {
        ReleasePhoto();
        photoMode=comparePhoto=false;
        cam.transform.SetPositionAndRotation(savedEye,savedLook);
        cam.fieldOfView=savedFov;cam.nearClipPlane=savedNear;
        Focus(savedEye.x,savedEye.z);
    }
    bool SelectPhoto(int index)
    {
        if(stops==null||stops.Length==0){Notify("Prepare the Panoramax cache first");return false;}
        index=(index+stops.Length)%stops.Length;
        var item=stops[index];
        if(!Guid.TryParseExact(item.id,"D",out var key))return false;
        string path=Path.Combine(PhotoDir,key+".jpg");
        if(!File.Exists(path)){Notify("Missing panorama");return false;}
        var bytes=File.ReadAllBytes(path);
        using var hash=SHA256.Create();
        if(!string.Equals(BitConverter.ToString(hash.ComputeHash(bytes)).Replace("-",""),item.sha256,
                          StringComparison.OrdinalIgnoreCase)){Notify("Panorama checksum mismatch");return false;}
        if(!projection)
        {
            var shader=Shader.Find("Hidden/KTDT/Pulchowk");
            if(!shader||!shader.isSupported)throw new InvalidOperationException("Photo shader unavailable");
            projection=Own(new Material(shader));
        }
        var next=new Texture2D(2,2,TextureFormat.RGB24,false);
        if(!next.LoadImage(bytes,true)||next.width!=next.height*2)
        {DestroyImmediate(next);return false;}
        if(!photoMode)
        {
            savedEye=cam.transform.position;savedLook=cam.transform.rotation;
            savedFov=cam.fieldOfView;savedNear=cam.nearClipPlane;
        }
        if(panorama)DestroyImmediate(panorama);
        panorama=next;panorama.wrapModeU=TextureWrapMode.Repeat;panorama.wrapModeV=TextureWrapMode.Clamp;
        photoIndex=index;photoMode=true;comparePhoto=false;
        projectionDirty=true;
        panYaw=item.target_yaw;panTilt=0;
        panFov=2*Mathf.Atan(Mathf.Tan(43*Mathf.Deg2Rad)/Mathf.Max(1,cam.aspect))*Mathf.Rad2Deg;
        return true;
    }
    void ProjectPhoto(int width,int height)
    {
        if(!photoView||!photoView.IsCreated()||photoView.width!=width||photoView.height!=height)
        {
            if(photoView){photoView.Release();DestroyImmediate(photoView);}
            photoView=new RenderTexture(width,height,0,RenderTextureFormat.ARGB32);
            photoView.Create();projectionDirty=true;
        }
        float y=Mathf.Tan(panFov*Mathf.Deg2Rad*.5f);
        var sight=new Vector4(panYaw*Mathf.Deg2Rad,panTilt*Mathf.Deg2Rad,y*width/height,y);
        if(!projectionDirty&&lastSight==sight)return;
        projection.SetVector("_Sight",sight);
        var old=RenderTexture.active;
        try{Graphics.Blit(panorama,photoView,projection);lastSight=sight;projectionDirty=false;}
        finally{RenderTexture.active=old;}
    }
    void PositionComparison()
    {
        var stop=stops[photoIndex];
        // Retain the original coordinates in the manifest. Only the model eye can shift.
        double east=stop.model_east>0?stop.model_east:stop.east;
        double north=stop.model_north>0?stop.model_north:stop.north;
        float x=(float)(east-334488.94),z=(float)(north-3066643.29);
        cam.transform.SetPositionAndRotation(new Vector3(x,Ground(x,z)+1.95f,z),
            Quaternion.Euler(-panTilt,(stop.bridge_reference?stop.model_heading:stop.heading)+panYaw,0));
        cam.fieldOfView=panFov;cam.nearClipPlane=.1f;
    }
    bool PhotoInput(float dt)
    {
        if(!photoMode)
        {
            if(!Input.GetKeyDown(KeyCode.F9)||mapOpen)return false;
            if(Riding||currentPatch>=0){Notify("Leave ride or press 1 for city view first");return true;}
            hideHUD=false;return SelectPhoto(photoIndex);
        }
        if(Input.GetKeyDown(KeyCode.Escape)||Input.GetKeyDown(KeyCode.F9)){ClosePhoto();return true;}
        if(Input.GetKeyDown(KeyCode.LeftArrow))SelectPhoto(photoIndex-1);
        if(Input.GetKeyDown(KeyCode.RightArrow))SelectPhoto(photoIndex+1);
        if(Input.GetKeyDown(KeyCode.Space))comparePhoto=!comparePhoto;
        panYaw+=((Input.GetKey(KeyCode.D)?1:0)-(Input.GetKey(KeyCode.A)?1:0))*dt*65;
        panTilt+=((Input.GetKey(KeyCode.W)?1:0)-(Input.GetKey(KeyCode.S)?1:0))*dt*50;
        if(Input.GetMouseButton(1))
        {
            panYaw+=Input.GetAxis("Mouse X")*2.3f;panTilt+=Input.GetAxis("Mouse Y")*2.3f;
        }
        panTilt=Mathf.Clamp(panTilt,-80,80);
        panFov=Mathf.Clamp(panFov-Input.mouseScrollDelta.y*4,15,95);
        if(comparePhoto)
        {
            PositionComparison();
            var point=cam.transform.position;
            Focus(point.x,point.z);StreamStep();StreetLife(true);At(cursor);
        }
        return true;
    }
    void PhotoHud(float w,float h)
    {
        var stop=stops[photoIndex];
        if(!comparePhoto&&Event.current.type==EventType.Repaint)
        {
            ProjectPhoto(Screen.width,Screen.height);
            GUI.DrawTexture(new Rect(0,0,w,h),photoView);
        }
        Fill(new Rect(18,18,544,84),ink,10);
        Caption(new Rect(34,26,510,28),$"Pulchowk   /   {photoIndex+1:00} of {stops.Length:00}    ·    "+
            (comparePhoto?"3D model":"360° photograph    "+stop.date),mint,19,true);
        string alignment=stop.shift_m>0?$"Approximate   /   Camera shifted {stop.shift_m:F2} m clear of roof":
            stop.road_gap_m>0?$"Approximate   /   {stop.road_gap_m:F2} m outside road surface":
            "Approximate position and heading   /   UTM 45N";
        if(stop.bridge_reference)alignment=stop.road_gap_m>0?$"Bridge heading estimate   /   {stop.road_gap_m:F2} m off road":"Heading estimated from the footbridge";
        else if(stop.heading==0)alignment="Approximate position   /   Heading unverified";
        Caption(new Rect(34,58,516,30),comparePhoto?alignment:
            stop.author+"   /   Panoramax   /   CC BY-SA 4.0",paper,15);
        if(ActionButton(new Rect(w-202,18,184,40),"Return    Esc",true)){ClosePhoto();return;}
        if(ActionButton(new Rect(w-202,68,184,40),comparePhoto?"View photo    Space":"View model    Space"))comparePhoto=!comparePhoto;
        Fill(new Rect(18,h-77,w-36,60),ink,10);
        if(ActionButton(new Rect(29,h-68,108,40),"Previous"))SelectPhoto(photoIndex-1);
        if(ActionButton(new Rect(146,h-68,94,40),"Next"))SelectPhoto(photoIndex+1);
        Caption(new Rect(262,h-68,w-515,40),"Right drag or WASD to look    /    Scroll to zoom    /    Arrows to switch",paper,15);
        if(ActionButton(new Rect(w-240,h-68,100,40),"Source"))
            Application.OpenURL("https://panoramax.xyz/#pic="+Guid.Parse(stop.id));
        if(ActionButton(new Rect(w-133,h-68,104,40),"Licence"))
            Application.OpenURL("https://creativecommons.org/licenses/by-sa/4.0/");
    }
#if UNITY_EDITOR
    public int ComparisonCount=>stops?.Length??0;
    public void FreezeComparisonSky()
    {
        // Volume histories and wind cannot be shared across six camera frusta.
        Clouds(false);fog.enableVolumetricFog.Override(false);
    }
    public string StageComparison(int index)
    {
        photoIndex=index;panYaw=panTilt=0;panFov=90;
        PositionComparison();
        var p=cam.transform.position;
        Focus(p.x,p.z);
        StreamStep();
        if(!Loading){StreetLife();At(32);}
        return Guid.Parse(stops[index].id).ToString();
    }
    public void CheckPhotos()
    {
        if(stops==null)return;
        var old=RenderTexture.active;
        var sample=new Texture2D(320,180,TextureFormat.RGB24,false);
        try
        {
            for(int i=0;i<stops.Length;i++)
            {
                if(!SelectPhoto(i))throw new InvalidDataException("Panorama "+i);
                PositionComparison();
                var eye=cam.transform.position;
                var stop=stops[i];
                double dx=eye.x+334488.94-stop.east,dz=eye.z+3066643.29-stop.north;
                if(!(Math.Abs(Math.Sqrt(dx*dx+dz*dz)-stop.shift_m)<.002)||stop.shift_m>5)
                    throw new InvalidDataException("Camera alignment "+i);
                ProjectPhoto(320,180);RenderTexture.active=photoView;
                sample.ReadPixels(new Rect(0,0,320,180),0,0);sample.Apply();
                var pixels=sample.GetPixels32();
                int range=0;
                foreach(var p in pixels)if(Math.Abs(p.g-pixels[0].g)>15)range++;
                if(range<100)throw new InvalidDataException("Empty projection");
                if(i==0)File.WriteAllBytes(Path.Combine(Data,"photo-check.png"),sample.EncodeToPNG());
                RenderTexture.active=old;
            }
            Debug.Log("KTDT verified spherical projections "+stops.Length);
        }
        finally{RenderTexture.active=old;DestroyImmediate(sample);if(photoMode)ClosePhoto();photoIndex=0;}
    }
#endif
}
