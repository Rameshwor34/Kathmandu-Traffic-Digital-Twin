// Tree crowns: light through the leaves, darker below, and a ragged edge cut by noise. Illustrative foliage.
Shader "KTDT/ValleyLeaf"
{
    Properties { [MainColor] _BaseColor("Leaf colour",Color)=(.3,.45,.2,1) }
    SubShader
    {
        Tags { "RenderPipeline"="UniversalPipeline" "RenderType"="TransparentCutout" "Queue"="AlphaTest" }
        Cull Off
        HLSLINCLUDE
        #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
        CBUFFER_START(UnityPerMaterial)
            float4 _BaseColor;
        CBUFFER_END
        float hash3(float3 p) { p=frac(p*.3183099+.1); p*=17; return frac(p.x*p.y*p.z*(p.x+p.y+p.z)); }
        float noise3(float3 x)
        {
            float3 i=floor(x), f=frac(x);
            f=f*f*(3-2*f);
            return lerp(lerp(lerp(hash3(i),hash3(i+float3(1,0,0)),f.x),lerp(hash3(i+float3(0,1,0)),hash3(i+float3(1,1,0)),f.x),f.y),
                        lerp(lerp(hash3(i+float3(0,0,1)),hash3(i+float3(1,0,1)),f.x),lerp(hash3(i+float3(0,1,1)),hash3(i+1),f.x),f.y),f.z);
        }
        ENDHLSL
        Pass
        {
            Tags { "LightMode"="UniversalForward" }
            HLSLPROGRAM
            #pragma target 3.5
            #pragma vertex vert
            #pragma fragment frag
            #pragma multi_compile_instancing
            #pragma multi_compile_fog
            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS _MAIN_LIGHT_SHADOWS_CASCADE
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"
            float3 _Fill;
            struct A { float4 p:POSITION; float3 n:NORMAL; UNITY_VERTEX_INPUT_INSTANCE_ID };
            struct V { float4 pos:SV_POSITION; float3 local:TEXCOORD0; float3 world:TEXCOORD1; float3 normal:TEXCOORD2; float2 fog:TEXCOORD3; };
            V vert(A v)
            {
                V o;
                UNITY_SETUP_INSTANCE_ID(v);
                o.world=TransformObjectToWorld(v.p.xyz);
                o.pos=TransformWorldToHClip(o.world);
                o.local=v.p.xyz;
                o.normal=TransformObjectToWorldNormal(v.n);
                float3 root=TransformObjectToWorld(float3(0,0,0));
                o.fog=float2(ComputeFogFactor(o.pos.z),hash3(floor(root*.7)));
                return o;
            }
            half4 frag(V i):SV_Target
            {
                float3 n=normalize(i.normal), view=_WorldSpaceCameraPos-i.world;
                float away=length(view);
                view/=away;
                float close=1-smoothstep(140,600,away);
                float fine=noise3(i.world*3.1), clump=noise3(i.world*.85);
                // Leaves thin out towards the outline of the crown.
                clip(abs(dot(n,view))-.42*close*(.35+fine)+.04);
                Light sun=GetMainLight(TransformWorldToShadowCoord(i.world));
                float lit=saturate(dot(n,sun.direction)*.62+.38)*lerp(.55,1,sun.shadowAttenuation);
                float through=pow(saturate(dot(-view,sun.direction)),3)*.35;
                float low=lerp(.46,1.1,saturate(i.local.y+.55));
                float3 leaf=_BaseColor.rgb*lerp(float3(.80,.92,.85),float3(1.22,1.10,.80),i.fog.y);
                leaf*=lerp(1,.60+.50*fine+.42*clump,lerp(.45,1,close));
                float3 rgb=leaf*(_Fill*(.55+.55*saturate(n.y*.5+.5))+sun.color*(lit+through))*low;
                return half4(MixFog(rgb,i.fog.x),1);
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
            #pragma multi_compile_instancing
            struct A { float4 p:POSITION; UNITY_VERTEX_INPUT_INSTANCE_ID };
            struct V { float4 pos:SV_POSITION; float3 world:TEXCOORD0; };
            V vert(A v)
            {
                V o;
                UNITY_SETUP_INSTANCE_ID(v);
                o.world=TransformObjectToWorld(v.p.xyz);
                o.pos=TransformWorldToHClip(o.world);
                return o;
            }
            half4 frag(V i):SV_Target { clip(noise3(i.world*2.4)-.28); return 0; }
            ENDHLSL
        }
    }
}
