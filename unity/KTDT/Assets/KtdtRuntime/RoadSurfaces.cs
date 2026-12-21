using System.Collections.Generic;
using System.IO;
using UnityEngine;

namespace TrafficTwin.Client
{
    public sealed partial class RegionalWorld
    {
        byte[] surfaces;
        readonly List<int> surfaceOffsets=new();
        readonly List<int>[] surfaceFaces={new(),new(),new(),new(),new()};
        readonly List<Material> batchFinishes=new();
        readonly Material[] surfaceMaterials=new Material[5];
        readonly Texture2D[] surfaceMaps=new Texture2D[5];
        public bool SurfaceVisible(int kind)
        {
            foreach(var pair in active)
                if(entries[pair.Key].kind==0 && System.Array.IndexOf(
                    pair.Value.GetComponent<MeshRenderer>().sharedMaterials,surfaceMaterials[kind])>=0)
                    return true;
            return false;
        }
        readonly Color[] baseTones={Color.white,new(.60f,.44f,.29f),new(.53f,.50f,.45f),
            new(.62f,.60f,.56f),new(.62f,.47f,.36f)};

        void PrepareSurfaces()
        {
            surfaces=File.ReadAllBytes(Data("surfaces.bin"));
            if(System.Array.Exists(surfaces,x=>x>4)) throw new InvalidDataException("Unknown road surface");
            surfaceMaterials[0]=roadMaterials[0];
            for(int kind=1;kind<5;kind++)
            {
                const int w=256,h=512;
                var tex=new Texture2D(w,h,TextureFormat.RGB24,true) {anisoLevel=8};
                var pixels=new Color32[w*h];
                var rng=new System.Random(45+kind);
                for(int y=0;y<h;y++)
                    for(int x=0;x<w;x++)
                    {
                        float grit=(float)rng.NextDouble();
                        float patch=Mathf.PerlinNoise(x*.046f,y*.043f);
                        float v=.63f+.23f*patch+.17f*grit;
                        if(kind<=2)
                        {
                            float track=Mathf.Abs(x-128)/256f-.16f+.016f*Mathf.Sin(y*.02454f);
                            v+=.13f*patch-.15f*Mathf.Exp(-track*track*820);
                            if(kind==2) v+=.36f*(grit-.5f);
                        }
                        if(kind==3 && (y%128<2 || x==127)) v*=.55f;
                        if(kind==4)
                        {
                            int u=x+((y/8)%2)*8;
                            v*=.77f+.43f*Mathf.PerlinNoise(u/16*2.37f,y/8*2.31f);
                            if(y%8==0 || u%16==0) v*=.59f;
                        }
                        pixels[y*w+x]=new Color(v,v,v);
                    }
                tex.SetPixels32(pixels);
                tex.Apply(true,true);
                surfaceMaps[kind]=tex;
                surfaceMaterials[kind]=new Material(roadSource){color=baseTones[kind],mainTexture=tex};
            }
        }

        void WetSurfaces()
        {
            for(int k=1;k<5;k++)
            {
                surfaceMaterials[k].color=Color.Lerp(baseTones[k],baseTones[k]*.62f,wetness);
                surfaceMaterials[k].SetFloat("_Smoothness",Mathf.Lerp(.08f,k<=2 ? .27f : .58f,wetness));
            }
        }
    }
}
