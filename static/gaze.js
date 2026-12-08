const workspace = document.querySelector('.round-workspace');
const dialog = document.getElementById('gaze-calibration');
const setupButton = workspace.querySelector('.setup-btn');
const submitButton = workspace.querySelector('.submit-btn');
const submitHint = document.getElementById('submit-hint');
const submitError = document.getElementById('submit-error');
const progress = document.getElementById('gaze-progress');
const recordedTime = document.getElementById('recorded-time');
const trackingIndicator = workspace.querySelector('.tracking-status');
const webcam = document.getElementById('round-camera-preview');
const calibrationPreview = document.getElementById('gaze-calibration-preview');
const images = ['image1', 'image2'].map(id => ({
    element: document.getElementById(id),
    time: document.getElementById(id + '-time'),
    indicator: document.querySelector('#' + id + '-wrapper .gaze-indicator'),
}));
const imageTimers = { image1: 0, image2: 0 };
const calibrationPoints = [
    [50, 55], [15, 24], [50, 24], [85, 24],
    [85, 55], [85, 85], [50, 85], [15, 85], [15, 55],
];
const samplesPerPoint = 2;
let cameraRunning = false;
let tracking = false;
let recordingReady = false;
let submitting = false;
let lastValidSample = 0;
let previousSample = null;
let calibrationSample = 0;
let lastCalibrationClick = -Infinity;

function trackingStatus(message, state = 'inactive') {
    if (trackingIndicator.textContent !== message) {
        trackingIndicator.textContent = message;
        trackingIndicator.className = 'tracking-status status-' + state;
    }
}

function resetSample() {
    previousSample = null;
    images.forEach(({ indicator }) => indicator.classList.remove('active'));
}

function isOnImageContent(image, x, y) {
    if (!image.naturalWidth || !image.naturalHeight) return false;
    const bounds = image.getBoundingClientRect();
    const scale = Math.min(bounds.width / image.naturalWidth, bounds.height / image.naturalHeight);
    const width = image.naturalWidth * scale;
    const height = image.naturalHeight * scale;
    const left = bounds.left + (bounds.width - width) / 2;
    const top = bounds.top + (bounds.height - height) / 2;

    // The image uses object-fit: contain, so ignore the blank space around it.
    return x >= left && x < left + width && y >= top && y < top + height;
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
    const target = images.find(({ element }) => image === element && isOnImageContent(element, data.x, data.y));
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
    for (const { element, time } of images) {
        time.textContent = imageTimers[element.id].toFixed(1) + 's';
    }
    recordedTime.textContent = total.toFixed(1) + 's';
    progress.value = total;
    const enoughGaze = Math.round(total * 1000) >= progress.max * 1000;
    submitButton.disabled = submitting || !recordingReady || !enoughGaze;
    const hint = submitting ? 'Saving this round…'
        : !recordingReady ? 'Calibrate first, then record at least one second of gaze.'
        : !enoughGaze ? 'Keep looking at the images until you record one second of gaze.'
        : 'You can continue when you’re ready.';
    if (submitHint.textContent !== hint) submitHint.textContent = hint;
}

function moveCameraPreview(destination) {
    const camera = document.getElementById('webgazerVideoContainer');
    if (camera) destination.append(camera);
}

async function startCalibration() {
    setupButton.disabled = true;
    submitError.hidden = true;
    tracking = false;
    recordingReady = false;
    resetSample();
    updateStats();
    trackingStatus('Starting camera…', 'setup');

    try {
        if (!window.webgazer) throw new Error('WebGazer failed to load');
        if (!cameraRunning) {
            Object.assign(webgazer.params, {
                faceMeshSolutionPath: 'https://cdn.jsdelivr.net/npm/webgazer@3.5.3/dist/mediapipe/face_mesh',
                showFaceOverlay: false,
                showFaceFeedbackBox: false,
            });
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
        lastCalibrationClick = -Infinity;
        updateCalibrationTarget();
        moveCameraPreview(calibrationPreview);
        dialog.showModal();
    } catch (error) {
        console.error('Eye tracking could not start.', error);
        stopEyeTracking();
        let message = 'Eye tracking unavailable. Check the camera and your connection.';
        if (error.name === 'NotAllowedError') {
            message = 'Camera permission was denied. Allow camera access in your browser, then try again.';
        } else if (error.name === 'NotFoundError') {
            message = 'No camera found. Connect a camera, then try again.';
        } else if (error.name === 'NotReadableError') {
            message = 'Could not open the camera. Close other apps using it, then try again.';
        }
        trackingStatus(message);
        setupButton.disabled = false;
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
        'Point ' + (pointIndex + 1) + ' of ' + calibrationPoints.length + ' · Click ' + target.textContent + ' of ' + samplesPerPoint;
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

    dialog.close();
    imageTimers.image1 = imageTimers.image2 = 0;
    lastValidSample = performance.now();
    tracking = true;
    recordingReady = true;
    trackingStatus('Calibration complete. Look at the images.', 'setup');
    setupButton.textContent = 'Recalibrate';
    updateStats();
}

function stopEyeTracking() {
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

async function submitTimes() {
    if (submitButton.disabled) return;
    submitting = true;
    submitError.hidden = true;
    setupButton.disabled = true;
    stopEyeTracking();
    trackingStatus('Recording complete');
    updateStats();

    try {
        const response = await fetch(workspace.dataset.submitUrl, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                round: workspace.dataset.round,
                image1_time: Number(imageTimers.image1.toFixed(2)),
                image2_time: Number(imageTimers.image2.toFixed(2)),
            }),
        });
        if (!response.ok || (await response.json()).status !== 'success') {
            throw new Error('Round submission failed');
        }
        window.location.assign(workspace.dataset.nextUrl);
    } catch (error) {
        console.error(error);
        submitError.textContent = 'Could not save this round. Your timings are still here. You can try again.';
        submitError.hidden = false;
        submitting = false;
        setupButton.disabled = false;
        updateStats();
        submitButton.focus();
    }
}

setupButton.addEventListener('click', startCalibration);
submitButton.addEventListener('click', submitTimes);
document.getElementById('gaze-target').addEventListener('click', acceptCalibrationClick);
document.getElementById('gaze-cancel').addEventListener('click', () => dialog.close());
dialog.addEventListener('close', () => {
    setupButton.disabled = false;
    if (!recordingReady) {
        stopEyeTracking();
        trackingStatus('Calibration canceled. Start calibration to continue.');
    } else {
        moveCameraPreview(webcam);
    }
    setupButton.focus();
});
document.addEventListener('visibilitychange', resetSample);
window.addEventListener('pagehide', stopEyeTracking);
window.addEventListener('pageshow', event => {
    if (!event.persisted) return;
    submitting = false;
    setupButton.disabled = false;
    trackingStatus('Camera stopped. Recalibrate to record again.');
    updateStats();
});
setInterval(() => {
    updateStats();
    if (tracking && performance.now() - lastValidSample > 1200) {
        resetSample();
        trackingStatus('No recent gaze detected. Face the camera in good light.');
    }
}, 250);
updateStats();
