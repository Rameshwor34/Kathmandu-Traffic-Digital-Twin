using System;
using System.IO;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.HighDefinition;

public static partial class Core120Studio
{
    const int Chapter=120;
    const int ChapterCount=5;
    public static void Journey()
    {
        Begin(false);
        EditorApplication.update-=Tick;
        output=Path.Combine(Core120World.Data,"journey");
        Directory.CreateDirectory(output);
        world.PrepareGuide();
        frame=-8;
        EditorApplication.update+=JourneyTick;
    }
    static void JourneyTick()
    {
        try
        {
            if(frame==-8)
            {
                if(shot==0){world.Visit(0);world.Hour(8.95f);}
                if(shot==1)
                {
                    world.SetView(0);world.Hour(9.2f);world.Guide(true);
                    var path=world.SelectStop(0);
                    if(Math.Abs(path.Length-6584.6f)>.5f)throw new InvalidDataException("Journey changed");
                    world.StartRide();
                }
                if(shot==2){world.CameraMode(1);world.Hour(10.6f);}
                if(shot==3){world.Visit(1);world.Hour(15.4f);}
                if(shot==4){world.Visit(2);world.Hour(16.7f);}
            }
            float u=Mathf.Max(0,frame)/(float)(Chapter-1);
            void Orbit(float x,float z,float height,float pitch,float yaw,float distance)
            {
                var t=world.cam.transform;
                t.rotation=Quaternion.Euler(pitch,yaw,0);
                t.position=new Vector3(x,world.Ground(x,z)+height,z)-t.forward*distance;
            }
            switch(shot)
            {
                case 0:Orbit(4031.2f,780.6f,16,26-11*u,-39+55*u,168-66*u);break;
                case 1:world.SeekRide(335+49*u);break;
                case 2:world.SeekRide(1908+54*u);break;
                case 3:Orbit(-911.1f,-1472.5f,39,17-11*u,-43+49*u,164-32*u);break;
                case 4:Orbit(-3036.6f,150.9f,12,14+13*u,70-51*u,79+54*u);break;
            }
            var pos=world.cam.transform.position;
            world.Focus(pos.x,pos.z);
            world.StreetLife();
            world.At(32+shot*5+Mathf.Max(frame,0)/24f);
            world.cam.Render();
            if(frame>=0)
            {
                if(!(RenderPipelineManager.currentPipeline is HDRenderPipeline)||world.Resident>25)
                    throw new InvalidOperationException("Render settings");
                var old=RenderTexture.active;
                RenderTexture.active=target;
                image.ReadPixels(new Rect(0,0,3840,2160),0,0,false);
                RenderTexture.active=old;
                image.Apply(false);
                int n=shot*Chapter+frame;
                File.WriteAllBytes(Path.Combine(output,$"Journey-{n:D4}.jpg"),image.EncodeToJPG(96));
                if(n%48==0||n==599)Debug.Log($"KTDT journey frame {n}, {world.StreetFronts} frontages, {world.visible} vehicles");
            }
            if(++frame!=Chapter)return;
            frame=-8;
            if(++shot<ChapterCount)return;
            Debug.Log("KTDT completed HDRP journey");
            FinishJourney(0);
        }
        catch(Exception ex){Debug.LogException(ex);FinishJourney(1);}
    }
    static void FinishJourney(int code)
    {
        EditorApplication.update-=JourneyTick;
        End(code);
    }
}
