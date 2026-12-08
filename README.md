# Autism Eye

Autism Eye is an educational web app that uses a webcam to estimate how long someone looks at each image across two rounds. It reports a Low, Moderate, or High autism-related gaze indicator using timing rules. The result cannot diagnose or rule out autism.

## Run on Windows

Install [Git for Windows](https://git-scm.com/download/win) and [Python 3.12](https://www.python.org/downloads/windows/). For a fresh copy, paste these commands into Command Prompt:

```cmd
git clone https://github.com/Nancy20052020/Autism_eye.git
cd Autism_eye
start.cmd
```

If you already have the repository, open its folder in Command Prompt and run `start.cmd`.

The launcher creates a virtual environment on first run, installs dependencies, and starts Autism Eye. Open **http://localhost:5000** in Chrome or Edge. Keep the Command Prompt window open while using the app and press **Ctrl+C** to stop it.

The default setup uses SQLite. Accounts and assessment results are stored in `instance/autism_eye.sqlite3`. The app creates its session key automatically in `instance/session.key`. Keep that directory private and retain it across updates.

If you prefer to run each command yourself:

```cmd
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe app.py
```

An internet connection is needed to install packages and load the browser's eye-tracking assets. To use an existing MySQL database, explicitly set `DB_HOST` and the other database variables before starting the app. Password-reset email requires optional SMTP settings.

## How a test runs

1. Sign up or continue as a guest from the home page.
2. Choose **Start assessment**. Use **Check camera** to preview your setup if you like, then choose **Start round 1**.
3. Click **Start calibration** and allow the camera. Keep your head still, look at each dot, and click it twice. Look at both images, then submit.
4. Calibrate again in Round 2, view both images, and submit. If the image indicator consistently follows the wrong image, improve the lighting or reposition your camera and select **Recalibrate**.
5. The report shows the result category and educational score and compares time spent on each image. Choose **Print or save PDF** to keep a copy. You can open the sample report from the home page without turning on the camera.

Use Chrome or Edge. Camera access requires HTTPS or localhost.

## Gaze tracking and timing rules

- **Gaze tracking** uses WebGazer 3.5.3 and a pretrained MediaPipe Face Mesh model in the browser. Face Mesh detects facial landmarks, and WebGazer fits a gaze regression from the calibration clicks. The app sends the time spent on each image to Flask. Webcam frames stay in the browser.
- **Timing rules** score the time spent looking at each image across both rounds. The displayed score is an educational estimate.

## Explain the project

**Demo.** Open **View sample report** first to show the result without needing a webcam. Then start an assessment to demonstrate camera setup, calibration, and the two image rounds.

**Data flow.** The browser estimates where the viewer is looking and adds up time spent on each image. It sends two viewing times per round to Flask. Flask keeps both rounds in the session, applies the timing rules, and renders the result with a comparison of the four image timings.

| File | What to show |
| --- | --- |
| `static/gaze.js` | Calibration, gaze tracking, and timing submission in the browser |
| `app.py` | `submit_times()` accepts each round, `predict_autism_simple()` combines the timings, and `result()` prepares the report |
| `templates/_assessment_round.html` | Shared layout for both assessment rounds |
| `templates/result.html` | Result category, score, timings, and print view |
| `config.py` | Local SQLite and optional hosted MySQL settings |

**How scoring works.** The rules check whether one image receives more than 75% of the viewing time in both rounds, whether either round records less than five seconds, and whether a strong preference for the same image position is consistent across rounds. The report groups the displayed score into Low (40 or below), Moderate (above 40 through 70), or High (above 70). These are project-defined bands. Camera position, lighting, and gaze-tracking accuracy can affect the score.

## Pages

| Path | Purpose |
| --- | --- |
| `/` | Home |
| `/signup`, `/login`, `/logout` | Account |
| `/forgot_password`, `/reset_password/<token>` | Password reset |
| `/autism` | Test introduction |
| `/round1`, `/round2` | Gaze rounds |
| `/result` | Combined results and print view |
| `/sample-results` | Example report using sample timings |

## Configuration

| Variable | Purpose |
| --- | --- |
| `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME` | MySQL connection |
| `SECRET_KEY` | Session and reset-link signing |
| `MAIL_SERVER`, `MAIL_PORT`, `MAIL_USERNAME`, `MAIL_PASSWORD` | Password-reset email |
| `MAIL_USE_TLS`, `MAIL_USE_SSL` | SMTP security |

Password reset uses the mailbox in `MAIL_USERNAME`. Gmail needs an app password, not the normal account password.
