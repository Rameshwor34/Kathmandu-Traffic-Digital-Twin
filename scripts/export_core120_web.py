"""Generate a lightweight film and gallery for the Pages deployment from Unity captures."""
from pathlib import Path
import json
import subprocess

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / ".ktdt_cache/core120"
WEB = BASE / "web"
GUIDE = ROOT / "scripts/core120_guide.html"


def ffmpeg(source, target, *flags):
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(source),
                    *flags, str(target)], check=True)


def browser_guide(page):
    """Keep local launcher instructions and checksum links out of the public build."""
    start = page.index('<section class="split" id="guide">')
    end = page.index('<section id="film">', start)
    page = page[:start] + """<section class="split" id="guide">
<div><b>01 &nbsp; / &nbsp; Explore in your browser</b><h2>Which way to Boudha?</h2>
<p>Start in Patan Durbar Square. Pick Boudhanath, then swap the two pins. The return route can take different streets because the model follows directed lanes and junction turns.</p>
<p>The dashed lines show the gap between each pin and its nearest eligible lane. Try another destination in English or search for ठमेल.</p>
<div class="actions"><a href="map/" class="cta">Try the route ↗</a><a href="../unity/" class="cta secondary">Drive in 3D ↗</a></div>
<p style="margin-top:1em;font-size:.9rem">The separate browser simulation lets you drive a car or follow a bus. In the desktop Unity editor, <a href="https://github.com/Rameshwor34/Kathmandu-Traffic-Digital-Twin/blob/main/docs/Core120Riding.md">motorcycles and nearby traffic can yield at crossings</a>. The gallery shows the updated street views. The film shows the previous build. All traffic is simulated.</p></div>
<a href="map/" aria-label="Explore the route map"><img src="previews/Route.jpg" alt="Patan to Boudhanath route in the city guide" width="1280" style="height:auto;aspect-ratio:auto"></a>
</section>
""" + page[end:]
    replacements = [
        ('<title>', '<link rel="icon" href="data:,"><title>'),
        ('<div class="logo">', '<a href="../" aria-label="KTDT research home" class="logo">'),
        ('<b>KTDT</b></div>', '<b>KTDT</b></a>'),
        ('href="map.html"', 'href="map/"'),
        ('href="#guide">Controls', 'href="#guide">Explore'),
        ('Kathmandu-Journey-4K.mp4', 'Journey.mp4'),
        ('· &nbsp; 4K', '· &nbsp; HD'),
        ('Five separate Unity shots, rendered offline at native 3840 × 2160.',
         'Five Unity shots rendered at 3840 × 2160 and reduced to 1280 × 720 for the web.'),
        ('03 &nbsp; / &nbsp; Native UHD', '03 &nbsp; / &nbsp; Unity gallery'),
        ('Open any view for the original full-resolution image.', 'Open a view to inspect the 1600 × 900 preview.'),
        ("a.href=file+'.png'", "a.href=img.src"),
        ('<a href="SHA256SUMS.txt">Checksums</a>', '<a href="../">Return to the study</a>'),
    ]
    for old, new in replacements:
        if old not in page:
            raise ValueError(f"Guide markup changed at {old}")
        page = page.replace(old, new)
    if any(key in page for key in ("Launch Kathmandu", ".lnk", "map.html", "SHA256SUMS", "4K.mp4")):
        raise ValueError("Local references in web build")
    return page


def build():
    previews = WEB / "previews"
    previews.mkdir(parents=True, exist_ok=True)
    page = browser_guide(GUIDE.read_text(encoding="utf8"))
    for name in ("Boudhanath", "Ride", "Dharahara", "Swayambhu", "Rider", "Shops", "Overhead", "Sunset", "Ridges", "Crossing"):
        ffmpeg(BASE / "tour" / (name + ".png"), previews / (name + ".jpg"),
               "-vf", "scale=1600:-2:flags=lanczos", "-frames:v", "1", "-q:v", "3")
    movie = WEB / "Journey.mp4"
    ffmpeg(BASE / "guide/Kathmandu-Journey-4K.mp4", movie,
           "-vf", "scale=1280:720:flags=lanczos", "-an", "-c:v", "libx264",
           "-crf", "20", "-threads", "5", "-preset", "medium", "-movflags", "+faststart")
    info = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0",
                                    "-show_streams", "-of", "json", str(movie)])
    track = json.loads(info)["streams"][0]
    if (track["width"], track["height"], track["avg_frame_rate"], int(track["nb_frames"])) != (1280,720,"24/1",600):
        raise ValueError("Unexpected web film")
    (WEB / "index.html").write_text(page, encoding="utf8")
    print("Web gallery in", WEB, "Add the route explorer and its Route.jpg preview before deployment.")


if __name__ == "__main__":
    build()
