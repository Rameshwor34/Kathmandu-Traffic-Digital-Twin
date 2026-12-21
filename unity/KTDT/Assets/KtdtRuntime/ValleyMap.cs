using UnityEngine;

namespace TrafficTwin.Client
{
    public sealed partial class ValleyExplorer
    {
        public bool MapOpen {get;private set;}
        public Shader mapShader;
        Material mapMaterial;
        RenderTexture mapTexture;
        readonly Vector4[] markers=new Vector4[64];
        bool queues;
        int placeZoom;
        Vector2 placeFocus;
        Rect paintedRegion;
        int paintedFrame=-1;
        public void ToggleQueues()
        {
            if(!MapOpen || replay.controller!="regional") return;
            queues=!queues;
            paintedFrame=-1;
            if(!queues)
            {
                zoom=placeZoom;
                mapFocus=placeFocus;
                return;
            }
            placeZoom=zoom;
            placeFocus=mapFocus;
            Vector2 low=bounds.max, high=bounds.min;
            for(int id=0;id<PointCount;id++)
                if(Point(id,out var p)) { low=Vector2.Min(low,p); high=Vector2.Max(high,p); }
            if(low.x>high.x) return;
            mapFocus=(low+high)*.5f;
            zoom=0;
            while(zoom<4)
            {
                var next=MapRegion(zoom+1,mapFocus);
                var margin=next.size*.045f;
                if(!next.Contains(low-margin) || !next.Contains(high+margin)) break;
                zoom++;
            }
        }

        bool Point(int id,out Vector2 pos)
        {
            if(!queues) { pos=Targets[Pins[id]]; return true; }
            bool valid=Traffic.SignalLocation(id,out var p);
            pos=new Vector2(p.x,p.z);
            return valid;
        }
        int PointCount => queues ? Mathf.Min(markers.Length,replay.SignalCount) : Pins.Length;

        void OnDestroy()
        {
            Destroy(mapMaterial);
            if(mapTexture) { mapTexture.Release(); Destroy(mapTexture); }
        }

        RenderTexture Paint(Rect region,int width,int height)
        {
            if(!mapMaterial) mapMaterial=new Material(mapShader);
            if(!mapTexture || mapTexture.width!=width || mapTexture.height!=height)
            {
                if(mapTexture) { mapTexture.Release(); Destroy(mapTexture); }
                mapTexture=new RenderTexture(width,height,0);
            }
            else if(mapTexture.IsCreated() && paintedRegion==region && paintedFrame==replay.Current)
                return mapTexture;
            paintedRegion=region;
            paintedFrame=replay.Current;
            var offset=Rect.PointToNormalized(bounds,region.min);
            mapMaterial.SetVector("_Region",new Vector4(offset.x,offset.y,region.width/bounds.width,region.height/bounds.height));
            mapMaterial.SetVector("_Size",new Vector4(width,height,0,0));
            Vector2 Pixel(Vector2 pos) => (pos-region.min)/region.size*new Vector2(width,height);
            int count=0;
            for(int id=0;id<PointCount;id++)
            {
                if(!Point(id,out var pos) || !region.Contains(pos)) continue;
                var p=Pixel(pos);
                markers[count++]=new Vector4(p.x,p.y,queues ? replay.Halted(replay.Current,id) : 0,0);
            }
            mapMaterial.SetInt("_ShowQueues",queues ? 1 : 0);
            mapMaterial.SetVectorArray("_Pins",markers);
            mapMaterial.SetInt("_PinCount",count);
            var cam=Pixel(new Vector2(transform.position.x,transform.position.z));
            float angle=yaw*Mathf.Deg2Rad;
            mapMaterial.SetVector("_CameraMarker",new Vector4(cam.x,cam.y,Mathf.Sin(angle),Mathf.Cos(angle)));
            var old=RenderTexture.active;
            Graphics.Blit(nature.world.Imagery,mapTexture,mapMaterial);
            RenderTexture.active=old;
            return mapTexture;
        }

        internal void CaptureMap(string path)
        {
            var previous=RenderTexture.active;
            var image=new Texture2D(1008,912,TextureFormat.RGB24,false);
            try
            {
                var region=MapRegion(zoom,mapFocus);
                RenderTexture.active=Paint(region,image.width,image.height);
                image.ReadPixels(new Rect(0,0,image.width,image.height),0,0);
                image.Apply();
                var pixels=image.GetPixels32();
                int mint=0,orange=0,red=0;
                foreach(var c in pixels)
                {
                    if(c.g>235 && c.b>190 && c.r<125) mint++;
                    if(c.r>245 && c.g>130 && c.g<160 && c.b<55) orange++;
                    if(c.r>245 && c.g<75 && c.b>85 && c.b<110) red++;
                }
                if(queues ? red<40 : mint<150 || orange<50) throw new System.IO.InvalidDataException("Map markers missing");
                System.IO.File.WriteAllBytes(path,image.EncodeToPNG());
                Debug.Log("KTDT satellite map rendered");
            }
            finally
            {
                RenderTexture.active=previous;
                Destroy(image);
            }
        }

        int zoom;
        Vector2 mapFocus;
        static readonly int[] Pins={1,2,3,4,5,8,10,11,12,14,15,16,17,18};
        static readonly Color Ink=new Color(.025f,.062f,.09f,.96f);

        public void ToggleMap()
        {
            MapOpen=!MapOpen;
            queues=false;
            paintedFrame=-1;
            zoom=0;
            mapFocus=new Vector2(transform.position.x,transform.position.z);
        }

        public Rect MapRegion(int level,Vector2 focus)
        {
            var size=bounds.size/(1<<Mathf.Clamp(level,0,4));
            var corner=focus-size*.5f;
            return new Rect(Mathf.Clamp(corner.x,bounds.xMin,bounds.xMax-size.x),
                            Mathf.Clamp(corner.y,bounds.yMin,bounds.yMax-size.y),size.x,size.y);
        }

        public static Vector2 Locate(Rect region,Vector2 uv) =>
            new Vector2(region.xMin+region.width*uv.x,region.yMax-region.height*uv.y);

        public void FlyToMap(Vector2 destination)
        {
            SelectedSignal=-1;
            MapOpen=false;
            walking=false;
            Traffic.Release();
            pitch=82;
            yaw=0;
            transform.rotation=Quaternion.Euler(pitch,yaw,0);
            MoveTo(new Vector3(destination.x,nature.world.Height(destination.x,destination.y)+260,destination.y));
        }

        static void Block(Rect rect,Color tint)
        {
            GUI.color=tint;
            GUI.DrawTexture(rect,Texture2D.whiteTexture);
            GUI.color=Color.white;
        }

        void Map(float w,float h)
        {
            float height=Mathf.Min(h-160,(w-60)*bounds.height/bounds.width);
            if(height<80) return;
            float width=height*bounds.width/bounds.height;
            var rect=new Rect((w-width)*.5f,109,width,height);
            Block(new Rect(0,73,w,h-105),new Color(.01f,.03f,.05f,.68f));
            Block(new Rect(rect.x-4,rect.y-34,width+8,height+38),Ink);
            GUI.Label(new Rect(rect.x+7,rect.y-30,width-12,25),queues ?
                $"SUMO {replay.Timestamp:F0} s   •   Halted    Blue 0    Yellow 1–5    Red 6+    |    ← → Step   K Places" :
                $"N ↑   {(1<<zoom)}×     Wheel to zoom    •    Click to fly    •    M to close"+(replay.controller=="regional" ? "    •    K Queues" : ""),caption);
            Rect region=MapRegion(zoom,mapFocus);
            if(Event.current.type==EventType.Repaint)
                GUI.DrawTexture(rect,Paint(region,Mathf.RoundToInt(width),Mathf.RoundToInt(height)));
            var e=Event.current;
            bool inside=rect.Contains(e.mousePosition);
            var mouse=Locate(region,Rect.PointToNormalized(rect,e.mousePosition));
            if(inside && e.type==EventType.ScrollWheel)
            {
                int next=Mathf.Clamp(zoom+(e.delta.y<0 ? 1 : -1),0,4);
                if(next!=zoom)
                {
                    mapFocus=mouse+(region.center-mouse)*Mathf.Pow(2,zoom-next);
                    zoom=next;
                }
                e.Use();
            }
            Vector2 Pixel(Vector2 pos)
            {
                var uv=Rect.PointToNormalized(region,pos);
                return Rect.NormalizedToPoint(rect,new Vector2(uv.x,1-uv.y));
            }
            int hover=-1;
            float nearest=11*11;
            for(int id=0;id<PointCount;id++)
            {
                if(!Point(id,out var pos) || !region.Contains(pos)) continue;
                var p=Pixel(pos);
                float d=(p-e.mousePosition).sqrMagnitude;
                if(d<nearest) { hover=id; nearest=d; }
            }
            if(!inside) return;
            var label=new Rect(Mathf.Min(rect.xMax-190,e.mousePosition.x+14),
                               Mathf.Min(rect.yMax-26,e.mousePosition.y+12),190,26);
            Block(label,Ink);
            label.x+=6;
            GUI.Label(label,hover<0 ? $"{334488.94+mouse.x:F0} E   {3066643.29+mouse.y:F0} N" :
                queues ? $"{replay.SignalName(hover)}   •   {replay.Halted(replay.Current,hover)} halted" : Places[Pins[hover]],caption);
            if(e.type==EventType.MouseDown && e.button==0)
            {
                if(hover<0) FlyToMap(mouse);
                else if(queues) CentreSignal(hover);
                else Visit(Pins[hover]);
                e.Use();
            }
        }
    }
}
