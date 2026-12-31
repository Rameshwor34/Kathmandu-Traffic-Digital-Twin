Shader "KTDT/ValleyLand"
{
    Properties {
        _MainTex("Satellite",2D)="white"{}
        _Channels("Water",2D)="black"{}
        _LandUse("OSM land use",2D)="black"{}
        _Grain("Ground variations",2D)="grey"{}
        _Ridge("Distant relief",Float)=0
    }
    SubShader
    {
        Tags { "RenderPipeline"="UniversalPipeline" "RenderType"="Opaque" }
        Pass
        {
            HLSLPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #pragma multi_compile_fog
            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS _MAIN_LIGHT_SHADOWS_CASCADE
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"
            sampler2D _MainTex, _Channels, _LandUse, _Grain;
            float _Ridge, _Haze;
            float3 _Fill, _Mist;
            float _KTDTShadowReach;
            float4 _LandSize;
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
            float3 ground(float id,float2 p,float height,float3 base,float patchNoise,float fade)
            {
                if(id<.5) return lerp(base,float3(.40,.35,.28),.19);
                if(id>131.5) return lerp(base,float3(.39,.34,.215)*(.83+.35*patchNoise),.58);
                if(id>128.5)
                {
                    float3 cover=id<129.5 ? float3(.30,.40,.16) :
                        (id<130.5 ? float3(.13,.235,.10) : float3(.50,.34,.21));
                    return lerp(base,cover*(.78+patchNoise*.42),.52);
                }
                float variant=fmod(floor((id-1)/16),4);
                float angle=fmod(id-1,16)*.19634954;
                float2 axis=float2(cos(angle),sin(angle));
                float crossRow=dot(p,float2(-axis.y,axis.x));
                float along=dot(p,axis);
                // Warp estimated beds with relief and stagger the ends of adjacent strips.
                float bend=1.75*sin(.039*along+variant)+.68*sin(.065*crossRow+.028*along);
                float row=crossRow+bend+height*1.3;
                float band=row/(13+variant*2.6)+.21*sin(row*.13);
                float strip=floor(band);
                float offset=frac(sin(strip*19.31+variant)*273.73);
                float segment=(along+.72*sin(row*.22))/(26+offset*37)+offset;
                float phase=frac(sin(strip*17.51+floor(segment)*3.7+variant)*173.13);
                float soil=smoothstep(.12,.95,phase+.22*(patchNoise-.5));
                float3 crop=lerp(float3(.25,.355,.12),float3(.51,.385,.225),soil);
                float furrow=sin(row*8.5+patchNoise*.52);
                float edge=min(abs(frac(band+.5)-.5)*15,abs(frac(segment+.5)-.5)*38);
                crop*=1+.12*furrow*fade;
                if(id>64.5)
                {
                    float2 tree=frac(float2(along,crossRow)/4)-.5;
                    crop=lerp(float3(.38,.35,.16),float3(.10,.23,.06),1-smoothstep(.27,.42,length(tree)));
                }
                crop=lerp(float3(.31,.24,.135),crop,smoothstep(.10,.42,edge));
                return lerp(base,crop*(.78+.40*patchNoise),.72);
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
                float dist=distance(i.world,_WorldSpaceCameraPos);
                float local=1-smoothstep(300,1350,dist);
                float patchNoise=tex2D(_Grain,p/1220).r;
                float grit=tex2D(_Grain,p/17).r;
                float clods=tex2D(_Grain,p/125).r;
                float fade=1-smoothstep(45,235,dist);
                if(local>0)
                {
                    float2 size=_LandSize.xy;
                    float2 pos=i.uv*size-.5;
                    float2 uv=(floor(pos)+.5)/size;
                    float2 stepUV=1/size;
                    float2 f=smoothstep(.16,.84,frac(pos));
                    float4 ids=round(255*float4(tex2Dlod(_LandUse,float4(uv,0,0)).r,
                        tex2Dlod(_LandUse,float4(uv+float2(stepUV.x,0),0,0)).r,
                        tex2Dlod(_LandUse,float4(uv+float2(0,stepUV.y),0,0)).r,
                        tex2Dlod(_LandUse,float4(uv+stepUV,0,0)).r));
                    float3 detail=ground(ids.x,p,i.world.y,rgb,patchNoise,fade);
                    if(any(ids.yzw!=ids.xxx))
                    {
                        float3 b=ground(ids.y,p,i.world.y,rgb,patchNoise,fade);
                        float3 c=ground(ids.z,p,i.world.y,rgb,patchNoise,fade);
                        float3 d=ground(ids.w,p,i.world.y,rgb,patchNoise,fade);
                        detail=lerp(lerp(detail,b,f.x),lerp(c,d,f.x),f.y);
                    }
                    detail*=1+.17*(patchNoise-.5)+.19*(clods-.5)+.32*(grit-.5);
                    rgb=lerp(rgb,detail,local);
                    float shadow=MainLightRealtimeShadow(TransformWorldToShadowCoord(i.world));
                    float reach=max(140,_KTDTShadowReach);
                    light=lerp(light,_Fill*.85,(1-shadow)*(1-smoothstep(65+0.52*(reach-140),reach,dist)));
                }
                float2 w=.49/max(_LandSize.xy,1);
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
