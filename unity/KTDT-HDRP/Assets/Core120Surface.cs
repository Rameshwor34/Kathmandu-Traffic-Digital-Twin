using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;

public sealed partial class Core120World
{
    readonly Dictionary<int,(long offset,int dry,int wet)> objects=new();
    readonly Dictionary<int,(long offset,int count)> details=new();
    Material mapped,water;
    int paletteCount;

    void PrepareObjects()
    {
        using var r=new BinaryReader(File.OpenRead(Path.Combine(Region,"objects.bin")));
        if(new string(r.ReadChars(4))!="KTO1") throw new InvalidDataException("Objects");
        int count=r.ReadInt32();
        paletteCount=r.ReadInt32();
        var tex=Own(new Texture2D(paletteCount,1,TextureFormat.RGBA32,false));
        var colours=r.ReadBytes(paletteCount*4);
        if(HasKit)for(int i=0;i<paletteCount;i++)
        {
            // Map colours are signs, not surfaces: bring them to outdoor strength.
            Color.RGBToHSV(new Color32(colours[4*i],colours[4*i+1],colours[4*i+2],255),out float hue,out float s,out float v);
            bool lawn=hue>.17f&&hue<.45f;
            if(hue>=.45f&&hue<.68f){hue=.17f;s*=.52f;v*=.62f;} // valley rivers run grey-brown
            Color32 c=Color.HSVToRGB(lawn?Mathf.Lerp(hue,.225f,.8f):hue,s*(lawn?.56f:.66f),v*(lawn?.44f:.80f));
            colours[4*i]=c.r;colours[4*i+1]=c.g;colours[4*i+2]=c.b;
        }
        tex.LoadRawTextureData(colours);
        tex.filterMode=FilterMode.Point;tex.wrapMode=TextureWrapMode.Clamp;tex.Apply(false,true);
        mapped=Lit(Color.white,.11f,tex);
        water=Lit(Color.white,.86f,tex);
        if(HasKit)OverDetail(mapped,.75f,.22f);
        for(int i=0;i<count;i++)
        {
            int cell=r.ReadInt32(),dry=r.ReadInt32(),wet=r.ReadInt32();
            objects.Add(cell,(r.BaseStream.Position,dry,wet));
            r.BaseStream.Position+=(dry+wet)*40L;
        }
        if(r.BaseStream.Position!=r.BaseStream.Length) throw new InvalidDataException("Objects length");
        using var d=new BinaryReader(File.OpenRead(Path.Combine(Region,"details.bin")));
        if(new string(d.ReadChars(4))!="KTD1") throw new InvalidDataException("Details");
        int total=d.ReadInt32();
        for(int i=0;i<total;i++)
        {
            int cell=d.ReadInt32(),n=d.ReadInt32();
            details.Add(cell,(d.BaseStream.Position,n));
            d.BaseStream.Position+=n*32L;
        }
    }

    // The terrain array and object indices are read-only once streaming starts.
    void DecodeObjects(int id,BlockData data,bool props)
    {
        int col=18+id%25,row=24+id/25;
        if(objects.TryGetValue(84*row+col,out var e))
        {
            using var r=new BinaryReader(File.OpenRead(Path.Combine(Region,"objects.bin")));
            r.BaseStream.Position=e.offset;
            int n=e.dry+e.wet;
            var p=new Vector3[n*3];var uv=new Vector2[n*3];
            var tris=new[]{new int[e.dry*3],new int[e.wet*3]};
            var paint=new int[n];
            for(int i=0;i<n;i++)
            {
                for(int j=0;j<3;j++)
                {
                    int k=i*3+j;
                    p[k]=new Vector3(r.ReadSingle(),r.ReadSingle(),r.ReadSingle());
                    if(i<e.dry) tris[0][k]=k;else tris[1][k-e.dry*3]=k;
                }
                var color=new Vector2(((paint[i]=r.ReadInt32())+.5f)/paletteCount,.5f);
                for(int j=0;j<3;j++) uv[i*3+j]=color;
            }
            ReplaceLowDeck(id,p,ref tris[0]);
            if(HasKit&&props)GrowMappedTrees(data,p,paint,e.dry,ref tris[0]);
            data.mappedPoints=p;data.mappedUV=uv;data.mappedTris=tris;
        }
        // Optional illustrative vegetation and lamp posts use the Explorer's prepared
        // roadside samples. No generated shops, floors or unverified rooftop tanks.
        if(!props)return;
        var obstacles=data.obstacles;
        var pts=new List<Vector3>();var uvs=new List<Vector2>();
        var sides=new List<int>();
        void Shape(Vector3 centre,float width,float height,int color,bool stem,int seed)
        {
            int rings=stem?1:5;
            int start=pts.Count;
            for(int j=0;j<=rings;j++) for(int a=0;a<8;a++)
            {
                float theta=a*Mathf.PI*.25f+j*.15f;
                float s=j/(float)rings;
                float noise=Mathf.PerlinNoise(a*.91f+seed,j*.83f);
                float r=stem?width:width*(.61f+noise*.69f+.11f*Mathf.Sin(a*27+j*2+seed))*Mathf.Sin(.045f+s*3.05f);
                pts.Add(centre+new Vector3(Mathf.Sin(theta)*r,s*height,Mathf.Cos(theta)*r));
                uvs.Add(new Vector2((color+.5f)/8,Mathf.Clamp01(s+(noise-.5f)*.71f)));
                if(j==rings)continue;
                int k=start+j*8+a,l=start+j*8+(a+1)%8;
                sides.Add(k);sides.Add(l);sides.Add(k+8);
                sides.Add(k+8);sides.Add(l);sides.Add(l+8);
            }
        }
        using var d=new BinaryReader(File.OpenRead(Path.Combine(Region,"details.bin")));
        for(int j=0;j<2;j++) for(int i=0;i<2;i++)
        {
            if(!details.TryGetValue((2*row+j)*168+2*col+i,out var entry))continue;
            d.BaseStream.Position=entry.offset;
            for(int k=0;k<entry.count;k++)
            {
                int type=(int)d.ReadSingle();
                float x=d.ReadSingle(),z=d.ReadSingle(),dx=d.ReadSingle(),dz=d.ReadSingle();
                float w=d.ReadSingle();
                d.ReadSingle();int style=Math.Abs((int)d.ReadSingle());
                var origin=new Vector3(x,Ground(x,z),z);
                var basePoint=new Vector2(x,z);
                if(type==0&&bridgeStairs.Count>0&&SegmentGap(basePoint,deckA,deckB)<3.1f*3.1f)continue;
                if(type==0||type==1)obstacles.Add((basePoint,basePoint,type==0?.15f:.085f));
                if(type==2)
                {
                    var arm=new Vector2(dz,-dx).normalized*.82f;
                    obstacles.Add((basePoint-arm,basePoint+arm,.26f));
                }
                if(type==0&&HasKit)
                {
                    data.planted.Add(Tree(origin,w,style,k));
                    // An invented street lamp beside every third roadside tree.
                    if(LampPost>0&&k%3==0)
                    {
                        var face=new Vector3(dx,0,dz).normalized;var side=new Vector3(face.z,0,-face.x)*3.4f;
                        var foot=origin+side;foot.y=Ground(foot.x,foot.z)+.1f;
                        data.planted.Add(new Placed{kind=LampPost,at=foot,yaw=Mathf.Atan2(face.x,face.z)*Mathf.Rad2Deg,size=1});
                        data.posts.Add(foot+face*1.5f);
                        obstacles.Add((Horizontal(foot),Horizontal(foot),.1f));
                    }
                }
                else if(type==0)
                {
                    float h=Mathf.Clamp(w*(5.2f+.34f*style),4.4f,9.4f);
                    Shape(origin,.15f,h*.72f,0,true,k);
                    Shape(origin+Vector3.up*h*.48f,h*.235f,h*.62f,2+style%5,false,k);
                    for(int arm=0;arm<5;arm++)
                    {
                        float angle=arm*2.4f+k;
                        var offset=new Vector3(Mathf.Cos(angle)*.18f,.395f+.048f*(arm%4),Mathf.Sin(angle)*.18f);
                        Shape(origin+offset*h,h*(.126f+.033f*(arm%3)),h*(.38f+arm*.017f),2+(style+arm)%5,false,k+arm*13);
                    }
                }
                if(type==1)
                {
                    data.posts.Add(origin+new Vector3(dx,0,dz).normalized*.9f+Vector3.up*.35f);
                    Shape(origin,.068f,6.35f,1,true,k);
                    Shape(origin+Vector3.up*6.3f,.32f,.19f,7,true,k);
                }
            }
        }
        if(pts.Count>0)
        {
            data.plantPoints=pts.ToArray();data.plantUV=uvs.ToArray();data.plantTris=new[]{sides.ToArray()};
        }
    }

    // A mapped tree arrives as a bark cone and two plain crowns. Draw a full tree of its height instead.
    static void GrowMappedTrees(BlockData data,Vector3[] p,int[] paint,int dry,ref int[] tris)
    {
        const int Grass=8,Leaf=9,Bark=10;
        var drop=new HashSet<int>();
        int Run(int at,int colour,int most)
        {
            int end=at;
            while(end<dry&&end-at<most&&paint[end]==colour)end++;
            return end;
        }
        for(int i=0;i<dry;)
        {
            if(paint[i]!=Bark){i++;continue;}
            int a=Run(i,Bark,40),b=Run(a,Leaf,80),c=Run(b,Grass,56);
            if(b-a<40||c-b<20){i=a;continue;}
            float low=1e9f,high=-1e9f;var mid=Vector3.zero;
            for(int k=i*3;k<a*3;k++){low=Mathf.Min(low,p[k].y);high=Mathf.Max(high,p[k].y);mid+=p[k]/((a-i)*3);}
            float tall=Mathf.Clamp((high-low-.3f)/.45f,3,24);
            int pick=Mix(mid.x,mid.z);
            data.planted.Add(new Placed{kind=new[]{0,1,5,0,4,1}[pick%6],at=new Vector3(mid.x,low+.25f,mid.z),yaw=pick/7%360,size=tall*1.05f});
            for(int k=i;k<c;k++)drop.Add(k);
            i=c;
        }
        if(drop.Count==0)return;
        var kept=new List<int>(tris.Length);
        for(int k=0;k<tris.Length;k+=3)if(!drop.Contains(tris[k]/3)){kept.Add(tris[k]);kept.Add(tris[k+1]);kept.Add(tris[k+2]);}
        tris=kept.ToArray();
    }

    public bool illustrative=true;
    Material plants;
    Texture2D Grain(int seed,bool roof)
    {
        var tex=Own(new Texture2D(256,256,TextureFormat.RGB24,true));
        var pixels=new Color32[65536];var rng=new System.Random(seed);
        for(int y=0;y<256;y++)for(int x=0;x<256;x++)
        {
            float a=.66f+(float)rng.NextDouble()*.19f+.16f*Mathf.PerlinNoise(x*.016f+seed,y*.016f);
            if(roof)
            {
                int edge=Math.Min(Math.Min(x,255-x),Math.Min(y,255-y));
                a*=edge<2?.94f:1;
                a*=.88f+.23f*Mathf.PerlinNoise(x*.031f,y*.027f);
                if(seed==2||seed==9)a*=x%12<4?.82f:1;
            }
            if(!roof)
            {
                float aggregate=Mathf.PerlinNoise(x*.41f,y*.41f);
                float weather=Mathf.PerlinNoise(x*.047f,y*.052f);
                a*=.88f+.22f*aggregate+.10f*weather;
                if(aggregate>.81f)a*=1.27f;
                if(aggregate<.18f)a*=.64f;
            }
            pixels[y*256+x]=new Color(a,a,a);
        }
        tex.SetPixels32(pixels);tex.Apply(true,true);tex.anisoLevel=8;
        return tex;
    }

    void GroundCover()
    {
        var palette=Own(new Texture2D(8,32,TextureFormat.RGB24,false));
        string[] codes={"594236","626167","475925","335534","617538","728139","335939","DAD9D2"};
        for(int x=0;x<8;x++)
        {
            ColorUtility.TryParseHtmlString("#"+codes[x],out var c);
            for(int y=0;y<32;y++)palette.SetPixel(x,y,c*(.67f+y/37f));
        }
        palette.wrapMode=TextureWrapMode.Clamp;palette.Apply(false,true);plants=Lit(Color.white,.08f,palette);
        const int w=2400,h=2016;
        byte[] crop(string file)
        {
            using var input=File.OpenRead(Path.Combine(Region,file));
            var rows=new byte[w*h];
            for(int y=0;y<h;y++)
            {
                input.Position=(long)(2976+y)*8064+1728;
                if(input.Read(rows,y*w,w)!=w)throw new InvalidDataException(file);
            }
            return rows;
        }
        landuse=crop("landcover.bin");var river=crop("channels.bin");
        var tex=Own(new Texture2D(w,h,TextureFormat.RGBA32,true));
        Color32[] px=new Color32[w*h];
        var rng=new System.Random(43);
        for(int i=0;i<px.Length;i++)
        {
            int id=landuse[i];
            if(id==0&&river[i]==0)continue;
            Color c=river[i]>200?(HasKit?new Color(.25f,.27f,.20f):new Color(.22f,.4f,.42f)):river[i]>0?new Color(.53f,.49f,.41f):
                id==130?(HasKit?new Color(.17f,.21f,.12f):new Color(.21f,.33f,.19f)):
                id==129?(HasKit?new Color(.30f,.36f,.18f):new Color(.39f,.52f,.25f)):
                id>=131?new Color(.59f,.51f,.39f):new Color(.51f,.52f,.31f);
            c*=.84f+.27f*(float)rng.NextDouble();c.a=1;px[i]=c;
        }
        tex.SetPixels32(px);tex.wrapMode=TextureWrapMode.Clamp;tex.Apply(true,true);
        var mat=Lit(Color.white,.07f,tex);
        Roughen(mat,groundDetail,new(600,672));
        mat.SetFloat("_AlphaCutoffEnable",1);mat.SetFloat("_AlphaCutoff",.5f);
        UnityEngine.Rendering.HighDefinition.HDMaterial.ValidateMaterial(mat);
        // Keep the channel/land mask below the road deck. Use the same 30 m triangles.
        for(int r=0;r<3;r++)for(int c=0;c<4;c++)
        {
            float west=West+3000*c,north=North-3360*r;
            var obj=Grid("Land use",west,north,3000,3360,100,112,mat,true);
            obj.transform.localPosition=Vector3.down*.47f;
            var mesh=obj.GetComponent<MeshFilter>().sharedMesh;
            // Patch UV remapping is handled by material tiling; the source grid is south-up.
            var block=new MaterialPropertyBlock();
            block.SetVector("_BaseColorMap_ST",new Vector4(.25f,1f/3,c*.25f,(2-r)/3f));
            obj.GetComponent<Renderer>().SetPropertyBlock(block);
        }
    }
}
