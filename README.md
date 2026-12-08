# Autism Eye

Webcam eye-tracking screening app. It times how long someone looks at paired images across two rounds, then estimates whether that gaze pattern is more consistent with autism-related viewing. People can create an account, sign in, and reset a forgotten password.

This is a screening aid for learning and early awareness. It is not a medical diagnosis.

## Run on Windows

Install Python 3.10 or newer from [python.org](https://www.python.org/downloads/windows/). In Command Prompt, change to the repository directory and run:

```cmd
start.cmd
```

The launcher creates a virtual environment on first run, installs dependencies, and starts Autism Eye. Open **http://localhost:5000** in Chrome or Edge. Keep the Command Prompt window open while using the app and press **Ctrl+C** to stop it.

The default setup uses SQLite. Accounts and assessment results are stored in `instance/autism_eye.sqlite3`. The app also creates a local signing key in `instance/session.key`. Keep that directory private and retain it across updates.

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
5. The report shows the educational score and compares time spent on each image. Choose **Print or save PDF** to keep a copy. You can open the sample report from the home page without turning on the camera.

Use Chrome or Edge. Camera access requires HTTPS or localhost.

## Gaze tracking and timing rules

- **Gaze tracking** uses WebGazer 3.5.3 and a pretrained MediaPipe Face Mesh model in the browser. Face Mesh detects facial landmarks, and WebGazer fits a gaze regression from the calibration clicks. The app sends the time spent on each image to Flask. Webcam frames stay in the browser.
- **Timing rules** score the time spent looking at each image across both rounds. The displayed score is an educational estimate.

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

## Deploy to Vercel

1. Import this GitHub repository into Vercel. Use the **Flask** framework preset and leave the root directory at the repository root. The repository pins Python 3.12 in `.python-version`.
2. In **Settings → Environment Variables**, set `SECRET_KEY` for each environment you deploy, including Preview if you use preview deployments. Generate a key with:

   ```cmd
   python -c "import secrets; print(secrets.token_hex(32))"
   ```

   Use a stable key within each deployment environment so sessions survive across requests.
3. Deploy and open the Vercel HTTPS URL. Open **View sample report** to check that the report and images load. Then use **Start assessment** to test camera permission, both calibration rounds, and the final report.

### Optional accounts and saved results

A deployment with only `SECRET_KEY` supports the full guest assessment and printable report. Add a hosted MySQL database to enable accounts and database storage for assessment results. Local Windows development uses SQLite by default.

1. Create a database with your MySQL provider. Set `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, and `DB_PASSWORD` in Vercel. Use the provider’s TLS hostname and allow connections from the deployment. TLS certificate and hostname verification are enabled by default on Vercel. If the provider uses a private CA, make the certificate available to the deployment and set `DB_SSL_CA` to its path.
2. From a trusted machine with the project dependencies installed, set the same database variables in your terminal. Use a database user with permission to create tables for this step. In Windows Command Prompt, run:

   ```cmd
   set "VERCEL=1"
   .venv\Scripts\python.exe -m flask --app app init-db
   set "VERCEL="
   ```

   In Bash, run `VERCEL=1 .venv/bin/python -m flask --app app init-db`. The command creates the tables in the existing database. The deployment account needs read and write access to those tables.
3. Redeploy after changing environment variables. Test signup and sign-in using a test account. If you enable password-reset email, configure the `MAIL_*` variables and test delivery from the deployed app.

If the home page loads but the assessment displays **Setup required**, check `SECRET_KEY` for the deployment’s environment and redeploy. For database failures, check Vercel’s runtime logs for connection or TLS errors.
