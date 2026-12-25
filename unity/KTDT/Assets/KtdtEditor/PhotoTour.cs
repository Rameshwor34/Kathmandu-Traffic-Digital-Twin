using System.Collections.Generic;
using System.Globalization;
using System.IO;
using TrafficTwin.Client;
using UnityEditor;
using UnityEngine;

namespace Ktdt.Editor
{
    // Play mode only: visits the places listed in .ktdt_cache/explorer/tour.txt and saves a picture of each next to it.
    // One place a line: name x z distance pitch yaw, with x and z the point looked at in metres.
    public static class PhotoTour
    {
        const double Settle=7;
        static readonly List<string[]> places=new();
        static ValleyExplorer explorer;
        static string folder;
        static int at;
        static double since;
        static bool taken;
        static double polled;

        static string Folder => Path.GetFullPath(Path.Combine(Application.dataPath,"../../../.ktdt_cache/explorer"));

        // Lets a script drive the editor without the mouse: write one word to .ktdt_cache/explorer/command.txt.
        [InitializeOnLoadMethod]
        static void Listen()
        {
            EditorApplication.update-=Poll;
            EditorApplication.update+=Poll;
        }

        static void Poll()
        {
            if(EditorApplication.timeSinceStartup<polled+1) return;
            polled=EditorApplication.timeSinceStartup;
            string path=Path.Combine(Folder,"command.txt");
            if(!File.Exists(path)) return;
            string word=File.ReadAllText(path).Trim();
            File.Delete(path);
            Debug.Log("KTDT command "+word);
            switch(word)
            {
                case "play": EditorApplication.isPlaying=true; break;
                case "stop": EditorApplication.isPlaying=false; break;
                case "refresh": if(!Application.isPlaying) AssetDatabase.Refresh(); break;
                case "tour": Begin(); break;
                case "physics": PhysicsCheck.Run(); break;
                case "build": if(!Application.isPlaying) ExplorerCheck.Windows(); break;
            }
        }

        [MenuItem("KTDT/Photo tour")]
        static void Begin()
        {
            explorer=Object.FindFirstObjectByType<ValleyExplorer>();
            if(!Application.isPlaying || !explorer) { Debug.LogWarning("Photo tour needs play mode in the Explorer scene"); return; }
            Application.runInBackground=true;
            folder=Folder;
            places.Clear();
            foreach(string line in File.ReadAllLines(Path.Combine(folder,"tour.txt")))
            {
                var part=line.Split((char[])null,System.StringSplitOptions.RemoveEmptyEntries);
                if(part.Length==6) places.Add(part);
            }
            Directory.CreateDirectory(Path.Combine(folder,"tour"));
            at=0;
            since=EditorApplication.timeSinceStartup;
            taken=false;
            EditorApplication.update-=Step;
            EditorApplication.update+=Step;
        }

        static void Step()
        {
            if(!Application.isPlaying || !explorer || at>=places.Count)
            {
                EditorApplication.update-=Step;
                Debug.Log($"KTDT photo tour ended after {at} of {places.Count}");
                return;
            }
            var place=places[at];
            float Number(int i) => float.Parse(place[i],CultureInfo.InvariantCulture);
            float x=Number(1), z=Number(2);
            var world=Object.FindFirstObjectByType<RegionalWorld>();
            var turn=Quaternion.Euler(Number(4),Number(5),0);
            explorer.transform.rotation=turn;
            explorer.MoveTo(new Vector3(x,world.Height(x,z)+2,z)-turn*Vector3.forward*Number(3));
            double age=EditorApplication.timeSinceStartup-since;
            if(!taken && age>Settle)
            {
                ScreenCapture.CaptureScreenshot(Path.Combine(folder,"tour",place[0]+".png"));
                taken=true;
            }
            if(age>Settle+1) { at++; since=EditorApplication.timeSinceStartup; taken=false; }
        }
    }
}
