using System;
using System.Collections.Generic;
using System.IO;
using System.Security.Cryptography;
using UnityEngine;

public sealed partial class Core120World
{
    sealed class RidgeTile
    {
        public readonly HashSet<Vector2> flat=new(),edges=new();
        public readonly List<(int style,Vector3[] vertices)> shapes=new();
    }
    readonly Dictionary<int,RidgeTile> ridges=new();
    void ReadRidges()
    {
        var path=Path.Combine(Data,"ridges.bin");
        if(!File.Exists(path))return;
        using var r=new BinaryReader(File.OpenRead(path));
        using var sha=SHA256.Create();
        var digest=sha.ComputeHash(File.ReadAllBytes(Path.Combine(Data,"tiles.json")));
        r.BaseStream.Position=r.BaseStream.Length-digest.Length;
        foreach(byte b in digest)if(r.ReadByte()!=b){Debug.LogWarning("Rebake Core120 ridges");return;}
        r.BaseStream.Position=0;
        if(new string(r.ReadChars(4))!="KTG1")throw new InvalidDataException(path);
        int tiles=r.ReadInt32(),loaded=0;
        for(int i=0;i<tiles;i++)
        {
            int id=r.ReadInt32(),count=r.ReadInt32();
            var tile=ridges[id]=new RidgeTile();
            for(int n=0;n<count;n++)
            {
                int edges=r.ReadInt32(),tops=r.ReadInt32(),faces=r.ReadInt32(),style=r.ReadInt32();
                var at=r.BaseStream.Position;
                r.BaseStream.Position+=8L*(edges+tops);
                var vertices=new Vector3[checked(faces*3)];
                for(int k=0;k<vertices.Length;k++)vertices[k]=new Vector3(r.ReadSingle(),r.ReadSingle(),r.ReadSingle());
                var mid=(vertices[0]+vertices[1]+vertices[2])/3;
                if(HeritageProxy(id,vertices[0].x,vertices[0].z)||InTemple(mid.x,mid.z,.4f))continue;
                var end=r.BaseStream.Position;
                r.BaseStream.Position=at;
                for(int k=0;k<edges+tops;k++)
                    (k<edges?tile.edges:tile.flat).Add(new Vector2(r.ReadSingle(),r.ReadSingle()));
                r.BaseStream.Position=end;
                tile.shapes.Add((style,vertices));loaded++;
            }
        }
        if(r.BaseStream.Position!=r.BaseStream.Length-32)throw new InvalidDataException(path);
        Debug.Log("KTDT pitched roofs loaded "+loaded);
    }
    static void AddRidges(BlockData data,RidgeTile tile)
    {
        foreach(var shape in tile.shapes)
        for(int i=0;i<shape.vertices.Length;i+=3)
        {
            var a=shape.vertices[i];var b=shape.vertices[i+1];var c=shape.vertices[i+2];
            var normal=Vector3.Cross(b-a,c-a).normalized;
            bool end=Mathf.Abs(normal.y)<.001f;
            var t=data.tris[end?shape.style%8:8+shape.style/8];
            var axis=Vector3.Cross(normal,end?Vector3.up:Vector3.forward).normalized;
            data.Basis(normal,new Vector4(axis.x,axis.y,axis.z,-1),3);
            for(int j=0;j<3;j++)
            {
                var v=shape.vertices[i+j];
                t.Add(data.points.Count);data.points.Add(v);
                data.uv.Add(end?new Vector2(Vector3.Dot(axis,v)/6,(v.y-a.y)/3):new Vector2(v.x,v.z)/9);
            }
        }
    }
}
