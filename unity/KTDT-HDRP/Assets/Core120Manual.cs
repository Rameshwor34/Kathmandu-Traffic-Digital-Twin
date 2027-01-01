using System.Collections.Generic;
using UnityEngine;

public sealed partial class Core120World
{
    // Free movement checks the drawn asphalt and wall outlines in active cells only.
    // Synthetic vehicles run on a separate clock and do not respond to this rider.
    readonly Dictionary<int,Vector3[]> rideRoads=new();
    readonly List<(Vector2 a,Vector2 b,Vector2 c)> nearRoad=new();
    readonly List<(Vector2 a,Vector2 b)> nearWall=new();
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
    void LocalSurface()
    {
        nearOrigin=freePos;nearRoad.Clear();nearWall.Clear();
        foreach(var road in rideRoads.Values)
        for(int j=0;j<road.Length;j+=4)
        {
            var a=Horizontal(road[j]);var b=Horizontal(road[j+1]);var c=Horizontal(road[j+2]);var d=Horizontal(road[j+3]);
            if(TriangleGap(freePos,a,b,c)<36*36)nearRoad.Add((a,b,c));
            if(TriangleGap(freePos,d,c,b)<36*36)nearRoad.Add((d,c,b));
        }
        foreach(var tile in nearWalls.Values)
        foreach(var edge in tile)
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
        if(!Passable(freePos,false)){Notify("Move to a mapped road before taking control");return false;}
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
            if(Passable(parked+right*1.35f,true))freePos+=right*1.35f;
            else if(Passable(parked-right*1.35f,true))freePos-=right*1.35f;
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
        if((freePos-nearOrigin).sqrMagnitude>15*15||nearRoad.Count==0)LocalSurface();
        if(walking)
        {
            freeYaw+=mouse;
            Vector3 v=Quaternion.Euler(0,freeYaw,0)*Vector3.ClampMagnitude(new Vector3(steer,0,throttle),1);
            var q=freePos+Horizontal(v)*(dt*2.6f);
            if(Passable(q,true)&&(q-parked).sqrMagnitude<180*180)freePos=q;
        }
        else
        {
            float goal=brake?0:throttle>0?16:throttle<0?-2.4f:0;
            Pace=Mathf.MoveTowards(Pace,goal,dt*(brake?10:throttle*Pace<0?6:throttle==0?1.4f:3.8f));
            float yawRate=Mathf.Clamp(Pace*Mathf.Tan(steer*Mathf.Lerp(.49f,.11f,Mathf.Abs(Pace)/16))/1.4f,-1.5f,1.5f);
            float leanGoal=-Mathf.Clamp(Mathf.Atan(Pace*yawRate/9.81f)*Mathf.Rad2Deg,-37,37);
            lean=Mathf.Lerp(lean,leanGoal,1-Mathf.Exp(-dt*8));
            freeYaw+=Mathf.Rad2Deg*yawRate*dt;
            int steps=Mathf.Max(1,Mathf.CeilToInt(Mathf.Abs(Pace)*dt/.23f));
            for(int i=0;i<steps;i++)
            {
                var q=freePos+Horizontal(Quaternion.Euler(0,freeYaw,0)*Vector3.forward)*(Pace*dt/steps);
                if(!Passable(q,false)){Pace=0;Notify("Road edge   /   Reverse or press F to rejoin");break;}
                freePos=q;
            }
        }
        RidePose(dt);
    }
}
