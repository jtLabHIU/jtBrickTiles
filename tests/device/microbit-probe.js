// Check a micro:bit through jtS3H. Run it with microbit-probe.sh, which passes the path of the ws module.
//   node microbit-probe.js <ws> uart <name> [seconds]   run the commands of the UART program, then read values
//   node microbit-probe.js <ws> gatt <name> [seconds]   check the display, sensors and buttons of the GATT program
// It exits with 0 when all was as expected.
const [wsPath, program, boardName, secondsText] = process.argv.slice(2);
const WebSocket = require(wsPath);

const started = Date.now();
const log = (...values) => console.log(((Date.now() - started) / 1000).toFixed(1).padStart(6), ...values);
const sleep = milliseconds => new Promise(resolve => setTimeout(resolve, milliseconds));
const problems = [];
const problem = text => {
    problems.push(text);
    log('PROBLEM', text);
};

// Send a request to the micro:bit and wait for its reply.
const socket = new WebSocket('ws://localhost:5963/jtS3H');
const waiting = new Map();
let lastId = 0;
socket.on('message', data => {
    let reply;
    try {
        reply = JSON.parse(String(data));
    } catch {
        return;
    }
    const resolve = waiting.get(reply.commID);
    waiting.delete(reply.commID);
    if (resolve) resolve(reply);
});
const request = (command, timeout = 40000) => new Promise(resolve => {
    const id = ++lastId;
    const timer = setTimeout(() => {
        waiting.delete(id);
        resolve({result: false, message: 'no reply'});
    }, timeout);
    waiting.set(id, reply => {
        clearTimeout(timer);
        resolve(reply);
    });
    socket.send(`${id}:microbit:sync:${command}`);
});

const finish = async () => {
    await request('disconnect', 10000);
    log(problems.length ? `FAILED: ${problems.length} problem(s)` : 'PASSED');
    process.exit(problems.length ? 1 : 0);
};

// The first connection can fail just after the micro:bit was started or disconnected.
const connect = async () => {
    for (let attempt = 1; attempt <= 3; attempt++) {
        const reply = await request(`connect BBC micro:bit [${boardName}]`);
        log('connect', reply.result, reply.message);
        if (reply.result) return JSON.parse(reply.message);
        await request('disconnect', 10000);
        await sleep(3000);
    }
    problem('could not connect');
    return finish();
};

// Commands that the UART program answers with an error on purpose.
const EXPECTED_ERRORS = {
    V1: {'sl': 'V2 only', 'pt 440 100': 'sound off', 'aw 8 5': 'bad pin', 'zz': 'unknown command'},
    V2: {'aw 8 5': 'bad pin', 'zz': 'unknown command'}
};
// A V1 stops with 020, or without a message, when it reads the light, the compass or a touched pin.
const COMMANDS = {
    V1: ['dn', 'si 40', 'n 12', 't ABCDEFGHIJKLMNOPQRST', 'i 0101010101100010101000100', 'c', 'p 2 2', 'q 2 2', 'o 2 2',
        'bg 5 10', 'br 100', 'gb', 'br 255', 'c', 'ba A', 'ig screenUp', 'ac x', 'ac s', 'ro p', 'ar 2', 'tm', 'sl',
        'dw 8 1', 'dr 8', 'aw 8 5', 'ad 1', 'pt 440 100', 'm hello', 'zz'],
    V2: ['dn', 'si 40', 'n 12', 't ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789abcdefghijklmn', 'bg 5 10', 'gb',
        'i 0101010101100010101000100', 'q 1 0', 'c', 'ac s', 'ro p', 'tm', 'll', 'sl', 'lg', 'tw 0', 'gw 3g', 'lw',
        'ig screenUp', 'dw 8 1', 'dr 8', 'ad 1', 'ad 3', 'vo 40', 'pt 440 100', 'se 1', 'ml 11', 'ms', 'sp 1',
        'm hello', 'aw 8 5', 'zz']
};
const READS = {
    V1: ['st', 'ac x', 'ac y', 'tm', 'ro p'],
    V2: ['tm', 'ac x', 'ac y', 'ac z', 'ig screenUp', 'ro p', 'sl', 'll']
};

const checkUart = async seconds => {
    const hello = await request('uart hi');
    log('hi', hello.result, hello.message);
    const version = /\bV1\b/.test(hello.message) ? 'V1' : 'V2';
    if (!hello.result) problem('no answer to hi');
    for (const command of COMMANDS[version]) {
        const reply = await request(`uart ${command}`);
        const expected = EXPECTED_ERRORS[version][command];
        log(command, '->', reply.result, reply.message);
        if (expected ? !String(reply.message).includes(expected) : !reply.result) problem(`unexpected reply to: ${command}`);
        // A V1 can stop when the next command follows the reply at once.
        if (version === 'V1') await sleep(30);
    }

    // Read values without a pause, and record every time the answers stop.
    let reads = 0;
    let failed = 0;
    let stalls = 0;
    let lastAnswer = Date.now();
    let reading = true;
    const readOnce = async value => {
        const reply = await request(version === 'V1' ? `uart ${value}` : `uartread ${value}`);
        if (reply.result) {
            const gap = Date.now() - lastAnswer;
            if (gap > 1500) {
                stalls++;
                log(`answers stopped for ${gap} ms`);
            }
            lastAnswer = Date.now();
            reads++;
        } else {
            if (failed++ < 5) log('failed', value, reply.message);
            await sleep(500);
        }
        await sleep(30);
    };
    const loops = version === 'V1' ?
        [async () => {
            while (reading) for (const value of READS.V1) if (reading) await readOnce(value);
        }] :
        READS.V2.map(value => async () => {
            while (reading) await readOnce(value);
        });
    // The Scratch extension also asks a V2 for its events all the time.
    if (version === 'V2') {
        loops.push(async () => {
            while (reading) {
                await request('uartevents');
                await sleep(50);
            }
        });
    }
    const running = loops.map(loop => loop());
    const end = Date.now() + (seconds * 1000);
    let nextReport = Date.now() + 30000;
    while (Date.now() < end) {
        await sleep(500);
        if (Date.now() - lastAnswer > 40000) {
            problem('no answer for 40 seconds');
            break;
        }
        if (Date.now() >= nextReport) {
            log(`reads ${reads}, failed ${failed}, stopped ${stalls} times`);
            nextReport += 30000;
        }
    }
    reading = false;
    await Promise.all(running);
    log(`reads ${reads}, failed ${failed}, stopped ${stalls} times in ${seconds} s`);
    if (failed || stalls) problem('reading values failed or stopped');
};

const checkGatt = async (seconds, connection) => {
    // Only the program for the V2 has the compass service.
    const isV2 = connection.subscribed.includes('magnetometerCalibration');
    await sleep(700);
    const run = async (command, expected) => {
        const reply = await request(command);
        log(command, '->', reply.result, reply.message);
        if (!reply.result || (expected && reply.message !== expected)) problem(`unexpected reply to: ${command}`);
    };
    log('the display shows "Hi", then a heart');
    await run(`write ledText ${Buffer.from('Hi').toString('hex')}`);
    await sleep(2500);
    await run('write ledMatrixState 0a1f1f0e04');
    await run('read ledMatrixState', '0a1f1f0e04');
    if (isV2) {
        for (const name of ['accelerometerData', 'magnetometerBearing', 'temperature']) await run(`read ${name}`);
    }
    log(`press the buttons A and B once each within ${seconds} seconds`);
    const pressed = new Set();
    const end = Date.now() + (seconds * 1000);
    while (pressed.size < 2 && Date.now() < end) {
        for (const button of ['buttonAState', 'buttonBState']) {
            const reply = await request(`notified ${button}`);
            if (reply.result && reply.message && reply.message !== '00' && !pressed.has(button)) {
                pressed.add(button);
                log(button, reply.message);
            }
        }
        await sleep(50);
    }
    if (pressed.size < 2) problem('both buttons were not seen');
};

socket.on('error', error => {
    // Newer versions of Node.js leave the message empty when every address of localhost refuses.
    console.error(`Error: Could not connect to jtS3H: ${error.message || error.code}. Run jtBrickTiles start s3h first.`);
    process.exit(1);
});
socket.on('open', async () => {
    const connection = await connect();
    if (program === 'uart') await checkUart(Number(secondsText || 60));
    else await checkGatt(Number(secondsText || 25), connection);
    await finish();
});
