# Ride the valley

[Play it in the browser](https://rameshwor34.github.io/Kathmandu-Traffic-Digital-Twin/ride/). It needs no installation, account or payment, and shows no advertisements.

A motorcycle game on the project's mapped 120 km² core (Kathmandu, Patan, Kirtipur and the Ring Road) and on 64 km² east of it, to Bhaktapur and Changu Narayan. The streets, building outlines, lanes and place names come from OpenStreetMap. House fronts, pitched roofs in the old towns, shops, signs, electricity poles, people, parked vehicles and jobs are invented. Most building heights are estimates. Traffic is simulated in the browser and is not measured. None of this is used by the research experiments.

## What you can do

| | |
|---|---|
| Ride | Three invented motorcycles, two riders, from behind or through the rider's eyes |
| Tricks | Wheelies, stoppies, drifts and burnouts, each balanced by hand. Lose the balance and you fall. While rolling: hands free, namaste, or standing on the pegs |
| Races | Five courses against the clock, with gold, silver and bronze times. Your best ride comes along as a pale ghost |
| Find the way | Search 97 places and 2,086 streets, or click any point on the map. A blue line on the road, a direction board with the next turn and its street, and a small map that turns with you. Leave the line and it finds a new way. Or start straight from the chosen place |
| Jobs | Ten errands and four tours, some against the clock or with a parcel that suffers from knocks. Game money buys engine, tyre and brake parts |
| Phone calls | People ask for a lift or send a parcel between two of the 97 places, without end. A passenger sits behind the rider, and hard knocks lower the pay. The phone also holds a radio with three stations that the page composes while it plays, the clues of the mask hunt and your last twelve saved pictures |
| Mask hunt | Twelve Lakhe masks, each near a known place and with a clue |
| On foot | Greet people, eat momo, pani puri, sel roti or Bhaktapur's juju dhau at a stall, turn prayer wheels, light butter lamps, scare the pigeons |
| People | Sixteen figures, four of them children, who cheer at tricks and answer a namaste |
| Animals | Dogs, cows, and monkeys by Swayambhu and Pashupatinath. Dogs and monkeys run from the motorcycle; a cow does not. Kites fly over the old towns by day. Where they are is invented |
| Bridges | Ride over the mapped bridges and flyovers, or under them |
| Light and weather | Morning, golden hour, dusk, night, or a day that passes in 15 minutes; dry or rain. After dark, strings of lamps hang down some house fronts. Wet roads have less grip |
| Pictures | Turn the camera round the rider, take a selfie, save a PNG |
| Phone | Left and right buttons or a round stick |
| Controller | Left stick, triggers and buttons of a standard game controller |
| Without a connection | Options keeps the whole valley on the device (82 MB). Browsers that allow it can install the page as an app |

Keys: W S A D or arrows, Space (rear brake), F (trick), 1 2 3 (hands free, namaste, stand), E (on and off), N (greet, eat), H (horn), V (view), C and X (photo, selfie), O, Y, R (phone, take the call, radio), M, J, G (map, jobs, garage).

## How it works

`scripts/pack_ride_web.py` cuts the Core120 bake into tiles of 480 m and adds the eastern tiles; `scripts/ride_lanes.py` makes the eastern lanes from OpenStreetMap. All tiles together take 36 MB. On the laptop the start took 21.8 MB, and after that only the tiles round the rider are fetched. `scripts/pack_ride_hero.py` packs the close-up motorcycle and both riders in eight poses. The page blends them: the rider leans and looks into bends, lies low at speed and puts a foot down to stop. `scripts/ride_shut_lanes.mjs` lists lanes that a wall of a hand-made square or landmark closes; the route finder and the traffic leave those 80 out.

| File in `viewer/ride/` | Holds |
|---|---|
| `city.mjs`, `worker.mjs` | Turn a tile into walls, shops, balconies, poles, roofs and roads, away from the page's own thread |
| `land.mjs` | Heights of the land |
| `animals.mjs`, `hunt.mjs`, `music.mjs` | Animals, the mask hunt and the radio. All models, pictures and notes are made by code in this project |
| `roads.mjs` | 279,875 directed lanes: street names, shortest legal routes, turns, and traffic |
| `moto.mjs` | The motorcycle |
| `bridges.mjs` | 407 mapped bridges as surfaces to ride on |
| `landmarks.mjs` | This project's own models of twelve landmarks and two far views of stupas |
| `races.mjs` | Races, medals and ghosts |
| `sw.js`, `app.webmanifest` | Riding without a connection, and the installed app |
| `jobs.mjs` | Jobs, tours, money and the book of places |
| `paint.mjs`, `square.mjs` | Materials, sky and light; the five detailed squares from `viewer/street/` |
| `ride.mjs` | Everything else on the page |

Vehicles follow the Intelligent Driver Model (Treiber, Hennecke and Helbing, 2000) along the lanes, wait at a junction while a crossing path is in use, and brake for people and the rider. The model's settings are chosen by hand for a lively street. They are not fitted to Kathmandu and say nothing about its real traffic.

An outline sometimes crosses a mapped lane, either because a passage runs under the house or because of small mapping errors. Such a wall starts 3.5 m above the lane, so that every lane can be ridden. This changed 116,767 of 1,458,148 drawn walls.

Three more things are guesses. About 9,000 plain oblong houses in the old towns get a tiled two-sided roof, because the map rarely says what a roof looks like. Bridges rise in a slight arch from bank to bank. Sixty-three footbridges that cross a road are lifted 5.2 m. Only the places of houses and bridges are mapped.

## Checks

`python -m pytest tests/test_viewer/test_ride.py` runs `ride_check.mjs` in Node: the tile format, walls and passages, routes and turns, traffic that keeps its distance and stops for people, the three motorcycles, falls, and every job from start to pay.

On 2 January 2027:

- A scripted rider followed the routes of all ten jobs over the real tiles, without traffic or bridges. Nine reached the goal, among them both between Bhaktapur and the city (11 and 12 km), and one kept circling 40 m before it. The script steers worse than a person and fell up to six times on a route.
- A computed ride along every lane that lies on a bridge deck went up on the deck on 241 of 245 lanes.
- On the published page with live traffic the script took the medicine job, was placed 500 m before its goal, delivered it and was paid.
- On the published page a scripted rider finished the race from Thamel to Basantapur, was given gold and left a ghost. The gold time was made stricter afterwards. The first attempt had found the closed lanes.
- In Chromium the whole valley was stored, the connection was cut, and the page opened again and drew Bhaktapur without an error. Not tried on a phone.
- On the RTX 5060 laptop at 1024×768, drawing a frame and waiting for it took a median of 9.7 ms in Asan and 10.5 ms before Nyatapola, and 15.2 ms in the crowd of Basantapur (95% within 12.4, 12.8 and 17.6 ms). The longest frame was 33 ms. Along 525 m of the Ring Road at 79 km/h, with new streets arriving, the median was 6.8 ms and the longest frame 18 ms. The earlier version had single frames of 112 ms. New streets now go to the graphics card one tile per frame. Loading was not part of this.
- Phone layouts were checked at 844×390 and 390×844 in an emulator. **Speed on a real phone is NOT VERIFIED.**

## Beside Yatra: Kathmandu

[Yatra](https://yatrakathmandu.com) is an independent motorcycle game set in the same city and was the yardstick for this page. Nothing was copied from it. The facts below come from its website and App Store page and from a short look at its start in Basantapur on 2 January 2027. It was not played through, and "better" is for players to judge.

| | This page | Yatra |
|---|---|---|
| Where it runs | Any browser with WebGL 2 | Browser, iPhone app |
| First download | About 22 MB | About 140 MB on a computer and 60 MB on a phone, by its own account. 1.1 GB as an app |
| Advertisements | None | Banner in the free iPhone app |
| Source | Public | Closed, all rights reserved |
| Area | 184 km²: Kathmandu, Patan, Kirtipur, Bhaktapur and the Ring Road | Kathmandu, Patan, Bhaktapur, Kirtipur, the Ring Road, and a first version of Pokhara |
| Places to find | 97 | 68 |
| Without a connection | Yes, in the browser | Not checked |
| Races with a ghost | Five | Not seen |
| Game controller | Yes | Not checked |
| Traffic | Up to 80 vehicles near the rider on 279,875 mapped lanes, with junction rules | Present, rules not published |
| Rain | Yes, with less grip | In the app |
| **Where Yatra is ahead** | | Pokhara with boats, a phone, an app in the App Store. Finer animation of people on foot |

## Limits

Only Basantapur, Patan, Boudhanath, Swayambhu and a main road near Thamel have detailed models. The landmarks are Nyatapola, Bhairavnath, Dattatreya, the palace of 55 windows with the Golden Gate, Changu Narayan, Pashupatinath, Dharahara, the clock tower, Singha Durbar, Shahid Gate, the temple in Rani Pokhari and Maitighar Mandala. They are simple models of this project's own, built from general knowledge and not from measurements or photographs, and without their real carving. Their heights are rounded and the mapped buildings within 27 m of Pashupatinath are left out for its court. Other temples use general forms on their mapped footprint. The medal times are guesses. Some mapped footbridges end in the road and block the view there. The snow peaks are drawn from noise. Do not use the map to find your way in the real city.
