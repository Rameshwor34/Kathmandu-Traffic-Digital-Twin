using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;

// Optional diagnostic surface. Only lanes used by the verified 121-frame replay.
public sealed partial class Core120World
{
    readonly Dictionary<int,(long offset,int count)> laneIndex=new();
    readonly Dictionary<int,GameObject> laneCells=new();
    readonly Queue<int> pendingLanes=new();
    bool modelLanes;
    Material simulatedLane,slow,steady,fast;
    public bool SpeedColours {get;set;}
    public int LaneCells=>laneCells.Count;
    public int Halted {get;private set;}
    public int Buses {get;private set;}
    static string LanePath=>Path.Combine(Data,"lanes.bin");

    void PrepareModel()
    {
        slow=Lit(new Color(1,.18f,.08f));
        steady=Lit(new Color(1,.71f,.1f));
        fast=Lit(new Color(.07f,.78f,.92f));
        simulatedLane=Lit(new Color(.19f,.36f,.41f),.16f);
        if(!File.Exists(LanePath))return;
        using var f=new BinaryReader(File.OpenRead(LanePath));
        if(new string(f.ReadChars(4))!="KTL1") throw new InvalidDataException("Lane surface version");
        int cells=f.ReadInt32();
        if(cells<1||cells>525) throw new InvalidDataException("Lane tile count");
        for(int i=0;i<cells;i++)
        {
            int id=f.ReadInt32(),count=f.ReadInt32();
            if(id<0||id>=525||count<1||count>1000000) throw new InvalidDataException("Lane cell");
            laneIndex.Add(id,(f.BaseStream.Position,count));
            f.BaseStream.Position+=count*24L;
        }
        if(f.BaseStream.Position!=f.BaseStream.Length)throw new InvalidDataException("Lane surface length");
    }
    public void SetModelLanes(bool value)
    {
        modelLanes=value&&laneIndex.Count>0;
        cx=-100;
    }
    void PlanLanes(int tx,int tz,int patch)
    {
        pendingLanes.Clear();
        bool active=modelLanes&&patch==-1;
        var discard=new List<int>();
        foreach(var pair in laneCells)
            if(!active||Math.Abs(pair.Key%25-tx)>radius||Math.Abs(pair.Key/25-tz)>radius)
                discard.Add(pair.Key);
        foreach(int key in discard){Free(laneCells[key]);laneCells.Remove(key);}
        if(!active)return;
        foreach(int key in laneIndex.Keys)
            if(!laneCells.ContainsKey(key)&&Math.Abs(key%25-tx)<=radius&&Math.Abs(key/25-tz)<=radius)
                pendingLanes.Enqueue(key);
    }
    void LoadLaneCell()
    {
        if(pendingLanes.Count==0)return;
        int id=pendingLanes.Dequeue();
        var entry=laneIndex[id];
        using var f=new BinaryReader(File.OpenRead(LanePath));
        f.BaseStream.Position=entry.offset;
        int n=entry.count*3;
        var p=new Vector3[n];
        var uv=new Vector2[n];
        var triangles=new int[n];
        for(int i=0;i<n;i++)
        {
            float x=f.ReadSingle(),z=f.ReadSingle();
            p[i]=new Vector3(x,Ground(x,z)+.375f,z);
            uv[i]=new Vector2(x,z)/8;
            triangles[i]=i;
            if(i%3==2&&Vector3.Cross(p[i-1]-p[i-2],p[i]-p[i-2]).y<0)
                (triangles[i],triangles[i-1])=(triangles[i-1],triangles[i]);
        }
        laneCells.Add(id,Geometry("SUMO inferred lane "+id,transform,p,uv,new[]{triangles},new[]{simulatedLane}));
    }
}
