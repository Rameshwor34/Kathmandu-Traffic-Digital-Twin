using System;
using UnityEngine;

namespace TrafficTwin.Client
{
    // One vehicle moved by forces: sprung corners, tyres with a friction limit, and a driver who steers and brakes.
    // The transform sits on the road under the vehicle's centre, with +Z forward, like the drawn models.
    public sealed class RoadBody
    {
        public sealed class Spec
        {
            public float mass, halfBase, halfTrack, centre, front, accelerate, brake;
            public Vector3 size;
            public bool leans;
        }

        // Assumed round values for typical vehicles, not measurements of Kathmandu's fleet.
        public static readonly Spec Car=new() { mass=1150, halfBase=1.36f, halfTrack=.75f, centre=.5f, front=2.2f,
            accelerate=3.5f, brake=7, size=new(1.75f,1.3f,4.3f) };
        public static readonly Spec Bike=new() { mass=210, halfBase=.68f, halfTrack=.04f, centre=.6f, front=1.05f,
            accelerate=5, brake=7, size=new(.65f,1.3f,2), leans=true };
        public static readonly Spec Bus=new() { mass=9500, halfBase=2.56f, halfTrack=1, centre=1.1f, front=4.3f,
            accelerate=1.5f, brake=6, size=new(2.3f,2.6f,8.5f) };
        public static Spec For(string type) => type=="motorcycle" ? Bike : type=="bus" ? Bus : Car;

        public const float Friction=.8f, Gravity=9.81f, MaxSteer=.6f;
        const float Stiffness=140, Damping=.45f, Cornering=11;  // per kilogram, of critical, per radian

        public readonly Spec spec;
        public readonly Rigidbody body;
        public float steer, demand;  // radians, m/s2
        public bool reversing;
        public int contacts;
        readonly Func<float,float,float> road;
        static PhysicMaterial paintwork;

        public RoadBody(Spec spec,GameObject holder,Vector3 position,float heading,float speed,Func<float,float,float> road)
        {
            this.spec=spec;
            this.road=road;
            holder.transform.SetPositionAndRotation(position,Quaternion.Euler(0,heading,0));
            body=holder.AddComponent<Rigidbody>();
            body.mass=spec.mass;
            body.drag=0;
            body.angularDrag=.05f;
            body.interpolation=RigidbodyInterpolation.Interpolate;
            body.maxAngularVelocity=4;
            var box=holder.AddComponent<BoxCollider>();
            box.size=spec.size;
            box.center=new Vector3(0,.25f+spec.size.y/2,0);
            if(!paintwork) paintwork=new PhysicMaterial { dynamicFriction=.2f, staticFriction=.2f, bounciness=0 };
            box.sharedMaterial=paintwork;
            body.centerOfMass=new Vector3(0,spec.centre,0);
            var s=spec.size;
            body.inertiaTensor=new Vector3(s.y*s.y+s.z*s.z,s.x*s.x+s.z*s.z,s.x*s.x+s.y*s.y)*(spec.mass/12);
            body.inertiaTensorRotation=Quaternion.identity;
            body.velocity=holder.transform.forward*speed;
        }

        public float Speed => Vector3.Dot(body.velocity,body.rotation*Vector3.forward);
        public Vector3 Nose => body.position+body.rotation*Vector3.forward*spec.front;

        Vector3 Normal(Vector3 p)
        {
            const float d=.5f;
            return new Vector3(road(p.x-d,p.z)-road(p.x+d,p.z),2*d,road(p.x,p.z-d)-road(p.x,p.z+d)).normalized;
        }

        // Steer for a point on the road ahead (pure pursuit from the rear axle).
        public void Steer(Vector3 ahead,float dt)
        {
            var forward=body.rotation*Vector3.forward;
            var to=ahead-(body.position-forward*spec.halfBase);
            to.y=0;
            float distance=to.magnitude;
            if(distance>2*spec.halfBase+.3f)
            {
                float side=Vector3.Dot(to,body.rotation*Vector3.right)/distance;
                float angle=Mathf.Clamp(Mathf.Atan(4*spec.halfBase*side/distance),-MaxSteer,MaxSteer);
                steer=Mathf.MoveTowards(steer,angle,1.2f*dt);
            }
        }

        // Accelerate or brake so as to cover a distance in a time and arrive at a speed, along a smooth (cubic) profile.
        public void Pace(float distance,float speed,float time)
        {
            float now=Speed;
            demand=Mathf.Clamp(6*distance/(time*time)-(4*now+2*speed)/time,-spec.brake,spec.accelerate);
            if(now<.05f && distance<.3f) demand=-spec.brake;  // stay stopped
        }

        public void Step(float dt)
        {
            float share=spec.mass/4;
            float spring=share*Stiffness, damper=2*Damping*share*Mathf.Sqrt(Stiffness);
            for(int corner=0;corner<4;corner++)
            {
                bool front=corner<2;
                var foot=body.position+body.rotation*new Vector3(corner%2==0 ? -spec.halfTrack : spec.halfTrack,0,
                    front ? spec.halfBase : -spec.halfBase);
                var normal=Normal(foot);
                var velocity=body.GetPointVelocity(foot);
                float load=share*Gravity+spring*(road(foot.x,foot.z)-foot.y)*normal.y-damper*Vector3.Dot(velocity,normal);
                if(load<=0) continue;
                load=Mathf.Min(load,share*Gravity*4);
                var along=body.rotation*Quaternion.Euler(0,front ? steer*Mathf.Rad2Deg : 0,0)*Vector3.forward;
                along=Vector3.ProjectOnPlane(along,normal).normalized;
                var across=Vector3.Cross(normal,along);
                float rolling=Vector3.Dot(velocity,along), sliding=Vector3.Dot(velocity,across);
                float push=demand;
                // Brakes hold a stopped vehicle. They never drive it backwards.
                if(demand<0 && !reversing) push=Mathf.Clamp(-rolling/dt*.5f,demand,-demand);
                // Drive and brakes follow the weight on each wheel, as it shifts forward when braking.
                float along1=(push/Gravity+Vector3.Dot(Vector3.up,along))*load;
                float side=-Cornering*load*Mathf.Atan2(sliding,Mathf.Abs(rolling)+.5f);
                float most=Mathf.Abs(sliding)*share/dt*.4f;
                side=Mathf.Clamp(side,-most,most);
                var grip=new Vector2(along1,side);
                if(grip.magnitude>Friction*load) grip*=Friction*load/grip.magnitude;
                body.AddForceAtPosition(normal*load+along*grip.x+across*grip.y,foot);
            }
            if(!spec.leans) return;
            // A rider balances: lean into the turn until gravity cancels the sideways pull.
            var ahead=body.rotation*Vector3.forward;
            float turning=Vector3.Dot(body.angularVelocity,Vector3.up);
            float lean=Mathf.Clamp(Mathf.Atan(Speed*turning/Gravity),-.6f,.6f);
            var flat=Vector3.Cross(Vector3.up,ahead).normalized;
            float now=Mathf.Asin(Mathf.Clamp(Vector3.Dot(body.rotation*Vector3.right,Vector3.up),-1,1));
            float wantedRoll=-lean;  // right side down in a right turn
            if(flat==Vector3.zero) return;
            float rate=Vector3.Dot(body.angularVelocity,ahead);
            body.AddTorque(ahead*(60*(wantedRoll-now)-14*rate),ForceMode.Acceleration);
        }
    }
}
