using System;
using System.Collections.Generic;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using TrafficTwin.Protocol;
using UnityEngine;

namespace TrafficTwin.Client
{
    /// <summary>
    /// Unity-side Protocol v1 receiver (read-only rendering client; SUMO is
    /// authoritative). Connects to the Python reference/live server, consumes
    /// FRAME/SNAPSHOT messages on the main thread, and pools one GameObject
    /// per vehicle id from the per-type prefabs below.
    ///
    /// Coordinates: EPSG:32645 metres minus the HELLO_ACK origin, mapped by
    /// identity under the project convention: Unity x = easting-origin,
    /// z = northing-origin (north), y = up. Heading (SUMO clockwise-from-
    /// north) is used directly as Unity yaw (rotation.y), so prefab forward
    /// must be +Z.
    /// </summary>
    public sealed class TrafficTwinReceiver : MonoBehaviour
    {
        [Header("Server")]
        public string host = "127.0.0.1";
        public int port = 17654;
        public string authToken = "";
        public bool useTls = false;

        [Header("Vehicle prefabs (forward = +Z)")]
        public GameObject motorcyclePrefab;
        public GameObject passengerCarPrefab;
        public GameObject tempoPrefab;
        public GameObject busPrefab;
        public GameObject truckPrefab;
        public GameObject fallbackPrefab;

        [Header("Behaviour")]
        public float smoothRate = 10f;
        public float sendPingIntervalSeconds = 5f;
        public Transform vehicleRoot;

        private ProtocolTransportClient _client;
        private double _originEasting;
        private double _originNorthing;
        private bool _hasOrigin;
        private float _pingTimer;

        private sealed class VehicleView
        {
            public GameObject Object;
            public string TypeId;
            public Vector3 TargetPosition;
            public float TargetYawDeg;
        }

        private readonly Dictionary<string, VehicleView> _active = new Dictionary<string, VehicleView>();
        private readonly Dictionary<string, Stack<GameObject>> _pool = new Dictionary<string, Stack<GameObject>>();

        public bool IsConnected => _client != null && _client.IsConnected;
        public ValleyVehicles instances;
        public int ActiveVehicleCount => instances ? instances.Count : _active.Count;
        public string ScenarioId { get; private set; } = "";
        public string SyntheticLabel { get; private set; } = "";

        private void Start() => Connect();

        public void Connect()
        {
            if (_client != null) return;
            if (vehicleRoot == null)
            {
                var root = new GameObject("TrafficTwinVehicles");
                vehicleRoot = root.transform;
            }
            _client = new ProtocolTransportClient(
                host, port,
                string.IsNullOrEmpty(authToken) ? null : authToken,
                useTls);
            try
            {
                _client.Connect();
                _client.SendHello();
                Debug.Log($"[TrafficTwin] connecting to {host}:{port} (TLS={useTls})");
            }
            catch (Exception ex)
            {
                Debug.LogError($"[TrafficTwin] connect failed: {ex.Message}");
                _client = null;
            }
        }

        private void Update() => Pump();

        public void Pump()
        {
            if (_client == null) return;
            string json;
            while (_client.TryDequeue(out json))
                HandleMessage(json);

            _pingTimer += Time.deltaTime;
            if (sendPingIntervalSeconds > 0 && _pingTimer >= sendPingIntervalSeconds)
            {
                _pingTimer = 0f;
                try { _client.SendPing("unity-" + Time.frameCount); }
                catch (Exception ex) { Debug.LogWarning($"[TrafficTwin] ping failed: {ex.Message}"); }
            }

            // Smooth toward the latest received state (rendering only).
            float k = 1f - Mathf.Exp(-Mathf.Max(0.01f, smoothRate) * Time.deltaTime);
            foreach (VehicleView view in _active.Values)
            {
                Transform t = view.Object.transform;
                t.position = Vector3.Lerp(t.position, view.TargetPosition, k);
                float yaw = Mathf.LerpAngle(t.eulerAngles.y, view.TargetYawDeg, k);
                t.rotation = Quaternion.Euler(0f, yaw, 0f);
            }
        }

        private void OnDestroy()
        {
            _client?.Dispose();
            _client = null;
        }

        public void RequestResync()
        {
            try { _client?.SendResync(); }
            catch (Exception ex) { Debug.LogWarning($"[TrafficTwin] resync failed: {ex.Message}"); }
        }

        private void HandleMessage(string json)
        {
            JObject envelope;
            try { envelope = JObject.Parse(json); }
            catch (JsonException ex) { Debug.LogWarning($"[TrafficTwin] malformed JSON: {ex.Message}"); return; }
            string type = (string)envelope["type"];

            switch (type)
            {
                case "hello_ack":
                    var ack = JsonConvert.DeserializeObject<HelloAckMessage>(json);
                    _originEasting = ack.OriginEastingM;
                    _originNorthing = ack.OriginNorthingM;
                    _hasOrigin = true;
                    ScenarioId = ack.ScenarioId ?? "";
                    SyntheticLabel = ack.SyntheticLabel ?? "";
                    Debug.Log($"[TrafficTwin] session {ack.SessionId} scenario='{ScenarioId}' " +
                              $"origin=({ _originEasting:F3}, {_originNorthing:F3}) crs={ack.Crs} " +
                              $"label='{SyntheticLabel}'");
                    break;
                case "frame":
                    ApplyVehicles(JsonConvert.DeserializeObject<FrameMessage>(json).Vehicles);
                    break;
                case "snapshot":
                    ApplyVehicles(JsonConvert.DeserializeObject<SnapshotMessage>(json).Vehicles);
                    break;
                case "event":
                    var ev = JsonConvert.DeserializeObject<EventMessage>(json);
                    Debug.Log($"[TrafficTwin] event {ev.Kind} {ev.VehicleId} ({ev.TypeId}) at {ev.TSimS}s");
                    break;
                case "pong":
                    break; // liveness only
                case "error":
                    var err = JsonConvert.DeserializeObject<ErrorMessage>(json);
                    Debug.LogWarning($"[TrafficTwin] server error {err.Code}: {err.Message}");
                    break;
                case "bye":
                    Debug.Log("[TrafficTwin] stream ended (bye)");
                    break;
                default:
                    Debug.LogWarning($"[TrafficTwin] unknown message type '{type}'");
                    break;
            }
        }

        private void ApplyVehicles(List<VehicleState> vehicles)
        {
            if (!_hasOrigin) return; // wait for HELLO_ACK origin
            if (instances)
            {
                instances.SetVehicles(vehicles);
                return;
            }
            var seen = new HashSet<string>();
            foreach (VehicleState v in vehicles)
            {
                seen.Add(v.Id);
                Vector3 local = new Vector3(
                    (float)(v.EastingM - _originEasting), 0f,
                    (float)(v.NorthingM - _originNorthing));
                VehicleView view;
                if (!_active.TryGetValue(v.Id, out view) || view.TypeId != v.TypeId)
                {
                    if (view != null) Release(v.Id);
                    view = Acquire(v.Id, v.TypeId, local, v.HeadingDeg);
                }
                view.TargetPosition = local;
                view.TargetYawDeg = (float)v.HeadingDeg;
            }
            var toRelease = new List<string>();
            foreach (string id in _active.Keys)
                if (!seen.Contains(id)) toRelease.Add(id);
            foreach (string id in toRelease) Release(id);
        }

        private GameObject PrefabFor(string typeId)
        {
            switch (typeId)
            {
                case "motorcycle": return motorcyclePrefab;
                case "passenger_car": return passengerCarPrefab;
                case "tempo": return tempoPrefab;
                case "bus": return busPrefab;
                case "truck": return truckPrefab;
                default: return fallbackPrefab;
            }
        }

        private VehicleView Acquire(string id, string typeId, Vector3 position, double headingDeg)
        {
            GameObject obj = null;
            Stack<GameObject> stack;
            if (_pool.TryGetValue(typeId, out stack) && stack.Count > 0)
            {
                obj = stack.Pop();
            }
            else
            {
                GameObject prefab = PrefabFor(typeId);
                if (prefab == null)
                {
                    Debug.LogWarning($"[TrafficTwin] no prefab assigned for type '{typeId}'; using fallback cube");
                    obj = GameObject.CreatePrimitive(PrimitiveType.Cube);
                    obj.transform.localScale = new Vector3(1.9f, 1.5f, 4.5f);
                }
                else
                {
                    obj = Instantiate(prefab, vehicleRoot);
                }
            }
            obj.name = "veh:" + id;
            obj.SetActive(true);
            obj.transform.SetParent(vehicleRoot, false);
            obj.transform.position = position;
            obj.transform.rotation = Quaternion.Euler(0f, (float)headingDeg, 0f);
            var view = new VehicleView
            {
                Object = obj,
                TypeId = typeId,
                TargetPosition = position,
                TargetYawDeg = (float)headingDeg,
            };
            _active[id] = view;
            return view;
        }

        private void Release(string id)
        {
            VehicleView view;
            if (!_active.TryGetValue(id, out view)) return;
            _active.Remove(id);
            view.Object.SetActive(false);
            Stack<GameObject> stack;
            if (!_pool.TryGetValue(view.TypeId, out stack))
            {
                stack = new Stack<GameObject>();
                _pool[view.TypeId] = stack;
            }
            stack.Push(view.Object);
        }
    }
}
