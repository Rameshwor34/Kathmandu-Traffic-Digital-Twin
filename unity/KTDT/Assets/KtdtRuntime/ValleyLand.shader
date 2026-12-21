Shader "KTDT/ValleyLand"
{
    Properties { _MainTex("Satellite",2D)="white"{} _Channels("Water",2D)="black"{} _Ridge("Distant relief",Float)=0 }
    SubShader
    {
        Tags { "RenderPipeline"="UniversalPipeline" "RenderType"="Opaque" }
        Pass
        {
            HLSLPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #pragma multi_compile_fog
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"
            sampler2D _MainTex, _Channels;
            float _Ridge, _Haze;
            float3 _Fill, _Mist;
            struct V { float4 pos:SV_POSITION; float2 uv:TEXCOORD0; float3 world:TEXCOORD1; float3 normal:TEXCOORD2; float fog:TEXCOORD3; };
            V vert(float4 p:POSITION,float3 n:NORMAL,float2 uv:TEXCOORD0)
            {
                V o;
                o.world=TransformObjectToWorld(p.xyz);
                o.pos=TransformWorldToHClip(o.world);
                o.normal=n;
                o.uv=uv;
                o.fog=ComputeFogFactor(o.pos.z);
                return o;
            }
            float4 frag(V i):SV_Target
            {
                Light sun=GetMainLight();
                float3 n=normalize(i.normal);
                float3 light=_Fill+sun.color*saturate(dot(n,sun.direction));
                if (_Ridge>.5)
                {
                    float snow=smoothstep(3000,4000,i.world.y+n.y*750);
                    float3 albedo=lerp(float3(.19,.26,.32),float3(.95,.98,1),snow);
                    float haze=saturate(.14+distance(i.world,_WorldSpaceCameraPos)*.000004+_Haze);
                    return float4(lerp(albedo*light,_Mist,haze),1);
                }
                float3 rgb=tex2D(_MainTex,i.uv).rgb;
                float2 p=i.world.xz;
                float2 w=float2(.49/8064,.49/7296);
                float m=(tex2D(_Channels,i.uv+w).r+tex2D(_Channels,i.uv-w).r+
                         tex2D(_Channels,i.uv+float2(w.x,-w.y)).r+tex2D(_Channels,i.uv+float2(-w.x,w.y)).r)*.25;
                float ripple=sin(p.y*1.6+sin(p.x*.7+_Time.y)*2+_Time.y*2)*sin(p.x*.32+p.y*2.4+sin(p.y*.31));
                rgb=lerp(rgb,float3(.46,.45,.34),smoothstep(.04,.37,m)*.75);
                rgb=lerp(rgb,float3(.23,.38,.37)+.033*ripple,smoothstep(.46,.68,m));
                return float4(MixFog(rgb*light,i.fog),1);
            }
            ENDHLSL
        }
    }
}
