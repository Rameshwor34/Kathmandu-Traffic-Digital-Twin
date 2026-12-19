using System;
using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace Ktdt.Editor
{
    public static class WorldCheck
    {
        public static void Verify()
        {
            EditorSceneManager.OpenScene(WorldBake.ScenePath);
            if (!(GraphicsSettings.defaultRenderPipeline is UniversalRenderPipelineAsset))
                throw new InvalidOperationException("URP unavailable");
            var meshes = UnityEngine.Object.FindObjectsOfType<MeshFilter>();
            foreach (var mesh in meshes)
                if (!mesh.sharedMesh || !mesh.GetComponent<Renderer>().sharedMaterial)
                    throw new InvalidOperationException(mesh.name);
            var terrain = GameObject.Find("Elevation").GetComponentInChildren<MeshRenderer>();
            if (!terrain.sharedMaterial.mainTexture || meshes.Length < 4)
                throw new InvalidOperationException("Missing layers");
            Debug.Log($"KTDT verified {meshes.Length} meshes, {terrain.sharedMaterial.mainTexture.width}px imagery");
            var camera = Camera.main;
            var rt = RenderTexture.GetTemporary(1920, 1080, 24);
            camera.targetTexture = rt;
            ShaderUtil.allowAsyncCompilation = false;
            camera.Render();
            RenderTexture.active = rt;
            var image = new Texture2D(rt.width, rt.height, TextureFormat.RGB24, false);
            image.ReadPixels(new Rect(0,0,rt.width,rt.height),0,0);
            image.Apply();
            var folder = Path.Combine(WorldBake.Root, "renders");
            Directory.CreateDirectory(folder);
            File.WriteAllBytes(Path.Combine(folder, "world.png"), image.EncodeToPNG());
            camera.targetTexture = null;
            RenderTexture.active = null;
            RenderTexture.ReleaseTemporary(rt);
            UnityEngine.Object.DestroyImmediate(image);
        }
    }
}
