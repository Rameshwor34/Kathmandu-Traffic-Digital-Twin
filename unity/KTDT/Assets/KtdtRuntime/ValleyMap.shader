Shader "KTDT/ValleyMap"
{
    Properties { _MainTex("Imagery",2D)="white"{} }
    SubShader
    {
        Cull Off ZWrite Off ZTest Always
        Pass
        {
            CGPROGRAM
            #pragma vertex vert_img
            #pragma fragment frag
            #pragma target 3.5
            #include "UnityCG.cginc"
            sampler2D _MainTex;
            float4 _Region, _CameraMarker, _Size;
            float4 _Pins[64];
            float4 _Route[128];
            int _RouteCount, _Progress;
            int _PinCount, _ShowQueues;
            fixed4 frag(v2f_img i):SV_Target
            {
                float3 color=tex2D(_MainTex,_Region.xy+i.uv*_Region.zw).rgb;
                float2 pixel=i.uv*_Size.xy;
                if(_RouteCount>1)
                {
                    float best=25;
                    int segment=-1;
                    [loop] for(int k=1;k<_RouteCount;k++)
                    {
                        float2 delta=_Route[k].xy-_Route[k-1].xy;
                        float2 rel=pixel-_Route[k-1].xy;
                        float2 gap=rel-delta*saturate(dot(rel,delta)/max(dot(delta,delta),.0001));
                        float squared=dot(gap,gap);
                        if(squared<best) { best=squared; segment=k; }
                    }
                    if(segment>=0)
                    {
                        float3 tint=segment<=_Progress ? float3(.1,.9,1) : float3(1,.81,.12);
                        color=lerp(tint,float3(.025,.062,.09),smoothstep(4,10,best));
                    }
                }
                float nearest=10000, halted=0;
                for(int j=0;j<_PinCount;j++)
                {
                    float2 delta=abs(pixel-_Pins[j].xy);
                    float d=_ShowQueues ? length(delta) : max(delta.x,delta.y);
                    if(d<nearest) { nearest=d; halted=_Pins[j].z; }
                }
                if(nearest<5) color=float3(.025,.062,.09);
                if(nearest<3) color=float3(.39,.99,.82);
                if(_ShowQueues)
                {
                    if(nearest<7) color=float3(.025,.062,.09);
                    if(nearest<5) color=halted>=6 ? float3(1,.24,.38) :
                        (halted>=1 ? float3(1,.83,.19) : float3(.25,.82,1));
                }
                float2 p=pixel-_CameraMarker.xy;
                float2 arrow=_CameraMarker.zw;
                if(length(p-arrow*clamp(dot(p,arrow),0,16))<2) color=1;
                if(length(p)<6) color=float3(1,.57,.16);
                return float4(color,1);
            }
            ENDCG
        }
    }
}
