using System.Collections.Generic;
using UnityEngine;

public sealed partial class Core120World
{
    // Free movement checks the drawn asphalt and wall outlines in active cells only.
    // Collision volumes use the front reference point used by the SUMO shapes.
    readonly Dictionary<int,Vector3[]> rideRoads=new();
    readonly List<(Vector2 a,Vector2 b,Vector2 c)> nearRoad=new();
    readonly List<(Vector2 a,Vector2 b)> nearWall=new();
    readonly Dictionary<int,List<(Vector2 a,Vector2 b,float r)>> roadside=new();
    readonly List<(Vector2 a,Vector2 b,float r)> closeProps=new();
    Vector2 freePos,parked,nearOrigin;
    float freeYaw,parkYaw;
    bool manual,walking;
    public bool ManualRide=>manual;
    public bool OnFoot=>walking;
    public Vector2 RiderPosition=>manual?freePos:itinerary.Sample(Travelled);

    static float SegmentGap(Vector2 q,Vector2 a,Vector2 b)
    {
        var delta=b-a;
        return (q-a-delta*Mathf.Clamp01(Vector2.Dot(q-a,delta)/Mathf.Max(.000001f,delta.sqrMagnitude))).sqrMagnitude;
    }
    static float Cross2(Vector2 a,Vector2 b)=>a.x*b.y-a.y*b.x;
    static float TriangleGap(Vector2 p,Vector2 a,Vector2 b,Vector2 c)
    {
        float x=Cross2(b-a,p-a),y=Cross2(c-b,p-b),z=Cross2(a-c,p-c);
        if(Mathf.Abs(Cross2(b-a,c-a))>.00001f&&((x>=0&&y>=0&&z>=0)||(x<=0&&y<=0&&z<=0)))return 0;
        return Mathf.Min(SegmentGap(p,a,b),Mathf.Min(SegmentGap(p,b,c),SegmentGap(p,c,a)));
    }
    static bool Crosses(Vector2 a,Vector2 b,Vector2 c,Vector2 d,out float t)
    {
        var v=b-a;var u=d-c;float det=Cross2(v,u);t=0;
        if(Mathf.Abs(det)<.00001f)return false;
        t=Cross2(c-a,u)/det;
        float s=Cross2(c-a,v)/det;
        return t>=0&&t<=1&&s>=0&&s<=1;
    }
    static bool Capsule(Vector2 a,Vector2 b,Vector2 c,Vector2 d,float r)
    {
        return Crosses(a,b,c,d,out _)||SegmentGap(a,c,d)<r*r||SegmentGap(b,c,d)<r*r||
            SegmentGap(c,a,b)<r*r||SegmentGap(d,a,b)<r*r;
    }
    bool BikeClear(Vector2 p,float angle)
    {
        var dir=Axis(angle);
        var a=p-dir*.28f;var b=p-dir*1.72f;
        foreach(var wall in nearWall)if(Capsule(a,b,wall.a,wall.b,.39f))return false;
        foreach(var o in closeProps)if(Capsule(a,b,o.a,o.b,.39f+o.r))return false;
        return true;
    }
    bool FootPath(Vector2 a,Vector2 b)
    {
        foreach(var wall in nearWall)if(Capsule(a,b,wall.a,wall.b,.29f))return false;
        foreach(var o in closeProps)if(Capsule(a,b,o.a,o.b,.29f+o.r))return false;
        return !RoadUserBlocked(a,b,.32f)&&Passable(b,true);
    }
    bool StepOff(Vector2 to)
    {
        if(!FootPath(parked,to))return false;
        freePos=to;return true;
    }
    Vector2 cameraAnchor=new(99999,99999);
    readonly List<(Vector2 a,Vector2 b)> cameraWalls=new();
    int cameraRevision=-1,wallRevision;
    float ChaseDistance(Vector2 at,Vector2 behind)
    {
        if((at-cameraAnchor).sqrMagnitude>100||cameraRevision!=wallRevision)
        {
            cameraAnchor=at;cameraRevision=wallRevision;cameraWalls.Clear();
            foreach(var pair in nearWalls)
            {
                if(!CloseTile(pair.Key,at,30))continue;
                foreach(var wall in pair.Value)
                {
                    var a=new Vector2(wall.x,wall.z);var b=new Vector2(wall.u,wall.v);
                    if(SegmentGap(at,a,b)<20*20)cameraWalls.Add((a,b));
                }
            }
        }
        float limit=5.7f;
        foreach(var wall in cameraWalls)
            if(Crosses(at,at+behind*6,wall.a,wall.b,out float t))limit=Mathf.Min(limit,6*t-.35f);
        return Mathf.Max(.18f,limit);
    }
    static bool CloseTile(int id,Vector2 p,float pad)
    {
        return Mathf.Abs(West+(id%25+.5f)*480-p.x)<=240+pad&&Mathf.Abs(North-(id/25+.5f)*480-p.y)<=240+pad;
    }
    int localRevision;
    void LocalSurface()
    {
        localRevision=wallRevision;nearOrigin=freePos;nearRoad.Clear();nearWall.Clear();
        closeProps.Clear();
        foreach(var tile in roadside)
        if(CloseTile(tile.Key,freePos,55))
        foreach(var o in tile.Value)if(SegmentGap(freePos,o.a,o.b)<36*36)closeProps.Add(o);
        foreach(var head in replay.heads)
        {
            var p=new Vector2(head.x,head.z);
            if((p-freePos).sqrMagnitude<36*36)closeProps.Add((p,p,.08f));
        }
        foreach(var road in rideRoads.Values)
        for(int j=0;j<road.Length;j+=4)
        {
            var a=Horizontal(road[j]);var b=Horizontal(road[j+1]);var c=Horizontal(road[j+2]);var d=Horizontal(road[j+3]);
            if(Mathf.Min(Mathf.Min(a.x,b.x),Mathf.Min(c.x,d.x))>freePos.x+36||
               Mathf.Max(Mathf.Max(a.x,b.x),Mathf.Max(c.x,d.x))<freePos.x-36||
               Mathf.Min(Mathf.Min(a.y,b.y),Mathf.Min(c.y,d.y))>freePos.y+36||
               Mathf.Max(Mathf.Max(a.y,b.y),Mathf.Max(c.y,d.y))<freePos.y-36)continue;
            if(TriangleGap(freePos,a,b,c)<36*36)nearRoad.Add((a,b,c));
            if(TriangleGap(freePos,d,c,b)<36*36)nearRoad.Add((d,c,b));
        }
        foreach(var tile in nearWalls)
        if(CloseTile(tile.Key,freePos,55))
        foreach(var edge in tile.Value)
        {
            var a=new Vector2(edge.x,edge.z);var b=new Vector2(edge.u,edge.v);
            if(SegmentGap(freePos,a,b)<36*36)nearWall.Add((a,b));
        }
    }
    bool Passable(Vector2 p,bool foot)
    {
        if(p.x<West||p.x>West+12000||p.y>North||p.y<North-10080)return false;
        foreach(var edge in nearWall)if(SegmentGap(p,edge.a,edge.b)<(foot?.085f:.2f))return false;
        foreach(var tri in nearRoad)if(TriangleGap(p,tri.a,tri.b,tri.c)<(foot?100:.09f))return true;
        return false;
    }
    public bool ManualControl()
    {
        stopTrial=0;
        if(!Riding||Loading)return false;
        if(manual)
        {
            if(walking)return false;
            startPos=freePos;
            SelectStop(activeDestination);
            if(plan.Length<5){LeaveJourney();return true;}
            StartRide(GuidedView);
            return true;
        }
        freePos=itinerary.Sample(Travelled);
        freeYaw=itinerary.Heading(Travelled,1.5f);
        LocalSurface();
        if(!Passable(freePos,false)||!BikeClear(freePos,freeYaw)){Notify("Move to a clear road before taking control");return false;}
        manual=true;walking=false;finished=false;look=0;lean=0;Pace=0;
        Notify("W / S pace   A / D steer   E walk   F resume guide");
        RidePose(0);
        return true;
    }
    public bool Walk()
    {
        if(!manual&&!ManualControl())return false;
        if(!walking)
        {
            parked=freePos;parkYaw=freeYaw;walking=true;
            rider.SetActive(true);Pace=0;
            var right=Horizontal(Quaternion.Euler(0,freeYaw,0)*Vector3.right);
            if(!StepOff(parked+right*1.35f)&&!StepOff(parked-right*1.35f))
            {
                walking=false;RidePose(0);Notify("No clear space to dismount");return false;
            }
            Notify("WASD walk   Right drag look   E return to bike");
        }
        else
        {
            walking=false;freePos=parked;freeYaw=parkYaw;Pace=0;LocalSurface();
        }
        RidePose(0);
        return true;
    }
    public void Steer(float dt,float throttle,float steer,bool brake,float mouse=0)
    {
        if(!manual||mapOpen)return;
        if(localRevision!=wallRevision||(freePos-nearOrigin).sqrMagnitude>15*15||nearRoad.Count==0)LocalSurface();
        if(walking)
        {
            freeYaw+=mouse;
            Vector3 v=Quaternion.Euler(0,freeYaw,0)*Vector3.ClampMagnitude(new Vector3(steer,0,throttle),1);
            var q=freePos+Horizontal(v)*(dt*2.6f);
            if((q-parked).sqrMagnitude<180*180)
            {
                if(FootPath(freePos,q))freePos=q;
                else
                {
                    var slide=new Vector2(q.x,freePos.y);
                    if(FootPath(freePos,slide))freePos=slide;
                    else if(FootPath(freePos,new Vector2(freePos.x,q.y)))freePos.y=q.y;
                }
            }
        }
        else
        {
            float goal=brake?0:throttle>0?16:throttle<0?-2.4f:0;
            Pace=Mathf.MoveTowards(Pace,goal,dt*(brake?10:throttle*Pace<0?6:throttle==0?1.4f:3.8f));
            float yawRate=Mathf.Clamp(Pace*Mathf.Tan(steer*Mathf.Lerp(.49f,.11f,Mathf.Abs(Pace)/16))/1.4f,-1.5f,1.5f);
            float leanGoal=-Mathf.Clamp(Mathf.Atan(Pace*yawRate/9.81f)*Mathf.Rad2Deg,-37,37);
            lean=Mathf.Lerp(lean,leanGoal,1-Mathf.Exp(-dt*8));
            float rotation=Mathf.Rad2Deg*yawRate*dt;
            int steps=Mathf.Max(1,Mathf.CeilToInt(Mathf.Abs(Pace)*dt/.23f));
            for(int i=0;i<steps;i++)
            {
                var angle=freeYaw+rotation/steps;
                var dir=Axis(angle);var q=freePos+dir*(Pace*dt/steps);
                if(!Passable(q,false)||!BikeClear(q,angle)){Pace=0;Notify("Road edge or wall   /   Reverse or press F");break;}
                if(RoadUserBlocked(freePos,q,.46f)||RoadUserBlocked(freePos-Axis(freeYaw)*1.8f,q-dir*1.8f,.46f))
                {Pace=0;Notify("Traffic ahead   /   Wait for clearance");break;}
                freeYaw=angle;freePos=q;
            }
        }
        RidePose(dt);
    }
}
