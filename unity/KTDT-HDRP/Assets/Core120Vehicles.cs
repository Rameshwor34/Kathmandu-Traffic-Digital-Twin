using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering.HighDefinition;

// Original illustrative silhouettes. Geometry and paint do not identify an actual
// vehicle. The SUMO front-centre is (0,0,0), the nose faces +Z and the tyres meet y=0.
public sealed partial class Core120World
{
    readonly Mesh[,] fleetGeometry=new Mesh[3,2];
    Material[] liveries;
    readonly List<(MeshFilter filter, MeshRenderer renderer)> vehicleSlots=new();

    // Every colour is a texel. A corresponding linear mask selects rubber, metal,
    // paint, fabric or smooth glazing without a draw call for each material.
    void PrepareFleet()
    {
        string[] colours={
            "FFFFFF","22252A","33383D","253A4A","4E6B79","BFC6CB","E5E4D7","F1A92D",
            "D62D27","DDEFF2","42505F","17272C","B99471","BDDED8","335770","777E82"};
        string[] coats={"B63A2B","28717C","EAE2D2","36577A","CE832D","A3ACB1","44494C","82977A",
                        "FF2E14","FFB518","12C7EB"};
        var mask=Own(new Texture2D(16,1,TextureFormat.RGBA32,false,true));
        mask.filterMode=FilterMode.Point;
        mask.wrapMode=TextureWrapMode.Clamp;
        for(int i=0;i<16;i++)
        {
            float metal=i==5?.84f:i==15?.54f:i==0?.25f:.02f;
            float gloss=i==3||i==4||i==13?.87f:i==0||i==5||i==8||i==9?.62f:i==1||i==10?.16f:.37f;
            mask.SetPixel(i,0,new Color(metal,1,0,gloss));
        }
        mask.Apply(false,true);
        liveries=new Material[coats.Length];
        for(int k=0;k<coats.Length;k++)
        {
            var tex=Own(new Texture2D(16,1,TextureFormat.RGBA32,false));
            tex.filterMode=FilterMode.Point;
            tex.wrapMode=TextureWrapMode.Clamp;
            for(int i=0;i<16;i++)
            {
                string tone=i==0?coats[k]:colours[i];
                if(!ColorUtility.TryParseHtmlString("#"+tone,out var rgb))throw new InvalidOperationException(tone);
                tex.SetPixel(i,0,rgb);
            }
            tex.Apply(false,true);
            var m=Lit(Color.white,.55f,tex);
            m.SetTexture("_MaskMap",mask);
            HDMaterial.ValidateMaterial(m);
            liveries[k]=m;
        }
        for(int type=0;type<3;type++)
            for(int lod=0;lod<2;lod++)
                fleetGeometry[type,lod]=Own(new Coachwork(lod==0).Build(type));
    }

    GameObject FleetVehicle(int slot,string kind,int id,float speed,float x,float z)
    {
        if(slot==cars.Count)
        {
            var obj=Node("Scheduled vehicle",traffic.transform);
            cars.Add(obj);
            vehicleSlots.Add((obj.AddComponent<MeshFilter>(),obj.AddComponent<MeshRenderer>()));
        }
        var car=cars[slot];
        if(!car.activeSelf)car.SetActive(true);
        var parts=vehicleSlots[slot];
        int type=kind=="motorcycle"?0:kind=="bus"?2:1;
        var camera=cam.transform.position;
        float dx=x-camera.x,dz=z-camera.z,dy=Ground(x,z)-camera.y;
        float cutoff=type==0?85:type==1?140:260;
        var mesh=fleetGeometry[type,dx*dx+dz*dz+dy*dy<cutoff*cutoff?0:1];
        if(KitVehicle(parts,type,id,dx*dx+dz*dz+dy*dy<(type==0?30*30:type==1?42*42:70*70),
            SpeedColours?(speed<.1f?8:speed<5?9:10):-1))return car;
        var colour=liveries[SpeedColours?(speed<.1f?8:speed<5?9:10):(id&7)];
        if(parts.filter.sharedMesh!=mesh)parts.filter.sharedMesh=mesh;
        if(parts.renderer.sharedMaterial!=colour)parts.renderer.sharedMaterial=colour;
        return car;
    }

    public GameObject CreateRider(int paintIndex=0)
    {
        var rider=Node("Rider");
        if(HasKit)
        {
            rider.AddComponent<MeshFilter>().sharedMesh=bike.lods[0];
            rider.AddComponent<MeshRenderer>().sharedMaterials=riderSets[paintIndex&7,0];
            return rider;
        }
        rider.AddComponent<MeshFilter>().sharedMesh=fleetGeometry[0,0];
        rider.AddComponent<MeshRenderer>().sharedMaterial=liveries[paintIndex&7];
        return rider;
    }

    // Build each shared model once. Tessellation only increases near the camera.
    sealed class Coachwork
    {
        const int Coat=0,Tyre=1,Trim=2,Glass=3,Sky=4,Steel=5,Cream=6,Gold=7,
                  Red=8,Lamp=9,Denim=10,Ink=11,Seat=12,Pale=13,Blue=14,Iron=15;
        readonly List<Vector3> vertices=new();
        readonly List<int> indices=new();
        readonly List<Vector2> uvs=new();
        readonly bool near;
        readonly int[] sides={-1,1};
        public Coachwork(bool detail){near=detail;}

        public Mesh Build(int type)
        {
            if(type==0)Motorcycle();else if(type==1)Car();else Bus();
            var mesh=new Mesh{name="KTDT vehicle "+type+(near?" nearby":" distant")};
            mesh.SetVertices(vertices);mesh.SetUVs(0,uvs);mesh.SetTriangles(indices,0);
            mesh.RecalculateNormals();mesh.RecalculateTangents();mesh.RecalculateBounds();
            mesh.UploadMeshData(true);
            return mesh;
        }

        void Face(int c,Vector3 a,Vector3 b,Vector3 d,Vector3 e,Vector3 outward)
        {
            if(Vector3.Dot(Vector3.Cross(b-a,d-a),outward)<0) (b,e)=(e,b);
            int i=vertices.Count;
            vertices.Add(a);vertices.Add(b);vertices.Add(d);vertices.Add(e);
            for(int j=0;j<4;j++)uvs.Add(new Vector2((c+.5f+(j==1||j==2?.2f:-.2f))/16,j<2?.3f:.7f));
            indices.Add(i);indices.Add(i+1);indices.Add(i+2);
            indices.Add(i);indices.Add(i+2);indices.Add(i+3);
        }

        // Cross-sections are (z, base, shoulder, bottom half-width, top half-width).
        void Shell(int c,float x,params (float z,float floor,float high,float a,float b)[] rows)
        {
            Vector3[] last=null;
            foreach(var r in rows)
            {
                var p=new[]{new Vector3(x-r.a,r.floor,r.z),new Vector3(x+r.a,r.floor,r.z),
                            new Vector3(x+r.b,r.high,r.z),new Vector3(x-r.b,r.high,r.z)};
                if(last==null)Face(c,p[0],p[1],p[2],p[3],Vector3.forward);
                else
                {
                    Face(c,last[0],last[1],p[1],p[0],Vector3.down);
                    Face(c,last[1],last[2],p[2],p[1],Vector3.right);
                    Face(c,last[2],last[3],p[3],p[2],Vector3.up);
                    Face(c,last[3],last[0],p[0],p[3],Vector3.left);
                }
                last=p;
            }
            Face(c,last[0],last[1],last[2],last[3],Vector3.back);
        }

        void Box(int c,float x,float y,float z,float w,float h,float l)
        {
            float top=y+h*.5f,baseY=y-h*.5f,r=w*.5f;
            Shell(c,x,(z+l*.5f,baseY,top,r,r),(z-l*.5f,baseY,top,r,r));
        }

        void Rod(int c,Vector3 a,Vector3 b,float r,float end=-1,int n=6)
        {
            if(end<0)end=r;
            var axis=(b-a).normalized;
            var u=Vector3.Cross(axis,Mathf.Abs(axis.y)>.95f?Vector3.right:Vector3.up).normalized;
            var v=Vector3.Cross(axis,u);
            Vector3 before=u;
            for(int i=1;i<=n;i++)
            {
                float turn=i*2*Mathf.PI/n;
                var after=u*Mathf.Cos(turn)+v*Mathf.Sin(turn);
                var a0=a+before*r;var a1=a+after*r;
                var b0=b+before*end;var b1=b+after*end;
                Face(c,a0,a1,b1,b0,before+after);
                // Each cap is a triangle fan with one common centre.
                Cap(c,a,a1,a0);
                Cap(c,b,b0,b1);
                before=after;
            }
        }

        void Cap(int c,Vector3 centre,Vector3 a,Vector3 b)
        {
            int i=vertices.Count;
            vertices.Add(centre);vertices.Add(a);vertices.Add(b);
            uvs.Add(new Vector2((c+.5f)/16,.25f));
            uvs.Add(new Vector2((c+.25f)/16,.75f));
            uvs.Add(new Vector2((c+.75f)/16,.75f));
            indices.Add(i);indices.Add(i+1);indices.Add(i+2);
        }

        void Oval(int c,Vector3 p,float x,float y,float z)
        {
            int n=near?12:6,m=near?8:4;
            Vector3 Pole(int row,int col)
            {
                float theta=col*2*Mathf.PI/n,phi=(row/(float)m-.5f)*Mathf.PI;
                return p+new Vector3(x*Mathf.Cos(theta)*Mathf.Cos(phi),y*Mathf.Sin(phi),z*Mathf.Sin(theta)*Mathf.Cos(phi));
            }
            for(int j=0;j<m;j++)for(int i=0;i<n;i++)
            {
                var a=Pole(j,i);var b=Pole(j,i+1);var d=Pole(j+1,i+1);var e=Pole(j+1,i);
                if(j==0)Cap(c,a,e,d);
                else if(j==m-1)Cap(c,d,b,a);
                else Face(c,a,b,d,e,(a+b+d+e)*.25f-p);
            }
        }

        void Wheel(float x,float z,float r,float w,bool bike=false)
        {
            int n=near?16:8;
            void Disk(int c,float width,float radius)
            {
                Rod(c,new Vector3(x-width*.5f,r,z),new Vector3(x+width*.5f,r,z),radius,-1,n);
            }
            Disk(Tyre,w,r);
            if(!near)return;
            Disk(Steel,w+.007f,r*(bike?.74f:.62f));
            Disk(Trim,w+.012f,r*(bike?.67f:.51f));
            Disk(Iron,w+.019f,r*.24f);
            foreach(float side in sides)
            {
                if(!bike&&side*x<0)continue;
                for(int i=0;i<6;i++)
                {
                    float theta=i*Mathf.PI/3;
                    var vec=new Vector3(0,Mathf.Cos(theta),Mathf.Sin(theta));
                    var pos=new Vector3(x+side*(w*.5f+.009f),r,z);
                    Rod(Steel,pos+vec*(r*.18f),pos+vec*(r*(bike?.69f:.54f)),bike?.012f:.028f,-1,4);
                }
            }
        }

        void Motorcycle()
        {
            const float front=-.317f,rear=-1.68f;
            Wheel(0,front,.317f,.108f,true);
            Wheel(0,rear,.32f,.147f,true);
            // Single-cylinder commuter, saddle and rear rack.
            Shell(Coat,0,(-.545f,.60f,.78f,.095f,.11f),(-.74f,.43f,.89f,.13f,.175f),
                  (-1.14f,.41f,.79f,.115f,.145f),(-1.65f,.58f,.75f,.10f,.15f),(-1.89f,.69f,.765f,.07f,.105f));
            Shell(Tyre,0,(-.88f,.72f,.793f,.105f,.11f),(-1.23f,.72f,.81f,.14f,.15f),
                  (-1.48f,.735f,.875f,.15f,.15f),(-1.83f,.75f,.86f,.13f,.115f));
            Box(Iron,0,.476f,-.83f,.345f,.335f,.34f);
            Box(Red,0,.729f,-1.903f,.204f,.055f,.042f);
            Box(Lamp,0,.842f,-.382f,.18f,.144f,.075f);
            foreach(float side in sides)
            {
                Rod(Iron,new Vector3(.082f*side,.317f,front),new Vector3(.079f*side,1.01f,-.577f),.025f);
                Rod(Tyre,new Vector3(.11f*side,.32f,rear),new Vector3(.135f*side,.381f,-.97f),.042f);
            }
            // Head, jacket and seated anatomy are shared across the two silhouettes.
            Oval(Coat,new Vector3(0,1.16f,-1.092f),.224f,.337f,.177f);
            Box(Trim,0,1.417f,-1.024f,.19f,.187f,.183f);
            Oval(Cream,new Vector3(0,1.59f,-.987f),.161f,.172f,.182f);
            Oval(Glass,new Vector3(0,1.599f,-.903f),.16f,.098f,.128f);
            foreach(float side in sides)
            {
                var hip=new Vector3(side*.113f,.899f,-1.193f);
                var knee=new Vector3(side*.206f,.666f,-.827f);
                var ankle=new Vector3(side*.217f,.327f,-1.033f);
                var shoulder=new Vector3(side*.183f,1.342f,-1.045f);
                var elbow=new Vector3(side*.298f,1.102f,-.923f);
                var wrist=new Vector3(side*.29f,1.053f,-.624f);
                Rod(Denim,hip,knee,.115f,.087f);
                Rod(Denim,knee,ankle,.086f,.057f);
                Box(Tyre,side*.215f,.31f,-.978f,.125f,.112f,.25f);
                Rod(Coat,shoulder,elbow,.086f,.067f);
                Rod(Coat,elbow,wrist,.07f,.049f);
                Box(Trim,wrist.x,wrist.y,wrist.z,.101f,.092f,.119f);
                if(!near)continue;
                Rod(Steel,new Vector3(0,.981f,-.56f),wrist,.018f);
                Rod(Trim,new Vector3(side*.222f,1.038f,-.589f),new Vector3(side*.381f,1.218f,-.529f),.013f);
                Oval(Trim,new Vector3(side*.381f,1.218f,-.528f),.077f,.051f,.03f);
                Oval(Pale,new Vector3(side*.381f,1.218f,-.542f),.062f,.04f,.023f);
                Rod(Steel,new Vector3(side*.116f,.335f,rear),new Vector3(side*.128f,.714f,-1.41f),.023f);
                Box(Gold,side*.149f,.717f,-1.846f,.056f,.051f,.063f);
                Box(Gold,side*.156f,.846f,-.429f,.043f,.053f,.069f);
                Box(Iron,side*.214f,.236f,-1.024f,.151f,.024f,.074f);
                // Short retroreflective panels across the jacket shoulders.
                Rod(Pale,shoulder+new Vector3(0,-.063f,.036f),shoulder+new Vector3(0,-.092f,.045f),.09f);
            }
            if(!near)return;
            Rod(Steel,new Vector3(.184f,.263f,-1.1f),new Vector3(.184f,.41f,-1.91f),.047f,.068f,10);
            Box(Tyre,0,.602f,-1.892f,.15f,.168f,.031f);
            Box(Red,0,.614f,-1.911f,.149f,.072f,.014f);
            for(int i=0;i<6;i++)Box(Steel,0,.438f+i*.031f,-.813f,.361f,.013f,.318f);
            // Front mudguard follows the wheel instead of crossing the tyre.
            for(int k=0;k<10;k++)
            {
                Vector3 Arc(float a,float side)=>new Vector3(.078f*side,.317f+.355f*Mathf.Cos(a),front+.355f*Mathf.Sin(a));
                float t=-1.15f+k*.205f;
                Face(Coat,Arc(t,-1),Arc(t,1),Arc(t+.205f,1),Arc(t+.205f,-1),new Vector3(0,Mathf.Cos(t),Mathf.Sin(t)));
            }
            // Compact canvas backpack with contrasting flap and carry strap.
            Shell(Ink,0,(-1.164f,1.014f,1.379f,.14f,.148f),(-1.333f,1.041f,1.357f,.151f,.147f),
                  (-1.402f,1.09f,1.277f,.119f,.117f));
            Box(Blue,0,1.234f,-1.392f,.257f,.109f,.043f);
            Box(Pale,0,1.204f,-1.417f,.218f,.019f,.011f);
            Box(Gold,0,1.256f,-1.417f,.051f,.022f,.012f);
            Box(Trim,0,1.591f,-1.163f,.085f,.04f,.024f);
            Box(Red,0,1.527f,-1.154f,.128f,.019f,.024f);
        }

        void Car()
        {
            Shell(Coat,0,(-.03f,.235f,.619f,.656f,.733f),(-.23f,.204f,.738f,.80f,.833f),
                  (-1.13f,.184f,.863f,.823f,.871f),(-3.68f,.19f,.895f,.818f,.861f),
                  (-4.073f,.261f,.803f,.737f,.769f));
            Shell(Glass,0,(-1.078f,.807f,.846f,.826f,.826f),(-1.92f,.827f,1.414f,.841f,.657f),
                  (-3.13f,.851f,1.435f,.831f,.636f),(-3.74f,.852f,.889f,.797f,.776f));
            Shell(Coat,0,(-1.87f,1.369f,1.424f,.67f,.632f),(-2.13f,1.41f,1.494f,.686f,.612f),
                  (-3.118f,1.395f,1.476f,.68f,.624f),(-3.275f,1.324f,1.402f,.672f,.626f));
            Box(Trim,0,.416f,-.032f,.81f,.219f,.049f);
            Box(Trim,0,.283f,-4.037f,1.396f,.115f,.106f);
            foreach(float side in sides)
            {
                foreach(float z in new[]{-.778f,-3.335f})Wheel(.763f*side,z,.313f,.224f);
                Box(Lamp,side*.545f,.579f,-.057f,.311f,.111f,.106f);
                Box(Red,side*.576f,.672f,-4.053f,.311f,.18f,.076f);
                if(!near)continue;
                Rod(Coat,new Vector3(side*.831f,.842f,-1.082f),new Vector3(side*.655f,1.41f,-1.924f),.049f);
                Rod(Trim,new Vector3(side*.858f,.857f,-2.44f),new Vector3(side*.66f,1.424f,-2.48f),.052f);
                Rod(Coat,new Vector3(side*.796f,.872f,-3.685f),new Vector3(side*.642f,1.419f,-3.127f),.113f);
                Rod(Trim,new Vector3(side*.828f,.873f,-1.519f),new Vector3(side*.966f,.963f,-1.572f),.027f);
                Oval(Coat,new Vector3(side*.956f,.971f,-1.549f),.099f,.066f,.072f);
                Box(Sky,side*.952f,.971f,-1.606f,.146f,.077f,.014f);
                Box(Tyre,side*.822f,.213f,-2.043f,.063f,.085f,1.712f);
                foreach(float z in new[]{-2.23f,-3.166f}) Box(Steel,side*.866f,.762f,z,.023f,.034f,.158f);
                Box(Gold,side*.697f,.575f,-.073f,.053f,.108f,.092f);
                Box(Cream,side*.45f,.667f,-4.092f,.079f,.052f,.013f);
                for(int j=0;j<8;j++)
                {
                    float t=(j-4)*.36f;
                    foreach(float z in new[]{-.778f,-3.335f})
                    {
                        Vector3 Rim(float a)=>new Vector3(side*.868f,.32f+.337f*Mathf.Cos(a),z+.337f*Mathf.Sin(a));
                        Rod(Trim,Rim(t),Rim(t+.36f),.024f,-1,4);
                    }
                }
            }
            if(!near)return;
            Box(Steel,0,.568f,-.015f,.82f,.03f,.011f);
            Box(Tyre,0,.25f,-.022f,1.218f,.077f,.033f);
            Box(Ink,0,.59f,-4.071f,.509f,.177f,.019f);
            Box(Red,0,.56f,-4.087f,.353f,.118f,.019f);
            Box(Red,0,.409f,-.012f,.357f,.121f,.016f);
            for(int i=0;i<3;i++)Box(Iron,0,.469f+i*.026f,-.005f,.671f,.009f,.009f);
            Box(Trim,0,.846f,-1.133f,1.53f,.021f,.097f);
            Box(Red,0,1.378f,-3.279f,.352f,.028f,.025f);
        }

        void Bus()
        {
            // Urban coach with a light roof, coloured skirt and left-side folding doors.
            Shell(Coat,0,(-.05f,.351f,1.43f,1.066f,1.115f),(-.318f,.305f,1.452f,1.212f,1.226f),
                  (-9.754f,.309f,1.449f,1.216f,1.221f),(-9.956f,.393f,1.436f,1.134f,1.164f));
            Shell(Glass,0,(-.078f,1.358f,1.494f,1.112f,1.116f),(-.263f,1.375f,2.758f,1.214f,1.146f),
                  (-9.798f,1.39f,2.778f,1.204f,1.145f),(-9.922f,1.377f,2.734f,1.154f,1.109f));
            Shell(Cream,0,(-.189f,2.671f,2.872f,1.13f,1.07f),(-.42f,2.695f,3.071f,1.188f,1.032f),
                  (-9.669f,2.706f,3.066f,1.177f,1.03f),(-9.951f,2.717f,2.981f,1.135f,1.063f));
            Box(Trim,0,.497f,-.058f,2.184f,.204f,.112f);
            Box(Trim,0,.53f,-9.93f,2.171f,.188f,.132f);
            Box(Cream,0,1.217f,-.067f,2.205f,.268f,.075f);
            Box(Trim,0,2.697f,-.209f,1.752f,.306f,.119f);
            foreach(float side in sides)
            {
                foreach(float z in new[]{-2.102f,-7.957f})Wheel(side*1.072f,z,.458f,.339f);
                Box(Lamp,side*.804f,.788f,-.059f,.366f,.168f,.097f);
                Box(Red,side*.938f,.933f,-9.957f,.213f,.455f,.078f);
                Box(Cream,side*1.219f,1.237f,-5.02f,.038f,.324f,9.36f);
                Box(Gold,side*1.222f,.996f,-5.02f,.04f,.074f,9.36f);
                for(int j=0;j<=8;j++)
                {
                    float z=-.37f-1.157f*j;
                    Rod(j==0||j==8?Cream:Trim,new Vector3(1.224f*side,1.393f,z),
                        new Vector3(1.147f*side,2.781f,z),j==0||j==8?.079f:.047f,-1,4);
                }
                if(!near)continue;
                Box(Iron,1.191f*side,2.369f,-5.009f,.051f,.042f,9.331f);
                Box(Tyre,1.209f*side,.414f,-5.016f,.041f,.069f,4.594f);
                for(int j=0;j<8;j++)Box(Gold,side*1.229f,.756f,-.523f-1.25f*j,.049f,.065f,.105f);
                for(int j=0;j<6;j++)Box(Iron,side*1.229f,.65f+.047f*j,-9.129f,.051f,.021f,.83f);
                Rod(Iron,new Vector3(1.108f*side,2.655f,-.377f),new Vector3(1.505f*side,2.634f,-.096f),.038f);
                Box(Trim,1.487f*side,2.37f,-.124f,.188f,.535f,.109f);
                Box(Pale,1.487f*side,2.37f,-.188f,.153f,.5f,.024f);
                Box(Gold,side*1.02f,.793f,-.055f,.068f,.137f,.079f);
                for(int j=0;j<2;j++)Box(Lamp,side*.938f,.889f+.176f*j,-9.988f,.152f,.058f,.022f);
                Rod(Cream,new Vector3(1.099f*side,1.425f,-.057f),new Vector3(1.104f*side,2.81f,-.248f),.055f);
                Rod(Trim,new Vector3(side*.64f,1.45f,-.046f),new Vector3(side*.21f,1.536f,-.054f),.022f);
            }
            if(!near)return;
            for(int j=0;j<6;j++)Box(Trim,0,.65f+j*.067f,-.044f,1.094f,.043f,.073f);
            Box(Tyre,0,.78f,-9.959f,1.337f,.309f,.038f);
            Box(Gold,0,.79f,-9.982f,.425f,.165f,.017f);
            Box(Gold,0,.491f,-.019f,.434f,.182f,.029f);
            Box(Cream,0,1.406f,-9.968f,2.069f,.368f,.055f);
            Box(Trim,0,1.97f,-9.925f,.085f,1.094f,.052f);
            Rod(Trim,new Vector3(0,1.442f,-.049f),new Vector3(0,2.791f,-.231f),.031f);
            for(int j=0;j<9;j++)Box(Gold,(j-4)*.153f,2.697f,-.142f,.038f,.092f,.021f);
            foreach(float z in new[]{-.923f,-6.731f})
            {
                Box(Trim,-1.229f,1.48f,z,.052f,2.276f,.982f);
                foreach(float s in sides)
                {
                    Box(Sky,-1.263f,1.823f,z+s*.237f,.029f,1.433f,.382f);
                    Box(Steel,-1.278f,1.062f,z+s*.234f,.029f,.052f,.386f);
                }
                Box(Gold,-1.273f,.355f,z,.143f,.044f,.959f);
            }
            foreach(float z in new[]{-2.7f,-6.9f})
            {
                Box(Iron,0,3.101f,z,1.25f,.117f,.891f);
                Box(Cream,0,3.172f,z,1.299f,.059f,.944f);
            }
        }
    }
}
