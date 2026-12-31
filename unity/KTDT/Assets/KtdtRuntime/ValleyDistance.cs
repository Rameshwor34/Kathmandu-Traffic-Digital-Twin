using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;
using UnityEngine.Rendering;

namespace TrafficTwin.Client
{
    // Keep the native binary records on the GPU. Detailed streamed tiles replace
    // distant surfaces individually. No second set of physics or traffic objects.
    public sealed class ValleyDistance : MonoBehaviour
    {
        public int BuildingTiles => buildings.Count;
        public int StreetTiles => streets.Count;
        public int WallCount { get; private set; }
        public int RoofCount { get; private set; }
        public int RoadCount { get; private set; }
        struct Tile
        {
            public Bounds bounds;
            public int key, start, walls, vertices;
        }
        readonly List<Tile> buildings = new(), streets = new();
        readonly HashSet<int> atlasBlocks = new(), atlasRoads = new();
        public int AtlasBlocks => atlasBlocks.Count;
        public int AtlasRoads => atlasRoads.Count;
        readonly Plane[] planes = new Plane[6];
        MaterialPropertyBlock properties;
        ComputeBuffer houses, roads, elevation;
        Material city, asphalt;
        Camera cam;
        ValleyBuildings blocks;
        RegionalWorld world;

        public void Prepare(RegionalWorld region)
        {
            properties=new MaterialPropertyBlock();
            world=region;
            cam=world.explorer.GetComponent<Camera>();
            blocks=world.explorer.roofs.GetComponent<ValleyBuildings>();
            var shader=Resources.Load<Shader>("ValleyDistance");
            if(!shader || !shader.isSupported || Vault.Packed)
                throw new NotSupportedException("4K regional geometry requires a desktop graphics device and local tiles.");
            elevation=world.HeightBuffer();
            city=new Material(shader);
            asphalt=new Material(shader);
            Read("buildings.bin", false, buildings, city, ref houses);
            Read("streets.bin", true, streets, asphalt, ref roads);
            Debug.Log($"KTDT geometry {BuildingTiles} building tiles, {WallCount} walls, {RoofCount} roofs, {StreetTiles} street tiles, {RoadCount} road faces");
        }

        void Read(string file, bool street, List<Tile> tiles, Material mat, ref ComputeBuffer buffer)
        {
            using var stream=File.OpenRead(Path.Combine(Application.streamingAssetsPath,"Valley",file));
            using var reader=new BinaryReader(stream);
            if(new string(reader.ReadChars(4))!=(street?"KTR1":"KTB1"))
                throw new InvalidDataException(file);
            int total=reader.ReadInt32(), width=street?42:84, size=street?960:480;
            var rect=world.explorer.bounds;
            for(int t=0;t<total;t++)
            {
                int id=reader.ReadInt32(), type=reader.ReadInt32(), count=reader.ReadInt32();
                int walls=street?count:type, roofs=street?0:count;
                if(id<0 || id>=width*(street?38:76) || count<=0 || walls<0 ||
                   stream.Position+32L*(walls+roofs)>stream.Length) throw new InvalidDataException(file);
                if(!street || type==0)
                {
                    var centre=new Vector3(rect.xMin+(id%width+.5f)*size,0,rect.yMax-(id/width+.5f)*size);
                    tiles.Add(new Tile {bounds=new Bounds(centre,new Vector3(size+900,5000,size+900)),
                        key=street?t:id, start=(int)stream.Position, walls=walls, vertices=walls*6+roofs*3});
                    if(street) RoadCount+=walls;
                    else {WallCount+=walls;RoofCount+=roofs;}
                }
                stream.Position+=32L*(walls+roofs);
            }
            if(stream.Position!=stream.Length) throw new InvalidDataException(file);
            // Bounded staging even for the complete metropolitan inventory.
            stream.Position=0;
            buffer=new ComputeBuffer((int)(stream.Length/4),4,ComputeBufferType.Raw);
            var words=new uint[1<<18];
            var bytes=new byte[words.Length*4];
            for(int start=0;start<buffer.count;start+=words.Length)
            {
                int n=Math.Min(words.Length,buffer.count-start);
                int read=0;
                while(read<n*4)
                {
                    int part=stream.Read(bytes,read,n*4-read);
                    if(part==0) throw new EndOfStreamException(file);
                    read+=part;
                }
                Buffer.BlockCopy(bytes,0,words,0,read);
                buffer.SetData(words,0,start,n);
            }
            mat.SetBuffer("_Records",buffer);
            mat.SetBuffer("_Elev",elevation);
            mat.SetVector("_Grid",new Vector4(rect.xMin,rect.yMax,1344,1216));
            mat.SetFloat("_Street",street?1:0);
        }

        public int DrawnBuildings { get; private set; }
        public int DrawnStreets { get; private set; }
        public void Record(CommandBuffer cmd,bool survey)
        {
            if(!world || !city || !asphalt) return;
            GeometryUtility.CalculateFrustumPlanes(cam,planes);
            DrawnBuildings=blocks.gameObject.activeInHierarchy ? Draw(cmd,buildings,city,false,survey) : 0;
            DrawnStreets=world.explorer.roads.activeInHierarchy ? Draw(cmd,streets,asphalt,true,survey) : 0;
        }

        int Draw(CommandBuffer cmd,List<Tile> tiles,Material mat,bool street,bool survey)
        {
            int count=0;
            foreach(var tile in tiles)
            {
                if((street ? world.HasRoadBatch(tile.key) : blocks.HasTile(tile.key)) ||
                    !GeometryUtility.TestPlanesAABB(planes,tile.bounds)) continue;
                // An offset into a 180 MB file cannot round-trip in one float.
                properties.SetVector("_Offset",new Vector4(tile.start & 65535,tile.start >> 16,tile.walls,0));
                cmd.DrawProcedural(Matrix4x4.identity,mat,0,MeshTopology.Triangles,tile.vertices,1,properties);
                if(survey) (street ? atlasRoads : atlasBlocks).Add(tile.key);
                count++;
            }
            return count;
        }

        void OnDestroy()
        {
            houses?.Release(); roads?.Release(); elevation?.Release();
            if(city) Destroy(city);
            if(asphalt) Destroy(asphalt);
        }
    }

    public sealed partial class RegionalWorld
    {
        public bool HasRoadBatch(int id) => active.ContainsKey(id);
        public ComputeBuffer HeightBuffer()
        {
            var result=new ComputeBuffer(heights.Length,4);
            result.SetData(heights);
            return result;
        }
    }

    public sealed partial class ValleyBuildings
    {
        public bool HasTile(int cell) => loaded.ContainsKey(cell);
    }
}
