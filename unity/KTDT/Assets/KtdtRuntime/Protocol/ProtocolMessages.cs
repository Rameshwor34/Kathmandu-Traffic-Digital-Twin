using System.Collections.Generic;
using Newtonsoft.Json;

namespace TrafficTwin.Protocol
{
    /// <summary>DTOs for Traffic-Twin Protocol v1 (mirrors
    /// src/traffic_twin/protocol/messages.py and protocol/frame.schema.json).
    /// Wire coordinates are EPSG:32645 metres; heading_deg is SUMO
    /// clockwise-from-north, which is Unity yaw by identity under the
    /// project convention (x=east, z=north, y=up).</summary>
    public static class ProtocolConstants
    {
        public const string Name = "traffic-twin";
        public const int Version = 1;
        public const string Crs = "EPSG:32645";
        public const int DefaultMaxMessageBytes = 16 * 1024 * 1024;
    }

    public class HelloMessage
    {
        [JsonProperty("type")] public string Type = "hello";
        [JsonProperty("version")] public int Version = ProtocolConstants.Version;
        [JsonProperty("protocol")] public string Protocol = ProtocolConstants.Name;
        [JsonProperty("version_min")] public int VersionMin = ProtocolConstants.Version;
        [JsonProperty("version_max")] public int VersionMax = ProtocolConstants.Version;
        [JsonProperty("client")] public string Client = "traffic-twin-unity";
        [JsonProperty("auth_token", NullValueHandling = NullValueHandling.Ignore)]
        public string AuthToken;
    }

    public class HelloAckMessage
    {
        [JsonProperty("type")] public string Type;
        [JsonProperty("version")] public int Version;
        [JsonProperty("protocol")] public string Protocol;
        [JsonProperty("server")] public string Server;
        [JsonProperty("session_id")] public string SessionId;
        [JsonProperty("crs")] public string Crs;
        [JsonProperty("origin_easting_m")] public double OriginEastingM;
        [JsonProperty("origin_northing_m")] public double OriginNorthingM;
        [JsonProperty("net_offset_xy")] public double[] NetOffsetXy;
        [JsonProperty("step_length_s")] public double StepLengthS;
        [JsonProperty("scenario_id")] public string ScenarioId;
        [JsonProperty("synthetic_label")] public string SyntheticLabel;
    }

    public class VehicleState
    {
        [JsonProperty("id")] public string Id;
        [JsonProperty("type_id")] public string TypeId;
        [JsonProperty("edge")] public string Edge;
        [JsonProperty("lane")] public int Lane;
        [JsonProperty("easting_m")] public double EastingM;
        [JsonProperty("northing_m")] public double NorthingM;
        [JsonProperty("speed_mps")] public double SpeedMps;
        [JsonProperty("heading_deg")] public double HeadingDeg;
    }

    public class FrameMessage
    {
        [JsonProperty("type")] public string Type;
        [JsonProperty("version")] public int Version;
        [JsonProperty("seq")] public long Seq;
        [JsonProperty("t_sim_s")] public double TSimS;
        [JsonProperty("vehicles")] public List<VehicleState> Vehicles = new List<VehicleState>();
        [JsonProperty("dropped_since_last")] public int DroppedSinceLast;
    }

    public class SnapshotMessage
    {
        [JsonProperty("type")] public string Type;
        [JsonProperty("version")] public int Version;
        [JsonProperty("seq")] public long Seq;
        [JsonProperty("snapshot_of_seq")] public long SnapshotOfSeq;
        [JsonProperty("t_sim_s")] public double TSimS;
        [JsonProperty("vehicles")] public List<VehicleState> Vehicles = new List<VehicleState>();
    }

    public class EventMessage
    {
        [JsonProperty("type")] public string Type;
        [JsonProperty("version")] public int Version;
        [JsonProperty("seq")] public long Seq;
        [JsonProperty("t_sim_s")] public double TSimS;
        [JsonProperty("kind")] public string Kind; // "arrived" | "departed"
        [JsonProperty("vehicle_id")] public string VehicleId;
        [JsonProperty("type_id")] public string TypeId;
    }

    public class PingMessage
    {
        [JsonProperty("type")] public string Type = "ping";
        [JsonProperty("version")] public int Version = ProtocolConstants.Version;
        [JsonProperty("nonce")] public object Nonce;
    }

    public class PongMessage
    {
        [JsonProperty("type")] public string Type;
        [JsonProperty("version")] public int Version;
        [JsonProperty("nonce")] public object Nonce;
        [JsonProperty("t_sim_s")] public double TSimS;
    }

    public class ResyncMessage
    {
        [JsonProperty("type")] public string Type = "resync";
        [JsonProperty("version")] public int Version = ProtocolConstants.Version;
    }

    public class ByeMessage
    {
        [JsonProperty("type")] public string Type = "bye";
        [JsonProperty("version")] public int Version = ProtocolConstants.Version;
    }

    public class ErrorMessage
    {
        [JsonProperty("type")] public string Type;
        [JsonProperty("version")] public int Version;
        [JsonProperty("code")] public string Code;
        [JsonProperty("message")] public string Message;
    }
}
