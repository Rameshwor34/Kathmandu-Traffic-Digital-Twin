# Unity client — Traffic-Twin Protocol v1 (M9)

`TrafficTwinClient/*.cs` is a **read-only rendering client**: SUMO (headless,
via the Python server) is authoritative; Unity only draws vehicle states.
Coordinates arrive as EPSG:32645 metres, and the receiver maps them by
identity under the project convention after subtracting the HELLO_ACK
origin: Unity `x = easting − originE`, `z = northing − originN` (north),
`y = up`. `heading_deg` (SUMO clockwise-from-north) is used directly as
Unity yaw, so vehicle prefabs must face **+Z**.

> Status: the C# sources are written and match the Python protocol exactly
> (wire format + DTOs verified against `src/traffic_twin/protocol/`), but
> they have **not been compiled in a Unity editor** in this environment —
> no Unity editor / .NET SDK is installed here (see `docs/CHECKPOINT.md`
> M9 known issues). First setup on a machine with Unity will surface any
> compiler issues; treat the first editor session as integration testing.

## Files

| File | Role |
|---|---|
| `ProtocolMessages.cs` | DTOs for `hello`, `hello_ack`, `frame`, `snapshot`, `event`, `ping`, `pong`, `resync`, `bye`, `error` |
| `ProtocolCodec.cs` | 4-byte unsigned little-endian length-prefixed UTF-8 JSON codec + incremental decoder (tolerates TCP fragmentation/coalescing) |
| `ProtocolTransportClient.cs` | TCP (optionally TLS) client; background reader thread → `ConcurrentQueue<string>`; `SendHello/Ping/Resync/Bye` |
| `TrafficTwinReceiver.cs` | `MonoBehaviour`: connects, drains queue in `Update()`, pools one GameObject per vehicle id, smooths motion for rendering only |

## 1. Install Unity (owner machine)

1. Install **Unity Hub**, then an editor (LTS recommended; this project has
   no version pin yet — record the editor version used in `docs/CHECKPOINT.md`
   after first compile).
2. Activate a licence by **signing in interactively** in Unity Hub with the
   project owner's Unity account. (Credentials are the owner's interactive
   step — never paste them into chat, scripts, or this repo.)
3. Create/open a Unity project and set it up as below — the repo ships only
   the client scripts, not a full Unity project.

## 2. Project setup

1. In the editor: **Window → Package Manager → + → Add package by name** →
   `com.unity.nuget.newtonsoft-json` (Newtonsoft-for-Unity; the client code
   depends on it — `TrafficTwin.Protocol` will not compile without it).
2. Copy `unity/TrafficTwinClient/*.cs` into the project's `Assets/` folder
   (e.g. `Assets/TrafficTwinClient/`). Scripts must stay in the
   `TrafficTwin.Protocol` / `TrafficTwin.Client` namespaces (unchanged).
3. Create an empty scene object (e.g. `TrafficTwinReceiver`), add the
   `TrafficTwinReceiver` component, and assign:
   - `motorcyclePrefab`, `passengerCarPrefab`, `tempoPrefab`, `busPrefab`,
     `truckPrefab` (or `fallbackPrefab` for all types). Prefab forward = +Z;
     lengths should roughly match the SUMO types (motorcycle 2.1 m,
     passenger_car 4.5 m, tempo 2.6 m, bus 10.5 m, truck 7.5 m).
   - Server fields: `host` (default `127.0.0.1`), `port` (default `17654`),
     `authToken` (only if the server was started with one), `useTls`
     (only against a TLS-configured server).
4. Camera/scene placement: vehicle positions are metres relative to the
   HELLO_ACK origin, so centre the camera on the origin and scale views in
   metres (the sample net spans ≈1.8 km × 1.5 km — start ~1.5 km back).
   Roads/buildings are **not** drawn by this client yet (vehicles only);
   use ground/interactive framing until a net-export step lands.

## 3. Run the Python server first

Replay recorded M7 frames (simplest end-to-end check):

```powershell
.\.venv\Scripts\python.exe scripts\stream_frames.py --port 17654 --interval-s 0.05
```

Live TraCI streaming is measured by `scripts/measure_live_stream.py`
(ephemeral port, self-terminating); for a persistent live server use the
`ProtocolServer` + `live_source_factory` wiring shown there with a fixed
`--port` and optional `--auth-token`.

Then press **Play** in Unity. Expected console output:

```
[TrafficTwin] connecting to 127.0.0.1:17654 (TLS=False)
[TrafficTwin] session <id> scenario='m7_sample_replay' origin=(...) crs=EPSG:32645 label='SYNTHETIC ...'
```

Vehicles appear/move as `frame` messages arrive; pooled objects keep the
hierarchy under the auto-created `TrafficTwinVehicles` root. Call
`RequestResync()` (inspector button/toy script) to trigger a `snapshot`.

## Notes / limitations

- TLS: `ProtocolTransportClient` validates with platform defaults unless a
  `RemoteCertificateValidationCallback` is supplied in code. Self-signed
  server certs will fail validation by design.
- Auth: a server started with `auth_token` rejects HELLO without the exact
  token (`unauthorized` error); set the same token in the inspector.
- Rendering smoothing (`smoothRate`) interpolates for display only; it does
  not change simulation truth. No traffic is simulated in Unity.
- **50–60 GB project-content goal is not met by this client** — it is a
  small code deliverable; generated data stays git-ignored per
  `docs/STORAGE_BUDGET.md`.
