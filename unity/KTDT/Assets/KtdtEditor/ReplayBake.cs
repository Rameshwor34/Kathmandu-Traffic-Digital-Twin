using System;
using TrafficTwin.Client;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace Ktdt.Editor
{
    public static class ReplayBake
    {
        [MenuItem("KTDT/Install and verify replays")]
        public static void Install()
        {
            var scene = EditorSceneManager.OpenScene(WorldBake.ScenePath);
            var layer = UnityEngine.Object.FindObjectOfType<ValleyVehicles>();
            var replay = layer.GetComponent<ValleyReplay>();
            if (!replay) replay = layer.gameObject.AddComponent<ValleyReplay>();
            Physics.SyncTransforms();
            foreach (string name in new[]{"fixed_time","coordinated","webster","max_pressure","actuated"})
            {
                replay.controller=name;
                replay.Load();
                if (replay.FrameCount!=121) throw new InvalidOperationException("Missing frames");
                int total=0;
                for(int i=0;i<replay.FrameCount;i++)
                {
                    replay.Show(i);
                    total+=layer.Count;
                }
                Debug.Log($"KTDT replay {name} {total} vehicle samples on terrain");
            }
            // The paper pair must cover the same seconds, or switching controllers would mislead.
            if (ValleyReplay.Recorded("paper_actuated") || ValleyReplay.Recorded("paper_max_pressure"))
            {
                double first=0;
                foreach (string name in new[]{"paper_actuated","paper_max_pressure"})
                {
                    replay.controller=name;
                    replay.Load();
                    if (replay.FrameCount!=181 || !replay.Description.StartsWith("SYNTHETIC"))
                        throw new InvalidOperationException("Invalid paper replay");
                    if (name=="paper_actuated") first=replay.Timestamp;
                    else if (replay.Timestamp!=first) throw new InvalidOperationException("Unsynchronized pair");
                    Debug.Log($"KTDT replay {name} {replay.Description}");
                }
                replay.controller="actuated";
                replay.Load();
            }
            EditorSceneManager.SaveScene(scene);
        }
    }
}
