"""Serve live corridor SUMO frames to Unity on loopback, with network signal programs."""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from traffic_twin.protocol.live_source import live_source_factory
from traffic_twin.protocol.server import ProtocolServer
from traffic_twin.sumo.smoke import find_sumo_executable


def main():
    folder = ROOT / ".ktdt_cache/experiments"
    offsets = (-326888.94, -3053273.29)
    source = live_source_factory(
        sumo_executable=find_sumo_executable(),
        network_path=ROOT/"data/derived/s6_subnet/corridor.net.xml",
        routes_path=folder/"s8_sweep/demand/balanced_03000/seed_0201/routes.rou.xml",
        net_offset_xy=offsets, tripinfo_path=folder/"live-tripinfo.xml",
        frame_stride_steps=1, end=3600, seed=201)
    with ProtocolServer(source, port=17654, origin_easting_m=334488.94,
                        origin_northing_m=3066643.29, net_offset_xy=offsets,
                        scenario_id="narayanhiti_live", synthetic_label="Synthetic demand",
                        send_interval_s=1) as server:
        print("Live corridor on 127.0.0.1:17654", flush=True)
        while True:
            time.sleep(1)


if __name__ == "__main__":
    main()
