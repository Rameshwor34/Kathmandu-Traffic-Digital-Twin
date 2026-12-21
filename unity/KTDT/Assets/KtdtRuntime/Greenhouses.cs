using System.Collections.Generic;
using System.IO;
using UnityEngine;

namespace TrafficTwin.Client
{
    public sealed partial class ValleyBuildings
    {
        readonly HashSet<Vector4> greenhouseEdges=new();
        readonly HashSet<Vector2> greenhouseCentres=new();
        readonly Dictionary<int,(Vector3[] points,Vector2[] uv)> greenhouseTiles=new();
        Material film;
        Texture2D filmTexture;
        public int ActiveGreenhouseFaces {get;private set;}

        void ReadGreenhouses()
        {
            using var file=new BinaryReader(File.OpenRead(Path.Combine(Application.streamingAssetsPath,"Valley","greenhouses.bin")));
            if(new string(file.ReadChars(4))!="KTH1") throw new InvalidDataException("Greenhouse format");
            int count=file.ReadInt32();
            if(count<0 || count>index.Count) throw new InvalidDataException("Greenhouse tiles");
            for(int i=0;i<count;i++)
            {
                int cell=file.ReadInt32(), houses=file.ReadInt32();
                if(!index.TryGetValue(cell,out var tile) || houses<1 || houses>tile.roofs)
                    throw new InvalidDataException("Greenhouse index");
                var points=new List<Vector3>();
                var samples=new List<Vector2>();
                for(int j=0;j<houses;j++)
                {
                    int walls=file.ReadInt32(), bases=file.ReadInt32(), faces=file.ReadInt32();
                    if(walls<3 || walls>tile.walls || bases<1 || bases>tile.roofs || faces<1 || faces>100000)
                        throw new InvalidDataException("Greenhouse dimensions");
                    for(int k=0;k<walls;k++)
                        greenhouseEdges.Add(new(file.ReadSingle(),file.ReadSingle(),file.ReadSingle(),file.ReadSingle()));
                    for(int k=0;k<bases;k++) greenhouseCentres.Add(new(file.ReadSingle(),file.ReadSingle()));
                    for(int k=0;k<faces*3;k++)
                    {
                        points.Add(new(file.ReadSingle(),file.ReadSingle(),file.ReadSingle()));
                        samples.Add(new(file.ReadSingle()/6,file.ReadSingle()/3));
                    }
                }
                greenhouseTiles.Add(cell,(points.ToArray(),samples.ToArray()));
            }
            if(file.BaseStream.Position!=file.BaseStream.Length) throw new InvalidDataException("Greenhouse file length");
            const int w=512,h=256;
            filmTexture=new Texture2D(w,h,TextureFormat.RGB24,true) {anisoLevel=4,wrapMode=TextureWrapMode.Repeat};
            var pixels=new Color32[w*h];
            for(int y=0;y<h;y++)
                for(int x=0;x<w;x++)
                {
                    float tint=Mathf.PerlinNoise(x*.021f,y*.032f);
                    var c=Color.Lerp(new Color(.55f,.67f,.57f),new Color(.91f,.92f,.84f),tint);
                    int u=x%128;
                    c*=.92f+.08f*Mathf.Sin(u*Mathf.PI/128);
                    if(u<4 || y%128<3) c*=.55f;
                    if(u==4 || y%128==3) c*=1.16f;
                    pixels[y*w+x]=c;
                }
            filmTexture.SetPixels32(pixels);
            filmTexture.Apply(true,true);
            film=new Material(source) {color=Color.white,mainTexture=filmTexture};
            film.SetFloat("_Smoothness",.34f);
        }
    }
}
