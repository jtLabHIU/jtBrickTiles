// Measure how much of the radio of many micro:bits arrives. All micro:bits, V1 and V2, run this same program.
// The one connected by USB passes the requests of microbit-radio.py to the others by radio, and their replies back.
// See ../README.md for how to use it.
//
// Requests and replies share one band and group, which the measurements do not use. Numbers are little-endian.
//   1 find    [1, wait/10ms]                                  -> 2, after a random wait
//   3 assign  [3, id(4), group, member, speed*10]             -> 2
//   2 board   [2, id(4), version, group, member, speed*10, connected to the computer]
//   4 start   [4, run, delay(2), 100ms(2), interval(2), jitter(2), band, step, power, length, groups(2), forward]
//   5 report  [5, id(4), index]                               -> 6
//   6 result  [6, id(4), run, group, member, index, count(2), missed(2), strength, gap in ms(2)]
// A group is 1 to 16. Member 0 receives, members 1 to 8 send. Group n uses the band "band + step * (n - 1)".
// In a team, members 1 to 3 send to the parent, and the parent passes the number of their last packet on to the relay:
// after each packet (forward 255), or those of all members every "forward * 10" ms.
// The index of a result is the member it came from. Index 0 is what the micro:bit itself sent, or for the relay,
// the packets of the parent. For the relay, the count of the other indexes is the number of new values.
// The gap is the longest time without a new value.
const CONTROL_GROUP = 200
const CONTROL_BAND = 78
const MEMBERS = 8
const RELAY = 9
const PARENT = 10
const CHILDREN = 3
const EACH = 255

const id = control.deviceSerialNumber()
const version = parseInt(control.hardwareVersion())
let group = 0
let member = 0
let speed = 10
let connected = false // to the computer
let running = false

// The next measurement, and the results of the last one.
let plan: Buffer = null
let startAt = 0
let run = 0
let sent = 0
let counts: number[] = []
let last: number[] = []
let missed: number[] = []
let strengths: number[] = []
let gaps: number[] = []
let freshAt: number[] = []
let forward = 0
let sendLength = 0

// A reply waits here, so that the handler of the radio stays short.
let reply: Buffer = null
let replyAt = 0

function useControl() {
    radio.setFrequencyBand(CONTROL_BAND)
    radio.setGroup(CONTROL_GROUP)
    radio.setTransmitPower(7)
}

function toHex(data: Buffer): string {
    const digits = "0123456789abcdef"
    let text = ""
    for (let i = 0; i < data.length; i++) {
        text += digits.charAt(data[i] >> 4) + digits.charAt(data[i] & 15)
    }
    return text
}

function isForMe(data: Buffer): boolean {
    return data.length >= 6 && data.getNumber(NumberFormat.Int32LE, 1) == id
}

function answer(data: Buffer, wait: number) {
    data.setNumber(NumberFormat.Int32LE, 1, id)
    reply = data
    replyAt = control.millis() + wait
}

function describe(wait: number) {
    const data = pins.createBuffer(10)
    data[0] = 2
    data[5] = version
    data[6] = group
    data[7] = member
    data[8] = speed
    data[9] = connected ? 1 : 0
    answer(data, wait)
}

function handle(data: Buffer) {
    if (data[0] == 1 && data.length >= 2) {
        describe(randint(0, data[1] * 10))
    } else if (data[0] == 3 && isForMe(data) && data.length >= 8) {
        group = data[5]
        member = data[6]
        speed = Math.max(1, data[7])
        describe(0)
    } else if (data[0] == 4 && data.length >= 17) {
        // The request is repeated, each time with the delay that is left.
        startAt = control.millis() + data.getNumber(NumberFormat.UInt16LE, 2)
        plan = data
    } else if (data[0] == 5 && isForMe(data)) {
        const index = data[5]
        const result = pins.createBuffer(16)
        result[0] = 6
        result[5] = run
        result[6] = group
        result[7] = member
        result[8] = index
        if (index == 0 && member != RELAY) {
            result.setNumber(NumberFormat.UInt16LE, 9, sent)
        } else if (index <= MEMBERS && counts.length > 0) {
            result.setNumber(NumberFormat.UInt16LE, 9, counts[index])
            result.setNumber(NumberFormat.UInt16LE, 11, missed[index])
            if (counts[index] > 0) result[13] = Math.round(-strengths[index] / counts[index])
            result.setNumber(NumberFormat.UInt16LE, 14, Math.min(65535, gaps[index]))
        }
        answer(result, 0)
    }
}

// Count a new value, and how many were missed since the last one.
function note(from: number, number: number, strength: number) {
    const now = control.millis()
    missed[from] = Math.max(missed[from], number - last[from] - 1)
    last[from] = number
    counts[from] += 1
    strengths[from] += strength
    gaps[from] = Math.max(gaps[from], now - freshAt[from])
    freshAt[from] = now
}

// The parent passes on the last number of one child, or of all with "only" 0:
// [17, run, group, number(2), number of child 1(2), of child 2(2), of child 3(2), ...]. 0 is no value.
function passOn(only: number) {
    const data = pins.createBuffer(Math.max(5 + CHILDREN * 2, sendLength))
    data[0] = 17
    data[1] = run
    data[2] = group
    sent += 1
    data.setNumber(NumberFormat.UInt16LE, 3, sent)
    for (let i = 1; i <= CHILDREN; i++) {
        if (only == 0 || only == i) data.setNumber(NumberFormat.UInt16LE, 3 + i * 2, last[i])
    }
    radio.sendBuffer(data)
}

// A packet of a measurement: [16, run, group, member, number(2), ...], or one that the parent passed on.
function count(data: Buffer, strength: number) {
    if (data.length < 6 || data[1] != run || data[2] != group) return
    if (data[0] == 16 && (member == 0 || member == PARENT)) {
        const from = data[3]
        if (from < 1 || from > MEMBERS) return
        note(from, data.getNumber(NumberFormat.UInt16LE, 4), strength)
        if (member == PARENT && forward == EACH && from <= CHILDREN) passOn(from)
    } else if (data[0] == 17 && member == RELAY && data.length >= 5 + CHILDREN * 2) {
        note(0, data.getNumber(NumberFormat.UInt16LE, 3), strength)
        for (let i = 1; i <= CHILDREN; i++) {
            const number = data.getNumber(NumberFormat.UInt16LE, 3 + i * 2)
            if (number > last[i]) note(i, number, strength)
        }
    }
}

function measure() {
    const settings = plan
    plan = null
    run = settings[1]
    sent = 0
    counts = []
    last = []
    missed = []
    strengths = []
    gaps = []
    freshAt = []
    forward = settings[16]
    sendLength = settings[13]
    for (let i = 0; i <= MEMBERS; i++) {
        counts.push(0)
        last.push(0)
        missed.push(0)
        strengths.push(0)
        gaps.push(0)
        freshAt.push(startAt)
    }
    const groups = settings.getNumber(NumberFormat.UInt16LE, 14)
    const active = group > 0 && (groups & (1 << (group - 1))) != 0
    const endAt = startAt + settings.getNumber(NumberFormat.UInt16LE, 4) * 100
    const interval = Math.idiv(settings.getNumber(NumberFormat.UInt16LE, 6) * 10, speed)
    const jitter = Math.idiv(settings.getNumber(NumberFormat.UInt16LE, 8) * 10, speed)

    running = true
    if (active) {
        radio.setFrequencyBand(settings[10] + settings[11] * (group - 1))
        radio.setGroup(group)
        radio.setTransmitPower(settings[12])
    }
    // The receivers are ready before the first packet, and wait a little for the last one.
    basic.pause(Math.max(0, startAt - control.millis()))
    if (active && member >= 1 && member <= MEMBERS) {
        const data = pins.createBuffer(Math.max(6, settings[13]))
        data[0] = 16
        data[1] = run
        data[2] = group
        data[3] = member
        basic.pause(randint(0, interval))
        while (control.millis() < endAt) {
            sent += 1
            data.setNumber(NumberFormat.UInt16LE, 4, sent)
            radio.sendBuffer(data)
            basic.pause(interval + randint(0, jitter))
        }
    } else if (active && member == PARENT && forward > 0 && forward != EACH) {
        let next = startAt + forward * 10
        while (next < endAt) {
            basic.pause(Math.max(0, next - control.millis()))
            passOn(0)
            next += forward * 10
        }
    }
    basic.pause(Math.max(0, endAt + 200 - control.millis()))
    // The time without a new value may last until the end.
    for (let i = 0; i <= MEMBERS; i++) {
        gaps[i] = Math.max(gaps[i], endAt - freshAt[i])
    }
    useControl()
    running = false
}

radio.onReceivedBuffer(function (data: Buffer) {
    if (running) {
        count(data, radio.receivedPacket(RadioPacketProperty.SignalStrength))
    } else if (data[0] == 2 || data[0] == 6) {
        if (connected) serial.writeLine("> " + toHex(data))
    } else {
        handle(data)
    }
})

// The request of the computer is one line of hex digits, answered by "ok" when it was passed on.
let line = ""
function readComputer() {
    const data = serial.readBuffer(0)
    for (let i = 0; i < data.length; i++) {
        if (data[i] != 10) {
            if (data[i] > 32 && line.length < 40) line += String.fromCharCode(data[i])
            continue
        }
        connected = true
        const request = pins.createBuffer(Math.idiv(line.length, 2))
        for (let j = 0; j < request.length; j++) {
            request[j] = parseInt(line.substr(j * 2, 2), 16)
        }
        line = ""
        if (request.length > 0) {
            radio.sendBuffer(request)
            handle(request)
        }
        serial.writeLine("ok")
    }
}

// Show the group (A to P) and the member (R receives, P is the parent, U the relay for the USB) in turn, "-" before they are assigned, and a dot while measuring.
control.inBackground(function () {
    let second = false
    while (true) {
        if (running) {
            basic.clearScreen()
            led.plot(2, 2)
            basic.pause(200)
        } else if (group == 0) {
            basic.showString("-")
        } else if (second) {
            basic.showString(member == 0 ? "R" : member == RELAY ? "U" : member == PARENT ? "P" : "" + member)
        } else {
            basic.showString(String.fromCharCode(64 + group))
        }
        second = !second
        basic.pause(300)
    }
})

serial.redirectToUSB()
serial.setBaudRate(BaudRate.BaudRate115200)
serial.setRxBufferSize(64)
serial.setWriteLinePadding(0)
useControl()
while (true) {
    readComputer()
    if (reply && control.millis() >= replyAt) {
        const data = reply
        reply = null
        radio.sendBuffer(data)
        if (connected) serial.writeLine("> " + toHex(data))
    }
    // Leave the band of the requests a little before the start.
    if (plan && control.millis() >= startAt - 100) measure()
    basic.pause(5)
}
