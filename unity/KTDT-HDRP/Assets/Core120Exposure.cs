using System;
using System.Collections.Generic;
using System.IO;
using System.Security.Cryptography;
using UnityEngine;

public sealed partial class Core120World
{
    Dictionary<int,byte[]> faceFlags;
    static Dictionary<int,byte[]> ReadExposure()
    {
        var path=Path.Combine(Data,"exposure.bin");
        if(!File.Exists(path))return new();
        var bytes=File.ReadAllBytes(path);
        using var hash=SHA256.Create();
        bool Matches(byte[] digest,int offset)
        {
            for(int i=0;i<digest.Length;i++)if(bytes[offset+i]!=digest[i])return false;
            return true;
        }
        if(bytes.Length<68||BitConverter.ToInt32(bytes,0)!=0x31505845||
           !Matches(hash.ComputeHash(File.ReadAllBytes(Path.Combine(Data,"tiles.json"))),4)||
           !Matches(hash.ComputeHash(bytes,0,bytes.Length-32),bytes.Length-32))
        {
            Debug.LogWarning("Rebuild stale Core120 exposure.bin with scripts/core120_exposure.py");
            return new();
        }
        var result=new Dictionary<int,byte[]>();
        using var reader=new BinaryReader(new MemoryStream(bytes));
        reader.BaseStream.Position=36;
        while(reader.BaseStream.Position<bytes.Length-32)
        {
            int id=reader.ReadInt32(),count=reader.ReadInt32();
            if(count<0||count>bytes.Length-32-reader.BaseStream.Position)throw new InvalidDataException(path);
            result.Add(id,reader.ReadBytes(count));
        }
        Debug.Log("KTDT wall exposure tiles "+result.Count);
        return result;
    }
}
