using UnityEngine;

public sealed partial class Core120World
{
    // Illustrative single-track model. SI units, steering and yaw rate in radians.
    float barAngle;
    static float BikeStep(ref float speed,ref float bar,float dt,float throttle,float steer,bool brake,float slope)
    {
        const float wheelbase=1.4f,gravity=9.81f,grip=.82f;
        float v=Mathf.Abs(speed);
        float target=Mathf.Clamp(steer,-1,1)*Mathf.Lerp(.49f,.11f,v/16);
        bar=Mathf.MoveTowards(bar,target,dt*(Mathf.Abs(target)<.01f?2.8f:1.95f));
        float longitudinal=grip*gravity/Mathf.Sqrt(1+slope*slope);
        float grade=gravity*slope/Mathf.Sqrt(1+slope*slope);
        float drag=.32f+.006f*v*v;
        bool opposing=speed*throttle<0;
        float before=speed;
        if(brake||opposing||Mathf.Abs(throttle)<.01f)
        {
            float corner=Mathf.Min(.65f*longitudinal,v*v*Mathf.Abs(Mathf.Tan(bar))/wheelbase);
            float decel=brake?Mathf.Sqrt(longitudinal*longitudinal-corner*corner):opposing?5.7f:drag+.75f;
            if(v>.001f)speed=Mathf.MoveTowards(speed,0,dt*Mathf.Max(0,decel+Mathf.Sign(speed)*grade));
        }
        else
        {
            float drive=throttle>0?4.1f:2.7f;
            float accel=Mathf.Sign(throttle)*(drive*Mathf.Abs(throttle)-drag)-grade;
            speed=Mathf.Clamp(speed+accel*dt,-2.4f,16);
        }
        float force=Mathf.Clamp((speed-before)/dt+grade,-longitudinal,longitudinal);
        float remaining=Mathf.Sqrt(Mathf.Max(0,longitudinal*longitudinal-force*force));
        float limit=Mathf.Min(1.5f,Mathf.Min(remaining,gravity*.7535f)/Mathf.Max(.1f,Mathf.Abs(speed)));
        return Mathf.Clamp(speed*Mathf.Tan(bar)/wheelbase,-limit,limit);
    }
    void AdvanceBike(float dt,float throttle,float steer,bool brake)
    {
        int steps=Mathf.Max(1,Mathf.CeilToInt(dt*90));
        float h=dt/steps;
        for(int i=0;i<steps&&h>0;i++)
        {
            var rear=freePos-Axis(freeYaw)*1.4f;
            float slope=Mathf.Clamp((Ground(freePos.x,freePos.y)-Ground(rear.x,rear.y))/1.4f,-.3f,.3f);
            float speed=Pace;
            float yawRate=BikeStep(ref speed,ref barAngle,h,throttle,steer,brake,slope);
            float turn=Mathf.Rad2Deg*yawRate*h;
            float angle=freeYaw+turn;
            var q=freePos+Axis(freeYaw+turn*.5f)*((Pace+speed)*.5f*h);
            float bank=-Mathf.Atan(speed*yawRate/9.81f)*Mathf.Rad2Deg;
            lean=Mathf.Lerp(lean,bank,1-Mathf.Exp(-h*8));
            if(!Passable(q,false)||!BikeClear(q,angle)){Pace=0;Notify("Road edge or wall   /   Reverse or press F");break;}
            if(RoadUserBlocked(freePos,q,.46f)||RoadUserBlocked(freePos-Axis(freeYaw)*1.8f,q-Axis(angle)*1.8f,.46f))
            {Pace=0;Notify("Traffic ahead   /   Wait for clearance");break;}
            freeYaw=angle;freePos=q;Pace=speed;
        }
    }
}
