#if UNITY_EDITOR
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using UnityEngine;

// Writes the part of the city around one place as plain geometry for the website's 3D square viewer
// (viewer/street). The browser then draws the same models as Unity, with simpler lighting.
public sealed partial class Core120World
{
    public static bool KeepMeshes;
    sealed class Out
    {
        public readonly List<float> p=new(),uv=new();
        public readonly List<sbyte> n=new();
        public readonly List<int> tri=new();
        readonly Dictionary<(int,int,int),int> seen=new();
        // Reuse a vertex of the same source mesh; x east, y up, z south for three.js.
        public int Add(int source,int sub,int index,Vector3 at,Vector3 normal,Vector2 map)
        {
            if(seen.TryGetValue((source,sub,index),out int k))return k;
            k=seen[(source,sub,index)]=p.Count/3;
            p.Add(at.x);p.Add(at.y);p.Add(-at.z);uv.Add(map.x);uv.Add(map.y);
            n.Add((sbyte)Mathf.RoundToInt(normal.x*127));n.Add((sbyte)Mathf.RoundToInt(normal.y*127));
            n.Add((sbyte)Mathf.RoundToInt(-normal.z*127));n.Add(0);
            return k;
        }
    }
    public string ExportScene(string folder,string name,Vector2 centre,float reach)
    {
        Directory.CreateDirectory(folder);
        var blob=new MemoryStream();var write=new BinaryWriter(blob);
        var materials=new List<string>();var ids=new Dictionary<Material,int>();
        string F(float v)=>v.ToString("0.#####",CultureInfo.InvariantCulture);
        int Paint(Material m)
        {
            if(ids.TryGetValue(m,out int id))return id;
            bool flat=m.shader.name=="HDRP/Unlit";
            var c=m.GetColor(flat?"_UnlitColor":"_BaseColor");
            var image=m.GetTexture(flat?"_UnlitColorMap":"_BaseColorMap") as Texture2D;
            string file="";
            if(image)
            {
                file=image.name;
                if(string.IsNullOrEmpty(file)||!Has(file))
                {
                    file=$"{name}_t{materials.Count}";
                    int w=Mathf.Min(1024,image.width),h=Mathf.Min(1024,image.height);
                    var rt=RenderTexture.GetTemporary(w,h,0,RenderTextureFormat.ARGB32,RenderTextureReadWrite.sRGB);
                    Graphics.Blit(image,rt);var old=RenderTexture.active;RenderTexture.active=rt;
                    var copy=new Texture2D(w,h,TextureFormat.RGBA32,false);copy.ReadPixels(new Rect(0,0,w,h),0,0);copy.Apply();
                    RenderTexture.active=old;RenderTexture.ReleaseTemporary(rt);
                    File.WriteAllBytes(Path.Combine(folder,file+".png"),copy.EncodeToPNG());DestroyImmediate(copy);
                }
            }
            bool cut=!flat&&m.GetFloat("_AlphaCutoffEnable")>0;
            materials.Add($"{{\"map\":\"{file}\",\"color\":[{F(c.r)},{F(c.g)},{F(c.b)}],\"cut\":{(cut?F(m.GetFloat("_AlphaCutoff")):"0")},"+
                $"\"smooth\":{(flat?"0":F(m.GetFloat("_Smoothness")))},\"clamp\":{(image&&image.wrapMode==TextureWrapMode.Clamp?"true":"false")}}}");
            return ids[m]=materials.Count-1;
        }
        string Range(Array data,int size)
        {
            while(blob.Position%4!=0)write.Write((byte)0);
            long at=blob.Position;
            var bytes=new byte[data.Length*size];Buffer.BlockCopy(data,0,bytes,0,bytes.Length);write.Write(bytes);
            return $"[{at},{data.Length}]";
        }
        string Part(int paint,Out o)=>$"{{\"m\":{paint},\"p\":{Range(o.p.ToArray(),4)},\"n\":{Range(o.n.ToArray(),1)},\"uv\":{Range(o.uv.ToArray(),4)},\"i\":{Range(o.tri.ToArray(),4)}}}";
        var groups=new SortedDictionary<int,Out>();
        int source=0;
        void Take(Mesh mesh,Matrix4x4 place,Material[] paints,Vector4? shift,float limit)
        {
            source++;
            var v=mesh.vertices;var n=mesh.normals;var uv=mesh.uv;
            bool mirrored=place.determinant<0;
            for(int i=0;i<v.Length;i++)v[i]=place.MultiplyPoint3x4(v[i])-new Vector3(centre.x,0,centre.y);
            for(int s=0;s<mesh.subMeshCount&&s<paints.Length;s++)
            {
                if(!paints[s])continue;
                var m=paints[s];
                int paint=Paint(m);
                var st=shift??(m.HasProperty("_BaseColorMap")?new Vector4(m.GetTextureScale("_BaseColorMap").x,m.GetTextureScale("_BaseColorMap").y,
                    m.GetTextureOffset("_BaseColorMap").x,m.GetTextureOffset("_BaseColorMap").y):new Vector4(1,1,0,0));
                if(!groups.TryGetValue(paint,out var o))groups[paint]=o=new Out();
                var t=mesh.GetTriangles(s);
                bool Near(int k)=>v[k].x*v[k].x+v[k].z*v[k].z<limit*limit;
                for(int i=0;i<t.Length;i+=3)
                {
                    if(!Near(t[i])&&!Near(t[i+1])&&!Near(t[i+2]))continue;
                    int Put(int k)=>o.Add(source,s,k,v[k],place.MultiplyVector(n.Length>k?n[k]:Vector3.up).normalized,
                        uv.Length>k?new Vector2(uv[k].x*st.x+st.z,uv[k].y*st.y+st.w):Vector2.zero);
                    int a=Put(t[i]),b=Put(t[i+1]),c=Put(t[i+2]);
                    // Flipping z turns the winding round.
                    o.tri.Add(a);o.tri.Add(mirrored?b:c);o.tri.Add(mirrored?c:b);
                }
            }
        }
        foreach(var filter in GetComponentsInChildren<MeshFilter>(false))
        {
            var render=filter.GetComponent<MeshRenderer>();
            if(!render||!render.enabled||!filter.sharedMesh||filter.transform.IsChildOf(traffic.transform)||
                skyline&&filter.transform.IsChildOf(skyline.transform)||rider&&filter.transform.IsChildOf(rider.transform)||
                crowd&&filter.transform.IsChildOf(crowd)||filter.name is "Prayer wheel" or "Flame" or "Lamp")continue;
            if(!filter.sharedMesh.isReadable)throw new InvalidOperationException("Set KeepMeshes before loading: "+filter.sharedMesh.name);
            Vector4? st=null;
            if(render.HasPropertyBlock()){var block=new MaterialPropertyBlock();render.GetPropertyBlock(block);if(block.HasVector("_BaseColorMap_ST"))st=block.GetVector("_BaseColorMap_ST");}
            bool ground=filter.name=="DEM"||filter.name=="Land use";
            Take(filter.sharedMesh,filter.transform.localToWorldMatrix,render.sharedMaterials,st,ground?reach*5:reach);
        }
        // People are written as roles; the browser draws and moves them from people.ktp.
        var people=new List<string>();
        foreach(var r in roles)
        {
            var d=new Vector2(r.at.x-centre.x,r.at.z-centre.y);
            if(d.magnitude>reach*.8f||r.ring>0)continue;
            string to=r.act==Act.Walk?$",{F(r.to.x-centre.x)},{F(-(r.to.z-centre.y))}":"";
            people.Add($"[{(int)r.act},{r.pick%cast.Length},{F(d.x)},{F(r.at.y)},{F(-d.y)},{F(-r.yaw*Mathf.Deg2Rad)}{to}]");
        }
        // Rings for the kora, prayer wheels and butter lamps near this place.
        var rites=new List<string>();
        foreach(var x in wheels)
        {
            var at=x.body.position;var d=new Vector2(at.x-centre.x,at.z-centre.y);
            if(d.magnitude>reach*.8f)continue;
            rites.Add($"[{F(d.x)},{F(at.y)},{F(-d.y)}]");
        }
        var lampsAt=new List<string>();
        foreach(var x in butter)
        {
            var d=new Vector2(x.at.x-centre.x,x.at.z-centre.y);
            if(d.magnitude<reach*.8f)lampsAt.Add($"[{F(d.x)},{F(x.at.y)},{F(-d.y)},{(x.flame.enabled?1:0)}]");
        }
        string kora="null";
        foreach(bool boudha in new[]{true,false})
        {
            var site=boudha?BoudhaSite:SwayambhuSite;
            if((site-centre).magnitude>30)continue;
            var ring=new List<string>();
            for(int i=0;i<120;i++)ring.Add(F(WallAt(boudha,i*3)));
            kora=$"{{\"x\":{F(site.x-centre.x)},\"z\":{F(-(site.y-centre.y))},\"people\":{(boudha?72:12)},\"wall\":[{string.Join(",",ring)}]}}";
        }
        var meshes=new List<string>();int triangles=0;
        foreach(var g in groups)if(g.Value.tri.Count>0){meshes.Add(Part(g.Key,g.Value));triangles+=g.Value.tri.Count/3;}
        // Repeated models once each, with their places: x, y, z, turn and three sizes.
        var lists=new SortedDictionary<(int kind,int level),List<float>>();
        void Place(Placed q)
        {
            float d=new Vector2(q.at.x-centre.x,q.at.z-centre.y).magnitude;
            var k=kinds[q.kind];
            bool large=k.range[^1]>1000;
            if(d>(large?reach*1.35f:reach))return;
            int level=Mathf.Min(d<(large?reach*.55f:reach*.28f)?0:1,k.shape.lods.Length-1);
            if(!lists.TryGetValue((q.kind,level),out var list))lists[(q.kind,level)]=list=new();
            var s=q.stretch.y>0?q.stretch:Vector3.one*q.size;
            list.AddRange(new[]{q.at.x-centre.x,q.at.y,-(q.at.z-centre.y),-q.yaw*Mathf.Deg2Rad,s.x,s.y,s.z});
        }
        foreach(var block in planted.Values)foreach(var q in block)Place(q);
        foreach(var q in staged)Place(q);
        // Moving traffic: each vehicle's place once a second while it is near.
        var ways=new List<string>();
        var started=new Dictionary<int,(int from,string kind,List<float> at)>();
        void Close(int id)
        {
            var (from,kind,at)=started[id];started.Remove(id);
            if(at.Count>=9)ways.Add($"[{(kind=="motorcycle"?0:kind=="bus"?2:1)},{id},{from},{Range(at.ToArray(),4)}]");
        }
        for(int f=0;f<replay.frames.Length;f++)
        {
            var here=new HashSet<int>();
            foreach(var v in replay.frames[f].vehicles)
            {
                var at=new Vector2(v.x-centre.x,v.z-centre.y);
                if(at.sqrMagnitude>reach*reach)continue;
                here.Add(v.id);
                if(!started.TryGetValue(v.id,out var way))started[v.id]=way=(f,v.kind,new List<float>());
                way.at.Add(at.x);way.at.Add(-at.y);way.at.Add(-v.angle*Mathf.Deg2Rad);
            }
            foreach(int id in new List<int>(started.Keys))if(!here.Contains(id))Close(id);
        }
        foreach(int id in new List<int>(started.Keys))Close(id);
        string Model(Mesh mesh,Material[] paints)
        {
            var old=new SortedDictionary<int,Out>(groups);groups.Clear();
            var back=centre;centre=Vector2.zero;
            Take(mesh,Matrix4x4.identity,paints,null,1e6f);
            centre=back;
            var parts=new List<string>();
            foreach(var g in groups)parts.Add(Part(g.Key,g.Value));
            groups.Clear();foreach(var g in old)groups[g.Key]=g.Value;
            return $"[{string.Join(",",parts)}]";
        }
        var fleet=new List<string>();
        for(int type=0;type<3;type++)
        {
            var looks=new List<string>();
            for(int i=0;i<4;i++)
                looks.Add(type==0?Model(bike.lods[1],riderSets[i*2,i%riders.Length]):type==2?Model(coach.lods[1],busSets[i]):
                    i==3?Model(cab.lods[1],cabSet):Model(hatch.lods[1],carSets[i*2]));
            fleet.Add($"[{string.Join(",",looks)}]");
        }
        var models=new List<string>();int copies=0;
        foreach(var l in lists)
        {
            var shape=kinds[l.Key.kind].shape;var mesh=shape.lods[l.Key.level];
            var old=new SortedDictionary<int,Out>(groups);groups.Clear();
            var back=centre;centre=Vector2.zero;
            Take(mesh,Matrix4x4.identity,shape.materials,null,1e6f);
            centre=back;
            var parts=new List<string>();
            foreach(var g in groups)if(g.Value.tri.Count>6)parts.Add(Part(g.Key,g.Value));
            groups.Clear();foreach(var g in old)groups[g.Key]=g.Value;
            models.Add($"{{\"kind\":{l.Key.kind},\"parts\":[{string.Join(",",parts)}],\"at\":{Range(l.Value.ToArray(),4)}}}");copies+=l.Value.Count/7;
        }
        // Ground heights for walking, and half-metre cells that a visitor cannot enter.
        const int grid=97;var high=new float[grid*grid];
        for(int j=0;j<grid;j++)for(int i=0;i<grid;i++)
            high[j*grid+i]=Ground(centre.x+(i/(grid-1f)*2-1)*reach,centre.y-(j/(grid-1f)*2-1)*reach)+.16f;
        int cells=(int)(reach*4);var full=new bool[cells*cells];
        float west=centre.x-reach,north=centre.y+reach;
        void Mark(float x,float z){int i=Mathf.FloorToInt((x-west)*2),j=Mathf.FloorToInt((north-z)*2);if(i>=0&&j>=0&&i<cells&&j<cells)full[j*cells+i]=true;}
        // Fill house outlines row by row, then widen every wall by a body's half width.
        // A house cut by a tile edge has an odd count in some rows; those rows keep only its walls.
        var cuts=new Dictionary<(int house,int row),List<float>>();
        foreach(var tile in nearWalls.Values)foreach(var e in tile)
        {
            if(Mathf.Max(e.x,e.u)<west-60||Mathf.Min(e.x,e.u)>west+2*reach+60||Mathf.Min(e.z,e.v)>north||Mathf.Max(e.z,e.v)<north-2*reach)continue;
            float top=Mathf.Max(e.z,e.v),low=Mathf.Min(e.z,e.v);
            for(int j=Mathf.Max(0,Mathf.FloorToInt((north-top)*2)-1);j<cells;j++)
            {
                float z=north-(j+.5f)*.5f;
                if(z<low-.5f)break;
                if((e.z>z)==(e.v>z))continue;
                var key=(Mathf.RoundToInt(e.top*1000),j);
                if(!cuts.TryGetValue(key,out var row))cuts[key]=row=new();
                row.Add(e.x+(z-e.z)*(e.u-e.x)/(e.v-e.z));
            }
            float run=new Vector2(e.u-e.x,e.v-e.z).magnitude;
            for(float s=0;s<=run;s+=.25f)
            {
                float x=Mathf.Lerp(e.x,e.u,s/Mathf.Max(run,.01f)),z=Mathf.Lerp(e.z,e.v,s/Mathf.Max(run,.01f));
                for(int k=0;k<8;k++)Mark(x+.42f*Mathf.Cos(k*.785f),z+.42f*Mathf.Sin(k*.785f));
            }
        }
        foreach(var cut in cuts)
        {
            var row=cut.Value;
            if(row.Count%2==1)continue;
            row.Sort();
            for(int k=0;k<row.Count;k+=2)if(row[k+1]-row[k]<90)for(float x=row[k];x<row[k+1];x+=.5f)Mark(x,north-(cut.Key.row+.5f)*.5f);
        }
        bool Solid(Vector2 p)=>(p-centre).sqrMagnitude<reach*reach&&(InPalace(p.x,p.y,.55f)||InTemple(p.x,p.y,.35f));
        for(int j=0;j<cells;j++)for(int i=0;i<cells;i++)if(!full[j*cells+i]&&Solid(new(west+(i+.5f)*.5f,north-(j+.5f)*.5f)))full[j*cells+i]=true;
        var walls=new byte[(cells*cells+7)/8];
        for(int k=0;k<full.Length;k++)if(full[k])walls[k>>3]|=(byte)(1<<(k&7));
        var lanes=new byte[walls.Length];stageReach=reach+10;StageRoad(centre);stageReach=130;
        for(int j=0;j<cells;j++)for(int i=0;i<cells;i++)
            if(OnRoad(new(west+(i+.5f)*.5f,north-(j+.5f)*.5f))){int k=j*cells+i;lanes[k>>3]|=(byte)(1<<(k&7));}
        var head=new StringBuilder($"{{\"name\":\"{name}\",\"reach\":{F(reach)},\"x\":{F(centre.x)},\"z\":{F(centre.y)},\"materials\":[{string.Join(",",materials)}],");
        head.Append($"\"people\":[{string.Join(",",people)}],\"wheels\":[{string.Join(",",rites)}],\"lamps\":[{string.Join(",",lampsAt)}],\"kora\":{kora},\"roads\":{Range(lanes,1)},\"seconds\":{replay.frames.Length},\"fleet\":[{string.Join(",",fleet)}],\"ways\":[{string.Join(",",ways)}],\"meshes\":[{string.Join(",",meshes)}],\"models\":[{string.Join(",",models)}],\"grid\":{grid},\"ground\":{Range(high,4)},\"cells\":{cells},\"walls\":{Range(walls,1)}}}");
        var text=Encoding.UTF8.GetBytes(head.ToString());
        using var file=new BinaryWriter(File.Create(Path.Combine(folder,name+".kts")));
        file.Write(Encoding.ASCII.GetBytes("KTS1"));file.Write(text.Length);file.Write(text);
        while(file.BaseStream.Position%4!=0)file.Write((byte)0);
        file.Write(blob.ToArray());
        return $"{name}: {triangles} triangles, {copies} copies of {models.Count} models, {people.Count} people, {rites.Count} prayer wheels, {ways.Count} vehicle paths, {materials.Count} materials, {file.BaseStream.Length>>20} MB";
    }
}
#endif
