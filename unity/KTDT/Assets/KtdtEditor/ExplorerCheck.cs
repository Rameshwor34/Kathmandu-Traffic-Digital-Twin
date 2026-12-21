using System;
using System.IO;
using TrafficTwin.Client;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace Ktdt.Editor
{
    [InitializeOnLoad]
    public static class ExplorerCheck
    {
        const string Key = "KTDT.CheckExplorer";
        static int place, frames;
        static ExplorerCheck()
        {
            EditorApplication.playModeStateChanged += state => {
                if (state!=PlayModeStateChange.EnteredPlayMode || !SessionState.GetBool(Key,false)) return;
                SessionState.EraseBool(Key);
                EditorApplication.update += Tick;
            };
        }

        public static void Run()
        {
            ExplorerBake.Regional();
            ShaderUtil.allowAsyncCompilation = false;
            SessionState.SetBool(Key,true);
            EditorApplication.EnterPlaymode();
        }

        static void Tick()
        {
            try
            {
                var cam=Camera.main;
                var world=UnityEngine.Object.FindObjectOfType<RegionalWorld>();
                var explorer=cam.GetComponent<ValleyExplorer>();
                if (frames++==0)
                {
                    if(place<ValleyExplorer.Places.Length) explorer.Visit(place);
                    else
                    {
                        int mode=place-ValleyExplorer.Places.Length;
                        explorer.Visit(mode==0 ? 10 : 7);
                        explorer.nature.weather=mode>=4 ? 0 : mode;
                        if(mode>=9) { explorer.NextTour(); explorer.StepFrame(35); }
                        else if(mode==7)
                        {
                            explorer.StepFrame(-999);
                            explorer.InspectQueue();
                            if(!explorer.Paused || explorer.replay.Timestamp!=181 || explorer.Queue!=9 ||
                                explorer.replay.SignalName(explorer.SelectedSignal)!="1832460028")
                                throw new InvalidOperationException("Regional queue ranking mismatch");
                            explorer.StepFrame(999);
                            if(explorer.replay.Timestamp!=301) throw new InvalidOperationException("Replay upper bound");
                            explorer.StepFrame(-120);
                            explorer.ToggleMap();
                            explorer.ToggleQueues();
                            explorer.CentreSignal(5);
                            if(explorer.MapOpen || explorer.Queue!=9 || !explorer.Paused)
                                throw new InvalidOperationException("Queue map selection mismatch");
                            Debug.Log("KTDT queue inspector verified");
                        }
                        else if(mode==8) { explorer.VisitCall(); explorer.ToggleSeat(); }
                        else if(mode==6) explorer.VisitCall();
                        else if(mode>=4) explorer.Follow(mode==5);
                        explorer.nature.hour=mode==0 ? 18 : mode==1 ? 22 : 14;
                    }
                }
                if(place==9)
                {
                    var stores=world.GetComponent<StreetDetails>();
                    if(frames==5) explorer.nature.hour=6.75f;
                    if(frames==15)
                    {
                        if(stores.ShutterCount==0) throw new InvalidOperationException("Missing dawn shutters");
                        Capture(cam,"Shops dawn");
                        explorer.nature.hour=23;
                    }
                    if(frames==23)
                    {
                        if(stores.ShutterCount!=stores.ShopCount || stores.ShopCount==0)
                            throw new InvalidOperationException("Late shop still open");
                        Debug.Log($"KTDT shutters {stores.ShutterCount} closed");
                        explorer.nature.hour=14;
                    }
                    if(frames==37 && stores.ShutterCount!=0) throw new InvalidOperationException("Shops did not reopen");
                }
                if(place==0 && frames==12)
                {
                    explorer.ToggleMap();
                    var bounds=explorer.bounds;
                    var tile=explorer.MapRegion(4,bounds.max);
                    var corner=ValleyExplorer.Locate(tile,new Vector2(1,0));
                    if(Vector2.Distance(corner,bounds.max)>.01f || Mathf.Abs(tile.width*16-bounds.width)>.01f)
                        throw new InvalidOperationException("Map projection mismatch");
                }
                if(place==0 && frames==24)
                {
                    explorer.FlyToMap(explorer.bounds.center);
                    var destination=cam.transform.position;
                    if(explorer.MapOpen || Vector2.Distance(new Vector2(destination.x,destination.z),explorer.bounds.center)>.01f)
                        throw new InvalidOperationException("Map destination mismatch");
                    Debug.Log("KTDT map projection and navigation verified");
                    explorer.Visit(0);
                }
                if (frames<38) return;
                var p=cam.transform.position;
                if(place==27 && (explorer.NearbyRoad(new Vector2(p.x,p.z))!="Kanti Path" ||
                    explorer.NearbyRoad(new Vector2(-1359.84f,-4375.9f))!="Bakhundol" ||
                    explorer.NearbyRoad(Vector2.zero)!=null))
                    throw new InvalidOperationException("Named road proximity mismatch");
                if (!Physics.Raycast(new Vector3(p.x,5000,p.z), Vector3.down, out var ground,6500) ||
                    Mathf.Abs(ground.point.y-world.Height(p.x,p.z))>.1f)
                    throw new InvalidOperationException("Terrain mismatch at "+p);
                if (place>=ValleyExplorer.Places.Length)
                {
                    int mode=place-ValleyExplorer.Places.Length;
                    if(mode>=4 && mode<=6 && !explorer.Following) throw new InvalidOperationException("Failed vehicle tracking");
                    if(mode==5 && !explorer.nature.models.TrackingBus) throw new InvalidOperationException("Missing bus");
                    if(mode==1 && world.GetComponent<StreetDetails>().Lit<1)
                        throw new InvalidOperationException("No active night lights");
                    if(mode==6 && explorer.nature.models.CurrentStop==null) throw new InvalidOperationException("No bus dwell");
                    if(mode==8)
                    {
                        if(!explorer.Riding || !explorer.nature.models.TrackingBus ||
                           Mathf.Abs(p.y-ground.point.y-2.26f)>.08f)
                            throw new InvalidOperationException("Bus eye height mismatch");
                        Debug.Log("KTDT ride verified");
                    }
                    if(mode>=9)
                    {
                        var traffic=explorer.nature.models;
                        if(!explorer.Touring || !explorer.Riding || traffic.TrackingBike!=(mode==9) ||
                           traffic.TrackingBus!=(mode==10) || explorer.replay.Current!=35)
                            throw new InvalidOperationException("Tour selection mismatch");
                        Debug.Log($"KTDT tour {traffic.Tracking} {traffic.TourMetres:F0} m");
                        explorer.ToggleMap();
                        explorer.CheckRoute();
                    }
                    Capture(cam,new[]{"Sunset","Night","Rain","Fog","Chase","Bus","Stop","Queue","Ride","Motorcycle tour","Bus tour","Car tour"}[mode]);
                    Debug.Log("KTDT environment "+explorer.nature.Status);
                    frames=0;
                    place++;
                    if (mode==11)
                    {
                        Debug.Log($"KTDT road audit {world.RoadSamples} triangles, {world.BuriedBefore} originally buried, max error {world.MaxRoadError:F5} m");
                        if(world.RoadSamples==0 || world.BuriedBefore==0 || world.MaxRoadError>.02f)
                            throw new InvalidOperationException("Road drape mismatch");
                        EditorApplication.update -= Tick;
                        EditorApplication.Exit(0);
                    }
                    return;
                }
                if (place==14 && explorer.nature.Trees==0) throw new InvalidOperationException("Forest missing");
                var buildings=explorer.roofs.GetComponent<ValleyBuildings>();
                if (place>0 && buildings.ActiveTiles==0) throw new InvalidOperationException("Missing buildings");
                if (place==1)
                {
                    explorer.ToggleTraffic();
                    if (explorer.replay.controller!="actuated") throw new InvalidOperationException("Corridor switch");
                    explorer.ToggleTraffic();
                    if (explorer.replay.controller!="regional") throw new InvalidOperationException("Regional switch");
                }
                var details=world.GetComponent<StreetDetails>();
                if(place==7)
                {
                    if(details.DetailedTrees==0) throw new InvalidOperationException("Missing near street trees");
                    Debug.Log($"KTDT street trees {details.DetailedTrees} detailed crowns");
                }
                if(place==25)
                {
                    if(details.SchoolBays<1) throw new InvalidOperationException("Missing school facade");
                    Debug.Log($"KTDT campus {details.SchoolBays} classroom bays");
                }
                if((place==23 && !world.SurfaceVisible(1)) || (place==24 && !world.SurfaceVisible(4)))
                    throw new InvalidOperationException("Mapped road surface missing");
                if(place==21)
                {
                    if(buildings.ActiveGreenhouseFaces<500) throw new InvalidOperationException("Missing greenhouses");
                    Debug.Log($"KTDT greenhouses {buildings.ActiveGreenhouseFaces} active faces");
                }
                if(place==20)
                {
                    if(buildings.ActiveGableFaces<100) throw new InvalidOperationException("Missing gables");
                    Debug.Log($"KTDT gables {buildings.ActiveGableFaces} active faces");
                    if(buildings.SheetRoofs<1 || buildings.ActiveSheetFaces<100 ||
                       buildings.ActiveSheetFaces>buildings.ActiveGableFaces)
                        throw new InvalidOperationException("Missing sheet roof geometry");
                    Debug.Log($"KTDT sheets {buildings.SheetRoofs} roofs, {buildings.ActiveSheetFaces} active faces");
                }
                if(place==19)
                {
                    if(buildings.MappedTriangles<100) throw new InvalidOperationException("Missing mapped roof finishes");
                    Debug.Log($"KTDT mapped roofs {buildings.MappedTriangles} loaded triangles");
                }
                if(place==18)
                {
                    if(!StreetDetails.TerraceCentre(Vector2.zero,new(12,0),new(0,16),out var centre) ||
                        Vector2.Distance(centre,new Vector2(4,4))>.001f ||
                        StreetDetails.TerraceCentre(Vector2.zero,new(4,0),new(0,4),out _) ||
                        StreetDetails.TerraceCentre(Vector2.zero,Vector2.one,Vector2.one*2,out _))
                        throw new InvalidOperationException("Roof clearance mismatch");
                    if(details.Collectors<1 || details.Stairwells<1 || details.DryingLines<1)
                        throw new InvalidOperationException("Missing terrace features");
                    Debug.Log($"KTDT terraces {details.Collectors} heaters, {details.Stairwells} stairwells, {details.DryingLines} drying lines");
                }
                if (place==17 || place==15 || place==9)
                {
                    if(details.TrimmedWalls<1 || details.WindowCount<1) throw new InvalidOperationException("Missing facade geometry");
                    Debug.Log($"KTDT facade {ValleyExplorer.Places[place]} {details.TrimmedWalls} walls, {details.WindowCount} windows");
                }
                if (place==16)
                {
                    var a=new Vector2(0,-2);
                    var b=new Vector2(0,2);
                    var slide=ValleyBuildings.Slide(new(.41f,0),new(.3f,.1f),a,b);
                    if(Vector2.Distance(slide,new Vector2(.38f,.1f))>.001f)
                        throw new InvalidOperationException("Walking slide");
                    var start=new Vector3(-1359.84f,18,-4375.9f);
                    var step=buildings.Walk(start,start+Vector3.back*.15f);
                    if(Vector3.Distance(step,start+Vector3.back*.15f)>.01f)
                        throw new InvalidOperationException("Sidewalk blocked");
                    var people=world.GetComponent<SidewalkLife>();
                    if(people.Visible<1 || people.TimeOnFoot<=0) throw new InvalidOperationException("Missing walkers");
                    Debug.Log($"KTDT pedestrians {people.Visible} nearby");
                }
                if (place==15 && (details.Balconies==0 || details.Spans==0))
                    throw new InvalidOperationException("Missing balconies or overhead lines");
                if (place==15) Debug.Log($"KTDT architecture {details.Balconies} balconies, {details.Spans} spans");
                if(place==9 || place==17)
                {
                    if(details.Landings<details.ShopCount || details.MaxThresholdLift<.25f)
                        throw new InvalidOperationException("Missing terrain-adjusted entrances");
                    Debug.Log($"KTDT entrances {details.Landings} landings, maximum lift {details.MaxThresholdLift:F2} m");
                }
                if (place>=7 && place<=9 && (details.VisibleProps==0 || details.ShopCount==0))
                    throw new InvalidOperationException("Missing neighborhood details");
                int vehicles=explorer.replay.GetComponent<ValleyVehicles>().Count;
                if (vehicles==0 || explorer.replay.FrameCount!=121 || world.TotalBatches==0 ||
                    (place>0 && world.ActiveBatches==0))
                    throw new InvalidOperationException($"Missing layers {vehicles} {world.ActiveBatches}");
                Debug.Log($"KTDT view {ValleyExplorer.Places[place]} at {p} with {vehicles} vehicles and {world.ActiveBatches}/{world.TotalBatches} road batches and {buildings.ActiveTiles} building tiles, {details.VisibleProps} details, {details.ShopCount} shops");
                if (place==0 || place==1 || place==5 || place>=6) Capture(cam,ValleyExplorer.Places[place]);
                frames=0;
                place++;
            }
            catch (Exception ex)
            {
                Debug.LogException(ex);
                EditorApplication.Exit(1);
            }
        }

        static void Capture(Camera cam, string label)
        {
            var rt=RenderTexture.GetTemporary(1600,900,24);
            var previous=RenderTexture.active;
            var image=new Texture2D(1600,900,TextureFormat.RGB24,false);
            try
            {
                cam.targetTexture=rt;
                cam.Render();
                RenderTexture.active=rt;
                image.ReadPixels(new Rect(0,0,1600,900),0,0);
                image.Apply();
                var folder=Path.Combine(WorldBake.Root,"renders");
                Directory.CreateDirectory(folder);
                File.WriteAllBytes(Path.Combine(folder,"Valley-"+label+".jpg"),image.EncodeToJPG(94));
            }
            finally
            {
                cam.targetTexture=null;
                RenderTexture.active=previous;
                RenderTexture.ReleaseTemporary(rt);
                UnityEngine.Object.Destroy(image);
            }
        }

        [MenuItem("KTDT/Build Windows explorer")]
        public static void Windows()
        {
            if (!Application.isBatchMode && !EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
            EditorSceneManager.OpenScene(ExplorerBake.PathName);
            if (!UnityEngine.Object.FindObjectOfType<RegionalWorld>()) throw new InvalidOperationException("Create regional explorer first");
            var result=BuildPipeline.BuildPlayer(new[]{ExplorerBake.PathName},
                Path.Combine(WorldBake.Root,"builds/Valley/Kathmandu.exe"),
                BuildTarget.StandaloneWindows64,BuildOptions.None);
            if (result.summary.result!=UnityEditor.Build.Reporting.BuildResult.Succeeded)
                throw new InvalidOperationException(result.summary.result.ToString());
        }
    }
}
