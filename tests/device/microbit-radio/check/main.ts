// Measure how much of the radio of many micro:bits arrives. All micro:bits, V1 and V2, run this same program.
// The one connected by USB passes the requests of microbit-radio.py to the others by radio, and their replies back.
// See ../README.md for how to use it.
//
// Requests and replies share one band and group, which the measurements do not use. Numbers are little-endian.
//   1 find    [1, wait/10ms]                                  -> 2, after a random wait
//   3 assign  [3, id(4), group, member, speed*10]             -> 2
//   2 board   [2, id(4), version, group, member, speed*10]
//   4 start   [4, run, delay(2), 100ms(2), interval(2), jitter(2), band, step, power, length, groups(2)]
//   5 report  [5, id(4), index]                               -> 6
//   6 result  [6, id(4), run, group, member, index, count(2), missed(2), strength]
// A group is 1 to 16. Member 0 receives, members 1 to 8 send. Group n uses the band "band + step * (n - 1)".
const CONTROL_GROUP = 200
const CONTROL_BAND = 78
const MEMBERS = 8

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
    const data = pins.createBuffer(9)
    data[0] = 2
    data[5] = version
    data[6] = group
    data[7] = member
    data[8] = speed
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
    } else if (data[0] == 4 && data.length >= 16) {
        // The request is repeated, each time with the delay that is left.
        startAt = control.millis() + data.getNumber(NumberFormat.UInt16LE, 2)
        plan = data
    } else if (data[0] == 5 && isForMe(data)) {
        const index = data[5]
        const result = pins.createBuffer(14)
        result[0] = 6
        result[5] = run
        result[6] = group
        result[7] = member
        result[8] = index
        if (member > 0) {
            result.setNumber(NumberFormat.UInt16LE, 9, sent)
        } else if (index >= 1 && index <= MEMBERS && counts.length > 0) {
            result.setNumber(NumberFormat.UInt16LE, 9, counts[index])
            result.setNumber(NumberFormat.UInt16LE, 11, missed[index])
            if (counts[index] > 0) result[13] = Math.round(-strengths[index] / counts[index])
        }
        answer(result, 0)
    }
}

// A packet of a measurement: [16, run, group, member, number(2), ...]
function count(data: Buffer, strength: number) {
    if (member != 0 || data.length < 6 || data[0] != 16 || data[1] != run || data[2] != group) return
    const from = data[3]
    if (from < 1 || from > MEMBERS) return
    const number = data.getNumber(NumberFormat.UInt16LE, 4)
    missed[from] = Math.max(missed[from], number - last[from] - 1)
    last[from] = number
    counts[from] += 1
    strengths[from] += strength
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
    for (let i = 0; i <= MEMBERS; i++) {
        counts.push(0)
        last.push(0)
        missed.push(0)
        strengths.push(0)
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
    if (active && member > 0) {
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
    }
    basic.pause(Math.max(0, endAt + 200 - control.millis()))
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

// Show the group (A to P) and the member (R receives) in turn, "-" before they are assigned, and a dot while measuring.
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
            basic.showString(member == 0 ? "R" : "" + member)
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
