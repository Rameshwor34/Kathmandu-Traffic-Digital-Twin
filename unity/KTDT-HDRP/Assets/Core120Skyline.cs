using System;
using System.IO;
using UnityEngine;
using UnityEngine.Rendering.HighDefinition;

// Snow peaks north of the valley at their true bearing and apparent height from the core's centre.
// The outline between named summits is interpretation; scripts/core120_kit_skyline.py has the list.
public sealed partial class Core120World
{
    GameObject skyline;
    Material snow;
    [Serializable] sealed class SkyFile {public float west,east,low,high;}
    void Skyline()
    {
        string file=Path.Combine(KitDir,"skyline.json");
        if(!File.Exists(file)||!Has("skyline"))return;
        var s=JsonUtility.FromJson<SkyFile>(File.ReadAllText(file));
        snow=Lit(Color.white,0,Packed("skyline"),true);
        snow.mainTexture.wrapMode=TextureWrapMode.Clamp;
        HDMaterial.SetSurfaceType(snow,true);snow.SetFloat("_BlendMode",0);
        snow.SetFloat("_EnableFogOnTransparent",0);snow.SetFloat("_ZWrite",0);
        HDMaterial.ValidateMaterial(snow);snow.renderQueue=3000;
        const int n=96;const float reach=34000;
        var p=new Vector3[(n+1)*2];var uv=new Vector2[p.Length];var t=new int[n*6];
        for(int i=0;i<=n;i++)
        {
            float a=Mathf.Lerp(s.west,s.east,i/(float)n)*Mathf.Deg2Rad;
            for(int j=0;j<2;j++)
            {
                float e=(j==0?s.low:s.high)*Mathf.Deg2Rad;
                p[2*i+j]=new Vector3(Mathf.Sin(a)*reach,Mathf.Tan(e)*reach,Mathf.Cos(a)*reach);
                uv[2*i+j]=new(i/(float)n,j);
            }
            if(i==n)break;
            int k=2*i,m=6*i;
            t[m]=k;t[m+1]=k+1;t[m+2]=k+2;t[m+3]=k+2;t[m+4]=k+1;t[m+5]=k+3;
        }
        skyline=Geometry("Himalaya skyline (interpretation)",transform,p,uv,new[]{t},new[]{snow});
        skyline.GetComponent<Renderer>().shadowCastingMode=UnityEngine.Rendering.ShadowCastingMode.Off;
    }
    void FollowSkyline()
    {
        if(!skyline)return;
        var eye=cam.transform.position;
        skyline.SetActive(illustrative&&currentPatch==-1&&eye.y<1500);
        skyline.transform.position=new Vector3(eye.x,eye.y,eye.z);
        float arc=(hour-6)*15;
        float day=Mathf.Clamp01(Mathf.Sin(arc*Mathf.Deg2Rad)*1.35f);
        var tone=Color.Lerp(new Color(1,.66f,.47f),new Color(.96f,.98f,1),Mathf.Clamp01(day*1.6f));
        tone*=1.35f;
        tone.a=Mathf.Clamp01(day*3)*(haze?.18f:.86f);
        snow.SetColor("_UnlitColor",tone);
    }
}
