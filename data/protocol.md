# SecondsMatter dispatch protocol (synthetic)

**This protocol was written by students for an academic simulation. It is not the protocol of
any real emergency service, and it must never be used for a real call.**

It says which ambulance types may be proposed for an incident, how fast they should arrive, and
how much later an alternative may arrive. The numbers come from the San Francisco dispatch
records of 2025. They describe **what was sent**, not what is medically right. The priority is
always an input, stated by the dispatcher: this document does not say how to choose it, and what
the codes 2 and 3 mean is not confirmed.

The application reads the rules below from this file and quotes them. A rule keeps its number
and its form of words, because a sentence the application does not recognise stops it.

## Which ambulances may be sent

An ambulance type is eligible when it was the first one sent in at least 5% of the incidents of
that kind in 2025. Call types with few incidents follow Rule 4.

**Rule 1.** For `Structure Fire / Smoke in Building`, the eligible units are `MEDIC`.

*Source:* a `MEDIC` was the first ambulance in 97.5% of 1,621 incidents.

**Rule 2.** For `Medical Incident` or `Other` with priority 2, the eligible units are `MEDIC`,
`PRIVATE` or `BLS`.

*Source:* a `BLS` was the first ambulance in 14.2% of the medical incidents and 11.9% of the
`Other` ones.

**Rule 3.** For `Medical Incident` or `Other` with priority 3, the eligible units are `MEDIC` or
`PRIVATE`.

*Source:* with priority 3 a `BLS` was the first ambulance in only 0.8% of the medical incidents and in
none of the `Other` ones.

**Rule 4.** For any other incident, the eligible units are `MEDIC` or `PRIVATE`.

*Source:* a `BLS` was the first ambulance in 0.4% of the traffic collisions, 0.6% of the water rescues
and 3.3% of the citizen assists.

## How fast they should arrive

The time runs from the moment the ambulance is sent until it arrives. An alternative must meet the
target too, so when even the fastest eligible unit misses it, no slower one is proposed.

**Rule 5.** With priority 3, the target time is 12 minutes.

*Source:* in 2025 the first ambulance arrived within 12.0 minutes in 90% of these incidents.

**Rule 6.** With priority 2, the target time is 22 minutes.

*Source:* in 2025 the first ambulance arrived within 22.2 minutes in 90% of these incidents.

## How much later an alternative may arrive

**Rule 7.** With priority 3, an alternative may arrive at most 1 minute after the fastest eligible
unit.

*Source:* measured on 100 simulated fleets with limits of 1, 2 and 3 minutes. One minute is the
smallest, and it still finds a better alternative in 48% of these incidents.

**Rule 8.** With priority 2, an alternative may arrive at most 2 minutes after the fastest eligible
unit.

*Source:* the same share of the target time as Rule 7, one minute in every 12 (22 / 12 = 1.8). It
finds a better alternative in 52% of these incidents.

The limit does not depend on the call type, because the arrivals of 2025 do not: with priority 3 the
first ambulance arrived within about 12 minutes in 90% of the medical incidents, of the traffic
collisions and of the fires in buildings alike.
