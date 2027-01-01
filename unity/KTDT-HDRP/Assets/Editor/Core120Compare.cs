using System;
using System.IO;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.HighDefinition;

// Capture a frozen model sphere at each camera. Source photos never enter this render.
public static partial class Core120Studio
{
    const string CompareKey="KTDT.Core.Compare";
    const int FacePixels=1024;
    // Right, left, up, down, front, back. The zero-yaw direction is the recorded azimuth.
    static readonly Quaternion[] FaceAngles={
        Quaternion.Euler(0,90,0),Quaternion.Euler(0,-90,0),
        Quaternion.Euler(-90,0,0),Quaternion.Euler(90,0,0),
        Quaternion.identity,Quaternion.Euler(0,180,0)
    };
    static int faceIndex;
    public static void Compare(){SessionState.SetBool(CompareKey,true);Check();}
    static void CompareTick()
    {
        try
        {
            if(EditorApplication.timeSinceStartup-start>360)throw new TimeoutException("Street comparison");
            if(!Application.isPlaying||Time.frameCount==last)return;
            last=Time.frameCount;
            if(!world)
            {
                Explore();
                if(world.ComparisonCount==0)throw new InvalidDataException("No camera stations");
                world.scripted=true;world.Hour(10.25f);world.FreezeComparisonSky();
                target=new RenderTexture(FacePixels,FacePixels,24,RenderTextureFormat.ARGB32);
                target.Create();
                world.cam.targetTexture=target;world.cam.aspect=1;world.cam.enabled=false;
                var hd=world.cam.GetComponent<HDAdditionalCameraData>();
                hd.antialiasing=HDAdditionalCameraData.AntialiasingMode.FastApproximateAntialiasing;
                hd.customRenderingSettings=true;
                hd.renderingPathCustomFrameSettingsOverrideMask.mask[(uint)FrameSettingsField.Bloom]=true;
                hd.renderingPathCustomFrameSettings.SetEnabled(FrameSettingsField.Bloom,false);
                image=new Texture2D(FacePixels,FacePixels,TextureFormat.RGB24,false);
                output=Path.Combine(Core120World.Data,"comparison");
                Directory.CreateDirectory(output);
                return;
            }
            string id=world.StageComparison(view);
            if(world.Loading)return;
            if(world.Resident<1||world.Resident>25||world.Batches==0||world.HasAerial)
                throw new InvalidDataException("Missing street geometry");
            world.cam.transform.rotation*=FaceAngles[faceIndex];
            world.cam.Render();
            if(++ticks<3)return;
            if(!(RenderPipelineManager.currentPipeline is HDRenderPipeline))throw new InvalidOperationException("Pipeline");
            var old=RenderTexture.active;
            try
            {
                RenderTexture.active=target;
                image.ReadPixels(new Rect(0,0,FacePixels,FacePixels),0,0,false);
                image.Apply(false);
            }
            finally{RenderTexture.active=old;}
            File.WriteAllBytes(Path.Combine(output,id+"-"+faceIndex+".png"),image.EncodeToPNG());
            ticks=0;
            if(++faceIndex<6)return;
            Debug.Log($"KTDT model sphere {id} eye {world.cam.transform.position} fronts {world.StreetFronts}");
            faceIndex=0;
            if(++view<world.ComparisonCount)return;
            Debug.Log("KTDT completed HDRP comparison "+view);
            EditorApplication.update-=CompareTick;
            EditorApplication.Exit(0);
        }
        catch(Exception error)
        {
            Debug.LogException(error);
            EditorApplication.update-=CompareTick;
            EditorApplication.Exit(1);
        }
    }
}
