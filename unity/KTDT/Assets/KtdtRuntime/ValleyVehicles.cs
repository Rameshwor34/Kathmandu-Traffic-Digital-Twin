using System.Collections.Generic;
using TrafficTwin.Protocol;
using UnityEngine;

namespace TrafficTwin.Client
{
    public sealed class ValleyVehicles : MonoBehaviour
    {
        public StreetTraffic street;
        public Mesh cube;
        public Material moving, halted, glass;
        public int Count { get; private set; }
        readonly List<Matrix4x4> rolling = new List<Matrix4x4>();
        readonly List<Matrix4x4> stopped = new List<Matrix4x4>();
        readonly List<Matrix4x4> windows = new List<Matrix4x4>();
        readonly Matrix4x4[] batch = new Matrix4x4[1023];

        public void SetVehicles(List<VehicleState> vehicles)
        {
            if (street && street.replay.enabled && street.replay.controller=="regional")
            {
                street.SetVehicles(vehicles);
                Count=vehicles.Count;
                return;
            }
            if (street) street.Clear();
            rolling.Clear();
            stopped.Clear();
            windows.Clear();
            foreach (var v in vehicles)
            {
                Vector3 size = v.TypeId switch {
                    "motorcycle" => new Vector3(.8f,1.2f,2.1f),
                    "bus" => new Vector3(2.5f,3.1f,10),
                    "truck" => new Vector3(2.4f,2.8f,7),
                    "tempo" => new Vector3(1.5f,1.8f,3),
                    _ => new Vector3(1.8f,1.45f,4.5f)
                };
                var yaw = Quaternion.Euler(0,(float)v.HeadingDeg,0);
                var position = new Vector3((float)(v.EastingM-334488.94), 2000,
                                           (float)(v.NorthingM-3066643.29));
                position -= yaw * Vector3.forward * (size.z*.5f);
                if (!Physics.Raycast(position,Vector3.down,out var hit,3000)) continue;
                position.y = hit.point.y+.27f;
                var body = size;
                body.y *= .65f;
                var list = v.SpeedMps < .1 ? stopped : rolling;
                list.Add(Matrix4x4.TRS(position+Vector3.up*body.y*.5f,yaw,body));
                windows.Add(Matrix4x4.TRS(position+Vector3.up*size.y*.82f,yaw,
                    Vector3.Scale(size,new Vector3(.88f,.35f,.72f))));
            }
            Count = windows.Count;
        }

        void Draw(List<Matrix4x4> transforms, Material material)
        {
            for (int offset=0; offset<transforms.Count; offset+=batch.Length)
            {
                int n = Mathf.Min(batch.Length, transforms.Count-offset);
                transforms.CopyTo(offset,batch,0,n);
                Graphics.DrawMeshInstanced(cube,0,material,batch,n);
            }
        }

        public void Render()
        {
            if (street && street.replay.enabled && street.replay.controller=="regional") return;
            Draw(rolling,moving);
            Draw(stopped,halted);
            Draw(windows,glass);
        }
        void LateUpdate() => Render();
    }
}
