using UnityEngine;

namespace TrafficTwin.Client
{
    [RequireComponent(typeof(Camera))]
    public sealed partial class ValleyExplorer : MonoBehaviour
    {
        public ValleyReplay replay;
        public ValleyNature nature;
        public GameObject roads, roofs, facades;
        public Rect bounds;
        public bool regional;
        public float overviewHeight = 15500;
        public static readonly string[] Places = { "Overview", "Narayanhiti", "Patan", "Kirtipur", "Thimi", "Bhaktapur", "Valley flight", "Street", "West", "Shops", "Boudhanath", "Dharahara", "Bagmati", "Ridges", "Forest", "Balconies", "Sidewalk", "Patan lane", "Terraces", "Mapped roofs", "Gables", "Greenhouses", "Fields", "Earth roads", "Stone lanes", "Campus", "Street trees", "Crossing" };
        // Local metres east and north in EPSG:32645, relative to the M14 origin.
        static readonly Vector2[] Targets = {
            Vector2.zero, new(-400,-50), new(450,-4800), new(-4313,-5071),
            new(6193,-3259), new(10558,-4182), new(700,-1300), new(50.35f,-6193.62f), new(-9904,-2188), new(52,-6241.92f),
            ValleyLandmarks.Stupa, ValleyLandmarks.Tower, new(-5,-3001), new(0,4300), new(1800,11300),
            new(-426.75f,-6497.46f),new(-1359.84f,-4375.9f),new(320.08f,-4582.58f),new(48,-6258.1f),
            new(19650,-9350),new(18318,-9462),new(18450,-7750),new(-4784,-6188),
            new(3950,-11350),new(-4350,-4850),new(-2.33f,-6365.7f),new(20.99f,-6214.81f),
            new(-576.07f,-39.93f)
        };
        Camera view;
        float pitch, yaw, clock, clearance;
        bool hud = true, paused;
        public bool ShowsHud => hud && !MapOpen;
        public bool Paused => paused;
        bool walking;
        StreetTraffic Traffic => nature ? nature.models : null;
        public bool Following => Traffic && Traffic.Tracking!=null;
        public bool Riding => Following && Traffic.OnBoard;
        public bool Touring => Following && Traffic.TourMetres>0;
        int nextTour;
        static readonly string[] TourTypes={"motorcycle","bus","car"};

        public void NextTour()
        {
            if(!regional || replay.controller!="regional") return;
            for(int i=0;i<TourTypes.Length;i++)
            {
                var route=replay.Tour(TourTypes[nextTour]);
                nextTour=(nextTour+1)%TourTypes.Length;
                if(route.id==null) continue;
                walking=paused=false;
                SelectedSignal=-1;
                clock=look=0;
                Traffic.StartTour(route.id,route.metres);
                replay.Sample(clock);
                return;
            }
        }
        float look;
        public void ToggleSeat()
        {
            if(!Following) return;
            Traffic.ToggleSeat();
            look=0;
        }

        void Ride()
        {
            var heading=Quaternion.Euler(0,Traffic.TrackedHeading,0);
            var front=heading*Vector3.forward;
            var p=Traffic.TrackedPosition+front*(Traffic.TrackingBus ? 3.34f : .18f);
            if(!Traffic.TrackingBike) p+=heading*Vector3.right*(Traffic.TrackingBus ? .57f : .35f);
            float Floor(Vector3 at) => nature.world.Height(at.x,at.z);
            float grade=(Floor(p+front*3)-Floor(p-front*3))/6;
            yaw=Traffic.TrackedHeading+look;
            pitch=3-Mathf.Clamp(Mathf.Atan(grade)*Mathf.Rad2Deg,-9,9)*Mathf.Cos(look*Mathf.Deg2Rad);
            clearance=.23f+(Traffic.TrackingBus ? 2.03f : Traffic.TrackingBike ? 1.56f : 1.21f);
            p.y=Floor(p)+clearance;
            transform.SetPositionAndRotation(p,Quaternion.Euler(pitch,yaw,0));
            view.nearClipPlane=.09f;
        }
        public void VisitCall()
        {
            if(!Traffic || replay.controller!="regional") return;
            walking=false;
            clock=Traffic.NextCall();
            SelectedSignal=-1;
            replay.Sample(clock);
        }
        public void Follow(bool bus=false)
        {
            if(!Traffic || replay.controller!="regional") return;
            walking=false;
            Traffic.Follow(bus);
            SelectedSignal=-1;
        }
        GUIStyle title, caption, button;

        void Awake()
        {
            view = GetComponent<Camera>();
            if(regional) ReadNames();
            if (replay) replay.manual = true;
            Visit(6);
            if (RenderSettings.sun) RenderSettings.sun.intensity = .86f;
            RenderSettings.ambientLight = new Color(.44f,.49f,.58f);
            RenderSettings.fogMode = FogMode.Linear;
            RenderSettings.fogColor = new Color(.68f,.78f,.85f);
        }

        public void Visit(int index)
        {
            MapOpen=false;
            walking=index==16;
            SelectedSignal=-1;
            if(Traffic) Traffic.Release();
            var target = index == 0 ? bounds.center : Targets[index];
            float height = index switch {
                0 => overviewHeight, 1 or 8 => 180, 6 => 2600, 7 => 18, 10 => 30, 11 => 53, 12 => 110, 13 => 2900, 14 => 180, 9 => 3.1f, _ => 1050
            };
            pitch = index==13 ? 7 : index==10 ? 18 : index==11 ? 21 : index == 0 ? 89 : index == 6 ? 27 : index == 7 ? 24 : index == 9 ? 18 : 44;
            yaw = index==10 ? 22 : index==11 ? -26 : index == 6 ? 32 : index == 9 ? 186 : 0;
            if (index==15) { pitch=6; yaw=98; height=1.35f; }
            if (index==18) { pitch=25; yaw=24; height=6; }
            if (index==19) { pitch=51; yaw=-28; height=68; }
            if (index==20) { pitch=30; yaw=40; height=29; }
            if (index==21) { pitch=27; yaw=-32; height=22; }
            if (index==22) { pitch=24; yaw=38; height=29; }
            if (index==23) { pitch=43; yaw=28; height=38; }
            if (index==27) { pitch=19; yaw=12; height=4.5f; }
            if (index==26) { pitch=3; yaw=112; height=.64f; }
            if (index==25) { pitch=12; yaw=68; height=3; }
            if (index==24) { pitch=53; yaw=-32; height=40; }
            if (index==17) { pitch=5; yaw=10; height=.76f; }
            if (walking) { pitch=2; yaw=188; }
            transform.rotation = Quaternion.Euler(pitch, yaw, 0);
            var point = new Vector3(target.x, 0, target.y);
            if (Physics.Raycast(point + Vector3.up * 5000, Vector3.down, out var hit, 6500))
                point.y = hit.point.y;
            if (index==9) point.y+=1.1f;
            if (index==10) point.y+=16;
            if (index==11) point.y+=36;
            if (index==26) point.y+=2.65f;
            if (index==15 || index==25) point.y+=3;
            if (index==18) point.y=39.25f;
            if (index==17) point.y+=3.3f;
            if (walking) { MoveTo(point); return; }
            if (index==13) { MoveTo(new Vector3(0,2900,-3600)); return; }
            MoveTo(point - transform.forward * (height / Mathf.Sin(pitch * Mathf.Deg2Rad)));
        }

        public void MoveTo(Vector3 p)
        {
            p.x = Mathf.Clamp(p.x, bounds.xMin, bounds.xMax);
            p.z = Mathf.Clamp(p.z, bounds.yMin, bounds.yMax);
            float floor = 0;
            if (Physics.Raycast(new Vector3(p.x,5000,p.z), Vector3.down, out var hit, 6500))
                floor = hit.point.y;
            p.y = walking ? floor+2.02f : Mathf.Clamp(p.y, floor + 4, overviewHeight * 1.4f);
            clearance = p.y - floor;
            transform.position = p;
            RenderSettings.fog = clearance < 12500;
            RenderSettings.fogStartDistance = Mathf.Max(800,clearance*1.7f);
            RenderSettings.fogEndDistance = Mathf.Max(11500,clearance*4.8f);
            view.backgroundColor = RenderSettings.fog ? RenderSettings.fogColor : new Color(.046f,.097f,.13f);
            view.nearClipPlane = Mathf.Clamp(clearance * .002f, .15f, 20);
        }

        public void ToggleTraffic()
        {
            if (!regional || !replay || !replay.enabled) return;
            if(Traffic) Traffic.Release();
            replay.controller = replay.controller=="regional" ? "actuated" : "regional";
            SelectedSignal=-1;
            replay.rate=1;
            queues=false;
            paintedFrame=-1;
            replay.Load();
            clock=0;
        }

        public bool PaperCase => replay && replay.controller.StartsWith("paper_");

        // Same synthetic traffic under two controllers. Keep the clock so both show the same second.
        public void TogglePaperCase()
        {
            if (!regional || !replay || !replay.enabled || !ValleyReplay.Recorded("paper_actuated") ||
                !ValleyReplay.Recorded("paper_max_pressure")) return;
            if(Traffic) Traffic.Release();
            float moment=PaperCase ? clock : 0;
            replay.controller=replay.controller=="paper_max_pressure" ? "paper_actuated" : "paper_max_pressure";
            SelectedSignal=-1;
            replay.rate=1;
            queues=false;
            paintedFrame=-1;
            replay.Load();
            clock=Mathf.Min(moment,replay.FrameCount-1);
            replay.Sample(clock);
        }

        void Update()
        {
            if (driver && driver.On)
            {
                if(!external && Input.GetKeyDown(KeyCode.Return)) driver.Leave();
                Advance();
                return;
            }
            if (external) { Advance(); Chase(); return; }
            if (regional && Input.GetKeyDown(KeyCode.Return)) Driver.Enter();
            if (Input.GetKeyDown(KeyCode.Backslash)) TogglePaperCase();
            if (regional && Input.GetKeyDown(KeyCode.M)) { hud=true; ToggleMap(); }
            if (Input.GetKeyDown(KeyCode.H)) { MapOpen=false; hud=!hud; }
            if (MapOpen && Input.GetKeyDown(KeyCode.Escape)) MapOpen=false;
            if (MapOpen)
            {
                if(Input.GetKeyDown(KeyCode.K)) ToggleQueues();
                if(Input.GetKeyDown(KeyCode.X)) CycleMapTour();
                if(Input.GetKeyDown(KeyCode.LeftArrow)) StepFrame(-1);
                if(Input.GetKeyDown(KeyCode.RightArrow)) StepFrame(1);
                return;
            }
            if(regional && replay.controller=="regional")
            {
                if(Input.GetKeyDown(KeyCode.LeftArrow)) StepFrame(-1);
                if(Input.GetKeyDown(KeyCode.RightArrow)) StepFrame(1);
                if(Input.GetKeyDown(KeyCode.K)) InspectQueue();
                if(Input.GetKeyDown(KeyCode.X)) NextTour();
                if(Input.GetKeyDown(KeyCode.I)) SelectedSignal=-1;
                if(Input.GetKeyDown(KeyCode.LeftBracket)) replay.rate=Mathf.Max(.25f,replay.rate*.5f);
                if(Input.GetKeyDown(KeyCode.RightBracket)) replay.rate=Mathf.Min(4,replay.rate*2);
            }
            if (regional && Input.GetKeyDown(KeyCode.G)) { Traffic.Release(); walking=!walking; }
            if (regional && Input.GetKeyDown(KeyCode.B)) Follow(true);
            if (regional && Input.GetKeyDown(KeyCode.J)) VisitCall();
            if (regional && Input.GetKeyDown(KeyCode.F))
            {
                if (Following) Traffic.Release(); else Follow();
            }
            if (Input.GetKey(KeyCode.E)) walking=false;
            if (Input.GetKeyDown(KeyCode.T)) ToggleTraffic();
            for (int i=0; i<(regional ? 10 : 7); i++)
                if (Input.GetKeyDown((KeyCode)((int)KeyCode.Alpha0+(i+1)%10))) Visit(i);
            if(nature && Input.GetKeyDown(KeyCode.Y)) Visit(22);
            if(nature && Input.GetKeyDown(KeyCode.U)) Visit(23);
            if(nature && Input.GetKeyDown(KeyCode.Z)) Visit(26);
            if(nature && Input.GetKeyDown(KeyCode.Comma)) Visit(27);
            if(nature && Input.GetKeyDown(KeyCode.N)) Visit(25);
            if(nature && Input.GetKeyDown(KeyCode.O)) Visit(24);
            if (nature)
                for (int i=10;i<22;i++)
                    if (Input.GetKeyDown((KeyCode)((int)KeyCode.F1+i-10))) Visit(i);
            if(Input.GetKeyDown(KeyCode.P)) ToggleSeat();
            if(Riding)
            {
                look=Input.GetMouseButton(1) ? Mathf.Clamp(look+Input.GetAxisRaw("Mouse X")*2,-100,100)
                    : Mathf.MoveTowards(look,0,Time.unscaledDeltaTime*155);
            }
            else if (Input.GetMouseButton(1))
            {
                yaw += Input.GetAxisRaw("Mouse X") * 2;
                pitch = Mathf.Clamp(pitch - Input.GetAxisRaw("Mouse Y") * 2, -75, 89);
                transform.rotation = Quaternion.Euler(pitch, yaw, 0);
            }
            var p = transform.position;
            float speed = walking ? 1.55f : Mathf.Clamp(clearance * .7f, 12, 12000);
            float dt = Mathf.Min(Time.unscaledDeltaTime, .1f);
            var direction = new Vector3(Input.GetAxisRaw("Horizontal"),
                (Input.GetKey(KeyCode.E) ? 1 : 0) - (Input.GetKey(KeyCode.Q) ? 1 : 0),
                Input.GetAxisRaw("Vertical"));
            if(regional && replay.controller=="regional" && (Input.GetKey(KeyCode.LeftArrow) || Input.GetKey(KeyCode.RightArrow)))
                direction.x=0;
            p += Quaternion.Euler(0, yaw, 0) * Vector3.ClampMagnitude(direction, 1) *
                 (dt * speed * (Input.GetKey(KeyCode.LeftShift) ? 3 : 1));
            if(!walking) p += transform.forward * (Input.mouseScrollDelta.y * speed * .23f);
            float uiScale = Mathf.Clamp(Screen.width / 1366f, .5f, 1.5f);
            bool overUI = hud && (Input.mousePosition.y >= Screen.height - 73*uiScale || Input.mousePosition.y < 32*uiScale);
            if(hud && SelectedSignal>=0 && Input.mousePosition.x>=Screen.width-341*uiScale &&
                Input.mousePosition.y>=Screen.height-230*uiScale) overUI=true;
            if (Following && (direction.sqrMagnitude>.001f || (!Riding && Input.GetMouseButton(1)) ||
                (Input.GetMouseButtonDown(0) && !overUI) || Input.mouseScrollDelta.y!=0)) Traffic.Release();
            if (!walking && Input.GetMouseButtonDown(0) && !overUI
                && Physics.Raycast(view.ScreenPointToRay(Input.mousePosition), out var hit, view.farClipPlane))
                p = Vector3.Lerp(p, hit.point, .65f);
            if(walking && roofs.activeSelf && p!=transform.position)
                p=roofs.GetComponent<ValleyBuildings>().Walk(transform.position,p);
            MoveTo(p);
            if (Input.GetKeyDown(KeyCode.Space)) paused = !paused;
            if (Input.GetKeyDown(KeyCode.R)) { clock=0; if(Touring) paused=false; }
            Advance();
            Chase();
        }

        void Advance()
        {
            if (!replay || !replay.enabled || replay.FrameCount < 1) return;
            float previous=clock;
            if(replay.Live) clock=replay.LiveClock(clock,Time.deltaTime);
            else if (!paused)
            {
                clock+=Time.deltaTime*replay.rate;
                if(Touring)
                {
                    if(clock>=replay.FrameCount-1) { clock=replay.FrameCount-1; paused=true; }
                }
                else clock=Mathf.Repeat(clock,replay.FrameCount);
            }
            if (clock<previous && Traffic && !Touring) Traffic.Release();
            replay.Sample(clock);
        }

        void Chase()
        {
            if (Riding) Ride();
            else if (Following)
            {
                yaw=Traffic.TrackedHeading+(Traffic.TrackingBus ? 43 : 0);
                pitch=18;
                transform.rotation=Quaternion.Euler(pitch,yaw,0);
                MoveTo(Traffic.TrackedPosition+Vector3.up*1.2f-transform.forward*(Traffic.TrackingBus ? 14 : 10));
            }
        }

        // Set when a web page supplies the controls instead of the keyboard shortcuts and panels here.
        public bool external;
        public void Look(float heading,float down)
        {
            yaw=heading;
            pitch=Mathf.Clamp(down,-75,89);
            transform.rotation=Quaternion.Euler(pitch,yaw,0);
        }
        public float Yaw => yaw;
        public float Pitch => pitch;
        public float Clearance => clearance;
        public void HideHud() => hud=false;

        PlayerCar driver;
        public PlayerCar Driver
        {
            get
            {
                if(!driver && Traffic)
                {
                    driver=gameObject.AddComponent<PlayerCar>();
                    driver.explorer=this;
                    driver.street=Traffic;
                    Traffic.player=driver;
                }
                return driver;
            }
        }

        void OnGUI()
        {
            if (!hud) return;
            if (title == null)
            {
                title = new GUIStyle(GUI.skin.label) { fontSize=18, fontStyle=FontStyle.Bold };
                caption = new GUIStyle(GUI.skin.label) { fontSize=13 };
                button = new GUIStyle(GUI.skin.button) { fontSize=13 };
            }
            float scale = Mathf.Clamp(Screen.width / 1366f, .5f, 1.5f);
            var previousMatrix = GUI.matrix;
            var previousColor = GUI.color;
            GUI.matrix = Matrix4x4.Scale(new Vector3(scale, scale, 1));
            float w = Screen.width / scale, h = Screen.height / scale;
            GUI.color = new Color(.035f,.09f,.13f,.93f);
            GUI.DrawTexture(new Rect(0,0,w,73), Texture2D.whiteTexture);
            GUI.DrawTexture(new Rect(0,h-32,w,32), Texture2D.whiteTexture);
            GUI.color = new Color(.42f,.94f,.83f);
            GUI.Label(new Rect(18,7,320,27), "KATHMANDU   /   Valley explorer", title);
            GUI.color = Color.white;
            if (Following) GUI.Label(new Rect(18,86,650,28),
                $"{(Traffic.TrackingBus ? "Bus" : Traffic.TrackingBike ? "Motorcycle" : "Car")} {Traffic.Tracking}    {Traffic.Speed:F0} km/h    P  {(Riding ? "Chase" : "Ride")}    F  Release",title);
            if (Following && Traffic.CurrentStop!=null)
                GUI.Label(new Rect(18,116,490,26),$"Scheduled stop   /   OSM {Traffic.CurrentStop}     J  Next call",title);
            if(Touring)
                GUI.Label(new Rect(18,148,620,26),
                    $"Replay tour   {clock:F0} / {replay.FrameCount-1} s    {Traffic.TourMetres/1000:F2} km total    X Next    R Restart",title);
            var p = transform.position;
            GUI.Label(new Rect(338,10,800,24),
                $"UTM 45N     {334488.94+p.x:F0} E     {3066643.29+p.z:F0} N      •      {clearance:F0} m above surface      •      Heading {Mathf.Repeat(yaw,360):000}°", caption);
            for (int i=0;i<(regional ? 10 : 7);i++)
                if (GUI.Button(new Rect(14+87*i,37,84,27), $"{(i+1)%10}  {Places[i]}", button)) Visit(i);
            if (roads && GUI.Button(new Rect(887,37,103,27), roads.activeSelf ? "Hide roads" : "Show roads", button))
                roads.SetActive(!roads.activeSelf);
            if (roofs && GUI.Button(new Rect(995,37,119,27), roofs.activeSelf ? "Hide buildings" : "Show buildings", button))
            {
                roofs.SetActive(!roofs.activeSelf);
                if (facades) facades.SetActive(roofs.activeSelf);
            }
            if (replay && replay.enabled)
            {
                if (GUI.Button(new Rect(1119,37,77,27), paused ? "Play" : "Pause", button)) paused = !paused;
                GUI.Label(new Rect(1000,10,355,25), $"{replay.controller}    {replay.Current+1}/{replay.FrameCount}    {replay.rate:0.##}×   K Queues   X Tour", caption);
                if (regional && GUI.Button(new Rect(1201,37,149,27),
                    replay.controller=="regional" ? "T   Use corridor" : "T   Use regional", button)) ToggleTraffic();
            }
            if (PaperCase)
                GUI.Label(new Rect(18,82,w-36,26),$"{replay.Description}    \\  Switch controller    T  Regional traffic",caption);
            if (nature)
                GUI.Label(new Rect(16,h-28,w-24,25),
                    $"{nature.Status}   L +3h  C Cycle  V Weather   |   F1 Boudhanath  F2 Dharahara  F3 Bagmati  F4 Ridges  F5 Forest  F6 Balconies  F7 Sidewalk  F8 Patan lane  F9 Terraces   |   Enter Drive  M Map  G {(walking ? "Fly" : "Walk")}  F Follow  B Bus  H HUD");
            else GUI.Label(new Rect(16,h-28,w-24,25),
                "WASD  Pan      Q/E  Height      Shift  Fast      Right drag  Look      Wheel  Zoom      Click  Approach      Space  Pause      R  Restart      H  Hide UI      |      Synthetic traffic", caption);
            QueuePanel(w);
            RoadCaption(h);
            if(MapOpen) Map(w,h);
            GUI.matrix = previousMatrix;
            GUI.color = previousColor;
        }
    }
}
