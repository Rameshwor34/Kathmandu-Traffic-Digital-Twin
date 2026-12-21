Shader "KTDT/ValleySky"
{
    SubShader
    {
        Tags { "Queue"="Background" "RenderType"="Background" "PreviewType"="Skybox" }
        Cull Off ZWrite Off
        Pass
        {
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "UnityCG.cginc"
            struct V { float4 pos:SV_POSITION; float3 dir:TEXCOORD0; };
            V vert(float4 p:POSITION)
            {
                V o;
                o.pos=UnityObjectToClipPos(p);
                o.dir=p.xyz;
                return o;
            }
            float3 _Horizon, _Zenith, _SunDir;
            float _Cloud, _Day;
            float hash(float2 p)
            {
                float3 q=frac(p.xyx*.1031);
                q+=dot(q,q.yzx+33.33);
                return frac((q.x+q.y)*q.z);
            }
            float noise(float2 p)
            {
                float2 a=floor(p), b=frac(p);
                b=b*b*(3-2*b);
                return lerp(lerp(hash(a),hash(a+float2(1,0)),b.x),
                            lerp(hash(a+float2(0,1)),hash(a+1),b.x),b.y);
            }
            float4 frag(V i):SV_Target
            {
                float3 d=normalize(i.dir);
                float3 sky=lerp(_Horizon,_Zenith,sqrt(saturate(d.y*1.55)));
                float s=saturate(dot(d,_SunDir));
                sky+=float3(1,.74,.42)*(pow(s,36)*.27+smoothstep(.99987,.99994,s))*_Day;
                float2 p=d.xz/max(.035,d.y)*2+_Time.y*float2(.014,.006);
                float f=noise(p)*.52+noise(p*2.1)*.27+noise(p*4.3)*.14+noise(p*9)*.07;
                float c=smoothstep(.62-_Cloud*.48,.82-_Cloud*.48,f)*smoothstep(.015,.19,d.y);
                float3 vapor=lerp(_Horizon*.78,float3(1,1,.98)*(.08+.92*_Day),f*(1-_Cloud*.72));
                sky+=step(.9985,hash(floor(d.xz/(1+d.y+.001)*550)))*.5*(1-_Day)*saturate(d.y*3);
                return float4(lerp(sky,vapor,c),1);
            }
            ENDCG
        }
    }
}
