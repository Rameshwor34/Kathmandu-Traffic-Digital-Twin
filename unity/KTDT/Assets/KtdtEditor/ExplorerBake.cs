using System;
using System.IO;
using TrafficTwin.Client;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.SceneManagement;
using UnityEngine.Rendering.Universal;

namespace Ktdt.Editor
{
    public static class ExplorerBake
    {
        public const string PathName = WorldBake.Folder + "/Explorer.unity";

        [MenuItem("KTDT/Create regional explorer")]
        public static void Regional()
        {
            foreach (var file in new[]{"surface.bin","streets.bin","satellite.jpg","buildings.bin",
                "heads.json","details.bin","signs.png","channels.bin","woods.bin","ridges.bin",
                "walks.bin","stops.json","gables.bin","greenhouses.bin","landcover.bin",
                "surfaces.bin","education.bin","bus-panels.png","street-names.bin"})
                if (!File.Exists(Path.Combine(Application.streamingAssetsPath,"Valley",file)))
                    throw new FileNotFoundException($"Missing Valley/{file}. Follow the regional bake steps in docs/M20-M21.md.",file);
            if (!File.Exists(Path.Combine(Application.streamingAssetsPath,"regional.ktdt")))
                throw new FileNotFoundException("Run scripts/bake_regional_traffic.py first");
            Create(true);
        }

        [MenuItem("KTDT/Create explorer from corridor")]
        public static void Build() => Create(false);

        static void Create(bool regional)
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
            if (regional)
            {
                RenderSettings.fog = true;
                RenderSettings.fogMode = FogMode.Linear;
                var ground = GameObject.Find("Elevation");
                var world = new GameObject("Kathmandu region").AddComponent<RegionalWorld>();
                world.terrainSource = ground.GetComponentInChildren<Renderer>().sharedMaterial;
                world.roadSource = explorer.roads.GetComponentInChildren<Renderer>().sharedMaterial;
                world.explorer = explorer;
                // This is the derived explorer scene only. Avoid bundling two building inventories.
                UnityEngine.Object.DestroyImmediate(explorer.roofs);
                UnityEngine.Object.DestroyImmediate(explorer.facades);
                explorer.roofs = new GameObject("Regional buildings");
                explorer.facades = null;
                var buildings = explorer.roofs.AddComponent<ValleyBuildings>();
                buildings.explorer = explorer;
                buildings.source = world.roadSource;
                var vehicles = explorer.replay.GetComponent<ValleyVehicles>();
                var street = vehicles.gameObject.AddComponent<StreetTraffic>();
                street.world = world;
                street.replay = explorer.replay;
                street.cube = vehicles.cube;
                street.cylinder = Resources.GetBuiltinResource<Mesh>("Cylinder.fbx");
                street.sphere = Resources.GetBuiltinResource<Mesh>("Sphere.fbx");
                street.paint = vehicles.moving;
                if (!street.sphere || !street.cylinder) throw new InvalidDataException("Missing vehicle primitives");
                vehicles.street = street;
                var details = world.gameObject.AddComponent<StreetDetails>();
                details.world = world;
                details.models = street;
                var pedestrians=world.gameObject.AddComponent<SidewalkLife>();
                pedestrians.models=street;
                pedestrians.world=world;
                var nature = world.gameObject.AddComponent<ValleyNature>();
                nature.models = street;
                // Keep the corridor's long-range shadow settings intact.
                var source = AssetDatabase.LoadAssetAtPath<UniversalRenderPipelineAsset>("Assets/KtdtWorld/ValleyURP.asset");
                const string profile = WorldBake.Folder + "/ExplorerLighting.asset";
                var lighting = AssetDatabase.LoadAssetAtPath<UniversalRenderPipelineAsset>(profile);
                if (!lighting)
                {
                    lighting = UnityEngine.Object.Instantiate(source);
                    AssetDatabase.CreateAsset(lighting, profile);
                }
                lighting.shadowDistance = 280;
                lighting.shadowCascadeCount = 4;
                EditorUtility.SetDirty(lighting);
                AssetDatabase.SaveAssets();
                nature.lighting = lighting;
                nature.world = world;
                nature.skyShader = Shader.Find("KTDT/ValleySky");
                explorer.mapShader = Shader.Find("KTDT/ValleyMap");
                if(!explorer.mapShader) throw new InvalidDataException("Missing map shader");
                nature.landShader = Shader.Find("KTDT/ValleyLand");
                if (!nature.landShader || !nature.skyShader) throw new InvalidDataException("Missing environment shaders");
                explorer.nature = nature;
                explorer.regional = true;
                explorer.replay.controller = "regional";
                ground.SetActive(false);
                explorer.roads.SetActive(false);
                explorer.roads = new GameObject("Regional streets");
            }
            Save(scene);
        }

        static void Save(Scene scene)
        {
            if (!EditorSceneManager.SaveScene(scene, PathName)) throw new IOException(PathName);
            EditorSceneManager.OpenScene(PathName);
            var explorer = Camera.main.GetComponent<ValleyExplorer>();
            if (!explorer || !explorer.replay || !explorer.roads) throw new InvalidDataException("Missing explorer");
            Physics.SyncTransforms();
            if (UnityEngine.Object.FindObjectOfType<RegionalWorld>()) return;
            explorer.replay.Load();
            Debug.Log($"KTDT explorer verified {explorer.bounds} with {explorer.replay.FrameCount} replay frames");
        }
    }
}
