"""Section-by-section timetable fitting for high frequency Shinkansen traffic.

Plan in the direction of travel. A platform cannot push a constraint back
through earlier stations. Re-use the regular dispatcher's preview/commit path.
"""
from bisect import bisect_left, insort
from collections import defaultdict
from math import ceil, floor

# Simulation margins in seconds. Runtime authority, braking and interlocking
# still make the final decision on admission. No physical block is removed.
LAUNCH = 90
LINE = 45
THROAT = 30
CLEAR = 20


def shinkansen(data):
    table = (data.get('traffic') or {}).get('weekday') or {}
    return data.get('recommended_train') in ('n700s', 'e5_10') or (
        isinstance(table, dict) and table.get('train') in ('n700s', 'e5_10'))


def pass_time(departure, arrival, fraction):
    # Constant-speed interpolation neglects the time lost leaving and
    # approaching a booked stop. Keep the allowance inside the timed leg.
    span = arrival-departure
    start = min(65, span*.16)
    finish = min(85, span*.18)
    return departure+start+(span-start-finish)*fraction


def supported(world):
    return shinkansen(world.game.route.data) and all(
        not w.cycle and all(a.finish == 'clear' and not a.source_trip for a in w.services)
        for w in (world, world.other) if w)


def next_free(slots, when, duration, gap):
    """First interval [when, when+duration] clear of the two neighbours."""
    i = bisect_left(slots, (when,))
    if i:
        when = max(when, slots[i-1][1]+gap)
    while i < len(slots) and when+duration+gap > slots[i][0]+1e-7:
        when = slots[i][1]+gap
        i += 1
    return when


def plan(w, player, fleet):
    route = w.game.route
    # 'delays' indexes independent events, not cumulative dwell additions.
    arrivals, departures, delays, causes = {}, {}, [], {}
    def event(items, key, due, delta, reason):
        index = len(delays)
        items[key] = index, due
        delays.append(delta)
        causes[index] = reason

    starts = defaultdict(list)
    for j, a in enumerate(fleet):
        starts[a.first-1].append(j)

    order = []
    previous = {}
    for i in range(-1, len(route.stations)):
        tracks = defaultdict(list)
        exits = []
        outbound = []
        # Preserve the player's launch even if a custom clock falls between
        # trains. Re-queue a conflicting AI behind it, never depart early.
        for j in sorted(starts[i], key=lambda j: (fleet[j] is not player, fleet[j].offset)):
            a = fleet[j]
            due = a.offset
            gap = LAUNCH if i == -1 else LINE
            shift = ceil(next_free(exits, due, 0, gap)-due-1e-7)
            leave = due+shift
            event(departures, (j,-1), due, shift, '始發站發車間隔')
            insort(exits, (leave, leave))
            if i >= 0:
                insort(tracks[a.tracks[i]], (leave, leave))
            outbound.append((leave, j))
            previous[j] = due, leave

        last_arrival = last_exit = float('-inf')
        for index,j in enumerate(order):
            a = fleet[j]
            pos, stop, due, dwell, name = a.schedule[i-a.first]
            end = i+1 == a.end
            tid = a.tracks[i]
            planned, actual = previous[j]
            # Recover only a little running margin, never shorten a station
            # call or advance a published time. The speed limit remains live.
            leg = due-planned
            slack = min(60, int(max(0, leg)*.12))
            # A calibrated player cannot recover more time than the
            # running margin between the two timing points.
            if a is player and route.stations[i].get('calibrated_leg'):
                minimum = route.stations[i]['prediction_leg_seconds']
                slack = min(slack, max(0., leg-minimum))
            earliest = max(due, actual+leg-slack, last_arrival+THROAT)
            if not end and not w.overtake:
                earliest = max(earliest, last_exit+LINE-dwell)
            shift = ceil(earliest-due-1e-7)
            # Allocate another connected platform before delaying a train
            # behind a long stop. Keep the actual path & live occupancy in sync.
            if stop and a is not player and i in a.platform_choices:
                options = a.platform_choices[i]
                best = min(options, key=lambda rail: next_free(tracks[rail], due+shift, dwell, CLEAR))
                if best != tid:
                    st = route.stations[i]
                    tid = a.tracks[i] = best
                    x = route.length-st['center'] if w.is_opposite else st['center']
                    a.path[str(round(x*1000))] = tid
                    if tid == (st.get('station_scene') or {}).get('resolved_tracks',{}).get(route.direction):
                        a.sidetrack.discard(i)
                    else:
                        a.sidetrack.add(i)
            reason = '區間調速'
            hold = 0
            # Look one section ahead. On separate rails, fit a local's
            # approach around an imminent express if it would otherwise
            # catch up before the next station. Retain the full booked dwell.
            if (not end and w.overtake and a is not player and i in a.sidetrack
                    and dwell>=THROAT+LINE and index+1<len(order)):
                follower = order[index+1]
                b = fleet[follower]
                if b.end>i+1 and b.tracks[i]!=tid and not b.schedule[i-b.first][1]:
                    eta = b.schedule[i-b.first][2] + max(0, previous[follower][1]-previous[follower][0])
                    conflict = a.schedule[i+1-a.first][2]-b.schedule[i+1-b.first][2]
                    need = ceil(eta+LINE-due-dwell)
                    # A through player may have less recovery time than
                    # the generic express estimate. Keep the local in its
                    # siding when the earlier pass slot is unreachable.
                    if (b is player and route.stations[i].get('calibrated_leg')
                            and shift < need <= shift+LINE
                            and previous[follower][1]+route.stations[i]['prediction_leg_seconds']
                            > eta+floor(due+shift+dwell-LINE-eta)+1e-7):
                        hold = need-shift
                        dwell += hold
                    elif shift + LINE < need <= shift+120 and conflict > THROAT:
                        shift = need
                        reason = '預留後車通過間隔'
            # Passing times are interpolated, not public stops. If a through
            # movement would just miss the last gap before a local departs,
            # test the earlier slot against its inbound and platform limits.
            if not stop and w.overtake and exits:
                k = bisect_left(exits, (due+shift-LINE+1e-7,))
                if k<len(exits) and exits[k][0] < due+shift+LINE:
                    early = floor(exits[k][0]-LINE-due+1e-7)
                    when = due+early
                    if (early >= -90 and when >= max(actual+leg-slack, last_arrival+THROAT)
                            and next_free(tracks[tid],when,0,CLEAR) <= when+1e-7
                            and next_free(exits,when,0,LINE) <= when+1e-7):
                        shift = early
                        reason = '調整通過時刻'
            # Fixed reservations are sparse. Every retry moves beyond a
            # conflicting reservation, hence terminates even at busy hubs.
            while True:
                arrival = due+shift
                ready = next_free(tracks[tid], arrival, dwell, CLEAR)
                if ready > arrival+1e-7:
                    reason = '股道出清'
                if not end:
                    free = next_free(exits, ready+dwell, 0, LINE)-dwell
                    if free > ready+1e-7:
                        reason = '出站匯流'
                    ready = free
                if ready <= arrival+1e-7:
                    break
                shift = ceil(ready-due-1e-7)
            leave = arrival+dwell
            insort(tracks[tid], (arrival, leave))
            event(arrivals, (j,i), due, shift, reason)
            event(departures, (j,i), due+dwell-hold, shift+hold, '待避後車通過' if hold else reason)
            last_arrival = arrival
            if end:
                continue
            # A later approach can leave first only during an actual dwell
            # on a separate track. Same-track clearance was checked above.
            if leave < last_exit and len(w.notes)<18:
                w.notes.append(name+' · '+a.name+' 異股道先行')
            last_exit = max(last_exit, leave)
            insort(exits, (leave, leave))
            outbound.append((leave, j))
            previous[j] = due+dwell-hold, leave
        order = [j for _, j in sorted(outbound)]
    return arrivals, departures, delays, causes
