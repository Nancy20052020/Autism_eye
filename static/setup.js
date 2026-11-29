const preview = document.querySelector('[data-camera-preview]');
const video = document.getElementById('setup-camera-video');
const cameraButton = document.getElementById('camera-check');
const cameraStatus = document.getElementById('camera-status');
const assessmentForm = document.querySelector('.assessment-choice');

let cameraStream = null;
let cameraRequest = 0;

function stopCamera() {
    cameraRequest += 1;
    delete cameraButton.dataset.waiting;
    cameraStream?.getTracks().forEach(track => track.stop());
    cameraStream = null;
    video.srcObject = null;
    video.hidden = true;
    preview.classList.remove('camera-on');
    cameraButton.textContent = 'Check camera';
    cameraStatus.textContent = 'Camera off';
}

async function toggleCamera() {
    if (cameraStream || cameraButton.dataset.waiting === 'true') {
        stopCamera();
        return;
    }

    const request = ++cameraRequest;
    cameraButton.dataset.waiting = 'true';
    cameraButton.textContent = 'Cancel check';
    cameraStatus.textContent = 'Waiting for permission…';
    try {
        const stream = await navigator.mediaDevices.getUserMedia({
            audio: false,
            video: { facingMode: 'user' },
        });
        if (request !== cameraRequest) {
            stream.getTracks().forEach(track => track.stop());
            return;
        }

        cameraStream = stream;
        video.srcObject = stream;
        await video.play();
        if (request !== cameraRequest) return;

        video.hidden = false;
        preview.classList.add('camera-on');
        cameraButton.textContent = 'Turn off preview';
        cameraStatus.textContent = 'Camera ready';
    } catch (error) {
        if (request !== cameraRequest) return;
        stopCamera();
        const messages = {
            NotAllowedError: 'Camera permission was denied. Allow access in your browser and try again.',
            NotFoundError: 'No camera was found. Connect a webcam and try again.',
            NotReadableError: 'The camera is busy. Close any app using it and try again.',
        };
        cameraStatus.textContent = messages[error.name] || 'Could not start the camera. Check your browser settings and try again.';
    } finally {
        if (request === cameraRequest) delete cameraButton.dataset.waiting;
    }
}

if (navigator.mediaDevices?.getUserMedia) {
    cameraButton.hidden = false;
    cameraButton.addEventListener('click', toggleCamera);
} else {
    cameraStatus.textContent = 'Camera access requires a supported browser on localhost or HTTPS.';
}

assessmentForm?.addEventListener('submit', event => {
    stopCamera();
    const form = event.currentTarget;
    if (form.elements.mode.value === 'model') {
        form.querySelector('.mode-status').hidden = false;
    }
    form.querySelector('button[type="submit"]').disabled = true;
});
window.addEventListener('pagehide', stopCamera);
window.addEventListener('pageshow', event => {
    if (!event.persisted || !assessmentForm) return;
    assessmentForm.querySelector('button[type="submit"]').disabled = false;
    assessmentForm.querySelector('.mode-status').hidden = true;
});
