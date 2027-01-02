# Ride the valley

[Play it in the browser](https://rameshwor34.github.io/Kathmandu-Traffic-Digital-Twin/ride/). It needs no installation, account or payment, and shows no advertisements.

A motorcycle game on the project's mapped 120 km² core: Kathmandu, Patan, Kirtipur and the Ring Road. The streets, building outlines, lanes and place names come from OpenStreetMap. House fronts, shops, signs, electricity poles, people, parked vehicles and jobs are invented. Most building heights are estimates. Traffic is simulated in the browser and is not measured. None of this is used by the research experiments.

## What you can do

| | |
|---|---|
| Ride | Three invented motorcycles, two riders, from behind or through the rider's eyes |
| Tricks | Wheelies, stoppies, drifts and burnouts, each balanced by hand. Lose the balance and you fall |
| Find the way | Search 78 places and 1,948 streets, or click any point on the map. A blue line on the road, a direction board with the next turn and its street, and a small map that turns with you. Leave the line and it finds a new way. Or start straight from the chosen place |
| Jobs | Eight errands and three tours, some against the clock or with a parcel that suffers from knocks. Game money buys engine, tyre and brake parts |
| On foot | Greet people, turn prayer wheels, light butter lamps, scare the pigeons |
| Light and weather | Morning, golden hour, dusk, dry or rain. Wet roads have less grip |
| Pictures | Turn the camera round the rider, take a selfie, save a PNG |
| Phone | Left and right buttons or a round stick |

Keys: W S A D or arrows, Space (rear brake), F (trick), E (on and off), N (greet), H (horn), V (view), C and X (photo, selfie), M, J, G (map, jobs, garage).

## How it works

`scripts/pack_ride_web.py` cuts the Core120 bake into 517 tiles of 480 m with data. All tiles together take 28 MB and a tile averages 53 kB. The page loads about 25 MB to start and then only the tiles round the rider. `scripts/pack_ride_hero.py` packs the close-up motorcycle and both seated riders.

| File in `viewer/ride/` | Holds |
|---|---|
| `city.mjs`, `worker.mjs` | Turn a tile into walls, shops, balconies, poles, roofs and roads, away from the page's own thread |
| `land.mjs` | Heights of the land |
| `roads.mjs` | 224,901 directed lanes: street names, shortest legal routes, turns, and traffic |
| `moto.mjs` | The motorcycle |
| `jobs.mjs` | Jobs, tours, money and the book of places |
| `paint.mjs`, `square.mjs` | Materials, sky and light; the five detailed squares from `viewer/street/` |
| `ride.mjs` | Everything else on the page |

Vehicles follow the Intelligent Driver Model (Treiber, Hennecke and Helbing, 2000) along the lanes, wait at a junction while a crossing path is in use, and brake for people and the rider. The model's settings are chosen by hand for a lively street. They are not fitted to Kathmandu and say nothing about its real traffic.

An outline sometimes crosses a mapped lane, either because a passage runs under the house or because of small mapping errors. Such a wall starts 3.5 m above the lane, so that every lane can be ridden. This changed 98,042 of 1,070,552 drawn walls.

## Checks

`python -m pytest tests/test_viewer/test_ride.py` runs `ride_check.mjs` in Node: the tile format, walls and passages, routes and turns, traffic that keeps its distance and stops for people, the three motorcycles, falls, and every job from start to pay.

On 2 January 2027:

- A scripted rider followed the routes of all eight jobs over the real tiles without traffic. Seven reached the goal, and the eighth kept circling 40 m before it. The script steers worse than a person and fell up to four times on a route.
- On the published page with live traffic the script took the medicine job, was placed 500 m before its goal, delivered it and was paid.
- On the RTX 5060 laptop at 1024×768, drawing a frame and waiting for it took a median of 8.8 to 10.2 ms in three places, with 95% of frames within 11.4 ms. Single frames took up to 112 ms, most likely while new streets arrive. The page reported no errors. Loading was not part of this.
- Phone layouts were checked at 844×390 and 390×844 in an emulator. **Speed on a real phone is NOT VERIFIED.**

## Beside Yatra: Kathmandu

[Yatra](https://yatrakathmandu.com) is an independent motorcycle game set in the same city and was the yardstick for this page. Nothing was copied from it. The facts below come from its website and App Store page and from a short look at its start in Basantapur on 2 January 2027. It was not played through, and "better" is for players to judge.

| | This page | Yatra |
|---|---|---|
| Where it runs | Any browser with WebGL 2 | Browser, iPhone app |
| First download | About 25 MB | About 140 MB on a computer and 60 MB on a phone, by its own account. 1.1 GB as an app |
| Advertisements | None | Banner in the free iPhone app |
| Source | Public | Closed, all rights reserved |
| Area | 120 km² core with Patan, Kirtipur and the Ring Road | Also Bhaktapur, and a first version of Pokhara |
| Places to find | 78 | 68 |
| Traffic | Up to 80 vehicles near the rider on 224,901 mapped lanes, with junction rules | Present, rules not published |
| Rain | Yes, with less grip | In the app |
| **Where Yatra is ahead** | | Pokhara with boats, Bhaktapur, food to eat, a phone, finer character animation, more landmarks modelled by hand |

## Limits

Only Basantapur, Patan, Boudhanath, Swayambhu and a main road near Thamel have detailed models. Other temples use one of six general forms on their mapped footprint. Pashupatinath has no model of its own. The white tower at Dharahara is a simple shape. Roads follow the land and have no bridges or underpasses. The snow peaks are drawn from noise. Do not use the map to find your way in the real city.
