using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using TrafficTwin.Client;
using UnityEditor;
using UnityEngine;

namespace Ktdt.Editor
{
    // Textbook tests of RoadBody on a flat road. Limits are those of the plan's unit U3, set before the first run.
    public static class PhysicsCheck
    {
        const float Dt=.02f;

        static (float distance,float radius,float roll,float sink,float creep) Measure(RoadBody.Spec spec)
        {
            var made=new List<GameObject>();
            RoadBody Place(float x,float speed)
            {
                var holder=new GameObject("check") { layer=31 };
                made.Add(holder);
                return new RoadBody(spec,holder,new Vector3(x,0,-90000),0,speed,(a,b)=>0);
            }
            var mode=Physics.simulationMode;
            Physics.simulationMode=SimulationMode.Script;
            try
            {
                // Full braking from 40 km/h.
                var stop=Place(0,40/3.6f);
                float start=stop.body.position.z;
                for(int i=0;i<300;i++) { stop.demand=-spec.brake; stop.Step(Dt); Physics.Simulate(Dt); }
                float distance=stop.body.position.z-start;
                // Steady turn at 15 km/h. Radius from speed over turning rate.
                var turn=Place(200,15/3.6f);
                float sum=0, roll=0;
                int n=0;
                for(int i=0;i<500;i++)
                {
                    turn.steer=.3f;
                    turn.demand=Mathf.Clamp((15/3.6f-turn.Speed)/.4f,-spec.brake,spec.accelerate);
                    turn.Step(Dt);
                    Physics.Simulate(Dt);
                    if(i<250) continue;
                    var v=turn.body.velocity;
                    v.y=0;
                    sum+=v.magnitude/Mathf.Abs(turn.body.angularVelocity.y);
                    n++;
                    float side=Vector3.Dot(turn.body.rotation*Vector3.right,Vector3.up);
                    roll+=Mathf.Asin(Mathf.Clamp(side,-1,1))*Mathf.Rad2Deg;
                }
                // Standing still for ten seconds.
                var rest=Place(400,0);
                for(int i=0;i<500;i++) { rest.demand=0; rest.Step(Dt); Physics.Simulate(Dt); }
                var p=rest.body.position;
                return (distance,sum/n,roll/n,Mathf.Abs(p.y),new Vector2(p.x-400,p.z+90000).magnitude);
            }
            finally
            {
                Physics.simulationMode=mode;
                foreach(var g in made) UnityEngine.Object.DestroyImmediate(g);
            }
        }

        [MenuItem("KTDT/Check vehicle physics")]
        public static void Run()
        {
            var lines=new List<string>{"vehicle,stop_m,stop_expected_m,radius_m,radius_expected_m,roll_deg,sink_m,creep_m,passed"};
            bool all=true;
            foreach(var (name,spec) in new[]{("car",RoadBody.Car),("motorcycle",RoadBody.Bike),("bus",RoadBody.Bus)})
            {
                var m=Measure(spec);
                float v=40/3.6f, stop=v*v/(2*Mathf.Min(spec.brake,RoadBody.Friction*RoadBody.Gravity));
                // Bicycle model: radius at the centre of the wheelbase.
                float radius=Mathf.Sqrt(Mathf.Pow(2*spec.halfBase/Mathf.Tan(.3f),2)+spec.halfBase*spec.halfBase);
                bool passed=Mathf.Abs(m.distance/stop-1)<=.1f && Mathf.Abs(m.radius/radius-1)<=.1f && m.sink<=.02f && m.creep<=.01f
                    && Mathf.Abs(m.roll)<35 && (!spec.leans || m.roll<0);
                all&=passed;
                lines.Add(string.Format(CultureInfo.InvariantCulture,"{0},{1:F2},{2:F2},{3:F2},{4:F2},{5:F1},{6:F4},{7:F4},{8}",
                    name,m.distance,stop,m.radius,radius,m.roll,m.sink,m.creep,passed ? "yes" : "no"));
            }
            string folder=Path.GetFullPath(Path.Combine(Application.dataPath,"../../../.ktdt_cache"));
            Directory.CreateDirectory(folder);
            File.WriteAllLines(Path.Combine(folder,"vehicle_physics.csv"),lines);
            Debug.Log("KTDT vehicle physics "+(all ? "passed" : "FAILED")+"\n"+string.Join("\n",lines));
        }
    }
}
