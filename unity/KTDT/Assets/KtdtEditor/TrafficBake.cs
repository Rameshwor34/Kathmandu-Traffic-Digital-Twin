using System;
using System.Threading;
using TrafficTwin.Client;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace Ktdt.Editor
{
    public static class TrafficBake
    {
        static Material Paint(string name, Color color)
        {
            var m = new Material(Shader.Find("Universal Render Pipeline/Lit"));
            m.SetColor("_BaseColor",color);
            m.enableInstancing = true;
            AssetDatabase.CreateAsset(m,WorldBake.Folder+"/"+name+".mat");
            return m;
        }

        [MenuItem("KTDT/Install traffic")]
        public static void Install()
        {
            var scene = EditorSceneManager.OpenScene(WorldBake.ScenePath);
            var layer = UnityEngine.Object.FindObjectOfType<ValleyVehicles>();
            if (!layer) layer = new GameObject("SUMO traffic").AddComponent<ValleyVehicles>();
            layer.cube = Resources.GetBuiltinResource<Mesh>("Cube.fbx");
            layer.moving = Paint("Moving",new Color(.04f,.78f,.64f));
            layer.halted = Paint("Halted",new Color(1,.39f,.05f));
            layer.glass = Paint("Windows",new Color(.08f,.16f,.23f));
            var receiver = layer.GetComponent<TrafficTwinReceiver>();
            if (!receiver) receiver = layer.gameObject.AddComponent<TrafficTwinReceiver>();
            receiver.instances = layer;
            receiver.enabled = false;
            EditorSceneManager.SaveScene(scene);
            AssetDatabase.SaveAssets();
        }

        public static void CheckLive()
        {
            Install();
            var receiver = UnityEngine.Object.FindObjectOfType<TrafficTwinReceiver>();
            Physics.SyncTransforms();
            receiver.Connect();
            for (int i=0; i<400; i++)
            {
                Thread.Sleep(50);
                receiver.Pump();
                if (receiver.ActiveVehicleCount < 5) continue;
                receiver.instances.Render();
                Debug.Log($"KTDT live {receiver.ActiveVehicleCount} instances from {receiver.ScenarioId}");
                return;
            }
            throw new InvalidOperationException("No live vehicles");
        }
    }
}
