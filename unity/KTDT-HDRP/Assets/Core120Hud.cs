using UnityEngine;
using System;
using Trip=Core120Navigation.Trip;

public sealed partial class Core120World
{
    static readonly Color ink=new(.039f,.085f,.113f,.94f), pale=new(.72f,.8f,.81f),
        mint=new(.45f,.94f,.8f), ember=new(1,.73f,.35f), paper=new(.96f,.96f,.91f);
    GUIStyle type,entry;
    static string DistanceLabel(float m)=>m<1000?Mathf.RoundToInt(m)+" m":(m*.001f).ToString("F2")+" km";
    static void Fill(Rect box,Color tone,int radius=0)
    {
        if(Event.current.type!=EventType.Repaint)return;
        GUI.DrawTexture(box,Texture2D.whiteTexture,ScaleMode.StretchToFill,true,0,tone,0,radius);
    }
    void Caption(Rect box,string message,Color tone,int size=14,bool bold=false,TextAnchor align=TextAnchor.MiddleLeft)
    {
        type.alignment=align;type.fontSize=size;type.fontStyle=bold?FontStyle.Bold:FontStyle.Normal;
        type.normal.textColor=tone;
        GUI.Label(box,message,type);
    }
    bool ActionButton(Rect box,string message,bool active=false)
    {
        bool hover=box.Contains(Event.current.mousePosition);
        Fill(box,active?mint:hover?new Color(.2f,.33f,.35f):new Color(.135f,.22f,.25f),6);
        Caption(box,message,active?ink:paper,14,true,TextAnchor.MiddleCenter);
        return GUI.Button(box,GUIContent.none,GUIStyle.none);
    }
    static Vector2 Locator(Rect frame,Vector2 point)
        =>new Vector2(frame.x+(point.x-West)/12000*frame.width,frame.y+(North-point.y)/10080*frame.height);
    static void Stroke(Vector2 a,Vector2 b,Color color,float width)
    {
        if(Event.current.type!=EventType.Repaint)return;
        var v=b-a;
        if(v.sqrMagnitude<.01f)return;
        var before=GUI.matrix;
        // Rotate in the logical map space before applying the screen DPI scale.
        // RotateAroundPivot uses screen-space pivots under a scaled GUI.matrix.
        try
        {
            GUI.matrix=before*Matrix4x4.TRS(a,Quaternion.Euler(0,0,Mathf.Atan2(v.y,v.x)*Mathf.Rad2Deg),Vector3.one);
            Fill(new Rect(-width/2,-width/2,v.magnitude+width,width),color);
        }
        finally{GUI.matrix=before;}
    }
    static void Dot(Vector2 point,float size,Color color)
    {
        Fill(new Rect(point.x-size/2,point.y-size/2,size,size),color,Mathf.CeilToInt(size*.5f));
    }
    static void PathLine(Rect frame,Trip trip,Color color,int weight)
    {
        if(trip==null||Event.current.type!=EventType.Repaint)return;
        Vector2 prior=Locator(frame,trip.points[0]);
        for(int j=1;j<trip.points.Count;j++)
        {
            var now=Locator(frame,trip.points[j]);
            if((now-prior).sqrMagnitude<4&&j!=trip.points.Count-1)continue;
            Stroke(prior,now,color,weight);prior=now;
        }
    }
    void Atlas(float w,float h)
    {
        Fill(new Rect(0,0,w,h),new Color(.025f,.066f,.083f,.97f));
        Caption(new Rect(28,17,250,20),"K T D T    /    K A T H M A N D U",mint,12,true);
        Caption(new Rect(26,40,440,40),"Explore the valley",paper,30,true);
        if(ActionButton(new Rect(w-132,24,106,36),"Close   Tab")){Guide(false);return;}
        float left=Mathf.Clamp(w*.31f,324,395);
        var input=new Rect(26,97,left-42,43);
        Fill(input,new Color(.12f,.2f,.225f),6);
        input.width-=42;
        string value=GUI.TextField(input,search,60,entry);
        if(value!=search){Filter(value);if(resultIds.Count>0&&chosen!=resultIds[0])SelectStop(resultIds[0]);}
        if(search.Length==0)Caption(new Rect(40,97,left-83,43),"Search a place or street",pale);
        if(search.Length!=0&&ActionButton(new Rect(left-54,102,33,32),"×"))Filter("");
        Caption(new Rect(28,149,left-30,24),search==""?"PLACES   /   "+Places.Length+" INDEXED LOCATIONS":resultIds.Count+" MATCHES",mint,11,true);
        var viewport=new Rect(24,182,left-31,h-243);
        scroll=GUI.BeginScrollView(viewport,scroll,new Rect(0,0,viewport.width-19,resultIds.Count*52));
        int first=Mathf.Max(0,(int)(scroll.y/52));
        int lastVisible=Mathf.Min(resultIds.Count,first+(int)(viewport.height/52)+2);
        for(int j=first;j<lastVisible;j++)
        {
            int id=resultIds[j];var site=Places[id];
            var row=new Rect(0,j*52,viewport.width-20,50);
            if(id==chosen||row.Contains(Event.current.mousePosition))
                Fill(row,id==chosen?new Color(.115f,.27f,.28f):new Color(.09f,.16f,.19f),6);
            Caption(new Rect(12,row.y+3,row.width-19,24),site.name,id==chosen?mint:paper,16,true);
            Caption(new Rect(12,row.y+25,row.width-19,21),site.category+"    /    "+DistanceLabel((site.Centre-startPos).magnitude)+" away",pale,12);
            if(GUI.Button(row,GUIContent.none,GUIStyle.none))SelectStop(id);
        }
        GUI.EndScrollView();
        if(resultIds.Count==0)Caption(viewport,"No match. Try Patan or Thamel.",paper,15,false,TextAnchor.UpperLeft);
        Caption(new Rect(26,h-47,left-32,24),bookmarks.Count+" visited this session",pale,13);
        float side=Mathf.Min(w-left-48,(h-236)/.84f);
        var map=new Rect(left+16+(w-left-46-side)/2,80,side,side*.84f);
        GUI.DrawTexture(map,mapArt);
        bool matched=resultIds.Count>0;
        if(matched){PathLine(map,plan,ink,6);PathLine(map,plan,mint,3);}
        int nearId=-1;float nearest=17*17;
        for(int i=0;i<Places.Length;i++)
        {
            if(Places[i].category=="Street"&&i!=chosen)continue;
            var pt=Locator(map,Places[i].Centre);
            float dist=(pt-Event.current.mousePosition).sqrMagnitude;
            if(dist<nearest){nearId=i;nearest=dist;}
            Dot(pt,7,ink);Dot(pt,4,bookmarks.Contains(i)?mint:paper);
        }
        Dot(Locator(map,startPos),14,ink);Dot(Locator(map,startPos),10,mint);
        if(matched)
        {
            var dest=Locator(map,Places[chosen].Centre);
            Dot(dest,18,ink);Dot(dest,13,ember);Dot(dest,5,ink);
        }
        if(nearId!=-1)
        {
            Vector2 point=Locator(map,Places[nearId].Centre);
            var tip=new Rect(Mathf.Clamp(point.x-90,map.x,map.xMax-190),Mathf.Max(map.y,point.y-43),190,29);
            Fill(tip,ink,6);Caption(tip,Places[nearId].name,ember,13,true,TextAnchor.MiddleCenter);
        }
        if(GUI.Button(map,GUIContent.none,GUIStyle.none))
        {
            Filter("");
            if(nearId>=0)SelectStop(nearId);
            else
            {
                Vector2 mouse=Event.current.mousePosition;
                float best=float.MaxValue;
                for(int i=0;i<Places.Length;i++)
                {
                    float d=(Locator(map,Places[i].Centre)-mouse).sqrMagnitude;
                    if(d<best){best=d;nearId=i;}
                }
                SelectStop(nearId);
            }
        }
        Caption(new Rect(map.x+10,map.y+6,75,22),"N   ↑",paper,13,true);
        Caption(new Rect(map.x+6,map.yMax-25,map.width-12,23),"© OpenStreetMap contributors   /   SUMO   /   simulation use only",paper,11,false,TextAnchor.MiddleRight);
        float x=left+23,y=h-149;
        if(resultIds.Count==0)
        {
            Caption(new Rect(x,y,w-x-25,34),"Change your search or select a point on the map.",pale,18);
            return;
        }
        Caption(new Rect(x,y,w-x-25,34),Places[chosen].name,ember,23,true);
        Caption(new Rect(x,y+35,w-x-24,24),"Guided route    "+DistanceLabel(plan.Length)+"     /     Stop "+DistanceLabel(plan.endGap)+" from pin     /     Starts "+DistanceLabel(plan.startGap)+" from view",pale,13);
        if(ActionButton(new Rect(x,y+70,145,42),"Go to place")){Visit(chosen);return;}
        if(plan.Length>=5&&ActionButton(new Rect(x+156,y+70,157,42),"Ride route",true)){StartRide();return;}
        if(ActionButton(new Rect(x+328,y+70,93,42),"Morning"))Hour(8);
        if(ActionButton(new Rect(x+431,y+70,93,42),"Noon"))Hour(12);
        if(ActionButton(new Rect(x+534,y+70,93,42),"Late sun"))Hour(16.65f);
        if(ActionButton(new Rect(x+637,y+70,93,42),"Evening"))Hour(18);
        Caption(new Rect(x,y+115,w-x-15,25),"Select a pin or a street. Guided rides use the nearest connected model lane.",pale,12);
    }
    void DrawGuide()
    {
        if(type==null)
        {
            type=new GUIStyle(GUI.skin.label){clipping=TextClipping.Clip,wordWrap=false,padding=new RectOffset(0,0,0,0)};
            entry=new GUIStyle(GUI.skin.textField){fontSize=16,padding=new RectOffset(14,4,0,0),alignment=TextAnchor.MiddleLeft};
            entry.normal.background=entry.hover.background=entry.focused.background=null;
            entry.normal.textColor=entry.hover.textColor=entry.focused.textColor=paper;
        }
        float factor=Mathf.Min(Screen.width/1100f,Screen.height/700f);
        float w=Screen.width/factor,h=Screen.height/factor;
        var previous=GUI.matrix;
        GUI.matrix=Matrix4x4.Scale(new Vector3(factor,factor,1));
        try
        {
            if(photoMode){PhotoHud(w,h);return;}
            if(mapOpen){Atlas(w,h);return;}
            Vector3 pos=cam.transform.position;
            Fill(new Rect(18,18,324,78),ink,10);
            Caption(new Rect(34,26,302,23),Riding?(walking?"K T D T    /    ON FOOT":manual?"K T D T    /    FREE RIDE":"K T D T    /    GUIDED RIDE"):currentPatch<0?"K T D T    /    KATHMANDU":"K T D T    /    AERIAL SURVEY",mint,12,true);
            Caption(new Rect(34,50,296,32),Riding?Places[activeDestination].name:currentPatch<0?
                "Valley explorer":currentPatch==0?"Chakupat   /   March 2026":"Dallu   /   November 2020",paper,21,true);
            if(network!=null&&ActionButton(new Rect(w-205,18,187,42),"Map & places    Tab",true))Guide(true);
            if(!Riding&&currentPatch<0&&stops!=null&&ActionButton(new Rect(w-205,69,187,40),"Street photos    F9"))SelectPhoto(photoIndex);
            if(Riding)
            {
                var nextCue=itinerary.cues[cue];
                if(!manual)
                {
                    Fill(new Rect(18,h-204,359,36),ink,8);
                    Caption(new Rect(30,h-201,336,30),stopTrial==0?"J    Precision ride   /   Three stops":TrialLabel(),mint,14,true);
                }
                Fill(new Rect(w-205,242,187,33),ink,6);
                Caption(new Rect(w-200,243,177,30),Responsive?(CrossingHolds>0?"B   Crossing   "+CrossingHolds:"B   Local yielding   "+Yielding):"B   Original replay",mint,13,true,TextAnchor.MiddleCenter);
                Fill(new Rect(18,h-162,359,125),ink,10);
                Caption(new Rect(34,h-153,180,33),walking?"On foot":Mathf.RoundToInt(Mathf.Abs(Pace)*3.6f)+" km/h",paper,25,true);
                Caption(new Rect(200,h-152,161,30),manual?"FREE EXPLORE":finished?"ARRIVED":cruise?"AUTO PACE":"MANUAL PACE",mint,12,true,TextAnchor.MiddleRight);
                Caption(new Rect(34,h-114,325,23),manual?(walking?"E   Return to motorcycle":"F   Route from here     E   Walk"):nextCue.text+"   ·   "+DistanceLabel(Mathf.Max(0,nextCue.at-Travelled)),ember,16,true);
                Caption(new Rect(34,h-87,320,22),manual?(walking?"WASD move   /   Right drag to look":"W / S pace   ·   A / D steer   ·   Space brake"):DistanceLabel(itinerary.Length-Travelled)+" left   /   "+DistanceLabel(itinerary.endGap)+" from stop to pin",pale,13);
                if(!manual){Fill(new Rect(34,h-53,326,4),pale);Fill(new Rect(34,h-53,326*Travelled/itinerary.Length,4),mint);}
                if(!walking&&ActionButton(new Rect(w-205,70,187,35),"View    V"))CameraMode((GuidedView+1)%3);
                if(!walking&&ActionButton(new Rect(w-205,156,187,35),manual?"Rejoin route    F":"Free ride    F"))ManualControl();
                if(ActionButton(new Rect(w-205,199,187,35),walking?"Return to bike    E":"Walk    E"))Walk();
                if(ActionButton(new Rect(w-205,113,187,35),"Leave ride    Esc"))LeaveJourney();
                var mini=new Rect(w-213,h-201,195,164);
                GUI.DrawTexture(mini,mapArt);if(!manual)PathLine(mini,itinerary,mint,2);
                Dot(Locator(mini,Places[activeDestination].Centre),8,ember);
                Dot(Locator(mini,RiderPosition),11,ink);Dot(Locator(mini,RiderPosition),7,paper);
            }
            ExploreHud(w,h,factor);
            if(readout>Time.realtimeSinceStartup)
            {
                Fill(new Rect(w/2-200,109,400,37),ink,7);
                Caption(new Rect(w/2-195,109,390,37),recent,paper,14,true,TextAnchor.MiddleCenter);
            }
            if(metric)
            {
                Fill(new Rect(18,109,473,206),ink,8);
                Caption(new Rect(32,118,446,24),$"UTM 45N   {pos.x+334488.94:F1} E   {pos.z+3066643.29:F1} N   /   {Resident} tiles",mint,14,true);
                Caption(new Rect(32,144,445,24),status+"   /   "+(automatic?"Adaptive "+quality+"%":"Native"),paper,13);
                Caption(new Rect(32,169,445,24),$"{visible} nearby vehicles    {Halted} halted    {Buses} buses    {Seconds} s",paper);
                Caption(new Rect(32,194,438,24),"1–3 City   4–5 Photos   F4–F6 Heritage   M Weather   F3 Hide",pale,13);
                Caption(new Rect(32,219,438,24),Riding?"F8 Light effects   L Range   I Props   F2 Resolution":"G Lanes   C Speed colours   L Tile radius   I Props   F2 Quality",pale,13);
                string moves=walking?"WASD Walk   Right drag Look   E Return to bike":manual?"A / D Steer   W / S Drive   Space Brake   E Walk":
                    Riding?"P Auto pace   A / D Look   W / S Pace   Space Brake   R Restart":Strolling?"WASD Walk   Right drag Look   Shift Run   X Fly":"WASD Move   Right drag Look   Q / E Height   Shift Fast   X Walk";
                string options=walking?"R Restart ride   Esc Leave ride":Riding?
                    (manual?"F Replan   R Restart":"Arrows ±30 m")+"   V View   K Engine audio "+(engineEnabled?"on":"off"):
                    "H Haze   T Sun   Y Day cycle   Space Pause   , / . Step";
                Caption(new Rect(32,244,438,24),moves,pale,13);
                Caption(new Rect(32,269,435,25),options,pale,13);
            }
            Fill(new Rect(0,h-27,w,27),ink);
            string credit=currentPatch==0?"Rabi Shrestha · OpenAerialMap CC BY 4.0":currentPatch==1?"Raj · OpenAerialMap CC BY 4.0":
                (LocalRide?"Local response over SUMO   ":"Synthetic SUMO   ")+Seconds+" s   /   "+(modelLanes?"Model lanes":"Inferred architecture")+(SpeedColours?"   /   Red <0.1    Yellow <5    Cyan ≥5 m/s":"");
            Caption(new Rect(16,h-26,w-410,25),"F1  Help    /    "+credit,paper,12);
            Caption(new Rect(w-398,h-26,380,25),"© OpenStreetMap contributors   ·   Copernicus",pale,12,false,TextAnchor.MiddleRight);
        }
        finally{GUI.matrix=previous;}
    }
}
