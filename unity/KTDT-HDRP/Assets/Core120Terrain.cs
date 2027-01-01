using System.Collections.Generic;
using UnityEngine;

public sealed partial class Core120World
{
    // Keep every perimeter sample so the 120 m interior grid still meets
    // an adjacent 30 m tile without a crack. Ground() always uses the source DEM.
    readonly List<(MeshFilter filter,Mesh full,Mesh distant)> terrainLevels=new();
    static int[] DistantIndices(int cols,int rows)
    {
        var t=new List<int>();
        int At(int x,int z)=>z*(cols+1)+x;
        for(int z=0;z<rows;z+=4)
        for(int x=0;x<cols;x+=4)
        {
            int center=At(x+2,z+2);
            void Side(int first,int stride,bool boundary)
            {
                int step=boundary?1:4;
                for(int j=0;j<4;j+=step)
                {
                    t.Add(center);t.Add(first+j*stride);t.Add(first+(j+step)*stride);
                }
            }
            Side(At(x,z),1,z==0);
            Side(At(x+4,z),cols+1,x+4==cols);
            Side(At(x+4,z+4),-1,z+4==rows);
            Side(At(x,z+4),-cols-1,x==0);
        }
        return t.ToArray();
    }
    void TerrainRange(float x,float z)
    {
        foreach(var tile in terrainLevels)
        {
            var box=tile.full.bounds;
            var eye=new Vector3(x,box.center.y,z);
            var selected=streetBudget&&box.SqrDistance(eye)>3500*3500?tile.distant:tile.full;
            if(tile.filter.sharedMesh!=selected)tile.filter.sharedMesh=selected;
        }
    }
}
