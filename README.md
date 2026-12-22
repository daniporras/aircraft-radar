# Aircraft radar

[Español](README.es.md)

Joins what several ADS-B antennas hear into one live radar for a web page. Python with no dependencies, and a page with no libraries.

It is a clean, simplified version of what runs behind the radar on [daniporras.es](https://daniporras.es/en/#antena).

![Radar with 18 made-up aircraft, the furthest one and the highest one](images/radar-en.png)

## Try it without an antenna

You need Python 3.9 or later. Nothing to install:

```bash
python3 radar.py --demo
```

Open <http://127.0.0.1:7120/>. The aircraft are made up.

## The problem

Aircraft broadcast their position by radio, and a cheap USB receiver with [dump1090](https://github.com/flightaware/dump1090) can decode it. I have two receivers in the same village, but my website read only one of them. When I compared them at the same moment, that one had 8 aircraft with position and the other had 23.

There was a second mistake. The list was cut to the 10 nearest aircraft *before* looking for the furthest and the highest, so both figures could be wrong.

## How it works

```mermaid
flowchart LR
    A[Receiver 1] --> J["radar.py"]
    B[Receiver 2] --> R["relay.py"]
    R --> J
    J --> D[(Daily records)]
    J --> F["aircraft.json"]
    F --> P[Web page]
```

Every 5 seconds `radar.py` asks all the receivers at once, joins the answers and publishes a summary. `relay.py` is only needed when a receiver cannot be reached from the machine that joins them.

## Decisions

**One entry per aircraft.** Each aircraft has its own ICAO address. If two receivers hear it, the freshest position wins, and a missing callsign is taken from the other one.

**One antenna can fail.** The radar carries on with the rest. If none answers, it returns an error instead of showing old data as live.

**Not everything heard should be published.** Positions are rounded to a tenth of a degree, and aircraft with an emergency code are left out, even if only one receiver heard the code.

**The totals use every aircraft.** The radar draws the 25 nearest, but the count, the furthest and the highest look at all of them.

**A name never drifts away from its dot.** When there is no room beside it, only the dot is drawn.

**Units depend on the reader.** The page shows metres in Spanish and feet in English.

## Use it with your receivers

```bash
RADAR_SOURCES="http://receiver-one.lan:8080/data/aircraft.json http://receiver-two.lan:8080/data/aircraft.json" \
RADAR_HOME="40.4,-3.7" python3 radar.py
```

`RADAR_HOME` is the centre of the radar, and **it is published with the data**: round it, so it does not point at your house. The address of `aircraft.json` changes with each dump1090 version.

It listens only on your own machine by default. To put it on the internet, place a web server in front. There is an example [systemd unit](examples/radar.service) and the [relay](examples/relay.py).

## Tests

```bash
python3 -m unittest discover -s tests
```

## What I would improve

- Draw the path of each aircraft, not only where it is now.
- Record how far each antenna hears in each direction, to find what blocks it.

## Author

Daniel Porras · [GitHub](https://github.com/daniporras) · [LinkedIn](https://www.linkedin.com/in/daniporras)
