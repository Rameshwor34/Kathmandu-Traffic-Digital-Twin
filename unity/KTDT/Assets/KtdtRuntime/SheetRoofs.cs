using System.Collections.Generic;
using UnityEngine;

namespace TrafficTwin.Client
{
    public sealed partial class ValleyBuildings
    {
        Material sheetMaterial;
        Texture2D sheetTexture;
        readonly Dictionary<int,int> sheetVertices=new();
        public int SheetRoofs {get;private set;}
        public int ActiveSheetFaces {get;private set;}

        void MakeSheets()
        {
            // Eight 0.9 m sheets by two 3 m courses. Mipmaps filter the fine ribs at distance.
            const int w=1024,h=512;
            var pixels=new Color32[w*h];
            var rng=new System.Random(420);
            for(int y=0;y<h;y++)
                for(int x=0;x<w;x++)
                {
                    int u=x%128,v=y%256;
                    int panel=x/128+8*(y/256);
                    float wear=Mathf.PerlinNoise(.04f*x,.009f*y);
                    float wave=Mathf.Cos(u*Mathf.PI*2/12.8f);
                    float light=.88f+.09f*wave+.12f*wear+.14f*Mathf.Sin(panel*13.4f);
                    light+=.04f*(float)rng.NextDouble();
                    if(u<3 || v<3) light*=.54f;
                    if(u==4 || v==4) light*=1.22f;
                    if((v+8)%128<2 && (u==12 || u==64 || u==115)) light*=.38f;
                    var tint=Color.Lerp(new Color(.45f,.53f,.58f),new Color(.63f,.66f,.65f),wear);
                    if(panel%5==1 || panel%7==2)
                    {
                        float oxide=Mathf.Clamp01((wear-.56f)*4)*Mathf.Clamp01((28-v)/24f);
                        tint=Color.Lerp(tint,new Color(.54f,.29f,.17f),oxide);
                    }
                    pixels[y*w+x]=tint*light;
                }
            sheetTexture=new Texture2D(w,h,TextureFormat.RGB24,true)
                {name="Corrugated roof panels",wrapMode=TextureWrapMode.Repeat,anisoLevel=8,filterMode=FilterMode.Trilinear};
            sheetTexture.SetPixels32(pixels);
            sheetTexture.Apply(true,true);
            sheetMaterial=new Material(source) {color=Color.white,mainTexture=sheetTexture};
            sheetMaterial.SetFloat("_Smoothness",.28f);
            sheetMaterial.SetFloat("_Metallic",.26f);
        }

        // Project the entire roof in one local frame. A per-triangle frame would break
        // the overlap seams at every cut in the footprint.
        static bool SheetSurface(Vector3[] roof,List<Vector3> points,List<Vector2> samples)
        {
            Vector3 best=Vector3.zero;
            float crest=float.MinValue;
            for(int i=0;i<roof.Length;i+=3)
            {
                var face=Vector3.Cross(roof[i+1]-roof[i],roof[i+2]-roof[i]);
                if(face.y>best.y) best=face;
                crest=Mathf.Max(crest,Mathf.Max(roof[i].y,Mathf.Max(roof[i+1].y,roof[i+2].y)));
            }
            Vector3 along=Vector3.Cross(Vector3.up,best).normalized;
            if(along.sqrMagnitude<.9f) return false;
            Vector3 across=Vector3.Cross(along,Vector3.up);
            float slope=best.magnitude/best.y;
            var origin=roof[0];
            foreach(var p in roof)
            {
                var offset=p-origin;
                points.Add(p);
                samples.Add(new Vector2(Vector3.Dot(offset,along)/7.2f,Vector3.Dot(offset,across)*slope/6));
            }
            // Fold a narrow flashing strip over the ridge. Use just one face of each pair.
            for(int i=0;i<roof.Length;i+=3)
            {
                var face=Vector3.Cross(roof[i+1]-roof[i],roof[i+2]-roof[i]);
                if(face.y<=0 || Vector3.Dot(face,across)<=0) continue;
                for(int j=0;j<3;j++)
                {
                    var a=roof[i+j];
                    var b=roof[i+(j+1)%3];
                    if(crest-a.y>.001f || crest-b.y>.001f || (a-b).sqrMagnitude<.0001f) continue;
                    if(Vector3.Dot(b-a,along)<0) (a,b)=(b,a);
                    a+=Vector3.up*.045f;
                    b+=Vector3.up*.045f;
                    for(int sign=-1;sign<=1;sign+=2)
                    {
                        var side=across*(.18f*sign)-Vector3.up*(.18f*Vector3.Dot(best,across)/best.y+.025f);
                        var p=sign>0 ? a : b;
                        var q=sign>0 ? b : a;
                        Add(p,0); Add(p+side,1); Add(q,0);
                        Add(q,0); Add(p+side,1); Add(q+side,1);
                    }
                }
            }
            return true;

            void Add(Vector3 p,float edge)
            {
                points.Add(p);
                samples.Add(new Vector2(Vector3.Dot(p-origin,along)/7.2f,.6f+.035f*edge));
            }
        }
    }
}
