// Pass the messages of the radio to Scratch by USB. All micro:bits run this same program.
// Button A starts and stops sending "<name> <number>" by radio. The one connected by USB passes on what it receives.
// See ../README.md for how to use it.
let sending = false
let number = 0

radio.setGroup(1)
radio.setFrequencyBand(7)
radio.setTransmitPower(7)
jtBrickTiles.startUsb()
basic.showString("M")

radio.onReceivedString(function (receivedString: string) {
    jtBrickTiles.sendMessage(receivedString)
})
input.onButtonPressed(Button.A, function () {
    sending = !sending
    if (sending) basic.showIcon(IconNames.Heart)
    else basic.showString("M")
})
basic.forever(function () {
    if (sending) {
        number += 1
        radio.sendString(control.deviceName() + " " + number)
    }
    basic.pause(80 + randint(0, 40))
})
