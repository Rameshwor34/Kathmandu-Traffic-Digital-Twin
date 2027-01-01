Shader "Hidden/KTDT/Pulchowk"
{
    Properties { _MainTex ("Panorama", 2D) = "white" {} }
    SubShader
    {
        Pass
        {
            Cull Off ZWrite Off ZTest Always
            CGPROGRAM
            #pragma vertex vert_img
            #pragma fragment frag
            #include "UnityCG.cginc"
            sampler2D _MainTex;
            float4 _Sight;
            fixed4 frag(v2f_img i) : SV_Target
            {
                float2 uv = (2*i.uv-1)*_Sight.zw;
                float s=sin(_Sight.y),c=cos(_Sight.y);
                float3 ray=normalize(float3(uv.x,c*uv.y+s,c-s*uv.y));
                float2 p=float2(.5+(atan2(ray.x,ray.z)+_Sight.x)/(2*UNITY_PI),
                                .5+asin(clamp(ray.y,-1,1))/UNITY_PI);
                return tex2Dlod(_MainTex,float4(p,0,0));
            }
            ENDCG
        }
    }
}
