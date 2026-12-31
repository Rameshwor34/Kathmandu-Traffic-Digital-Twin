Shader "KTDT/ValleyDistance"
{
    SubShader
    {
        Tags { "RenderPipeline"="UniversalPipeline" "RenderType"="Opaque" }
        Pass
        {
            Cull Off
            HLSLPROGRAM
            #pragma target 4.5
            #pragma vertex vert
            #pragma fragment frag
            #pragma multi_compile_fog
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"
            ByteAddressBuffer _Records;
            StructuredBuffer<float> _Elev;
            float4 _Grid;
            float4 _Offset;
            float _Street;
            float3 _Fill;
            struct V { float4 pos:SV_POSITION; half3 tint:COLOR; float fog:TEXCOORD0; };

            // Same diagonal as RegionalWorld.Height, with one metre lift for the far road mesh.
            float ground(float2 p)
            {
                float2 uv=clamp((p-_Grid.xy)*float2(1,-1)/30,0,_Grid.zw-.001);
                uint2 ij=(uint2)uv;
                float2 f=uv-ij;
                uint width=(uint)_Grid.z+1, i=ij.x+ij.y*width;
                float a=_Elev[i], b=_Elev[i+1], c=_Elev[i+width], d=_Elev[i+width+1];
                return f.x+f.y<=1 ? a+(b-a)*f.x+(c-a)*f.y :
                    d+(b-d)*(1-f.y)+(c-d)*(1-f.x);
            }

            V vert(uint id:SV_VertexID)
            {
                V o;
                uint boundary=(uint)_Offset.z*6;
                bool roof=id>=boundary;
                uint row=roof ? (uint)_Offset.z+(id-boundary)/3 : id/6;
                uint ptr=(uint)_Offset.x+((uint)_Offset.y<<16)+row*32;
                float4 a=asfloat(_Records.Load4(ptr)), b=asfloat(_Records.Load4(ptr+16));
                uint n=id%6;
                uint k=n==0 ? 0 : (n==1 || n==4) ? 1 : n==5 ? 3 : 2;
                float2 xz;
                float y;
                float3 color;
                if(_Street==1)
                {
                    xz=k==0 ? a.xy : k==1 ? a.zw : k==2 ? b.xy : b.zw;
                    y=ground(xz)+.85;
                    color=float3(.32,.32,.31);
                }
                else if(roof)
                {
                    uint r=(id-boundary)%3;
                    xz=r==0 ? a.xy : r==1 ? a.zw : b.xy;
                    y=b.z;
                    uint style=(uint)b.w;
                    color=lerp(float3(.52,.50,.46),float3(.72,.68,.60),frac(style*.618));
                    if(style==2 || style==9) color=float3(.37,.50,.57);
                    if(style==10 || style==11) color=float3(.64,.31,.23);
                }
                else
                {
                    xz=k<2 ? a.xy : a.zw;
                    y=(k%2)==1 ? b.z : k<2 ? b.x : b.y;
                    color=lerp(float3(.60,.36,.27),float3(.87,.80,.68),frac(b.w*.618));
                    color*=k%2==1 ? .96 : .68;
                }
                float3 normal=float3(0,1,0);
                if(_Street==0 && !roof)
                    normal=normalize(float3(a.w-a.y,.0001,a.x-a.z));
                Light sun=GetMainLight();
                o.tint=color*(_Fill+sun.color*saturate(dot(sun.direction,normal)));
                o.pos=TransformWorldToHClip(float3(xz.x,y,xz.y));
                o.fog=ComputeFogFactor(o.pos.z);
                return o;
            }
            half4 frag(V i):SV_Target {return half4(MixFog(i.tint,i.fog),1);}
            ENDHLSL
        }
    }
}
