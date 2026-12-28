"""Exploratory transfer using two pinned RESCO schedules and synthetic KTDT fleets."""

import argparse
import json
import random
import subprocess
import xml.etree.ElementTree as ET
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import historical_mix as hm
import run_resco_information as resco
from analyse_robustness import text
from run_mix_confirmation import ARMS, CACHE, OUT, batch

from traffic_twin.experiments.demand import render_trips_xml
from traffic_twin.robustness.backend import run_inprocess

STAGES = {"cologne1": (2, 6), "ingolstadt1": (0, 2, 4)}
SEEDS = range(93101, 93121)


def setup(folder, city):
    netfile = folder / f"{city}.net.xml"
    net = ET.parse(netfile)
    logic = net.find("tlLogic")
    signal = logic.attrib["id"]
    phases = logic.findall("phase")
    states = [phases[i].attrib["state"] for i in STAGES[city]]
    links = [c for c in net.findall("connection") if c.get("tl") == signal]
    indices = [int(c.attrib["linkIndex"]) for c in links]
    if len(net.findall("tlLogic")) != 1 or sorted(indices) != list(
        range(len(states[0]))
    ):
        raise ValueError("expected one signal and one movement per index")
    if any(not any(state[i] in "Gg" for state in states) for i in indices):
        raise ValueError("unserved connection")
    approaches = batch.approach_edges(batch.parse_sumo_net(netfile), [signal], 150)
    if not {c.attrib["from"] for c in links} <= set(approaches[signal]):
        raise ValueError("missing approach edge")
    return netfile, signal, {signal: [(30.0, s) for s in states]}, approaches


def fleets(folder, city):
    paths = resco.routes_by_id(folder, city)
    trips = ET.parse(folder / f"{city}.rou.xml").findall("trip")
    begin = int(ET.parse(folder / f"{city}.sumocfg").find("time/begin").attrib["value"])
    if (
        len(trips) != len(paths)
        or len(trips) != {"cologne1": 2015, "ingolstadt1": 1716}[city]
    ):
        raise ValueError("unexpected source trips")
    for seed in SEEDS:
        rng = random.Random(f"resco-mix-v1|{city}|{seed}")
        root = ET.fromstring(render_trips_xml([]))
        for t in trips:
            ident = t.attrib["id"]
            sec = round(float(t.attrib["depart"]) - begin, 3)
            if not 0 <= sec < 3600:
                raise ValueError("trip outside horizon")
            kind = rng.choices(
                list(hm.DEFAULT_MIX), weights=list(hm.DEFAULT_MIX.values())
            )[0]
            node = ET.SubElement(
                root, "vehicle", id=ident, type=kind, depart=str(sec), departLane="best"
            )
            ET.SubElement(node, "route", edges=" ".join(paths[ident]))
        name = f"{city}/{seed}"
        base = CACHE / "external" / name / "45.rou.xml"
        base.parent.mkdir(exist_ok=True, parents=True)
        ET.ElementTree(root).write(base, encoding="utf8", xml_declaration=True)
        stress = base.with_name("69.rou.xml")
        n, a, b = hm.promote(base, stress, name)
        yield seed, [(45, base, a, n), (69, stress, b, n)]


def execute(job):
    (
        city,
        seed,
        mix,
        path,
        count,
        n,
        network,
        family,
        timing,
        params,
        timeline,
        no_timeout,
    ) = job
    netfile, signal, programs, approaches = network
    context = batch.ControllerContext(
        timing=timing, programs=programs, approaches=approaches
    )
    workdir = path.parent / str(mix) / family
    if no_timeout:
        workdir = workdir / "no_timeout"
    metrics = run_inprocess(
        net_path=netfile,
        routes_path=path,
        controller=batch.make_controller(family, params, context),
        approaches=approaches,
        signals=[signal],
        timeline=timeline,
        seed=seed,
        workdir=workdir,
        timing=timing,
        time_to_teleport_s=-1 if no_timeout else 300,
    )
    log = (workdir / "sumo.log").read_text(encoding="utf8")
    return {
        "city": city,
        "seed": seed,
        "mix": mix,
        "family": family,
        "scheduled": n,
        "motorcycles": count,
        "routes_sha256": batch.sha(path),
        "uncontrolled_warning": int("no controlling detector" in log),
        **metrics,
    }


def run(root, workers, no_timeout):
    if (
        subprocess.check_output(
            ["git", "-C", root, "rev-parse", "HEAD"], text=True
        ).strip()
        != resco.PIN
        or subprocess.check_output(
            ["git", "-C", root, "status", "--porcelain"], text=True
        ).strip()
    ):
        raise ValueError("requires clean pinned RESCO checkout")
    study = batch.load_study("r1")
    selection = json.loads((hm.R1 / "selection.json").read_text())["families"]
    shares = batch.design_shares(study)
    jobs = []
    for city in STAGES:
        folder = root / "resco_benchmark/environments" / city
        network = setup(folder, city)
        for seed, files in fleets(folder, city):
            for mix, path, count, n in files:
                for family in ARMS:
                    setting = hm.settings.make(
                        family, selection[family]["global"]["values"]
                    )
                    job = batch.make_job(
                        study,
                        setting,
                        ("balanced", 2000, seed),
                        {"path": path, "sha256": batch.sha(path)},
                        shares,
                        ("", ""),
                    )
                    jobs.append(
                        (
                            city,
                            seed,
                            mix,
                            path,
                            count,
                            n,
                            network,
                            family,
                            job["timing"],
                            job["parameters"],
                            job["timeline"],
                            no_timeout,
                        )
                    )
    with ProcessPoolExecutor(workers) as pool:
        rows = list(pool.map(execute, jobs))
    name = "external_no_timeout.csv" if no_timeout else "external.csv"
    (OUT / name).write_text(text(rows), encoding="utf8", newline="\n")
    print(len(rows), "external runs")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("resco", type=Path)
    p.add_argument("--workers", type=int, default=3)
    p.add_argument("--no-timeout", action="store_true")
    a = p.parse_args()
    run(a.resco.resolve(), a.workers, a.no_timeout)
