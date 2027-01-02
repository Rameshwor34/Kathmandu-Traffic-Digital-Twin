// House walls from sixteen painted fronts of four bays by four storeys (scripts/pack_web_fronts.py). Illustrative finishes.
// UV: x holds the finish and the bay, y counts storeys down from the eaves. Roof samples keep their colour from the old atlas.
Shader "KTDT/ValleyFronts"
{
    Properties {
        _MainTex("Roof colours",2D)="white"{}
        _Fronts("Fronts, lit windows in alpha",2DArray)=""{}
        _EmissionColor("Window light",Color)=(0,0,0,1)
    }
    SubShader
    {
        Tags { "RenderPipeline"="UniversalPipeline" "RenderType"="Opaque" }
        HLSLINCLUDE
        #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
        TEXTURE2D(_MainTex); SAMPLER(sampler_MainTex);
        TEXTURE2D_ARRAY(_Fronts); SAMPLER(sampler_Fronts);
        CBUFFER_START(UnityPerMaterial)
            float4 _MainTex_ST, _EmissionColor;
        CBUFFER_END
        ENDHLSL
        Pass
        {
            Tags { "LightMode"="UniversalForward" }
            HLSLPROGRAM
            #pragma target 3.5
            #pragma vertex vert
            #pragma fragment frag
            #pragma multi_compile_fog
            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS _MAIN_LIGHT_SHADOWS_CASCADE
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"
            float3 _Fill;
            struct V { float4 pos:SV_POSITION; float2 uv:TEXCOORD0; float3 world:TEXCOORD1; float3 normal:TEXCOORD2; float fog:TEXCOORD3; };
            V vert(float4 p:POSITION,float3 n:NORMAL,float2 uv:TEXCOORD0)
            {
                V o;
                o.world=TransformObjectToWorld(p.xyz);
                o.pos=TransformWorldToHClip(o.world);
                o.normal=TransformObjectToWorldNormal(n);
                o.uv=uv;
                o.fog=ComputeFogFactor(o.pos.z);
                return o;
            }
            float hash(float2 p) { float3 q=frac(p.xyx*.1031); q+=dot(q,q.yzx+33.33); return frac((q.x+q.y)*q.z); }
            float noise(float2 p)
            {
                float2 a=floor(p), b=frac(p);
                b=b*b*(3-2*b);
                return lerp(lerp(hash(a),hash(a+float2(1,0)),b.x),lerp(hash(a+float2(0,1)),hash(a+1),b.x),b.y);
            }
            half4 frag(V i):SV_Target
            {
                float3 n=normalize(i.normal);
                float at=i.uv.x*16+.002, style=floor(at), bay=(at-style)*8;
                style=fmod(style+16,16);
                float2 uv=float2(bay,i.uv.y)*.25;
                // Style 13 is white plaster here; the thirteenth front is old brick with lattice windows.
                float4 front=SAMPLE_TEXTURE2D_ARRAY(_Fronts,sampler_Fronts,uv,style==13 ? 6 : style);
                float3 rgb=front.rgb;
                float glow=front.a;
                if(bay>7.1)
                {
                    rgb=SAMPLE_TEXTURE2D_LOD(_MainTex,sampler_MainTex,i.uv,2).rgb;
                    float2 q=i.world.xz;
                    float close=1-smoothstep(120,700,distance(i.world,_WorldSpaceCameraPos));
                    float stain=noise(q*.21)*.6+noise(q*.9+7)*.4;
                    rgb*=.74+.46*stain+close*(.16*noise(q*3.7)-.08);
                    rgb=lerp(rgb,float3(.20,.19,.17),smoothstep(.62,.9,noise(q*.33+31))*.35);   // damp patches
                    glow=0;
                }
                Light sun=GetMainLight(TransformWorldToShadowCoord(i.world));
                float shade=sun.shadowAttenuation;
                float3 sky=_Fill*(.82+.30*n.y)+float3(.10,.085,.06)*saturate(.35-n.y)*Luminance(sun.color);
                float3 light=sky+sun.color*saturate(dot(n,sun.direction))*shade;
                rgb=rgb*light+_EmissionColor.rgb*glow*1.4;
                return half4(MixFog(rgb,i.fog),1);
            }
            ENDHLSL
        }
        Pass
        {
            Name "ShadowCaster"
            Tags { "LightMode"="ShadowCaster" }
            ColorMask 0
            HLSLPROGRAM
            #pragma target 3.5
            #pragma vertex vert
            #pragma fragment frag
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Shadows.hlsl"
            float3 _LightDirection;
            float4 vert(float4 p:POSITION,float3 n:NORMAL):SV_POSITION
            {
                float4 pos=TransformWorldToHClip(ApplyShadowBias(TransformObjectToWorld(p.xyz),TransformObjectToWorldNormal(n),_LightDirection));
                #if UNITY_REVERSED_Z
                pos.z=min(pos.z,UNITY_NEAR_CLIP_VALUE*pos.w);
                #else
                pos.z=max(pos.z,UNITY_NEAR_CLIP_VALUE*pos.w);
                #endif
                return pos;
            }
            half4 frag():SV_Target { return 0; }
            ENDHLSL
        }
        Pass
        {
            Name "DepthOnly"
            Tags { "LightMode"="DepthOnly" }
            ColorMask R
            HLSLPROGRAM
            #pragma target 3.5
            #pragma vertex vert
            #pragma fragment frag
            float4 vert(float4 p:POSITION):SV_POSITION { return TransformWorldToHClip(TransformObjectToWorld(p.xyz)); }
            half4 frag():SV_Target { return 0; }
            ENDHLSL
        }
    }
}
