const imageTimers = { image1: 0, image2: 0 };
const calibrationPoints = [
    [50, 55], [15, 24], [50, 24], [85, 24],
    [85, 55], [85, 85], [50, 85], [15, 85], [15, 55],
];
const samplesPerPoint = 2;
let cameraRunning = false;
let tracking = false;
let startTime = 0;
let endTime = 0;
let lastValidSample = 0;
let previousSample = null;
let calibrationSample = 0;
let lastCalibrationClick = 0;
let images;

function trackingStatus(message, state = 'inactive') {
    const indicator = document.querySelector('.tracking-status');
    if (indicator.textContent !== message) {
        indicator.textContent = message;
        indicator.className = 'tracking-status status-' + state;
    }
}

function resetSample() {
    previousSample = null;
    images.forEach(({ indicator }) => indicator.classList.remove('active'));
}

function recordGaze(data, timestamp) {
    if (!tracking || document.hidden) return;

    if (!Number.isFinite(data?.x) || !Number.isFinite(data?.y) || !Number.isFinite(timestamp)) {
        resetSample();
        return;
    }

    lastValidSample = performance.now();
    trackingStatus('Eye tracking active', 'active');
    const image = document.elementFromPoint(data.x, data.y);
    const target = images.find(({ element }) => image === element);
    const delta = timestamp - (previousSample?.timestamp ?? timestamp);
    // Count only consecutive observations on the same image, without bridging lost frames.
    if (target && target === previousSample?.target && delta > 0 && delta <= 500) {
        imageTimers[target.element.id] += delta / 1000;
    }

    previousSample = { target, timestamp };
    images.forEach(entry => entry.indicator.classList.toggle('active', entry === target));
}

function updateStats() {
    const total = imageTimers.image1 + imageTimers.image2;
    document.getElementById('image1-time').textContent = imageTimers.image1.toFixed(1) + 's';
    document.getElementById('image2-time').textContent = imageTimers.image2.toFixed(1) + 's';
    for (const [index, time] of Object.values(imageTimers).entries()) {
        document.getElementById('ratio' + (index + 1)).textContent =
            total ? (time / total * 100).toFixed(1) + '%' : '—';
    }

    const elapsed = startTime ? ((endTime || performance.now()) - startTime) / 1000 : 0;
    document.getElementById('elapsed-time').textContent = elapsed.toFixed(1) + 's';
    document.querySelector('.progress-fill').style.width = Math.min(elapsed / 60 * 100, 100) + '%';
}

async function startCalibration() {
    const setup = document.querySelector('.setup-btn');
    setup.disabled = true;
    document.querySelector('.submit-btn').disabled = true;
    tracking = false;
    endTime = performance.now();
    resetSample();
    trackingStatus('Starting camera…', 'setup');
    try {
        if (!window.webgazer) throw new Error('WebGazer failed to load');
        if (!cameraRunning) {
            webgazer.params.faceMeshSolutionPath =
                'https://cdn.jsdelivr.net/npm/webgazer@3.5.3/dist/mediapipe/face_mesh';
            await webgazer.saveDataAcrossSessions(false)
                .showPredictionPoints(false)
                .setGazeListener(recordGaze)
                .begin();
            cameraRunning = true;
            webgazer.removeMouseEventListeners();
        }
        // Clear in-memory training without touching other browser storage.
        webgazer.getRegression()[0].init();
        calibrationSample = 0;
        lastCalibrationClick = 0;
        updateCalibrationTarget();
        document.getElementById('gaze-calibration').showModal();
    } catch (error) {
        console.error('Eye tracking could not start.', error);
        stopEyeTracking();
        trackingStatus('Eye tracking unavailable. Check camera permission and your connection.');
        setup.disabled = false;
    }
}

function updateCalibrationTarget() {
    const pointIndex = Math.floor(calibrationSample / samplesPerPoint);
    const [x, y] = calibrationPoints[pointIndex];
    const target = document.getElementById('gaze-target');
    target.style.left = x + '%';
    target.style.top = y + '%';
    target.textContent = calibrationSample % samplesPerPoint + 1;
    document.getElementById('gaze-calibration-feedback').textContent =
        'Point ' + (pointIndex + 1) + ' of ' + calibrationPoints.length + ' · Look at the dot, then click it twice.';
}

function acceptCalibrationClick(event) {
    const now = performance.now();
    if (now - lastCalibrationClick < 300) return;
    const target = event.currentTarget.getBoundingClientRect();
    const regression = webgazer.getRegression()[0];
    const count = regression.getData().length;
    webgazer.recordScreenPosition(target.left + target.width / 2, target.top + target.height / 2, 'click');
    if (regression.getData().length === count) {
        document.getElementById('gaze-calibration-feedback').textContent =
            'No eyes detected. Face the camera in good light and try the same dot again.';
        return;
    }

    lastCalibrationClick = now;
    calibrationSample++;
    if (calibrationSample < calibrationPoints.length * samplesPerPoint) {
        updateCalibrationTarget();
        return;
    }

    document.getElementById('gaze-calibration').close();
    imageTimers.image1 = imageTimers.image2 = 0;
    startTime = lastValidSample = performance.now();
    endTime = 0;
    tracking = true;
    trackingStatus('Calibration complete. Look at the images.', 'setup');
    document.querySelector('.setup-btn').textContent = 'Recalibrate';
    document.querySelector('.submit-btn').disabled = false;
    updateStats();
}

function stopEyeTracking() {
    if (tracking) endTime = performance.now();
    tracking = false;
    resetSample();
    const video = document.getElementById('webgazerVideoFeed');
    // Stop the stream even if initialization failed before begin() resolved.
    video?.srcObject?.getTracks().forEach(track => track.stop());
    if (cameraRunning) {
        cameraRunning = false;
        webgazer.end();
    }
}

window.addEventListener('DOMContentLoaded', () => {
    images = ['image1', 'image2'].map(id => ({
        element: document.getElementById(id),
        indicator: document.querySelector('#' + id + '-wrapper .gaze-indicator'),
    }));

    const dialog = document.getElementById('gaze-calibration');
    document.querySelector('.setup-btn').addEventListener('click', startCalibration);
    document.getElementById('gaze-target').addEventListener('click', acceptCalibrationClick);
    document.getElementById('gaze-cancel').addEventListener('click', () => dialog.close());
    dialog.addEventListener('close', () => {
        document.querySelector('.setup-btn').disabled = false;
        if (calibrationSample < calibrationPoints.length * samplesPerPoint) {
            stopEyeTracking();
            trackingStatus('Calibration canceled. Start calibration to continue.');
        }
    });
    document.addEventListener('visibilitychange', resetSample);
    window.addEventListener('pagehide', stopEyeTracking);
    setInterval(() => {
        updateStats();
        if (tracking && performance.now() - lastValidSample > 1200) {
            resetSample();
            trackingStatus('No recent gaze detected. Face the camera in good light.');
        }
    }, 250);
    updateStats();
});
