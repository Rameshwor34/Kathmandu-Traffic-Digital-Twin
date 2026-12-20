using System;
using System.IO;
using TrafficTwin.Client;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace Ktdt.Editor
{
    public static class ExplorerBake
    {
        public const string PathName = WorldBake.Folder + "/Explorer.unity";

        [MenuItem("KTDT/Create explorer from corridor")]
        public static void Build()
        {
            if (!Application.isBatchMode && !EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
            var scene = EditorSceneManager.OpenScene(WorldBake.ScenePath);
            var camera = Camera.main;
            var explorer = camera.gameObject.AddComponent<ValleyExplorer>();
            explorer.replay = UnityEngine.Object.FindObjectOfType<ValleyReplay>();
            explorer.roads = GameObject.Find("Roads");
            explorer.roofs = GameObject.Find("Roofs");
            explorer.facades = GameObject.Find("Facades");
            if (!explorer.replay || !explorer.roads || !explorer.roofs || !explorer.facades)
                throw new InvalidOperationException("Bake M14, M15 and M16 before the explorer");
            var area = GameObject.Find("Elevation").GetComponentInChildren<Renderer>().bounds;
            explorer.bounds = new Rect(area.min.x,area.min.z,area.size.x,area.size.z);
            explorer.overviewHeight = area.size.z;
            camera.farClipPlane = 65000;
            Save(scene);
        }

        static void Save(Scene scene)
        {
            if (!EditorSceneManager.SaveScene(scene, PathName)) throw new IOException(PathName);
            EditorSceneManager.OpenScene(PathName);
            var explorer = Camera.main.GetComponent<ValleyExplorer>();
            if (!explorer || !explorer.replay || !explorer.roads) throw new InvalidDataException("Missing explorer");
            Physics.SyncTransforms();
            explorer.replay.Load();
            Debug.Log($"KTDT explorer verified {explorer.bounds} with {explorer.replay.FrameCount} replay frames");
        }
    }
}
