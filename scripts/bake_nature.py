"""Bake river channels, woodland candidates and northern relief for Unity."""
import argparse
import json
from urllib.request import urlretrieve
from PIL import ImageDraw
from bake_explorer import (CACHE, ROOT, OUT, PROJ, NORTH, WEST, NX, NZ, np, shp,
                           digest, Image, rasterio, reproject, Resampling)

TILE = "Copernicus_DSM_COG_10_N28_00_E085_00_DEM"


def width(name, tag):
    try:
        value = float(tag.removesuffix("m").strip())
        if 2 <= value <= 100:
            return value
    except ValueError:
        pass
    if "bagmati" in name.lower():
        return 32
    if any(s in name.lower() for s in ("bishnumati", "manohara", "hanumante")):
        return 18
    return 9


def channels():
    bounds = shp.box(WEST, NORTH-NZ*30, WEST+NX*30, NORTH)
    image = Image.new("L", (NX*6, NZ*6))
    km = 0
    draw = ImageDraw.Draw(image)
    paths = []
    with (CACHE/"nature.jsonl").open() as src:
        for line in src:
            _, name, tag, pts = json.loads(line)
            xy = list(zip(*PROJ.transform(*zip(*pts))))
            length = shp.LineString(xy).intersection(bounds).length
            if length <= 0:
                continue
            km += length/1000
            paths.append(([(round((x-WEST)/5), round((NORTH-y)/5)) for x,y in xy],
                          max(1, round(width(name, tag)/5))))
    for extra, value in [(2,95), (0,255)]:
        for line, size in paths:
            draw.line(line, value, size+extra, joint="curve")
    np.flipud(np.asarray(image)).tofile(OUT/"channels.bin")
    return image, dict(river_ways=len(paths), centerline_km=round(km,2))


def woods(mask):
    rgb = np.asarray(Image.open(OUT/"satellite.jpg")).astype(np.int16)
    r,g,b = rgb.transpose(2,0,1)
    dem = np.fromfile(OUT/"surface.bin",dtype="<f4",offset=20).reshape(NZ+1,NX+1)
    hills = np.repeat(np.repeat(dem[:-1,:-1]>180,3,0),3,1)
    green = (g>r+8)&(g>b+6)&(r<100)&hills
    green &= np.asarray(mask.resize((NX*3,NZ*3), Image.Resampling.BOX))==0
    cells = green.reshape(NZ*3//2,2,NX*3//2,2).all(axis=(1,3))
    cells.astype("u1").tofile(OUT/"woods.bin")
    return int(cells.sum())


def relief():
    arr = np.full((320,320),np.nan,dtype="f4")
    for file,sha in [("dem.tif","5a0ec09cda62bcacfccacae0724e6493bee8f3f6fe11fb0ef47ccf3fa3716194"),
                     ("north.tif","1590255a0ae7e8c1f49b277e287032a18a2e32c8e13c4c3298ed458f851cd3c7")]:
        if digest(CACHE/file)!=sha:
            raise ValueError(file)
        with rasterio.open(CACHE/file) as src:
            reproject(rasterio.band(src,1),arr,dst_crs="EPSG:32645",init_dest_nodata=False,
                      dst_transform=rasterio.transform.from_origin(305000,3160000,240,240),
                      resampling=Resampling.bilinear)
    if not np.isfinite(arr).all() or arr.min()<0 or arr.max()>8900:
        raise ValueError("incomplete relief")
    (arr-1300).astype("<f4").tofile(OUT/"ridges.bin")
    return round(float(arr.max()))


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--fetch",action="store_true")
    if parser.parse_args().fetch:
        urlretrieve(f"https://copernicus-dem-30m.s3.amazonaws.com/{TILE}/{TILE}.tif",CACHE/"north.tif")
    peak = relief()
    mask,stats = channels()
    stats.update(woodland_cells=woods(mask),highest_sample_m=peak)
    print(stats)
    (ROOT/"research/results/explorer/nature.json").write_text(json.dumps(stats,indent=2)+"\n")
