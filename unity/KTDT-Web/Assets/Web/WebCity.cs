using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.Runtime.InteropServices;
using TrafficTwin.Client;
using TrafficTwin.Protocol;
using UnityEngine;
using UnityEngine.Networking;
using UnityEngine.SceneManagement;

namespace TrafficTwin.Web
{
    // First thing in the browser build. Fetches the city, starts it, and links it to the page around it.
    public sealed class WebCity : MonoBehaviour
    {
#if UNITY_WEBGL && !UNITY_EDITOR
        [DllImport("__Internal")] static extern void KtdtTell(string text);
#else
        static void KtdtTell(string text) { }
#endif
        [Serializable] struct State
        {
            public string kind, mode, road, error;
            public float x, z, yaw, pitch, height, speed, progress, fps, nose_x, nose_z;
            public int vehicles, blocks, waiting, physics;
        }

        static readonly string[] Types={"motorcycle","car","car","car","bus"};  // motorcycle, car, van, tempo, heavy
        ValleyExplorer explorer;
        PhysicsTraffic physics;
        ValleyVehicles layer;
        int loading;
        float told, frame=.03f;
        string root;
        Vector2 drag;
        float touchGap, touchTurn;
        int fingers;

        IEnumerator Start()
        {
            DontDestroyOnLoad(gameObject);
            Application.runInBackground=false;
            Time.maximumDeltaTime=.1f;  // a slow computer should not spend its frames catching up on physics
            root=Application.isEditor ? "file://"+System.IO.Path.GetFullPath(System.IO.Path.Combine(Application.dataPath,"../Pack"))+"/"
                : new Uri(new Uri(Application.absoluteURL),"city/").AbsoluteUri;
            using(var request=UnityWebRequest.Get(root+"base.ktc"))
            {
                var sending=request.SendWebRequest();
                while(!sending.isDone)
                {
                    Tell(new State { kind="progress", progress=request.downloadProgress });
                    yield return new WaitForSecondsRealtime(.1f);
                }
                if(request.result!=UnityWebRequest.Result.Success) { Fail(request.error); yield break; }
                try { Vault.ReadBase(request.downloadHandler.data); }
                catch(Exception e) { Fail(e.Message); yield break; }
            }
            Tell(new State { kind="progress", progress=1 });
            yield return null;
            yield return SceneManager.LoadSceneAsync("City");
            explorer=Camera.main.GetComponent<ValleyExplorer>();
            explorer.external=true;
            explorer.HideHud();
            layer=explorer.replay.GetComponent<ValleyVehicles>();
            physics=explorer.replay.GetComponent<PhysicsTraffic>();
            explorer.nature.hour=14;
            Visit("-420 -120 330 24 18");
            yield return null;
            Tell(new State { kind="ready" });
        }

        static void Tell(State state) => KtdtTell(JsonUtility.ToJson(state));
        static void Fail(string message) { Debug.LogError(message); Tell(new State { kind="error", error=message }); }

        IEnumerator Fetch(int id)
        {
            loading++;
            using(var request=UnityWebRequest.Get(root+id+".ktc"))
            {
                yield return request.SendWebRequest();
                if(request.result==UnityWebRequest.Result.Success) Vault.ReadBlock(id,request.downloadHandler.data);
                else
                {
                    yield return new WaitForSecondsRealtime(3);
                    Vault.Forget(id);
                }
            }
            loading--;
        }

        void Update()
        {
            for(;loading<5 && Vault.Wanted.Count>0;Vault.Wanted.RemoveAt(0)) StartCoroutine(Fetch(Vault.Wanted[0]));
            if(!explorer) return;
            frame=Mathf.Lerp(frame,Time.unscaledDeltaTime,.05f);
            if(!explorer.Driver.On) Move();
            told-=Time.unscaledDeltaTime;
            if(told>0) return;
            told=.25f;
            var p=explorer.transform.position;
            var car=explorer.Driver;
            Tell(new State {
                kind="state", mode=car.On ? "drive" : explorer.Following ? "follow" : "fly",
                x=p.x, z=p.z, yaw=explorer.transform.eulerAngles.y, pitch=explorer.Pitch, height=explorer.Clearance,
                speed=car.On ? car.SpeedKmh : explorer.Following ? explorer.nature.models.Speed : 0,
                nose_x=car.On ? car.Nose.x : 0, nose_z=car.On ? car.Nose.z : 0,
                road=explorer.NearbyRoad(car.On ? new Vector2(car.Nose.x,car.Nose.z) : new Vector2(p.x,p.z)) ?? "",
                vehicles=layer.Count, physics=physics.Count, blocks=Vault.Blocks, waiting=loading+Vault.Wanted.Count, fps=1/frame });
        }

        // Drag to look, wheel or pinch to move in and out, two fingers or right drag to slide, WASD to fly.
        void Move()
        {
            float dt=Mathf.Min(Time.unscaledDeltaTime,.1f);
            var p=explorer.transform.position;
            float yaw=explorer.Yaw, pitch=explorer.Pitch;
            float speed=Mathf.Clamp(explorer.Clearance*.9f,10,6000);
            var flat=Quaternion.Euler(0,yaw,0);
            bool moved=false;
            void Slide(Vector2 pixels)
            {
                float metres=explorer.Clearance*1.3f/Screen.height;
                p-=flat*new Vector3(pixels.x,0,pixels.y)*Mathf.Max(metres,.02f);
                moved=true;
            }
            if(Input.touchCount>0)
            {
                var a=Input.GetTouch(0);
                if(Input.touchCount==1 && fingers==1)
                {
                    yaw-=a.deltaPosition.x*90/Screen.height;
                    pitch+=a.deltaPosition.y*70/Screen.height;
                    moved=a.deltaPosition.sqrMagnitude>0;
                }
                else if(Input.touchCount==2)
                {
                    var b=Input.GetTouch(1);
                    var line=b.position-a.position;
                    float gap=line.magnitude, turn=Mathf.Atan2(line.y,line.x)*Mathf.Rad2Deg;
                    if(fingers==2)
                    {
                        Slide((a.deltaPosition+b.deltaPosition)*.5f);
                        p+=explorer.transform.forward*((gap-touchGap)/Screen.height*2.2f*Mathf.Max(explorer.Clearance,6));
                        yaw+=Mathf.DeltaAngle(touchTurn,turn);
                    }
                    touchGap=gap;
                    touchTurn=turn;
                }
                fingers=Input.touchCount;
            }
            else
            {
                fingers=0;
                Vector2 mouse=Input.mousePosition;
                if(Input.GetMouseButtonDown(0) || Input.GetMouseButtonDown(1)) drag=mouse;
                var delta=mouse-drag;
                if(Input.GetMouseButton(1)) Slide(delta);
                else if(Input.GetMouseButton(0) && delta!=Vector2.zero)
                {
                    yaw-=delta.x*80/Screen.height;
                    pitch+=delta.y*60/Screen.height;
                    moved=true;
                }
                drag=mouse;
                float wheel=Mathf.Clamp(Input.mouseScrollDelta.y,-3,3);
                if(wheel!=0) { p+=explorer.transform.forward*(wheel*Mathf.Max(explorer.Clearance,8)*.14f); moved=true; }
                var walk=new Vector3(Input.GetAxisRaw("Horizontal"),(Input.GetKey(KeyCode.E) ? 1 : 0)-(Input.GetKey(KeyCode.Q) ? 1 : 0),
                    Input.GetAxisRaw("Vertical"));
                if(walk!=Vector3.zero)
                {
                    p+=flat*Vector3.ClampMagnitude(walk,1)*(speed*dt*(Input.GetKey(KeyCode.LeftShift) ? 3 : 1));
                    moved=true;
                }
            }
            if(!moved) return;
            if(explorer.Following) explorer.nature.models.Release();
            explorer.Look(yaw,Mathf.Clamp(pitch,-25,88));
            explorer.MoveTo(p);
        }

        static float[] Numbers(string text) =>
            Array.ConvertAll(text.Split(' '),s=>float.Parse(s,CultureInfo.InvariantCulture));

        // Messages from the page.
        public void Visit(string text)
        {
            if(!explorer) return;
            var n=Numbers(text);  // x z distance pitch yaw
            explorer.Driver.Leave();
            explorer.nature.models.Release();
            var turn=Quaternion.Euler(n[3],n[4],0);
            explorer.Look(n[4],n[3]);
            explorer.MoveTo(new Vector3(n[0],explorer.nature.world.Height(n[0],n[1])+2,n[1])-turn*Vector3.forward*n[2]);
        }
        public void Hour(float hour) { if(explorer) explorer.nature.hour=hour; }
        public void Weather(int kind) { if(explorer) explorer.nature.weather=Mathf.Clamp(kind,0,3); }
        public void Follow(string type) { if(explorer) { explorer.Driver.Leave(); explorer.Follow(type=="bus"); } }
        public void Free() { if(explorer) { explorer.Driver.Leave(); explorer.nature.models.Release(); } }
        public void Drive() { if(explorer && !explorer.Driver.Enter()) Tell(new State { kind="notice", error="There is no named road here to drive on. Move closer to a road." }); }
        public void Pad(string text) { if(explorer) { var n=Numbers(text); explorer.Driver.pad=new Vector2(n[0],n[1]); } }

        // Base64 of little-endian floats: id, type, x, z, heading, speed for each vehicle near the camera.
        public void Frame(string text)
        {
            if(!explorer) return;
            var bytes=Convert.FromBase64String(text);
            var list=new List<VehicleState>(bytes.Length/24);
            for(int i=0;i+24<=bytes.Length;i+=24)
                list.Add(new VehicleState {
                    Id=((int)BitConverter.ToSingle(bytes,i)).ToString(CultureInfo.InvariantCulture),
                    TypeId=Types[(int)BitConverter.ToSingle(bytes,i+4)],
                    EastingM=334488.94+BitConverter.ToSingle(bytes,i+8), NorthingM=3066643.29+BitConverter.ToSingle(bytes,i+12),
                    HeadingDeg=BitConverter.ToSingle(bytes,i+16), SpeedMps=BitConverter.ToSingle(bytes,i+20) });
            explorer.replay.Push(list);
        }
    }
}
