using System;
using System.Collections.Generic;
using System.IO;
using UnityEditor;
using UnityEditor.Build.Reporting;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.SceneManagement;

// Builds the standalone Windows app. Everything in the city is made at run time, so the build needs one empty
// scene and a saved copy of every material set-up in use; otherwise Unity strips those shader variants.
// City files are copied beside the program afterwards by scripts/package_core120_app.py.
public static class Core120Build
{
    const string Kept="Assets/Resources/Core120Variants",Scene="Assets/Core120App.unity";
    // Call in Play mode with the city loaded.
    public static int KeepVariants()
    {
        if(!Application.isPlaying)throw new InvalidOperationException("Needs the running city");
        AssetDatabase.DeleteAsset(Kept);
        Directory.CreateDirectory(Kept);AssetDatabase.Refresh();
        // HDRP recomputes keywords from the textures present, so each used slot keeps a tiny stand-in.
        var blank=new Texture2D(4,4,TextureFormat.RGBA32,false);AssetDatabase.CreateAsset(blank,Kept+"/blank.asset");
        var seen=new HashSet<string>();
        foreach(var m in Resources.FindObjectsOfTypeAll<Material>())
        {
            string shader=m.shader?m.shader.name:"";
            if(AssetDatabase.Contains(m)||shader!="HDRP/Lit"&&shader!="HDRP/Unlit"&&!shader.StartsWith("Hidden/KTDT"))continue;
            var words=new List<string>(m.shaderKeywords);words.Sort();
            string key=shader+"|"+string.Join(" ",words)+"|"+m.enableInstancing+"|"+m.renderQueue;
            if(!seen.Add(key))continue;
            var copy=new Material(m);
            foreach(var name in copy.GetTexturePropertyNames())if(copy.GetTexture(name))copy.SetTexture(name,blank);
            AssetDatabase.CreateAsset(copy,$"{Kept}/v{seen.Count}.mat");
            UnityEngine.Rendering.HighDefinition.HDMaterial.ValidateMaterial(copy);
            Debug.Log("KTDT variant "+key);
        }
        var photo=Shader.Find("Hidden/KTDT/Pulchowk");
        if(photo)AssetDatabase.CreateAsset(new Material(photo),Kept+"/photo.mat");
        AssetDatabase.SaveAssets();
        return seen.Count;
    }
    public static string Run(string folder)
    {
        if(AssetDatabase.FindAssets("t:Material",new[]{Kept}).Length<3)throw new InvalidOperationException("Run the variants step first");
        var scene=EditorSceneManager.NewScene(NewSceneSetup.EmptyScene,NewSceneMode.Single);
        EditorSceneManager.SaveScene(scene,Scene);
        PlayerSettings.companyName="Rameshwor Poudel";PlayerSettings.productName="Kathmandu";
        PlayerSettings.resizableWindow=true;PlayerSettings.defaultIsNativeResolution=true;PlayerSettings.runInBackground=true;
        PlayerSettings.fullScreenMode=FullScreenMode.FullScreenWindow;
        PlayerSettings.SetManagedStrippingLevel(UnityEditor.Build.NamedBuildTarget.Standalone,ManagedStrippingLevel.Minimal);
        PlayerSettings.SetScriptingBackend(UnityEditor.Build.NamedBuildTarget.Standalone,ScriptingImplementation.Mono2x);
        Directory.CreateDirectory(folder);
        var report=BuildPipeline.BuildPlayer(new[]{Scene},Path.Combine(folder,"Kathmandu.exe"),BuildTarget.StandaloneWindows64,BuildOptions.None);
        EditorSceneManager.NewScene(NewSceneSetup.EmptyScene,NewSceneMode.Single); // leave no edited scene that would ask to be saved
        return $"build {report.summary.result}, {report.summary.totalErrors} errors, {report.summary.totalSize>>20} MB, {report.summary.totalTime.TotalMinutes:F1} min";
    }
}
