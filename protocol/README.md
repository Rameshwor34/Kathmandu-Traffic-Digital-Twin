# Traffic-Twin Protocol v1 — SUMO to Unity

**Status:** v1 designed and reference-implemented (M8, 2026-12-10); live
TraCI source, optional HELLO auth token + TLS, Unity C# client sources and a
Three.js web viewer added (M9, 2026-12-11).
**Schema:** [`frame.schema.json`](frame.schema.json) (JSON Schema draft 2020-12).
**Reference implementation:** `src/traffic_twin/protocol/`
(`messages.py`, `codec.py`, `server.py`, `client.py`, `live_source.py`).
**Framing:** TCP, 4-byte little-endian length-prefixed UTF-8 JSON.
**Unity client:** C# sources in `unity/TrafficTwinClient/` (Newtonsoft-for-Unity
chosen per §12.10; **not yet compiled in an editor** — Unity/.NET absent on the
dev machine, GATE tracked in `docs/CHECKPOINT.md` M9).
**Web viewer:** `viewer/` (Three.js, vendored; replays exported scene data).

> Authority rule (unchanged): SUMO is the only traffic simulation engine.
> This protocol carries SUMO-reported vehicle states to a read-only
> rendering client. Unity must never fabricate, extrapolate-silently, or
> independently simulate traffic; interpolation between received frames is
> a rendering choice, not simulation (see §9.3).

## 1. Scope and non-goals

In scope (v1):

- One server session streaming timestamped vehicle-state frames from the
  Python side (live TraCI source or recorded-frame replay) to one Unity
  client over TCP.
- Session handshake with version negotiation, keepalive, resync-by-
  snapshot, graceful close, and a small closed set of error codes.
- Wire coordinates in EPSG:32645 metres with an explicit conversion from
  SUMO net coordinates (§7).

Explicitly out of scope for v1:

- Controlling SUMO from Unity (no teleport/control messages). Control, if
  ever needed, is a separate, later design; TraCI control stays in Python.
- Multiple simultaneous clients sharing one live run (v1 live sessions are
  single-client: each connection starts a fresh seeded SUMO run),
  compression, and binary payloads (§13 sketches the v2 path).
- Pedestrian/cyclist rendering states beyond what appears as vehicles in
  frames (M6 scenarios are motorized only).

Implemented in M9 as additive v1.x changes (no wire break): optional HELLO
`auth_token` + `unauthorized` error, optional TLS wrapping on server and
clients, and the live TraCI source adapter (§10, §11).

## 2. Architecture

```mermaid
flowchart LR
    subgraph PY["Python host (authoritative)"]
        SUMO["SUMO 1.29.0<br/>simulation"] -->|TraCI stepping| TR["traffic_twin.sumo.traci_runner<br/>M7 frames"]
        FILE["Recorded frames<br/>frames.jsonl (M7)"] --> SRC["Source adapter<br/>convert_m7_frame"]
        TR --> SRC
        SRC --> SRV["protocol.server<br/>ProtocolServer (TCP)"]
    end
    SRV -->|"TCP 127.0.0.1, length-prefixed JSON"| CLI["Unity client (M9)<br/>TcpClient + decoder<br/>(unity/TrafficTwinClient)"]
    CLI --> RENDER["Unity scene<br/>read-only rendering"]
    WEB["Web viewer (M9)<br/>viewer/ Three.js"] -->|"recorded scene JSON<br/>(export_viewer_data.py)"| WEBDATA["viewer/data/sample_scene.json"]
    REF["protocol.client<br/>ReferenceClient (tests/probes)"] -->|"loopback conformance"| SRV
```

Two source modes feed the same server:

1. **Replay** (implemented, measured in M8): recorded M7 `frames.jsonl`
   converted per §7, streamed by `scripts/stream_frames.py`.
2. **Live** (implemented and measured in M9): `live_source.live_payloads`
   drives `traci_runner.iter_traci_frames` — a real TraCI-stepped SUMO
   process — and converts each v0 frame on the fly; no recording file.
   `live_source_factory` adapts it to `ProtocolServer`'s `source_factory`
   (each connection = a fresh seeded run; single-client v1). Measured by
   `scripts/measure_live_stream.py` (§11).

The M9 web viewer (`viewer/`) is a separate read-only client of the
*recording* path: `scripts/export_viewer_data.py` converts the sample net +
M7 frames + manifests into `viewer/data/sample_scene.json`, rendered by
vendored Three.js. It never talks to the protocol server.

## 3. Transport decision

**Decision: TCP with 4-byte little-endian unsigned length prefixes and
UTF-8 JSON payloads. Default bind `127.0.0.1`. No third-party dependency
on either side** (Python stdlib `socket`/`socketserver`; Unity built-in
`System.Net.Sockets.TcpClient`).

| Alternative | Verdict | Reason |
|---|---|---|
| **TCP + length-prefixed JSON (chosen)** | ✅ | Reliable ordered byte stream; message boundaries explicit; `TcpClient` is built into Unity's .NET profile (zero packages); stdlib server in Python; human-inspectable payloads while debugging a brand-new client; measured sizes are small (§11). |
| UDP datagrams | ❌ | Loss/reordering semantics would need a reliability/ordering layer for state sync; MTU fragmentation for full-pilot frames (~5.5 KB measured) is exactly what lengths solve. Keep as v2 candidate only with a snapshot-mostly design. |
| WebSocket | ❌ (v1) | Needs a server library in Python (not stdlib) and a client story in Unity (built-in limited / third-party). Buys browser compatibility this desktop application does not need. Revisit if a web viewer appears. |
| ZeroMQ | ❌ | Extra native dependency on both sides; excellent pub-sub, but v1 is strictly 1:1. |
| Named pipes | ❌ | Windows-only; the project targets Windows first but the protocol should not be Windows-locked. |
| gRPC / Protobuf | ❌ (v1) | Strong schema/binary story, but codegen + runtime packages in Unity and bulk in Python for a two-message-type problem. Named as the v2 evolution path (§13), enabled by the version field. |
| TraCI directly from Unity | ❌ | Violates the authority split: TraCI control/orchestration belongs to the Python host; Unity stays a read-only renderer. Also C# TraCI clients are third-party. |

Payload decision (JSON vs binary) is revisited at v2 with data (§11,
§13). JSON's cost at measured scale is ~110–120 bytes per vehicle per
frame — acceptable for the pilot scene sizes in this project.

## 4. Wire format

Each message on the wire is:

```
+-------------------------------+---------------------------+
| uint32 LE payload length (4B) | UTF-8 JSON payload (N B)  |
+-------------------------------+---------------------------+
```

- Length counts payload bytes only (header excluded), little-endian.
- JSON is compact (`separators=(",", ":")`), keys sorted — encoding is
  deterministic for a given message (reference `codec.encode_message`).
- Maximum payload: **16 MiB** (`DEFAULT_MAX_MESSAGE_BYTES`). A declared
  length above the limit is a terminal `malformed_message` error — the
  decoder raises instead of buffering unboundedly.
- TCP gives no message boundaries: receivers must run an incremental
  decoder exactly like `protocol.codec.MessageDecoder` (tolerates any
  fragmentation/coalescing). Partial headers and split payloads are
  normal and handled.
- Example (PING, 31 payload bytes):
  `1f 00 00 00` + `{"nonce":1,"type":"ping","version":1}`.

## 5. Session lifecycle

```
client                                  server
  | --- HELLO {protocol, version_min,
  |       version_max, client} -------> |
  | <-- HELLO_ACK {version, session_id, |
  |        crs, origin, net_offset_xy,  |
  |        step_length_s, scenario_id,  |
  |        synthetic_label} ------------ |
  | <-- FRAME {seq, t_sim_s,            |
  |        vehicles[]} ----------------- |   (repeated; EVENT may interleave)
  | <-- EVENT {seq, kind, vehicle_id} -- |
  | --- PING {nonce} ------------------> |
  | <-- PONG {nonce, t_sim_s} ---------- |
  | --- RESYNC ------------------------> |
  | <-- SNAPSHOT {seq, snapshot_of_seq, |
  |        t_sim_s, vehicles[]} --------- |
  | <-- BYE ---------------------------- |   (source exhausted; then server closes)
  | --- BYE ---------------------------> |   (client-initiated close, any time)
```

Rules:

1. The **first** message on a connection must be HELLO. Anything else is
   `malformed_message` (terminal).
2. Negotiation: the server supports version 1. The negotiated version is
   the highest mutually supported integer in
   `[client.version_min, client.version_max] ∩ {1}`. No overlap ⇒ server
   sends `ERROR unsupported_version` and closes. A client that sends a
   HELLO for version 2–3 against this server gets exactly that error
   (tested).
3. `session_id` is a fresh random hex token per connection, returned in
   HELLO_ACK. It identifies logs/diagnostics; it is **not** a credential.
4. After the source is exhausted the server sends BYE and closes. A client
   may send BYE at any time to end the session; the server stops streaming
   that connection.
5. Control messages arriving just as the source ends are still answered
   (server grace-drain, 1 s) before BYE — a PING after the last FRAME
   still gets its PONG.

## 6. Message catalogue

Every message is a JSON object with envelope `type` (string) and
`version` (integer, always `1` in this version). Unknown **extra** fields
must be ignored by receivers (additive evolution, §8). Field semantics:

### 6.1 `hello` (client → server)

| Field | Type | Required | Meaning |
|---|---|---|---|
| `protocol` | string | yes | Must be `"traffic-twin"`. |
| `version_min`, `version_max` | int | yes | Client's supported version range. |
| `client` | string | no | Free-form client identifier for logs. |
| `auth_token` | string | no (M9) | Present only when the server requires one; compared in constant time (`hmac.compare_digest`). Mismatch ⇒ `error unauthorized`, connection closed. This is a shared-secret check for leaving localhost, not a user credential — prefer TLS for transport confidentiality. |

### 6.2 `hello_ack` (server → client)

| Field | Type | Required | Meaning |
|---|---|---|---|
| `protocol`, `version` | string/int | yes | `"traffic-twin"`, negotiated version. |
| `server` | string | yes | Server implementation identifier. |
| `session_id` | string | yes | Per-connection token (§5). |
| `crs` | string | yes | `"EPSG:32645"` for v1. |
| `origin_easting_m`, `origin_northing_m` | number | yes | Advisory local origin (§7.3). |
| `net_offset_xy` | [number, number] | no | The SUMO net's offset, for provenance/traceability. |
| `step_length_s` | number | yes | Simulation step the frames were produced with. |
| `scenario_id` | string | yes | Scenario identifier (may be `""`). |
| `synthetic_label` | string | yes | Human-readable provenance/synthetic warning (may be `""`). Unity should display it whenever it states synthetic demand. |

### 6.3 `frame` (server → client)

| Field | Type | Meaning |
|---|---|---|
| `seq` | int ≥ 0 | Session sequence (§8). |
| `t_sim_s` | number ≥ 0 | Simulation time in seconds. |
| `vehicles` | array | Vehicle states (§6.7). May be empty. |
| `dropped_since_last` | int ≥ 0 | Frames the server skipped before this one. **Always 0 in the v1 reference server** (blocking send = backpressure, §9). Reserved so a future dropping server is wire-compatible. |

### 6.4 `event` (server → client)

`seq`, `t_sim_s`, `kind` (`"arrived"` | `"departed"`), `vehicle_id`
(required), `type_id` (optional). Events carry lifecycle facts between
frames so renderers can spawn/despawn precisely instead of diffing lists.
The current replay source (M7 frames) emits frames only; live TraCI
sources should emit departed/arrived events from
`getDepartedIDList`/`getArrivedIDList` — the message type exists so that
integration needs no protocol change.

### 6.5 `snapshot` (server → client, on RESYNC)

Like `frame`, plus `snapshot_of_seq`: the `seq` of the FRAME whose vehicle
list this snapshot repeats (the latest frame sent before the RESYNC was
serviced). `seq` is a fresh session sequence value. A client that detects
a seq gap (§8) sends RESYNC and applies the SNAPSHOT as its new baseline.

### 6.6 `ping` / `pong`, `resync`, `bye`, `error`

- `ping`: `{nonce}` — nonce is string or int, echoed verbatim.
- `pong`: `{nonce, t_sim_s}` — `t_sim_s` is the server's latest frame time
  (0.0 before any frame).
- `resync`: no fields. Server answers `snapshot`, or
  `error resync_unavailable` if no frame has been sent yet (non-terminal;
  streaming continues).
- `bye`: no fields; graceful close in either direction.
- `error`: `{code, message}`; codes in §10.

### 6.7 Vehicle object

| Field | Type | Meaning |
|---|---|---|
| `id` | string | SUMO vehicle id (stable within a session). |
| `type_id` | string | SUMO vType id (e.g. `motorcycle`, `passenger_car`, `bus`). |
| `edge` | string | SUMO edge id the vehicle is on. Internal edges (`:…`) may appear mid-junction. |
| `lane` | int ≥ 0 | Lane index on that edge. |
| `easting_m`, `northing_m` | number | EPSG:32645 metres (§7). |
| `speed_mps` | number ≥ 0 | Speed along the lane, m/s. |
| `heading_deg` | number | SUMO angle: degrees **clockwise from north** (§7.4). |

## 7. Coordinates, units, angles

### 7.1 Wire coordinates are EPSG:32645 — never raw net coordinates

SUMO net files store coordinates minus a per-net `netOffset` (M4 ADR).
The reference server converts at the source boundary:

```
easting_m   = net_x − netOffset_xy[0]
northing_m  = net_y − netOffset_xy[1]
```

(`traffic_twin.protocol.messages.net_coords_to_epsg32645`; the offset is
read from the net file's `<location netOffset>` by
`sumo.netconvert.parse_net_summary`, never hardcoded.)

Worked example (M4 sample centre junction): stored `(991.48, 819.30)`,
offset `(−331778.34, −3065299.04)` ⇒ EPSG:32645
`(332769.82, 3066118.34)` — verified against pyproj to <1 cm at M4 and
spot-checked on the wire at M8 (§11).

### 7.2 Units

Metres, seconds, m/s, degrees. No unit negotiation in v1; field names
carry the unit (`_m`, `_mps`, `_s`, `_deg`).

### 7.3 The advisory origin (float32 precision)

EPSG:32645 northings near Kathmandu are ≈ 3,066,000 m. Unity =
float32 positions lose ~0.25 m resolution at that magnitude — visible
jitter. HELLO_ACK therefore carries `origin_easting_m/northing_m`
(the reference replay server sends the centroid of the session's vehicle
positions). Clients **must** compute, in double precision from the JSON
numbers:

```
local_east  = easting_m  − origin_easting_m
local_north = northing_m − origin_northing_m
```

and only then cast to `float` for Unity transforms. Wire values stay
absolute so recordings remain globally comparable; the origin is session
advice, not a coordinate change.

### 7.4 Unity mapping (project convention, `traffic_twin.coords`)

Unity world: **x = east, z = north, y = up**; Unity yaw = SUMO angle
(identity — `coords.sumo_angle_to_unity_yaw`, `coords.sumo_to_unity` are
both identity by design under this convention). So a renderer applies:

```
position = Vector3(local_east, 0, local_north)
rotation.y = heading_deg        // SUMO 0=N, 90=E, 180=S, 270=W ⇒ Unity yaw likewise
```

Cardinal check: heading 0 → vehicle faces +Z (north) ✓; 90 → faces +X
(east) with Unity's clockwise-from-above yaw ✓; 180 → −Z (south) ✓;
270 → −X (west) ✓. Do not "correct" this into a z = −north mapping; that
would contradict `coords.py` and mirror the scene.

## 8. Versioning and sequencing

- `version` in every envelope is the negotiated major version (1).
  Within v1, additive **optional** fields may be added; receivers must
  ignore unknown fields. Removing/renaming a field, changing semantics,
  or changing units ⇒ new major version + HELLO negotiation.
- `seq` is a per-session, strictly increasing integer shared by `frame`,
  `event` and `snapshot` (PONG/ERROR/BYE carry no seq). A gap in received
  `seq` values means "you missed state" → client sends RESYNC (§6.5).
  The reference server never gaps unless it sends a snapshot (which
  consumes a seq by design).
- `t_sim_s` is authoritative simulation time; arrival wall-clock order
  must never be used for simulation state.

## 9. Flow control, pacing, rendering

### 9.1 Backpressure, not dropping (v1 reference behaviour)

The server uses blocking `sendall`. If Unity applies frames slower than
the source produces them, TCP windows fill and the server blocks —
latency grows, nothing is lost, `dropped_since_last` stays 0. This is the
correct default for a research digital twin: silent frame dropping would
hide a too-slow renderer.

### 9.2 Pacing

Replay sources pace with `send_interval_s`; live sources are paced by the
simulation step itself (one frame per `frame_stride_steps` TraCI steps —
M7 used stride 5/10 at 1 s steps). A renderer consuming a recording
faster than real time is legitimate for review tooling; the protocol does
not distinguish replay from live except via `synthetic_label`/
`scenario_id` provenance in HELLO_ACK.

### 9.3 Rendering rule

Unity may interpolate between the last two received frames for smoothness,
but must treat the newest received frame as truth, must not advance
vehicle state beyond the newest `t_sim_s`, and must surface stream lag
(paused/stale) rather than extrapolating. Any interpolation is display
only and must never be fed back as "simulation".

## 10. Errors and security

| Code | Raised by | Terminal? | Meaning |
|---|---|---|---|
| `unsupported_version` | server | yes (close after send) | No common protocol version. |
| `malformed_message` | either | yes | Bad framing/JSON, unknown type, validation failure, HELLO not first, oversize message. |
| `invalid_frame` | server | yes | Source produced a frame failing §6.7 validation; session aborted rather than streaming bad state. |
| `unauthorized` | server | yes | Server configured an auth token and HELLO's `auth_token` is missing/wrong (M9). |
| `resync_unavailable` | server | **no** | RESYNC before any frame was sent. |
| `internal_error` | server | yes | Source/streaming failure (message carries detail). |

Security model for v1 (local research tool):

- Bind **`127.0.0.1` by default**; the reference server refuses nothing
  but defaults safe. Never expose a v1 session on an untrusted network
  without the M9 options below: there is no encryption by default, and
  HELLO's `session_id` is an identifier, not a credential.
- **Auth (M9, additive):** a server started with `auth_token` requires the
  exact token in HELLO (`unauthorized` otherwise; constant-time compare).
  Client + Unity client + reference client all support sending it.
- **TLS (M9, transport option):** `ProtocolServer(tls_context=...)` wraps
  the listening socket; `ReferenceClient`/`ProtocolTransportClient` wrap
  with client SSL contexts (platform validation by default; Unity exposes
  a custom validation callback). Plaintext remains the default for
  localhost development.
- If a future deployment leaves localhost beyond this, the upgrade path is
  the auth token + TLS above — a v1.x-compatible change; recorded here so
  clients do not paint themselves into a corner: read HELLO_ACK fields
  defensively and ignore unknowns.

## 11. Measured performance (M8, loopback, 2026-12-10)

Recorded M7 frames streamed over loopback TCP with the reference server
and client (`scripts/measure_protocol_stream.py`; paced at
10 ms/frame, so wall/throughput figures are **pacing-bound lower bounds**,
not ceilings):

| Dataset | Frames | Payload (frames only) | Avg/frame | Wire est. (payload + 4 B/msg) | Socket bytes received | Wall (paced) |
|---|---|---|---|---|---|---|
| Sample (60 veh scenario) | 119 | 183,861 B | 1,545 B | 184,337 B | 186,853 B | 2.473 s |
| Full pilot (300 veh scenario) | 51 | 283,246 B | 5,554 B | 283,450 B | 291,207 B | 1.747 s |

Both runs: HELLO/HELLO_ACK verified, every frame received in order,
mid-stream PING/PONG and RESYNC/SNAPSHOT verified, coordinate spot-checks
exact (sample: `veh_0056` → (332727.763, 3066011.144); full pilot:
`veh_0127` → (333588.441, 3069135.492); wire = raw M7 net coord − offset).
Socket bytes exceed frame wire estimates by the HELLO/HELLO_ACK/PONG/
SNAPSHOT/BYE messages, as expected.

M9 addendum (live + unpaced, 2026-12-11, `scripts/measure_live_stream.py`
and `scripts/measure_protocol_stream.py --interval-s 0`):

| Mode | Frames | Payload (frames) | Stream wall | FPS | TraCI | Controls |
|---|---|---|---|---|---|---|
| Live TraCI→protocol, sample, unpaced, auth token set | 119 | 183,861 B | 5.029 s (incl. live SUMO load/step) | 23.66 | 600 steps, 156.184 steps/s, 59 arrived, rc 0 | ping/snapshot ✓ |
| Replay, sample, unpaced | 119/119 | 183,861 B | 1.186 s | ~100 | — (recorded) | ping/snapshot/spot ✓ |
| Replay, full pilot, unpaced | 51/51 | 283,246 B | 1.235 s | ~41 | — (recorded) | ping/snapshot/spot ✓ |

Live bug found+fixed during M9 measurement: the server reader thread's
socket timeout queued a spurious EOF during >0.2 s SUMO stepping gaps;
the reader now retries on `TimeoutError` (blocking socket,
`server.py`). Auth run with `--auth-token test-token-123` also passed
(ok=True, 5.029 s) after the fix; before the fix live streams truncated
at the first stepping gap.

Scaling sketch (JSON, ~115 B/vehicle/frame): 10,000 vehicles at 1 Hz
≈ 1.2 MB/s; at 10 Hz ≈ 12 MB/s — the point where §13's binary v2 becomes
worthwhile. The pilot AOI scenarios in this project are two orders of
magnitude below that.

## 12. Unity client specification (for M9)

**M9 status:** implemented as C# sources in `unity/TrafficTwinClient/`
(`ProtocolCodec.cs`, `ProtocolMessages.cs`, `ProtocolTransportClient.cs`,
`TrafficTwinReceiver.cs`; setup in `unity/README.md`). The §12.10 choice was
made there: **Newtonsoft-for-Unity** (`com.unity.nuget.newtonsoft-json`).
The sources mirror the Python codec/DTOs and §12.1–12.9, but are **not yet
compiled/run in an editor** (no Unity/.NET on the dev machine — owner GATE);
first-editor compile is pending integration verification. Text below is the
original specification the implementation follows.

Implement exactly this surface; the Python `ReferenceClient` is the
executable oracle for messages 1–9 below.

1. **Connect** with `TcpClient` to `127.0.0.1:<port>` (configurable).
2. **Send HELLO** `{protocol:"traffic-twin", version:1, version_min:1,
   version_max:1, client:"unity/<editor version>"}` length-prefixed.
3. **Read HELLO_ACK**; store `session_id`, `origin_*`, `crs` (assert
   `"EPSG:32645"`), `step_length_s`, `synthetic_label` (display it).
   On `error` message: show `code`/`message`, do not retry-loop.
4. **Framing reader** on a background thread: loop reading exactly 4
   bytes → little-endian uint32 (`BitConverter.ToUInt32` is LE on all
   supported .NET/Unity platforms; assert with a self-check at startup),
   then exactly N bytes → UTF-8 string → JSON object. Partial reads are
   expected: loop until filled. A declared length > 16 MiB = fatal.
5. **Hand-off**: reader thread only enqueues parsed messages into a
   `ConcurrentQueue`; the Unity main thread dequeues in `Update()`.
   Never touch Unity APIs from the reader thread.
6. **Apply FRAME**: for each vehicle — double-precision
   `local = (easting − origin_e, northing − origin_n)` per §7.3, then
   `float` cast; `lane`/`edge`/`type_id` key the pooled GameObject
   registry by `id`. Spawn missing, despawn ids absent from the newest
   applied frame **only when seq is contiguous**; on a seq gap, send
   RESYNC and freeze spawns/despawns until SNAPSHOT arrives.
7. **EVENT**: `arrived` → ensure object exists at last known state (or
   await next FRAME); `departed` → remove object.
8. **PING**: every ≤10 s send PING with a monotone nonce; require PONG
   within a timeout (suggest 5 s) else declare the stream stale (show
   UI state per §9.3; do not extrapolate).
9. **Close**: send BYE on scene unload; on server BYE, mark session ended.
10. **JSON parser**: must handle nested arrays/objects and ignore unknown
    fields. `JsonUtility` is usable but brittle (no dictionaries, no
    polymorphic dispatch) — either pin `Newtonsoft.Json` for Unity at M9
    (package approval recorded in DECISIONS then) or hand-roll DTOs for
    JsonUtility. Record the choice at M9; the wire format does not change.

## 13. Evolution path

- **v1.x (additive, done in M9):** optional HELLO `auth_token` +
  `unauthorized` error, optional TLS transport wrapping, live TraCI source.
  Receivers already ignore unknowns.
- **v2 (breaking, negotiated):** binary payload (protobuf or MessagePack)
  if §11 scaling demands it; multi-client broadcast; TLS. The versioned
  envelope + HELLO negotiation exist precisely so v2 can be offered
  alongside v1 without breaking recorded tooling.

## 14. Conformance checklist

An implementation claiming v1 conformance must demonstrate, against the
reference peer:

- [ ] HELLO rejected with `unsupported_version` when ranges are disjoint.
- [ ] Non-HELLO first message rejected with `malformed_message`.
- [ ] Frames decode correctly under arbitrary fragmentation/coalescing.
- [ ] `seq` strictly increasing across frame/event/snapshot; gap ⇒ RESYNC.
- [ ] RESYNC before any frame ⇒ `resync_unavailable`, stream continues.
- [ ] Coordinates arrive as EPSG:32645 (§7.1 worked example matches).
- [ ] Origin subtracted in double precision before float32 use (§7.3).
- [ ] Oversize declared length (>16 MiB) is fatal, not buffered forever.
- [ ] BYE from either side closes cleanly; no half-open spinner.

Executable evidence: `tests/test_protocol/` (codec/messages unit tests +
loopback server/client integration) and `scripts/measure_protocol_stream.py`
(§11 measurements).
