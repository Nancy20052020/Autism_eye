# Autism Eye

Webcam eye-tracking screening app. It times how long someone looks at paired images across two rounds, then estimates whether that gaze pattern is more consistent with autism-related viewing. People can create an account, sign in, and reset a forgotten password.

This is a screening aid for learning and early awareness. It is not a medical diagnosis.

## Setup

1. Use Python 3.10 or newer, and have MySQL running.
2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Optional: copy `.env.example` to `.env` and export the variables you want to override. Export your own database credentials, and set a stable `SECRET_KEY` to preserve sessions and reset links across restarts. Set `MODEL_PATH` only if you have a trained `autism_eye_model.h5` file. Without that file, the app uses its built-in rule-based estimate.

4. Start the app:

```bash
python app.py
```

5. Open http://localhost:5000

On startup the app creates the `autism_detection` database and the `users` and `test_results` tables when MySQL accepts the connection.

TensorFlow is optional. Install it only if you want the Keras model path:

```bash
pip install tensorflow
```

## How a test runs

1. Sign up or continue as a guest from the home page.
2. Choose **Start Test**, then Round 1.
3. Allow the camera and click **Quick Setup**. Look at both images, then submit.
4. Round 2 starts on its own. Submit again.
5. The result page shows a low, moderate, or high possibility, plus the time spent on each image.

Use Chrome or Edge. The eye tracker runs in the browser with WebGazer and MediaPipe assets served by jsDelivr. Camera access requires HTTPS or localhost.

## Pages

| Path | Purpose |
| --- | --- |
| `/` | Home |
| `/signup`, `/login`, `/logout` | Account |
| `/forgot_password`, `/reset_password/<token>` | Password reset |
| `/autism` | Test introduction |
| `/round1`, `/round2` | Gaze rounds |
| `/result` | Combined result |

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

The default Vercel deployment uses the rule-based estimate. For password-reset delivery, configure the `MAIL_*` settings for an SMTP service reachable from the deployment. Replace any previously committed credentials with new credentials in the provider's settings before deploying.

If Vercel shows `FUNCTION_INVOCATION_FAILED`, open the deployment's Runtime Logs and look up the request ID from the error page. Check that `SECRET_KEY` is set for the deployment's target (Production or Preview), then redeploy after changing it. The home page can load without a key, while account and assessment routes display a setup message until the key is set.
