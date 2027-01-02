// Downloads and builds city tiles away from the page, so that riding stays smooth.
import { Land, fetchGz } from "./land.mjs";
import { build, read } from "./city.mjs";
let land, palette;
onmessage = async ({ data: m }) => {
  try {
    if (m.land) { land = new Land(m.land); palette = m.palette; return; }
    const parts = read(await fetchGz(`tiles/${m.id}.bin.gz`));
    const out = build(parts, land, m.cx, m.cz, m.detail, palette);
    postMessage({ id: m.id, out }, [out.near.v.buffer, out.near.i.buffer, out.trim.v.buffer, out.trim.i.buffer]);
  } catch (e) { postMessage({ id: m.id, error: e.message }); }
};
