# Kathmandu core • engineering checkpoint

## Scope and sequence

The working four-signal research model and regional Unity 2022.3 Explorer remain independent. The core uses the existing EPSG:32645 grid. Columns 18–42 and rows 24–44 of the 480 m grid cover 328665–340665 m east and 3059895–3069975 m north. This choice spans 12 × 10.08 km (120.96 km²) around the existing study and includes the palace, Boudhanath, Patan and Kirtipur. It does not cover all of Bhaktapur. Local scene coordinates use east and north relative to (334488.94, 3066643.29) m with a 1300 m height offset. A projected metre and a Unity unit have the same scale.

1. Preserve the original pipeline. Export and test the 14 native UHD regional views and the north/south coverage check.
2. Run the core in a separate HDRP project. Pin Unity, Cesium and render packages. Keep the same local grid, bounded active tiles, and a separate overview. Retain editable OSM-derived geometry, archived traffic and the offline path.
3. Validate the coverage, projection, road offsets, source rights and height attribution. Add licensed observations where available. Keep aerial observations distinct from synthetic façades.
4. Check reference frames, generate an actual flythrough, measure resources and benchmark the delivery. Evaluate online options only when coverage, permission and credentials allow.
5. Expose geographically bounded inventory and provenance through local read-only tools. Keep raw data, model output, time, and simulated state distinct. Record unresolved validation and access limits.

## Starting state

On 31 December 2026 the repository had 927 tracked paths at 414727b on main. Earlier milestones cover OSM extraction, SUMO network conversion, mixed vehicle experiments, the streaming valley, desktop/WebGL clients and reproducible research. Branches include a pre-rewrite checkpoint and a project site. Keep the independent research records and the URP project settings intact.

Windows 11 reported 16,478,072 KiB usable memory, approximately 5 GB then available, 32.68 GB free disk, i7-13500HX and RTX 5060 Laptop with 8,151 MiB VRAM, driver 610.74. Unity 2022.3.62f3 and 6000.7.0f1 were available. The Explorer uses URP 14.0.12. Addressables 1.22.3, Recorder, Python, SUMO, FFmpeg, git, GitHub CLI, uv, and Node were available. Initial active MCP tools came from the Codex app, computer use and Node. No project GIS or rendering MCP was active. No plugin-directory search API was available in the session. Avoid installing redundant general-purpose command bridges.
