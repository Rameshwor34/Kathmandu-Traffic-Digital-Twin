using System;
using System.IO;
using UnityEngine;
using UnityEngine.Rendering;

namespace TrafficTwin.Client
{
    public sealed class ValleyNature : MonoBehaviour
    {
        public Shader skyShader, landShader, leafShader;
        public RenderPipelineAsset lighting;
        RenderPipelineAsset previous;
        public RegionalWorld world;
        public StreetTraffic models;
        public float hour=14;
        public int weather;
        public bool cycle;
        public int Trees {get;private set;}
        public float Darkness {get;private set;}
        public string Status => $"{(int)hour:00}:{(int)(hour*60)%60:00} {(cycle ? "▶" : "")}  {Modes[weather]}";
        static readonly string[] Modes={"Clear","Cloudy","Rain","Fog"};
        Material sky, ridge, leaves, rain;
        Texture2D channels,landcover,grain;
        Mesh crown;
        GameObject mountains;
        byte[] woods;
        readonly Matrix4x4[] trees=new Matrix4x4[1023], drops=new Matrix4x4[900];
        readonly Vector3[] seeds=new Vector3[900];
        static byte[] Read(string file,int size)
        {
            var data=Vault.Bytes("Valley/"+file+".bin");
            if (data.Length!=size) throw new InvalidDataException(file);
            return data;
        }

        public void Prepare(Material surface)
        {
            previous=QualitySettings.renderPipeline;
            QualitySettings.renderPipeline=lighting;
            world.explorer.roofs.AddComponent<ValleyLandmarks>().Build(this);
            // The browser pack holds these grids at half size.
            int cut=Vault.Packed ? 2 : 1, wide=8064/cut, tall=7296/cut;
            surface.SetVector("_LandSize",new Vector4(wide,tall));
            channels=new Texture2D(wide,tall,TextureFormat.R8,true,true){wrapMode=TextureWrapMode.Clamp};
            channels.SetPixelData(Read("channels",wide*tall),0);
            channels.Apply(true,true);
            surface.SetTexture("_Channels",channels);
            // Packed categorical values must never be averaged by a mip filter.
            landcover=new Texture2D(wide,tall,TextureFormat.R8,false,true)
                {wrapMode=TextureWrapMode.Clamp,filterMode=FilterMode.Point};
            landcover.SetPixelData(Read("landcover",wide*tall),0);
            landcover.Apply(false,true);
            surface.SetTexture("_LandUse",landcover);
            var noise=new byte[512*512];
            new System.Random(440).NextBytes(noise);
            grain=new Texture2D(512,512,TextureFormat.R8,true,true)
                {wrapMode=TextureWrapMode.Repeat,filterMode=FilterMode.Trilinear,anisoLevel=4};
            grain.SetPixelData(noise,0);
            grain.Apply(true,true);
            surface.SetTexture("_Grain",grain);
            woods=Read("woods",2016*1824);
            sky=new Material(skyShader);
            ridge=new Material(landShader);
            ridge.SetFloat("_Ridge",1);
            mountains=new GameObject("Northern relief");
            mountains.transform.SetParent(transform,false);
            mountains.AddComponent<MeshFilter>().sharedMesh=Relief();
            mountains.AddComponent<MeshRenderer>().sharedMaterial=ridge;
            crown=StreetDetails.Crown();
            leaves=new Material(models.paint){color=new Color(.19f,.33f,.145f),enableInstancing=true};
            leaves.SetFloat("_Smoothness",0);
            if(leafShader) { Destroy(leaves); leaves=new Material(leafShader){color=new Color(.17f,.29f,.10f),enableInstancing=true}; }
            rain=new Material(models.paint){color=new Color(.74f,.83f,.87f),enableInstancing=true};
            var rng=new System.Random(23);
            for(int i=0;i<seeds.Length;i++)
                seeds[i]=new Vector3(rng.Next(-1500,1500)*.01f,rng.Next(2000)*.01f,rng.Next(-1500,1500)*.01f);
        }

        Mesh Relief()
        {
            const int n=320;
            var data=Read("ridges",n*n*4);
            var v=new Vector3[n*n];
            var t=new int[6*(n-1)*(n-1)];
            int k=0;
            for(int j=0;j<n;j++)
                for(int i=0;i<n;i++)
                {
                    int a=j*n+i;
                    float x=305120+240*i-334488.94f;
                    float z=3159880-240*j-3066643.29f;
                    float h=BitConverter.ToSingle(data,a*4);
                    // Stitch the southern edge to the regional heightfield.
                    if(j==n-1)
                    {
                        z=world.explorer.bounds.yMax-2;
                        h=world.Height(Mathf.Clamp(x,world.explorer.bounds.xMin,world.explorer.bounds.xMax),z)-20;
                    }
                    v[a]=new Vector3(x,h,z);
                    if(i==n-1 || j==n-1) continue;
                    t[k++]=a;t[k++]=a+1;t[k++]=a+n;
                    t[k++]=a+n;t[k++]=a+1;t[k++]=a+n+1;
                }
            var mesh=new Mesh{name="GLO-30 north",indexFormat=IndexFormat.UInt32,vertices=v,triangles=t};
            mesh.RecalculateNormals();
            mesh.UploadMeshData(true);
            return mesh;
        }

        void Update()
        {
            if(Input.GetKeyDown(KeyCode.C)) cycle=!cycle;
            if(Input.GetKeyDown(KeyCode.V)) weather=(weather+1)%Modes.Length;
            if(Input.GetKeyDown(KeyCode.L)) hour=(hour+3)%24;
            if(cycle) hour=Mathf.Repeat(hour+Time.deltaTime*.1f,24);
        }

        void LateUpdate()
        {
            var cam=world.explorer.GetComponent<Camera>();
            var p=cam.transform.position;
            float above=p.y-world.Height(p.x,p.z);
            bool high=above>8000;
            mountains.SetActive(!high && weather<2);
            cam.farClipPlane=120000;
            cam.clearFlags=high ? CameraClearFlags.SolidColor : CameraClearFlags.Skybox;
            RenderSettings.skybox=sky;
            float a=(hour-6)*Mathf.PI/12;
            var dir=new Vector3(Mathf.Cos(a),Mathf.Sin(a),-.43f).normalized;
            float day=Mathf.SmoothStep(0,1,Mathf.InverseLerp(-.14f,.24f,dir.y));
            Darkness=1-day;
            float dusk=Mathf.Clamp01(1-Mathf.Abs(dir.y-.06f)*3.1f);
            float cloud=weather==0 ? 0 : weather==1 ? .64f : 1;
            float haze=weather==0 ? 0 : weather==1 ? .34f : .9f;
            var sun=RenderSettings.sun;
            sun.transform.rotation=Quaternion.LookRotation(-dir);
            sun.color=Color.Lerp(new Color(1,.98f,.92f),new Color(1,.47f,.19f),dusk);
            sun.intensity=day*(1-.78f*cloud)*.89f;
            var fill=Color.Lerp(new Color(.15f,.19f,.29f),new Color(.46f,.5f,.55f),day);
            RenderSettings.ambientLight=fill;
            var mist=Color.Lerp(new Color(.75f,.84f,.92f),new Color(.57f,.62f,.65f),cloud);
            mist=Color.Lerp(mist,new Color(1,.56f,.33f),dusk*(1-cloud));
            mist=Color.Lerp(new Color(.045f,.068f,.14f),mist,Mathf.Max(day,dusk*.84f));
            RenderSettings.fogColor=mist;
            RenderSettings.fogStartDistance=Mathf.Max(above*1.15f,weather>=2 ? 12 : 460);
            float range=weather switch {1=>11000,2=>1200,3=>180,_=>26000};
            RenderSettings.fogEndDistance=Mathf.Max(range,above*3.3f);
            sky.SetColor("_Horizon",mist);
            sky.SetColor("_Zenith",Color.Lerp(new Color(.008f,.018f,.054f),new Color(.13f,.42f,.76f),day));
            sky.SetVector("_SunDir",dir);
            sky.SetFloat("_Cloud",cloud);
            sky.SetFloat("_Day",day);
            Shader.SetGlobalColor("_Fill",fill);
            Shader.SetGlobalColor("_Mist",mist);
            Shader.SetGlobalFloat("_Haze",haze);
            world.explorer.roofs.GetComponent<ValleyBuildings>().Night(Darkness);
            Trees=0;
            if(above<1800) Forest(p);
            if(weather!=2 || high) return;
            for(int i=0;i<drops.Length;i++)
            {
                Vector3 s=seeds[i];
                s.y=Mathf.Repeat(s.y-Time.time*16,20)-10;
                s.x-=s.y*.12f;
                drops[i]=Matrix4x4.TRS(p+s,Quaternion.Euler(0,0,7),new Vector3(.009f,.36f,.009f));
            }
            Graphics.DrawMeshInstanced(models.cube,0,rain,drops,drops.Length,null,ShadowCastingMode.Off,false);
        }

        void Forest(Vector3 p)
        {
            var bounds=world.explorer.bounds;
            int col=(int)((p.x-bounds.xMin)/20), row=(int)((bounds.yMax-p.z)/20);
            int count=0;
            for(int j=Math.Max(0,row-63);j<Math.Min(1824,row+64);j++)
                for(int i=Math.Max(0,col-63);i<Math.Min(2016,col+64);i++)
                {
                    int id=j*2016+i;
                    if(woods[id]==0) continue;
                    uint h=unchecked((uint)id*2654435761u);
                    h=unchecked((h^(h>>16))*2246822519u);
                    h^=h>>13;
                    float x=bounds.xMin+i*20+1+(h&255)*.07f;
                    float z=bounds.yMax-j*20-1-((h>>8)&255)*.07f;
                    float size=8+(h>>24)*.043f;
                    trees[count++]=Matrix4x4.TRS(new Vector3(x,world.Height(x,z)+size*.47f,z),
                        Quaternion.Euler(0,(h>>16)&255,0),new Vector3(size,size*1.37f,size));
                    Trees++;
                    if(count==trees.Length) { Draw(count); count=0; }
                }
            if(count>0) Draw(count);
        }

        readonly Matrix4x4[] part=new Matrix4x4[1023];
        public void Draw(Matrix4x4[] list,int from,int count)
        {
            if(!leaves) return;
            Array.Copy(list,from,part,0,count);
            Graphics.DrawMeshInstanced(crown,0,leaves,part,count,null,ShadowCastingMode.On,false);
        }
        void Draw(int count) => Graphics.DrawMeshInstanced(crown,0,leaves,trees,count,null,ShadowCastingMode.Off,false);

        void OnDestroy()
        {
            if(QualitySettings.renderPipeline==lighting) QualitySettings.renderPipeline=previous;
            Destroy(landcover); Destroy(grain);
            Destroy(sky); Destroy(ridge); Destroy(channels); Destroy(crown); Destroy(leaves); Destroy(rain);
        }
    }
}
