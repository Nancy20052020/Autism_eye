# Autism Eye

Webcam eye-tracking screening app. It times how long someone looks at paired images across two rounds, then estimates whether that gaze pattern is more consistent with autism-related viewing. People can create an account, sign in, and reset a forgotten password.

This is a screening aid for learning and early awareness. It is not a medical diagnosis.

## Run on Windows

Install Python 3.10 or newer from [python.org](https://www.python.org/downloads/windows/). In Command Prompt, change to the repository directory and run:

```cmd
start.cmd
```

The launcher creates a virtual environment on first run, installs dependencies for both assessment methods, and starts Autism Eye. Choose your method on the website. Open **http://localhost:5000** in Chrome or Edge. Keep the Command Prompt window open while using the app and press **Ctrl+C** to stop it.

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
2. Choose **Start assessment**. Use **Check camera** to preview your setup if you like, then select **Timing rules** or **Keras model** and choose **Start round 1**.
3. Click **Start calibration** and allow the camera. Keep your head still, look at each dot, and click it twice. Look at both images, then submit.
4. Calibrate again in Round 2, view both images, and submit. If the image indicator consistently follows the wrong image, improve the lighting or reposition your camera and select **Recalibrate**.
5. The report shows the educational score and compares time spent on each image. Choose **Print or save PDF** to keep a copy. You can open the sample report from the home page without turning on the camera.

Use Chrome or Edge. Camera access requires HTTPS or localhost.

## Models and scoring

- **Gaze tracking** uses WebGazer 3.5.3 and a pretrained MediaPipe Face Mesh model in the browser. Face Mesh detects facial landmarks, and WebGazer fits a gaze regression from the calibration clicks. The app sends the time spent on each image to Flask. Webcam frames stay in the browser.
- **Timing rules** scores the time spent looking at each image using built-in rules. It works without TensorFlow or an assessment model file.
- **Keras model** scores features derived from those same gaze timings using a trained model. The first time you select it, the app downloads the [assessment model from Google Drive](https://drive.google.com/file/d/178F5pScTclg8bQm1Y_a03WP6t2LsO_wW/view) to `instance/autism_eye_model.h5` and loads it. Later assessments reuse the file. To switch methods, return to **Start assessment** and choose again.

The Keras model must accept one input containing 20 timing features per example and return one score from 0 to 1. If downloading or loading fails, the site explains the problem and lets you select Timing rules instead. You can also download the model manually and place it at `instance/autism_eye_model.h5`.

If the site reports an input mismatch, inspect the cached model in Command Prompt:

```cmd
.venv\Scripts\python.exe -c "from tensorflow import keras; m=keras.models.load_model(r'instance\autism_eye_model.h5',compile=False); print('Inputs:', [tuple(x.shape) for x in m.inputs]); print('Outputs:', [tuple(x.shape) for x in m.outputs])"
```

Compare the input shape with `(None, 20)`, where `None` is the batch size. To connect a model trained on a different representation, use its original feature order and preprocessing. A matching shape alone does not establish that the model was trained on the app's timing features.

For manual Python setup, install the optional model dependencies with `.venv\Scripts\python.exe -m pip install -r requirements-model.txt` before starting the server. Set `MODEL_PATH` before starting the app if you want to use a different file. The displayed score is an educational estimate.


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
| `MODEL_PATH` | Optional Keras `.h5` model |

Password reset uses the mailbox in `MAIL_USERNAME`. Gmail needs an app password, not the normal account password.

## Deploy to Vercel

1. Provision a hosted MySQL-compatible database and create the database named by `DB_NAME`. Its endpoint must be reachable from Vercel. Use the provider's TLS hostname.
2. Import the repository into Vercel with the **Flask** framework and the repository root as the project root. The checked-in configuration selects Python 3.12.
3. In the Vercel project settings, set `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, and `SECRET_KEY` for each environment you plan to deploy. Generate the secret with `python -c "import secrets; print(secrets.token_hex(32))"`. Database TLS certificate and hostname verification are enabled on Vercel. If your provider uses a private CA, supply its CA file in the deployment and set `DB_SSL_CA` to that file's path.
4. From a trusted workstation with the project's Python dependencies installed, export the database settings for the target environment and initialize the tables once:

   ```bash
   VERCEL=1 python -m flask --app app init-db
   ```

   The initialization account needs table creation privileges. The deployed app needs read and write access to the application tables. The Vercel function connects to the existing schema at request time.
5. Deploy from Vercel and verify signup, sign-in, and both camera rounds over HTTPS.

The Vercel deployment uses timing rules. Model downloading is supported by the local server. For password-reset delivery, configure the `MAIL_*` settings for an SMTP service reachable from the deployment. Replace any previously committed credentials with new credentials in the provider's settings before deploying.

If Vercel shows `FUNCTION_INVOCATION_FAILED`, open the deployment's Runtime Logs and look up the request ID from the error page. Check that `SECRET_KEY` is set for the deployment's target (Production or Preview), then redeploy after changing it. The home page can load without a key, while account and assessment routes display a setup message until the key is set.
