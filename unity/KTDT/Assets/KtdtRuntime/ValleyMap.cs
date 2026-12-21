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
        readonly Vector4[] routePixels=new Vector4[128];
        Vector2[] route;
        bool RouteOpen => MapOpen && Touring && !queues && route!=null;

        void FitRoute()
        {
            route=replay.TourPath(Traffic.Tracking);
            if(route.Length>routePixels.Length) { route=null; return; }
            var low=route[0];
            var high=low;
            foreach(var point in route)
            {
                low=Vector2.Min(low,point);
                high=Vector2.Max(high,point);
            }
            mapFocus=(low+high)*.5f;
            zoom=4;
            while(zoom>0 && !MapRegion(zoom,mapFocus).Contains(low)) zoom--;
            paintedFrame=-1;
            ResetPointer();
        }

        public void CycleMapTour()
        {
            if(!RouteOpen) return;
            NextTour();
            FitRoute();
        }

        int RouteSample(Vector2 mouse,float radius)
        {
            int best=-1;
            float limit=radius*radius;
            for(int i=0;i<route.Length;i++)
            {
                float d=(route[i]-mouse).sqrMagnitude;
                if(d<limit || (best>=0 && d==limit && Mathf.Abs(i-replay.Current)<Mathf.Abs(best-replay.Current)))
                { limit=d; best=i; }
            }
            return best;
        }

        void SeekRoute(int sample)
        {
            MapOpen=false;
            StepFrame(sample-replay.Current);
        }

        public void CheckRoute()
        {
            if(!RouteOpen) throw new System.IO.InvalidDataException("Tour map unavailable");
            var region=MapRegion(zoom,mapFocus);
            foreach(var point in route)
                if(!region.Contains(point)) throw new System.IO.InvalidDataException("Tour outside map");
            int sample=RouteSample(route[35],.5f);
            if(sample<0) throw new System.IO.InvalidDataException("Route hit test");
            string id=Traffic.Tracking;
            SeekRoute(sample);
            if(!Touring || MapOpen || !paused || replay.Current!=sample || id!=Traffic.Tracking)
                throw new System.IO.InvalidDataException("Tour seek failed");
            Debug.Log("KTDT route seek verified");
        }
        readonly int[] hits=new int[64];
        readonly float[] distances=new float[64];
        int hitCount,choice;
        bool panning;
        Vector2 anchor,panStart;

        void ResetPointer()
        {
            hitCount=choice=0;
            panning=false;
        }

        static Vector2 Project(Rect region,Rect panel,Vector2 pos)
        {
            var uv=Rect.PointToNormalized(region,pos);
            return Rect.NormalizedToPoint(panel,new Vector2(uv.x,1-uv.y));
        }

        int Pick(Rect region,Rect panel,Vector2 pointer,bool cycle)
        {
            int previous=hitCount>0 ? hits[choice] : -1;
            hitCount=0;
            for(int id=0;id<PointCount;id++)
            {
                if(!Point(id,out var pos) || !region.Contains(pos)) continue;
                float d=(Project(region,panel,pos)-pointer).sqrMagnitude;
                if(d>=121) continue;
                int k=hitCount++;
                while(k>0 && distances[k-1]>d)
                {
                    hits[k]=hits[k-1];
                    distances[k]=distances[k-1];
                    k--;
                }
                hits[k]=id;
                distances[k]=d;
            }
            choice=0;
            if(hitCount==0) return -1;
            if((pointer-anchor).sqrMagnitude<=9)
            {
                for(int i=0;i<hitCount;i++) if(hits[i]==previous) choice=i;
            }
            else anchor=pointer;
            if(cycle) { choice=(choice+1)%hitCount; anchor=pointer; }
            return hits[choice];
        }

        static Vector2 Pan(Vector2 start,Vector2 delta,Vector2 size) =>
            start+new Vector2(-delta.x,delta.y)*size;

        internal void CheckMapSelection()
        {
            var region=MapRegion(zoom,mapFocus);
            var panel=new Rect(100,109,560,507);
            int grouped=0;
            for(int id=0;id<PointCount;id++)
            {
                if(!Point(id,out var pos) || !region.Contains(pos))
                    throw new System.IO.InvalidDataException("Signal outside fitted map");
                var pointer=Project(region,panel,pos);
                ResetPointer();
                int first=Pick(region,panel,pointer,false);
                if(hitCount>1) grouped++;
                ulong seen=0;
                for(int i=0;i<hitCount;i++) seen|=1UL<<Pick(region,panel,pointer,true);
                if((seen & (1UL<<id))==0 || Pick(region,panel,pointer,false)!=first)
                    throw new System.IO.InvalidDataException("Cannot cycle map selection");
            }
            ResetPointer();
            var delta=new Vector2(.1f,-.15f);
            var before=MapRegion(3,bounds.center);
            var after=MapRegion(3,Pan(before.center,delta,before.size));
            if(grouped==0 || Vector2.Distance(before.center,Locate(after,Vector2.one*.5f+delta))>.02f)
                throw new System.IO.InvalidDataException("Map interaction check failed");
            Debug.Log($"KTDT map selection verified {PointCount} signals, {grouped} with neighbours");
        }
        public void ToggleQueues()
        {
            if(!MapOpen || replay.controller!="regional") return;
            queues=!queues;
            ResetPointer();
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
            mapMaterial.SetInt("_RouteCount",RouteOpen ? route.Length : 0);
            mapMaterial.SetVectorArray("_Pins",markers);
            mapMaterial.SetInt("_PinCount",count);
            var cam=Pixel(new Vector2(transform.position.x,transform.position.z));
            float angle=yaw*Mathf.Deg2Rad;
            if(RouteOpen)
            {
                for(int i=0;i<route.Length;i++)
                {
                    var p=Pixel(route[i]);
                    routePixels[i]=new Vector4(p.x,p.y,0,0);
                }
                mapMaterial.SetVectorArray("_Route",routePixels);
                mapMaterial.SetInt("_Progress",replay.Current);
                cam=Pixel(route[replay.Current]);
                angle=Traffic.TrackedHeading*Mathf.Deg2Rad;
            }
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
                int mint=0,orange=0,red=0,cyan=0,gold=0;
                foreach(var c in pixels)
                {
                    if(c.g>235 && c.b>190 && c.r<125) mint++;
                    if(c.r>245 && c.g>130 && c.g<160 && c.b<55) orange++;
                    if(c.r>245 && c.g<75 && c.b>85 && c.b<110) red++;
                    if(c.r<45 && c.g>215 && c.b>245) cyan++;
                    if(c.r>245 && c.g>195 && c.g<220 && c.b<50) gold++;
                }
                if(RouteOpen)
                {
                    if(cyan<80 || gold<80 || orange<50) throw new System.IO.InvalidDataException("Missing tour line");
                    Debug.Log($"KTDT route map rendered {cyan} travelled, {gold} remaining pixels");
                }
                else if(queues ? red<40 : mint<150 || orange<50) throw new System.IO.InvalidDataException("Map markers missing");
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
        static readonly int[] Pins={1,2,3,4,5,8,10,11,12,14,15,16,17,18,19,20,21,22,23,24,25,26,27};
        static readonly Color Ink=new Color(.025f,.062f,.09f,.96f);

        public void ToggleMap()
        {
            MapOpen=!MapOpen;
            ResetPointer();
            queues=false;
            paintedFrame=-1;
            zoom=0;
            mapFocus=new Vector2(transform.position.x,transform.position.z);
            route=null;
            if(MapOpen && Touring) FitRoute();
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
                $"SUMO {replay.Timestamp:F0} s    Blue 0   Yellow 1–5   Red 6+    Right drag to pan   K Places" :
                RouteOpen ? $"Tour {replay.Current} s    Cyan travelled    Gold ahead    Click path to seek    X Next   M Close" :
                $"N ↑   {(1<<zoom)}×    Wheel zoom    Right drag to pan    Click to fly    M Close"+(replay.controller=="regional" ? "    K Queues" : ""),caption);
            Rect region=MapRegion(zoom,mapFocus);
            if(Event.current.type==EventType.Repaint)
                GUI.DrawTexture(rect,Paint(region,Mathf.RoundToInt(width),Mathf.RoundToInt(height)));
            var e=Event.current;
            bool inside=rect.Contains(e.mousePosition);
            var mouse=Locate(region,Rect.PointToNormalized(rect,e.mousePosition));
            if(inside && e.type==EventType.MouseDown && e.button==1)
            {
                ResetPointer();
                panning=true;
                panStart=e.mousePosition;
                mapFocus=region.center;
                e.Use();
            }
            if(panning && e.type==EventType.MouseDrag && e.button==1)
            {
                mapFocus=Pan(mapFocus,(e.mousePosition-panStart)/rect.size,region.size);
                mapFocus=MapRegion(zoom,mapFocus).center;
                panStart=e.mousePosition;
                e.Use();
            }
            if(panning && e.type==EventType.MouseUp && e.button==1)
            {
                panning=false;
                e.Use();
            }
            if(panning || !inside) return;
            if(e.type==EventType.ScrollWheel)
            {
                int next=Mathf.Clamp(zoom+(e.delta.y<0 ? 1 : -1),0,4);
                if(next!=zoom)
                {
                    mapFocus=mouse+(region.center-mouse)*Mathf.Pow(2,zoom-next);
                    zoom=next;
                    ResetPointer();
                }
                e.Use();
            }
            bool cycle=e.type==EventType.KeyDown && e.keyCode==KeyCode.Tab;
            int hover=Pick(region,rect,e.mousePosition,cycle);
            int sample=RouteOpen && hover<0 ? RouteSample(mouse,region.width*9/width) : -1;
            if(cycle) e.Use();
            string prefix=hitCount>1 ? $"Tab {choice+1}/{hitCount}    " : "";
            string nearby=zoom>=3 && hover<0 && sample<0 ? NearbyRoad(mouse) : null;
            float span=Mathf.Min(width,nearby!=null ? 380 : hitCount>1 ? 325 : 230);
            var label=new Rect(Mathf.Min(rect.xMax-span,e.mousePosition.x+14),
                               Mathf.Min(rect.yMax-26,e.mousePosition.y+12),span,26);
            Block(label,Ink);
            label.x+=6;
            GUI.Label(label,sample>=0 ? $"Pause at {sample} s" : nearby!=null ? $"Near {nearby}" : hover<0 ? $"{334488.94+mouse.x:F0} E   {3066643.29+mouse.y:F0} N" :
                prefix+(queues ? $"{replay.SignalName(hover)}   •   {replay.Halted(replay.Current,hover)} halted" : Places[Pins[hover]]),caption);
            if(e.type==EventType.MouseDown && e.button==0)
            {
                if(sample>=0) SeekRoute(sample);
                else if(hover<0) FlyToMap(mouse);
                else if(queues) CentreSignal(hover);
                else Visit(Pins[hover]);
                e.Use();
            }
        }
    }
}
