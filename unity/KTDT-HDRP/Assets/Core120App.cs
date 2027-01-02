using System;
using System.Collections;
using System.Globalization;
using System.IO;
using UnityEngine;

// Entry point of the standalone Windows app (Editor/Core120Build.cs). The editor has its own menu.
// Kathmandu.exe -ktdt-shots <folder> saves a few views and quits, so a build can be checked without clicks.
public sealed class Core120App : MonoBehaviour
{
#if !UNITY_EDITOR
    [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
    static void Open()
    {
        Application.targetFrameRate=60;QualitySettings.vSyncCount=0;
        QualitySettings.anisotropicFiltering=AnisotropicFiltering.ForceEnable;
        Core120World.BusyTraffic=true;
        new GameObject("Kathmandu app").AddComponent<Core120App>();
    }
#endif
    Core120World world;
    string failure,folder;
    int shown;
    IEnumerator Start()
    {
        var args=Environment.GetCommandLineArgs();
        int at=Array.IndexOf(args,"-ktdt-shots");
        if(at>=0&&at+1<args.Length)folder=args[at+1];
        yield return null;yield return null; // let the opening screen show first
        try
        {
            Core120World.CheckGuideFiles();
            world=new GameObject("Kathmandu").AddComponent<Core120World>();
            world.Setup();world.hour=9.25f;world.Lighting();world.EnableExplorer();
            Stand(-1400,-1135,2.2f,20,-9);if(folder==null)world.Foot(true);
        }
        catch(Exception e){Debug.LogException(e);failure=e.Message;}
        if(folder!=null)yield return Shots();
    }
    void Stand(float x,float z,float height,float yaw,float pitch)
    {
        world.cam.transform.SetPositionAndRotation(new Vector3(x,world.Ground(x,z)+height,z),Quaternion.Euler(pitch,yaw,0));
        world.cam.fieldOfView=66;world.cam.nearClipPlane=.12f;world.Focus(x,z);
    }
    IEnumerator Shots()
    {
        Directory.CreateDirectory(folder);
        if(failure==null)
        {
            var views=new[]{(-1400f,-1135f,2.2f,20f,-9f,9.25f),(-1400f,-1190f,45f,-60f,12f,18.1f),(308f,-4560f,2.2f,30f,-4f,9.25f),(-600f,-146f,3f,20f,2f,18.3f)};
            for(int i=0;i<views.Length;i++)
            {
                var v=views[i];
                world.Hour(v.Item6);Stand(v.Item1,v.Item2,v.Item3,v.Item4,v.Item5);
                float from=Time.realtimeSinceStartup;int frames=0;
                while(world.Loading&&Time.realtimeSinceStartup-from<40)yield return null;
                from=Time.realtimeSinceStartup;
                while(Time.realtimeSinceStartup-from<3){frames++;yield return null;}
                float rate=frames/(Time.realtimeSinceStartup-from);
                yield return new WaitForEndOfFrame();
                var image=new Texture2D(Screen.width,Screen.height,TextureFormat.RGB24,false);
                image.ReadPixels(new Rect(0,0,Screen.width,Screen.height),0,0);image.Apply();
                File.WriteAllBytes(Path.Combine(folder,"app"+i+".jpg"),image.EncodeToJPG(92));Destroy(image);
                File.AppendAllText(Path.Combine(folder,"app.txt"),FormattableString.Invariant(
                    $"view {i}: {rate:F1} fps at {Screen.width}x{Screen.height}, {world.Instances} objects, {world.visible} vehicles, {world.StreetPeople} people, {SystemInfo.graphicsDeviceName}\n"));
            }
        }
        else File.WriteAllText(Path.Combine(folder,"app.txt"),"failed "+failure);
        Application.Quit();
    }
    void OnGUI()
    {
        if(world&&failure==null)return;
        var style=new GUIStyle(GUI.skin.label){alignment=TextAnchor.MiddleCenter,fontSize=Mathf.Max(18,Screen.height/38),wordWrap=true};
        GUI.Label(new Rect(Screen.width*.15f,0,Screen.width*.7f,Screen.height),failure==null?"काठमाडौँ\n\nOpening the city…":"The city could not open.\n\n"+failure,style);
    }
}
