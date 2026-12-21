"""Make the explorer basemap from two Sentinel-2 L2A true-colour COG windows."""
import json
from urllib.request import urlretrieve

from PIL import ImageFilter
from bake_explorer import CACHE, ROOT, WEST, NORTH, NX, NZ, Image, digest, np, rasterio

DATES = ("20261220", "20261130")
BASE = "https://sentinel-cogs.s3.us-west-2.amazonaws.com/sentinel-s2-l2a-cogs/45/R/UL"
TARGET = ROOT/"assets/imagery/kathmandu-2026.jpg"


def source(date):
    scene = f"S2C_45RUL_{date}_0_L2A"
    prefix = f"{BASE}/{date[:4]}/{int(date[4:6])}/{scene}"
    classes = CACHE/f"{scene}-scl.tif"
    visual = CACHE/f"{scene}-visual.npy"
    if not classes.exists():
        urlretrieve(prefix+"/SCL.tif", classes.with_suffix(".part"))
        classes.with_suffix(".part").replace(classes)
    if not visual.exists():
        with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="3"):
            with rasterio.open(prefix+"/TCI.tif") as src:
                if src.crs.to_epsg() != 32645 or src.res != (10,10):
                    raise ValueError("Unexpected TCI grid")
                col, row = ~src.transform * (WEST, NORTH)
                if (col, row) != (2002.5, 1852.5):
                    raise ValueError("Unexpected grid alignment")
                data = src.read(window=rasterio.windows.Window(2002,1852,NX*3+1,NZ*3+1))
        np.save(visual, data)
    data = np.load(visual)
    if data.shape != (3,NZ*3+1,NX*3+1) or data.dtype != np.uint8:
        raise ValueError("Invalid TCI window")
    # The requested pixel centres fall halfway between source samples on both axes.
    pairs = data[:, :-1].astype("u2") + data[:, 1:]
    rgb = ((pairs[:, :, :-1]+pairs[:, :, 1:]+2)//4).astype("u1").transpose(1,2,0)
    with rasterio.open(classes) as src:
        if src.crs.to_epsg() != 32645 or src.res != (20,20):
            raise ValueError("Unexpected SCL grid")
        x, y = ~src.transform * (WEST+5, NORTH-5)
        scl = src.read(1)[(y+np.arange(NZ*3)*.5).astype(int)[:,None], (x+np.arange(NX*3)*.5).astype(int)]
    info = dict(scene=scene, tci=prefix+"/TCI.tif", scl=prefix+"/SCL.tif",
                scl_sha256=digest(classes), window_sha256=digest(visual))
    return rgb, scl, info


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    a, classes, first = source(DATES[0])
    b, fallback, second = source(DATES[1])
    # Retain terrain shadows (class 2). Buffer cloud, cirrus and cloud-shadow pixels by 40 m.
    reject = ~np.isin(classes, [2,4,5,6,11])
    mask = Image.fromarray(reject.astype("u1")*255).filter(ImageFilter.MaxFilter(9))
    patch = (np.asarray(mask)>0) & np.isin(fallback, [2,4,5,6,11])
    if np.any(reject & ~patch):
        raise ValueError("No usable scene at a rejected pixel")
    a[patch] = b[patch]
    Image.fromarray(a).save(TARGET, quality=94, subsampling=0)
    info = dict(credit="Contains modified Copernicus Sentinel data 2026",
                source="https://registry.opendata.aws/sentinel-2-l2a-cogs/",
                scenes=[first, second], epsg=32645, west=WEST, north=NORTH,
                pixel_metres=10, pixels=int(patch.size), replacement_pixels=int(patch.sum()),
                sha256=digest(TARGET))
    TARGET.with_suffix(".json").write_text(json.dumps(info, indent=2)+"\n")
    print(info)


if __name__ == "__main__":
    main()
