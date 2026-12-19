using System;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace Ktdt.Editor
{
    public static class WorldBake
    {
        public const string Folder = "Assets/GeneratedWorld";
        public const string ScenePath = Folder + "/Kathmandu.unity";
        public static string Root => Path.GetFullPath(Path.Combine(Application.dataPath, "../../.."));
        static string Input => Path.Combine(Root, ".ktdt_cache/world");
        static readonly string[] Names = { "Elevation", "Roads", "Roofs", "Facades" };

        public static void Pipeline()
        {
            const string path = "Assets/KtdtWorld/ValleyURP.asset";
            var pipeline = AssetDatabase.LoadAssetAtPath<UniversalRenderPipelineAsset>(path);
            if (!pipeline)
            {
                var renderer = ScriptableObject.CreateInstance<UniversalRendererData>();
                ResourceReloader.ReloadAllNullIn(renderer, "Packages/com.unity.render-pipelines.universal");
                AssetDatabase.CreateAsset(renderer, "Assets/KtdtWorld/ValleyRenderer.asset");
                pipeline = UniversalRenderPipelineAsset.Create(renderer);
                pipeline.shadowDistance = 800;
                pipeline.msaaSampleCount = 2;
                AssetDatabase.CreateAsset(pipeline, path);
            }
            GraphicsSettings.defaultRenderPipeline = pipeline;
            QualitySettings.renderPipeline = pipeline;
            AssetDatabase.SaveAssets();
        }

        static Material Surface(int kind, Color color)
        {
            var material = new Material(Shader.Find("Universal Render Pipeline/Lit"));
            material.SetColor("_BaseColor", color);
            material.SetFloat("_Smoothness", .12f);
            material.SetFloat("_Cull", 0);
            material.enableInstancing = true;
            AssetDatabase.CreateAsset(material, Folder + "/" + Names[kind] + ".mat");
            return material;
        }

        [MenuItem("KTDT/Bake valley")]
        public static void Build()
        {
            if (!Application.isBatchMode && !EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
            using var reader = new BinaryReader(File.OpenRead(Path.Combine(Input, "world.bin")));
            if (new string(reader.ReadChars(4)) != "KTW1") throw new InvalidDataException("Expected KTW1");
            var rect = new Rect(reader.ReadSingle(), reader.ReadSingle(), reader.ReadSingle(), reader.ReadSingle());
            Pipeline();
            var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
            if (!AssetDatabase.IsValidFolder(Folder)) AssetDatabase.CreateFolder("Assets", "GeneratedWorld");
            var materials = new[] {
                Surface(0, Color.white), Surface(1, new Color(.22f,.24f,.26f)),
                Surface(2, new Color(.73f,.62f,.51f)), Surface(3, new Color(.86f,.79f,.68f))
            };
            var image = new Texture2D(2, 2, TextureFormat.RGB24, true);
            if (!image.LoadImage(File.ReadAllBytes(Path.Combine(Input, "satellite.png"))))
                throw new InvalidDataException("Invalid satellite image");
            image.wrapMode = TextureWrapMode.Clamp;
            image.anisoLevel = 8;
            AssetDatabase.CreateAsset(image, Folder + "/Sentinel.asset");
            materials[0].mainTexture = image;
            EditorUtility.SetDirty(materials[0]);
            var parents = Names.Select(n => new GameObject(n).transform).ToArray();
            int count = 0;
            long total = 0;
            AssetDatabase.StartAssetEditing();
            try
            {
                while (reader.BaseStream.Position < reader.BaseStream.Length)
                {
                    int kind = reader.ReadInt32(), n = reader.ReadInt32();
                    if (n <= 0 || n % 3 != 0 || n > 5000000) throw new InvalidDataException("Bad vertex count");
                    var vertices = new Vector3[n];
                    var uv = kind == 0 ? new Vector2[n] : null;
                    for (int i=0; i<n; i++)
                    {
                        vertices[i] = new Vector3(reader.ReadSingle(), reader.ReadSingle(), reader.ReadSingle());
                        if (uv != null) uv[i] = Rect.PointToNormalized(rect, new Vector2(vertices[i].x, vertices[i].z));
                    }
                    var mesh = new Mesh { name = Names[kind] + count, indexFormat = IndexFormat.UInt32 };
                    mesh.vertices = vertices;
                    if (uv != null) mesh.uv = uv;
                    mesh.triangles = Enumerable.Range(0, n).ToArray();
                    mesh.RecalculateNormals();
                    AssetDatabase.CreateAsset(mesh, Folder + "/" + mesh.name + ".asset");
                    var obj = new GameObject(mesh.name);
                    obj.transform.SetParent(parents[kind]);
                    obj.AddComponent<MeshFilter>().sharedMesh = mesh;
                    obj.AddComponent<MeshRenderer>().sharedMaterial = materials[kind];
                    if (kind == 0) obj.AddComponent<MeshCollider>().sharedMesh = mesh;
                    count++;
                    total += n/3;
                }
            }
            finally { AssetDatabase.StopAssetEditing(); }
            var sun = new GameObject("Afternoon sun").AddComponent<Light>();
            sun.type = LightType.Directional;
            sun.transform.rotation = Quaternion.Euler(42, -32, 0);
            sun.shadows = LightShadows.Soft;
            sun.intensity = 1.3f;
            RenderSettings.sun = sun;
            RenderSettings.ambientMode = AmbientMode.Flat;
            RenderSettings.ambientLight = new Color(.62f,.68f,.77f);
            var camera = new GameObject("Corridor camera").AddComponent<Camera>();
            camera.tag = "MainCamera";
            camera.transform.position = new Vector3(-350, 550, -680);
            camera.transform.LookAt(new Vector3(-120, 30, 0));
            camera.farClipPlane = 24000;
            camera.nearClipPlane = 1;
            camera.clearFlags = CameraClearFlags.SolidColor;
            camera.backgroundColor = new Color(.68f,.81f,.91f);
            if (!EditorSceneManager.SaveScene(scene, ScenePath)) throw new IOException(ScenePath);
            EditorBuildSettings.scenes = new[] {new EditorBuildSettingsScene(ScenePath, true)};
            AssetDatabase.SaveAssets();
            Debug.Log($"KTDT baked {count} meshes, {total} triangles, {GraphicsSettings.defaultRenderPipeline.name}");
        }
    }
}
