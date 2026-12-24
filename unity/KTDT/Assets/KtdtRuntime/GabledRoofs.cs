using System.Collections.Generic;
using System.IO;
using UnityEngine;

namespace TrafficTwin.Client
{
    public sealed partial class ValleyBuildings
    {
        readonly HashSet<Vector2> pitchedEdges=new();
        readonly HashSet<Vector2> pitchedCentres=new();
        readonly Dictionary<int,(Vector3[] points,Vector2[] uv)> pitchedTiles=new();
        public int ActiveGableFaces {get;private set;}
        public bool Pitched(Vector2 centre) => pitchedCentres.Contains(centre) || greenhouseCentres.Contains(centre);

        static Vector2 RoofSample(int code)
        {
            int swatch=(code>>3)-1;
            if(code<0 || swatch>=11) throw new InvalidDataException("Unknown roof finish");
            return swatch<0 ? new Vector2((code+.90625f)/Styles,.5f) :
                new Vector2((swatch/2+.96875f)/Styles,swatch%2==0 ? .25f : .75f);
        }

        void ReadGables()
        {
            using var file=new BinaryReader(File.OpenRead(Path.Combine(Application.streamingAssetsPath,"Valley","gables.bin")));
            if(new string(file.ReadChars(4))!="KTG1") throw new InvalidDataException("Gable format");
            int count=file.ReadInt32();
            if(count<0 || count>index.Count) throw new InvalidDataException("Gable tiles");
            for(int i=0;i<count;i++)
            {
                int cell=file.ReadInt32(), roofs=file.ReadInt32();
                if(!index.TryGetValue(cell,out var tile) || roofs<1 || roofs>tile.roofs)
                    throw new InvalidDataException("Gable index");
                var points=new List<Vector3>();
                var samples=new List<Vector2>();
                var metal=new List<Vector3>();
                var panelUV=new List<Vector2>();
                for(int j=0;j<roofs;j++)
                {
                    int edges=file.ReadInt32(), bases=file.ReadInt32(), faces=file.ReadInt32();
                    int code=file.ReadInt32();
                    var uv=RoofSample(code);
                    if(edges<3 || edges>tile.walls || bases<1 || bases>tile.roofs || faces<1 || faces>100000)
                        throw new InvalidDataException("Gable size");
                    for(int k=0;k<edges;k++) pitchedEdges.Add(new(file.ReadSingle(),file.ReadSingle()));
                    for(int k=0;k<bases;k++) pitchedCentres.Add(new(file.ReadSingle(),file.ReadSingle()));
                    var roof=new Vector3[faces*3];
                    for(int k=0;k<roof.Length;k++)
                        roof[k]=new(file.ReadSingle(),file.ReadSingle(),file.ReadSingle());
                    if((code>>3)==2 && SheetSurface(roof,metal,panelUV))
                    {
                        SheetRoofs++;
                        continue;
                    }
                    points.AddRange(roof);
                    for(int k=0;k<roof.Length;k++) samples.Add(uv);
                }
                sheetVertices.Add(cell,metal.Count);
                points.AddRange(metal);
                samples.AddRange(panelUV);
                pitchedTiles.Add(cell,(points.ToArray(),samples.ToArray()));
            }
            if(file.BaseStream.Position!=file.BaseStream.Length) throw new InvalidDataException("Gable file length");
        }
    }
}
