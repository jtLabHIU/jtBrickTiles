#!/usr/bin/env python3
"""Measure how much of the radio of many micro:bits arrives. See README.md for how to use it.

All micro:bits run check/main.ts. One of them is connected by USB and passes the requests to the others by radio.
The format of the requests and replies is in check/main.ts.
"""
import argparse
import json
from pathlib import Path
import queue
import random
import struct
import subprocess
import sys
import threading
import time

FOLDER = Path(__file__).resolve().parent
MAX_GROUPS = 16
MAX_SENDERS = 8  # of one group
LAST_BAND = 83
RELAY = 9
PARENT = 10
CHILDREN = 3  # at most, of one team
EACH = 255


class RadioError(Exception):
    pass


class Bridge:
    """The lines of the micro:bit connected by USB."""

    def __init__(self, command):
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
        self.lines = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()
        first = self.next_line(30)
        if first is None or not first.startswith("ready"):
            raise RadioError("Could not talk to the micro:bit connected by USB.")

    def _read(self):
        for line in self.process.stdout:
            self.lines.put(line.strip())
        self.lines.put(None)

    def next_line(self, timeout):
        try:
            line = self.lines.get(timeout=max(0, timeout))
        except queue.Empty:
            return None
        if line is None:
            raise RadioError("The connection to the micro:bit was closed.")
        return line

    def write(self, line):
        self.process.stdin.write(line + "\n")
        self.process.stdin.flush()

    def close(self):
        self.process.stdin.close()
        try:
            self.process.wait(10)
        except subprocess.TimeoutExpired:
            self.process.kill()


class Boards:
    """The micro:bits, as seen through the one connected by USB."""

    def __init__(self, bridge):
        self.bridge = bridge
        self.replies = []
        self.connected = None  # the id of the one connected by USB

    def request(self, data, attempts=3):
        """Send one request to all micro:bits, and wait until it was passed on."""
        # A line can be lost while the micro:bit is busy, so try again.
        for _ in range(attempts):
            self.bridge.write(data.hex())
            end = time.monotonic() + 0.5
            while time.monotonic() < end:
                line = self.bridge.next_line(end - time.monotonic())
                if line == "ok":
                    return True
                self._keep(line)
        if attempts == 1:
            return False
        raise RadioError("The micro:bit connected by USB does not answer. Write the program \"check\" to it.")

    def _keep(self, line):
        if line and line.startswith("> "):
            try:
                self.replies.append(bytes.fromhex(line[2:]))
            except ValueError:
                pass  # a damaged line

    def collect(self, seconds):
        """Return the replies that came until now, and those of the given time."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self._keep(self.bridge.next_line(end - time.monotonic()))
        replies, self.replies = self.replies, []
        return replies

    def ask(self, data, matches, attempts=12):
        """Repeat a request to one micro:bit until its reply comes."""
        self.replies = []
        for _ in range(attempts):
            self.request(data)
            end = time.monotonic() + 0.25
            while True:
                for reply in self.replies:
                    if matches(reply):
                        return reply
                self.replies = []
                if time.monotonic() >= end:
                    break
                self._keep(self.bridge.next_line(end - time.monotonic()))
        return None

    def find(self, quiet_rounds=4, wait=0.6):
        """Return the version of every micro:bit in reach, by its id."""
        found = {}
        # The micro:bit connected by USB may have been started just now, so give it more time to answer.
        attempts = 12
        # Many replies can collide, so go on until no new micro:bit appears for some rounds.
        quiet = 0
        while quiet < quiet_rounds:
            before = len(found)
            self.request(bytes([1, int(wait * 100)]), attempts)
            attempts = 3
            for reply in self.collect(wait + 0.2):
                if len(reply) == 10 and reply[0] == 2:
                    found[reply[1:5]] = reply[5]
                    if reply[9]:
                        self.connected = reply[1:5]
            quiet = quiet + 1 if len(found) == before else 0
        return found

    def assign(self, layout):
        for board in layout:
            data = bytes([3]) + board["id"] + bytes([board["group"], board["member"], board["speed"]])
            if not self.ask(data, lambda reply: reply[:1] == b"\x02" and reply[1:5] == board["id"] and
                            reply[6:9] == data[5:8]):
                raise RadioError(f"{name(board)} did not take its role. Check its battery and distance.")

    def start(self, run, condition, settings):
        """Start a measurement on all micro:bits at the same time, and wait until it ends."""
        start = time.monotonic() + 1.5
        while (left := start - time.monotonic()) > 0.25:
            # Never repeat an old delay: the next one is counted anew.
            self.request(struct.pack("<BBHHHHBBBBHB", 4, run, int(left * 1000), int(settings["seconds"] * 10),
                                     settings["interval"], settings["jitter"], condition["band"], condition["step"],
                                     settings["power"], settings["length"],
                                     sum(1 << (group - 1) for group in condition["groups"]),
                                     condition["forward"]), attempts=1)
            time.sleep(0.05)
        time.sleep(max(0, start + settings["seconds"] + 0.5 - time.monotonic()))

    def report(self, run, layout, groups):
        """Return what each receiver got from each sender, or raise an error if a result is missing.

        In a team, the link of the parent is what the relay got from it, and "values" are the new values of a child
        that came to the relay. "gap" is the longest time in ms without one.
        """
        def result(board, index):
            reply = self.ask(bytes([5]) + board["id"] + bytes([index]), lambda reply: len(reply) == 16 and
                             reply[0] == 6 and reply[1:5] == board["id"] and reply[8] == index)
            if reply is None:
                raise RadioError(f"no result from {name(board)}")
            if reply[5] != run or reply[6] != board["group"] or reply[7] != board["member"]:
                raise RadioError(f"{name(board)} did not take part, or was restarted")
            return struct.unpack("<HHBH", reply[9:16])

        links = []
        for group in groups:
            members = {board["member"]: board for board in layout if board["group"] == group}
            relay = members.pop(RELAY, None)
            receiver = members.pop(0) if relay is None else members[PARENT]
            for member, sender in members.items():
                sent = result(sender, 0)[0]
                received, missed, strength, gap = result(relay, 0) if member == PARENT else result(receiver, member)
                link = {"group": group, "member": member, "sent": sent, "received": received,
                        "missed_in_a_row": missed, "strength": -strength if received else None}
                if relay:
                    link["gap"] = gap
                    if member != PARENT:
                        link["values"], _, _, link["value_gap"] = result(relay, member)
                links.append(link)
        return links


def name(board):
    member = {0: "R", RELAY: "U", PARENT: "P"}.get(board["member"], board["member"])
    return f"{chr(64 + board['group'])}{member} (V{board['version']})"


def make_layout(found, sender_version, receiver_version, groups=None):
    """Give each group one receiver, and share the senders among the groups."""
    boards = sorted(found.items())
    receivers = [board for board, version in boards if version == receiver_version]
    senders = [board for board, version in boards if version == sender_version]
    if sender_version == receiver_version:
        count = groups or max(1, len(boards) // 3)
        receivers, senders = receivers[:count], senders[count:]
    count = min(groups or MAX_GROUPS, len(receivers), len(senders), MAX_GROUPS)
    if count == 0 or (groups and count < groups):
        raise RadioError(f"Not enough micro:bits: {len(receivers)} to receive, {len(senders)} to send.")
    senders = senders[:count * MAX_SENDERS]
    layout = []
    for group in range(1, count + 1):
        members = senders[group - 1::count]
        # Fewer senders send more often, so that all groups are equally busy.
        speed = round(10 * len(senders[::count]) / len(members))
        layout.append({"id": receivers[group - 1], "version": receiver_version, "group": group, "member": 0, "speed": 10})
        layout += [{"id": board, "version": sender_version, "group": group, "member": member, "speed": speed}
                   for member, board in enumerate(members, 1)]
    return layout


def make_teams(found, connected, groups=None):
    """Give each team a relay and a parent (V2), and up to three children (V1). The one connected by USB is a relay."""
    boards = sorted(found.items())
    children = [board for board, version in boards if version == 1]
    others = sorted((board for board, version in boards if version == 2), key=lambda board: board != connected)
    count = groups or min(len(others) // 2, max(1, len(children) // CHILDREN), MAX_GROUPS)
    if count == 0 or len(others) < count * 2 or len(children) < count:
        raise RadioError(f"Not enough micro:bits: V1 x {len(children)}, V2 x {len(others)}. A team needs two V2 and a V1.")
    if connected not in others:
        raise RadioError("Connect a V2 by USB. It is the relay of the first team.")
    layout = []
    for team in range(1, count + 1):
        members = {RELAY: others[team - 1], PARENT: others[count + team - 1],
                   **dict(enumerate(children[team - 1::count][:CHILDREN], 1))}
        layout += [{"id": board, "version": found[board], "group": team, "member": member, "speed": 10}
                   for member, board in members.items()]
    return layout


def make_conditions(plan, count, band, step, round_number, together=10):
    """Return the measurements of one round. Each has a label, the bands and the groups that take part."""
    everyone = list(range(1, count + 1))
    one = [round_number % count + 1]

    def condition(label, band, step, groups, forward=0):
        if band + step * (max(groups) - 1) > LAST_BAND:
            raise RadioError(f"{label}: the bands go beyond {LAST_BAND}. Use fewer groups, or a smaller --band or --step.")
        return {"label": label, "band": band, "step": step, "groups": groups, "forward": forward}

    if plan == "compare":
        return [condition("one group", band, 0, one), condition("all, own bands", band, step, everyone),
                condition("all, same band", band, 0, everyone)]
    if plan == "team":
        conditions = [condition(f"{label}, {way}", band, step, teams, forward)
                      for label, teams in [("one team", one)] + ([("all teams", everyone)] if count > 1 else [])
                      for way, forward in (("each", EACH), ("together", together))]
        # Turn the order around every second time, so that a change with time does not look like one of the way.
        return conditions[::-1] if (round_number + round_number // count) % 2 else conditions
    if plan == "spacing":
        return [condition(f"spacing {size:2} MHz", band, size, everyone) for size in (0, 1, 2, 3, 5, 8)
                if band + size * (count - 1) <= LAST_BAND]
    # The order is random, so that a change with time does not look like one with the band.
    bands = list(range(0, LAST_BAND + 1, step))
    random.shuffle(bands)
    return [condition(f"band {number:2}", number, 0, one) for number in bands]


def total(links):
    sent = sum(link["sent"] for link in links)
    received = sum(link["received"] for link in links)
    strengths = [link["strength"] for link in links if link["strength"] is not None]
    # Compare senders over all runs, so that a short run does not decide the worst one.
    senders = {}
    for link in links:
        one = senders.setdefault((link["group"], link["member"]), [0, 0])
        one[0] += link["sent"]
        one[1] += link["received"]
    return {"sent": sent, "received": received, "percent": 100 * received / sent if sent else 0,
            "worst": min((100 * got / of if of else 0 for of, got in senders.values()), default=0),
            "missed": max((link["missed_in_a_row"] for link in links), default=0),
            "strength": sum(strengths) / len(strengths) if strengths else None}


def show(label, links):
    result = total(links)
    strength = "-" if result["strength"] is None else f"{result['strength']:.0f} dBm"
    print(f"  {label:16} {result['percent']:6.2f}%  worst {result['worst']:6.2f}%  "
          f"{result['received']}/{result['sent']}  in a row {result['missed']}  {strength}", flush=True)


def show_team(label, links):
    show(f"{label}: child > parent", [link for link in links if link["member"] != PARENT])
    show(f"{label}: parent > relay", [link for link in links if link["member"] == PARENT])
    children = [link for link in links if link["member"] != PARENT]
    sent = sum(link["sent"] for link in children)
    values = sum(link["values"] for link in children)
    print(f"  {label}: new values at the relay {100 * values / sent if sent else 0:.2f}%  "
          f"longest time without one {max(link['value_gap'] for link in children)} ms "
          f"(at the parent {max(link['gap'] for link in children)} ms)", flush=True)


def measure(boards, layout, options, settings, results, problems):
    """Run all conditions in turn, several times. Add to the results and problems, so that an error does not lose them."""
    count = max(board["group"] for board in layout)
    run = random.randrange(256)
    for round_number in range(options.rounds):
        print(f"round {round_number + 1}/{options.rounds}", flush=True)
        for condition in make_conditions(options.plan, count, options.band, options.step, round_number,
                                         options.together // 10):
            for attempt in range(2):
                run = (run + 1) % 256
                boards.start(run, condition, settings)
                try:
                    links = boards.report(run, layout, condition["groups"])
                    break
                except RadioError as error:
                    print(f"  {condition['label']}: {error}", flush=True)
                    problems.append(f"{condition['label']}: {error}")
                    # A micro:bit that was restarted has lost its role.
                    boards.assign(layout)
            else:
                continue
            (show_team if options.plan == "team" else show)(condition["label"], links)
            results.append({"round": round_number + 1, **condition, "links": links})


def parse(arguments):
    parser = argparse.ArgumentParser(prog="microbit-radio.sh", description="Measure the radio of many micro:bits.")
    parser.add_argument("plan", choices=["find", "compare", "spacing", "sweep", "team"])
    parser.add_argument("--senders", type=int, choices=[1, 2], default=2, help="version of the senders (default 2)")
    parser.add_argument("--receivers", type=int, choices=[1, 2], default=1, help="version of the receivers (default 1)")
    parser.add_argument("--groups", type=int, help="number of groups (default: as many as possible)")
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--seconds", type=float, default=20, help="length of one measurement (default 20)")
    parser.add_argument("--band", type=int, help="band of the first group (default 0, or 50 for team)")
    parser.add_argument("--step", type=int, help="distance of the bands (default 8, or 5 for sweep and team)")
    parser.add_argument("--interval", type=int, default=80, help="shortest time between packets in ms (default 80)")
    parser.add_argument("--jitter", type=int, default=40, help="longest random time added to it in ms (default 40)")
    parser.add_argument("--power", type=int, default=7, help="transmit power, 0 to 7 (default 7)")
    parser.add_argument("--length", type=int, default=18, help="bytes of a packet, 6 to 19 (default 18)")
    parser.add_argument("--together", type=int, default=100,
                        help="team: time between the packets of the parent in ms, when it sends all values in one (default 100)")
    parser.add_argument("--output", type=Path, help="write the results to this JSON file")
    options = parser.parse_args(arguments)
    if options.step is None:
        options.step = 5 if options.plan in ("sweep", "team") else 8
    if options.band is None:
        options.band = 50 if options.plan == "team" else 0
    limits = {"groups": (1, MAX_GROUPS), "rounds": (1, 1000), "seconds": (1, 600), "band": (0, LAST_BAND),
              "step": (1, LAST_BAND), "interval": (1, 10000), "jitter": (0, 10000), "power": (0, 7), "length": (6, 19), "together": (10, 2540)}
    for option, (low, high) in limits.items():
        value = getattr(options, option)
        if value is not None and not low <= value <= high:
            parser.error(f"--{option} must be {low} to {high}")
    return options


def main(options, bridge):
    boards = Boards(bridge)
    found = boards.find()
    versions = list(found.values())
    print(f"found: V1 x {versions.count(1)}, V2 x {versions.count(2)}", flush=True)
    if options.plan == "find":
        return 0
    if options.plan == "team":
        layout = make_teams(found, boards.connected, options.groups)
    else:
        layout = make_layout(found, options.senders, options.receivers, options.groups)
    # Stop before the first measurement if the bands do not fit.
    make_conditions(options.plan, max(board["group"] for board in layout), options.band, options.step, 0)
    boards.assign(layout)
    print("roles: " + ", ".join(name(board) + ("" if board["speed"] == 10 else f" x{board['speed'] / 10:g}")
                                for board in layout), flush=True)
    settings = {key: getattr(options, key) for key in ("seconds", "interval", "jitter", "power", "length", "together")}
    results, problems = [], []
    try:
        measure(boards, layout, options, settings, results, problems)
    except RadioError as error:
        problems.append(str(error))
        raise
    finally:
        # Keep what was measured, also after an error or Ctrl+C.
        finish(options, layout, settings, results, problems)
    return 0 if results and not problems else 1


def finish(options, layout, settings, results, problems):
    """Show the results, and write them to the file."""
    # Show all rounds together. "worst" is the sender with the lowest share.
    print("total")
    for label in sorted({result["label"] for result in results}):
        (show_team if options.plan == "team" else show)(
            label, [link for result in results if result["label"] == label for link in result["links"]])
    if options.output:
        # Leave out the ids, which belong to single micro:bits.
        roles = [{key: value for key, value in board.items() if key != "id"} for board in layout]
        options.output.write_text(json.dumps({"plan": options.plan, "settings": settings, "roles": roles,
                                              "results": results, "problems": problems}, indent=1) + "\n")
        print(f"wrote {options.output}")
    if problems:
        print(f"{len(problems)} problem(s) in this run", flush=True)


if __name__ == "__main__":
    selected = parse(sys.argv[2:])
    connection = None
    try:
        connection = Bridge(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", sys.argv[1]])
        status = main(selected, connection)
    except RadioError as failure:
        print(f"Error: {failure}", file=sys.stderr)
        status = 1
    except KeyboardInterrupt:
        status = 130
    finally:
        if connection:
            connection.close()
    sys.exit(status)
