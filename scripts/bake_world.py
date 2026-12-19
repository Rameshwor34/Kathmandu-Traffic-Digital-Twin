"""M14. Convert verified S4 rasters and OSM polygons to Unity mesh batches."""
import gzip
import hashlib
import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from traffic_twin.proj_env import isolate_proj_environment
isolate_proj_environment()

import geopandas as gpd
import numpy as np
import rasterio
import shapely as shp
from PIL import Image
from rasterio.fill import fillnodata

S4 = ROOT / "data/derived/s4_geodata"
OUT = ROOT / ".ktdt_cache/world"
ORIGIN = np.array([334488.94, 3066643.29])
DATUM = 1300
FILES = {
    "dem/dem_utm.tif": "31e4d8ce9487b0d6cc7683eefba9eaef5604c45859514d1f0fb13978e82b41a0",
    "sentinel/sentinel_utm.tif": "4ec127a1c1afcfa8ade3a02115495c3ee9dcd17dbf225bdc4c52ab9c1f0d9e87",
    "buildings/buildings.parquet": "64ed10c2eba20b87852edba2a126453b617bea7744a21c09da5241b0f197fb9a",
}


def batch(stream, kind, points):
    if not np.isfinite(points).all() or points.size % 9:
        raise ValueError("invalid mesh batch")
    stream.write(struct.pack("<ii", kind, points.size // 3))
    stream.write(points.astype("<f4").tobytes())


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for name, digest in FILES.items():
        if hashlib.sha256((S4/name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"S4 input mismatch: {name}")
    with rasterio.open(S4/"sentinel/sentinel_utm.tif") as src:
        rgb = src.read([3, 2, 1]).transpose(1, 2, 0)
        bounds = src.bounds
    rgb = np.clip((np.nan_to_num(rgb)-.015)/.28, 0, 1)**.75
    Image.fromarray((255*rgb).astype("uint8")).save(OUT/"satellite.png")
    with rasterio.open(S4/"dem/dem_utm.tif") as src:
        dem = src.read(1)-DATUM
        valid = np.isfinite(dem)
        # Extend only the boundary samples for interpolation at clipped footprints.
        dem = fillnodata(dem, mask=valid.astype("uint8"), max_search_distance=4)
        x0, z0 = np.array(src.xy(0, 0))-ORIGIN

    def elevation(xz):
        x, z = xz.T
        u, v = (x-x0)/30, (z0-z)/30
        i, j = np.floor(u).astype(int), np.floor(v).astype(int)
        a, b = u-i, v-j
        # Match the mesh diagonal, including slopes under the road ribbons.
        return np.where(a+b <= 1,
            dem[j, i]*(1-a-b)+dem[j, i+1]*a+dem[j+1, i]*b,
            dem[j+1, i+1]*(a+b-1)+dem[j+1, i]*(1-a)+dem[j, i+1]*(1-b))

    y, x = np.indices(dem.shape)
    points = np.stack([x0+x*30, dem, z0-y*30], axis=-1)
    j, i = np.where(valid[:-1,:-1] | valid[1:,:-1] | valid[:-1,1:] | valid[1:,1:])
    cells = np.stack([points[j,i],points[j,i+1],points[j+1,i],points[j+1,i+1]], axis=1)
    buildings = gpd.read_parquet(S4/"buildings/buildings.parquet")
    if buildings.crs.to_epsg() != 32645:
        raise ValueError("building CRS")
    recording = json.loads(gzip.decompress((ROOT/"viewer/data/corridor.json.gz").read_bytes()))
    shift = ORIGIN + recording["offset"]
    temp = OUT/"world.tmp"
    with temp.open("wb") as stream:
        stream.write(b"KTW1")
        stream.write(struct.pack("<4f", bounds.left-ORIGIN[0], bounds.bottom-ORIGIN[1],
                                 bounds.right-bounds.left, bounds.top-bounds.bottom))
        batch(stream, 0, cells[:, [0,1,2,2,1,3]])
        roads = []
        for line in recording["roads"]:
            coords = np.asarray(shp.segmentize(shp.LineString(line), 4).coords)-shift
            delta = np.gradient(coords, axis=0)
            normal = delta[:, ::-1]*[1,-1]*1.65/np.maximum(.001,np.linalg.norm(delta,axis=1)[:,None])
            left, right = coords-normal, coords+normal
            strip = np.stack([left[:-1],left[1:],right[:-1],right[:-1],left[1:],right[1:]],axis=1)
            roads.append(strip.reshape(-1,2))
        road = np.concatenate(roads)
        batch(stream, 1, np.insert(road,1,elevation(road)+.23,axis=1))

        centres = shp.get_coordinates(shp.point_on_surface(buildings.geometry.array))-ORIGIN
        levels = elevation(centres)
        heights = buildings.render_height_m.to_numpy()
        tiles = np.floor(centres/500).astype(int)
        for tile in np.unique(tiles, axis=0):
            ids = np.where((tiles == tile).all(axis=1))[0]
            poly, parent = shp.get_parts(buildings.geometry.array.take(ids),return_index=True)
            poly = shp.orient_polygons(poly)
            triangles, owners = shp.get_parts(shp.constrained_delaunay_triangles(poly),return_index=True)
            corners = shp.get_coordinates(triangles).reshape(-1,4,2)[:,:3]-ORIGIN
            reverse = shp.is_ccw(shp.get_exterior_ring(triangles))
            corners[reverse] = corners[reverse,::-1]
            roof = levels[ids]+heights[ids]
            tops = np.insert(corners.reshape(-1,2),1,np.repeat(roof[parent[owners]],3),axis=1)
            batch(stream, 2, tops)
            rings, owner = shp.get_rings(poly,return_index=True)
            xy, ring = shp.get_coordinates(rings,return_index=True)
            xy -= ORIGIN
            k = np.where(ring[1:]==ring[:-1])[0]
            roofline = np.insert(xy,1,roof[parent[owner[ring]]],axis=1)
            bottom = np.insert(xy,1,np.minimum(elevation(xy),levels[ids][parent[owner[ring]]])-1,axis=1)
            walls = np.stack([bottom[k],roofline[k],bottom[k+1],bottom[k+1],roofline[k],roofline[k+1]],axis=1)
            batch(stream, 3, walls)
    temp.replace(OUT/"world.bin")
    report = dict(crs=32645, origin=ORIGIN.tolist(), vertical_datum_m=DATUM, inputs=FILES,
                  features=len(buildings), terrain_cells=len(cells), lanes=len(roads))
    (OUT/"manifest.json").write_text(json.dumps(report,indent=2))
    print(report)


if __name__ == "__main__":
    main()
