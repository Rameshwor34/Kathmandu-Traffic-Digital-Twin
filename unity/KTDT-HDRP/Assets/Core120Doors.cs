using System;
using System.IO;
using System.Security.Cryptography;
using UnityEngine;

public sealed partial class Core120World
{
    [Serializable] sealed class Door
    {
        public float x,z,dx,dz;
        public string kind;
    }
    [Serializable] sealed class DoorFile {public string tiles;public Door[] items;}
    Door[] doors=Array.Empty<Door>();
    void ReadDoors()
    {
        var file=Path.Combine(Data,"doors.json");
        if(!File.Exists(file))return;
        var candidate=JsonUtility.FromJson<DoorFile>(File.ReadAllText(file));
        using var hash=SHA256.Create();
        string key=BitConverter.ToString(hash.ComputeHash(File.ReadAllBytes(Path.Combine(Data,"tiles.json")))).Replace("-","");
        if(!key.Equals(candidate.tiles,StringComparison.OrdinalIgnoreCase))return;
        doors=candidate.items;
        Debug.Log("KTDT aligned entrance nodes "+doors.Length);
    }
    bool OverDoor(Vector2 at,float width)
    {
        foreach(var d in doors)
        {
            var delta=at-new Vector2(d.x,d.z);
            var normal=new Vector2(d.dx,d.dz);
            if(Mathf.Abs(Vector2.Dot(delta,normal))<.68f&&Mathf.Abs(Cross2(delta,normal))<width*.5f+.76f)return true;
        }
        return false;
    }
    void DrawDoors(DetailBatch mesh,Vector2 focus)
    {
        foreach(var d in doors)
        {
            if((focus-new Vector2(d.x,d.z)).sqrMagnitude>130*130)continue;
            mesh.Basis(new Vector3(d.x,Ground(d.x,d.z)+.33f,d.z),new Vector3(d.dx,0,d.dz));
            bool glazed=d.kind=="main"||d.kind=="shop";
            mesh.Box(0,0,1.25f,.03f,1.28f,2.54f,.12f);
            mesh.Box(glazed?2:5,0,1.13f,.1f,1.06f,2.22f,.075f);
            mesh.Box(3,0,.025f,.24f,1.25f,.095f,.47f);
            mesh.Box(2,0,2.36f,.12f,1.07f,.17f,.036f);
            for(int k=-3;k<=3;k++)mesh.Box(0,k*.15f,2.36f,.16f,.027f,.19f,.054f);
            for(int s=-1;s<=1;s+=2)
            {
                mesh.Box(0,s*.49f,1.13f,.15f,.065f,2.22f,.06f);
                mesh.Box(7,s*.085f,1.06f,.21f,.031f,.23f,.044f);
                if(!glazed)for(int j=0;j<3;j++)
                    mesh.Box(0,s*.25f,.42f+.68f*j,.15f,.34f,.53f,.05f);
            }
            mesh.Box(0,0,1.13f,.15f,.063f,2.23f,.075f);
            mesh.Box(5,0,2.56f,.19f,1.34f,.093f,.43f);
        }
    }
}
