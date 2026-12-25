using UnityEngine;

namespace TrafficTwin.Client
{
    // A car driven by the viewer, with the same physics as the traffic. It exists only on screen and in the live browser
    // traffic. It never touches recorded SUMO results.
    public sealed class PlayerCar : MonoBehaviour
    {
        public ValleyExplorer explorer;
        public StreetTraffic street;
        public Vector2 pad;       // steering and pedal from touch controls, -1 to 1
        public bool On => body!=null;
        public bool Braking {get;private set;}
        public float SpeedKmh => On ? Mathf.Abs(body.Speed)*3.6f : 0;
        public Matrix4x4 Pose => Matrix4x4.TRS(holder.transform.position,holder.transform.rotation,Vector3.one);
        public Vector3 Nose => body.Nose;
        public float Heading => holder.transform.eulerAngles.y;
        const float Top=25;       // m/s
        RoadBody body;
        GameObject holder;
        Vector3 front, rear, eye;
        float view;

        public bool Enter()
        {
            if(On) return true;
            var p=explorer.transform.position;
            // Prefer the road in the middle of the picture to the one below the camera.
            var forward=explorer.transform.forward;
            if(forward.y<-.1f) p+=forward*Mathf.Min((p.y-street.world.Height(p.x,p.z))/-forward.y,1500);
            if(!explorer.NearestRoad(new Vector2(p.x,p.z),out var on,out var along)) return false;
            if(Vector2.Dot(along,new Vector2(forward.x,forward.z))<0) along=-along;
            on+=new Vector2(-along.y,along.x)*1.7f;  // keep left
            float heading=Mathf.Atan2(along.x,along.y)*Mathf.Rad2Deg;
            street.Release();
            holder=new GameObject("Your car") { layer=31 };
            var at=new Vector3(on.x,street.world.Road(on.x,on.y,heading),on.y);
            body=new RoadBody(RoadBody.Car,holder,at,heading,0,(x,z)=>street.world.Road(x,z,holder.transform.eulerAngles.y));
            front=body.Nose;
            rear=at-(body.Nose-at);
            view=heading;
            eye=Vector3.zero;
            return true;
        }

        public void Leave()
        {
            if(!On) return;
            Destroy(holder);
            body=null;
            holder=null;
            explorer.Look(view,18);
        }

        void FixedUpdate()
        {
            if(!On) return;
            float dt=Time.fixedDeltaTime, speed=body.Speed;
            float turn=Mathf.Clamp(Input.GetAxisRaw("Horizontal")+pad.x,-1,1);
            float pedal=Mathf.Clamp(Input.GetAxisRaw("Vertical")+pad.y,-1,1);
            bool hand=Input.GetKey(KeyCode.Space);
            // Less lock at speed, as a driver would use.
            float lock_=RoadBody.MaxSteer/(1+Mathf.Abs(speed)*.09f);
            body.steer=Mathf.MoveTowards(body.steer,turn*lock_,(turn==0 ? 1.6f : 1)*dt);
            body.reversing=pedal<-.05f && speed<.6f && !hand;
            if(hand) body.demand=-body.spec.brake;
            else if(body.reversing) body.demand=speed>-4 ? pedal*2 : 0;
            else if(pedal>0) body.demand=speed<-.2f ? body.spec.brake*pedal : pedal*body.spec.accelerate*Mathf.Clamp01(1-speed/Top);
            else if(pedal<0) body.demand=pedal*body.spec.brake;
            else body.demand=-.5f;  // engine braking
            Braking=hand || pedal<-.05f && speed>.6f;
            body.Step(dt);
            Walls();
        }

        // Houses are drawn without colliders, so keep both bumpers outside their walls.
        void Walls()
        {
            var houses=explorer.roofs.GetComponent<ValleyBuildings>();
            if(!explorer.roofs.activeSelf || !houses) return;
            Vector3 centre=body.body.position, nose=body.Nose, tail=centre-(nose-centre);
            Vector3 a=houses.Walk(front,nose)-nose, b=houses.Walk(rear,tail)-tail;
            var push=a.sqrMagnitude>b.sqrMagnitude ? a : b;
            push.y=0;
            if(push.sqrMagnitude>1e-8f)
            {
                var away=push.normalized;
                body.body.position+=push;
                float into=Vector3.Dot(body.body.velocity,away);
                if(into<0) body.body.velocity-=away*into*1.15f;
                body.body.angularVelocity*=.9f;
                nose+=push;
                tail+=push;
            }
            front=nose;
            rear=tail;
        }

        void LateUpdate()
        {
            if(!On) return;
            view=Mathf.LerpAngle(view,Heading+(body.Speed<-1 ? 180 : 0),1-Mathf.Exp(-3.2f*Time.deltaTime));
            var back=Quaternion.Euler(0,view,0)*Vector3.forward;
            var p=holder.transform.position;
            var want=p-back*7.2f+Vector3.up*2.7f;
            want.y=Mathf.Max(want.y,street.world.Height(want.x,want.z)+1.2f);
            eye=eye==Vector3.zero ? want : Vector3.Lerp(eye,want,1-Mathf.Exp(-12*Time.deltaTime));
            transform.SetPositionAndRotation(eye,Quaternion.LookRotation(p+Vector3.up*1.1f+back*3-eye));
            var camera=GetComponent<Camera>();
            camera.nearClipPlane=.15f;
        }

        void OnDestroy() { if(holder) Destroy(holder); }
    }
}
