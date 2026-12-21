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
            #include "UnityCG.cginc"
            sampler2D _MainTex;
            float4 _Region, _CameraMarker, _Size;
            float4 _Pins[16];
            int _PinCount;
            fixed4 frag(v2f_img i):SV_Target
            {
                float3 color=tex2D(_MainTex,_Region.xy+i.uv*_Region.zw).rgb;
                float2 pixel=i.uv*_Size.xy;
                float nearest=10000;
                for(int j=0;j<_PinCount;j++)
                {
                    float2 delta=abs(pixel-_Pins[j].xy);
                    nearest=min(nearest,max(delta.x,delta.y));
                }
                if(nearest<5) color=float3(.025,.062,.09);
                if(nearest<3) color=float3(.39,.99,.82);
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
