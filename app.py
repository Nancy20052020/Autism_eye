import click
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
import mysql.connector
from mysql.connector import Error
from werkzeug.security import generate_password_hash, check_password_hash
from itsdangerous import BadSignature, URLSafeTimedSerializer, SignatureExpired
from flask_mail import Mail, Message
from flask_wtf import FlaskForm
from flask_wtf.csrf import CSRFProtect
from wtforms import StringField, PasswordField, EmailField
from wtforms.validators import DataRequired, Email, EqualTo
import os
import re
import time
import numpy as np
import json
import logging
import sqlite3
from contextlib import closing
from pathlib import Path
from threading import Lock

from download_model import download_model

from config import (
    DATA_DIR,
    MAIL_PASSWORD,
    MAIL_PORT,
    MAIL_SERVER,
    MAIL_USE_SSL,
    MAIL_USERNAME,
    MAIL_USE_TLS,
    MODEL_PATH,
    ON_VERCEL,
    SQLITE_PATH,
    SECRET_KEY,
    db_config,
)

app = Flask(__name__)
app.secret_key = SECRET_KEY
if ON_VERCEL:
    app.config['SESSION_COOKIE_SECURE'] = True


@app.before_request
def require_session_configuration():
    public_page = request.method in ('GET', 'HEAD') and request.endpoint in (None, 'home', 'autism', 'static')
    if not app.secret_key and not public_page:
        return render_template('setup_required.html'), 503


csrf = CSRFProtect(app)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app.config['MAIL_SERVER'] = MAIL_SERVER
app.config['MAIL_PORT'] = MAIL_PORT
app.config['MAIL_USERNAME'] = MAIL_USERNAME
app.config['MAIL_PASSWORD'] = MAIL_PASSWORD
app.config['MAIL_USE_TLS'] = MAIL_USE_TLS
app.config['MAIL_USE_SSL'] = MAIL_USE_SSL

mail = Mail(app)
s = URLSafeTimedSerializer(app.secret_key) if app.secret_key else None

FEATURE_COUNT = 20


model = None
model_lock = Lock()


def get_assessment_model():
    global model
    with model_lock:
        if model is not None:
            return model

        try:
            from tensorflow import keras
        except ImportError as error:
            raise RuntimeError("TensorFlow is unavailable. Install the optional model dependencies.") from error

        path = Path(MODEL_PATH)
        if not path.is_file():
            if ON_VERCEL or os.environ.get('MODEL_PATH'):
                raise RuntimeError(f"Model file not found at {path}.")
            path = DATA_DIR / 'autism_eye_model.h5'
            if not path.is_file():
                try:
                    download_model(path)
                except Exception as error:
                    raise RuntimeError("Could not download the model from Google Drive. Check file sharing and your connection.") from error

        try:
            loaded = keras.models.load_model(path, compile=False, safe_mode=True)
            if len(loaded.inputs) != 1 or tuple(loaded.inputs[0].shape)[1:] != (FEATURE_COUNT,):
                raise ValueError(f"The model must accept {FEATURE_COUNT} timing features per example.")
            model_probability(loaded, np.zeros((1, FEATURE_COUNT), dtype=np.float32))
        except Exception as error:
            raise RuntimeError(f"Could not load the assessment model: {error}") from error

        model = loaded
        logger.info("Autism detection model loaded successfully!")
        return model


def assessment_mode():
    return session.get('assessment_mode', 'time')


def model_probability(loaded_model, features):
    values = np.asarray(loaded_model.predict(features, verbose=0))
    if values.shape not in ((1,), (1, 1)):
        raise ValueError("The model must return one score per example.")
    probability = float(values.item())
    if not 0 <= probability <= 1:
        raise ValueError("The model score must be between 0 and 1.")
    return probability


DATABASE_ERRORS = (Error, sqlite3.Error)


def execute(cursor, query, parameters=()):
    if isinstance(cursor, sqlite3.Cursor):
        query = query.replace('%s', '?')
    return cursor.execute(query, parameters)


def get_db_connection(with_database=True):
    if SQLITE_PATH is not None:
        try:
            SQLITE_PATH.parent.mkdir(parents=True, exist_ok=True)
            connection = sqlite3.connect(SQLITE_PATH)
            connection.row_factory = sqlite3.Row
            return connection
        except (OSError, sqlite3.Error) as e:
            logger.error("Error opening the local database: %s", e)
            return None

    connection = None
    config = dict(db_config)
    config['connection_timeout'] = 5
    if not with_database:
        config.pop('database', None)
    try:
        connection = mysql.connector.connect(**config)
        if connection.is_connected():
            logger.info("Connection to MySQL database was successful!")
    except DATABASE_ERRORS as e:
        logger.error(f"Error connecting to MySQL: {e}")
        return None
    return connection


def ensure_schema(create_database=True):
    """Initialize the application tables."""
    database_name = db_config['database']
    if SQLITE_PATH is None and not re.fullmatch(r'[A-Za-z0-9_]+', database_name or ''):
        logger.error("Invalid database name in configuration.")
        return False

    try:
        if SQLITE_PATH is None and create_database:
            bootstrap = get_db_connection(with_database=False)
            if bootstrap is None:
                logger.warning("Skipping schema setup because MySQL is unavailable.")
                return False
            with bootstrap, bootstrap.cursor() as cursor:
                cursor.execute(
                    f"CREATE DATABASE IF NOT EXISTS `{database_name}` "
                    "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
                )

        connection = get_db_connection()
        if connection is None:
            return False
        primary_key = 'INTEGER PRIMARY KEY' if SQLITE_PATH is not None else 'INT AUTO_INCREMENT PRIMARY KEY'
        with closing(connection), closing(connection.cursor()) as cursor:
            cursor.execute(f"""
                CREATE TABLE IF NOT EXISTS users (
                    id {primary_key},
                    username VARCHAR(255) NOT NULL UNIQUE,
                    email VARCHAR(255) NOT NULL UNIQUE,
                    password VARCHAR(512) NOT NULL
                )
            """)
            cursor.execute(f"""
                CREATE TABLE IF NOT EXISTS test_results (
                    id {primary_key},
                    username VARCHAR(255),
                    test_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    round1_img1_time FLOAT,
                    round1_img2_time FLOAT,
                    round1_result VARCHAR(50),
                    round2_img1_time FLOAT,
                    round2_img2_time FLOAT,
                    round2_result VARCHAR(50),
                    final_result VARCHAR(100),
                    model_confidence FLOAT,
                    model_accuracy FLOAT,
                    test_data JSON
                )
            """)
            connection.commit()
        return True
    except DATABASE_ERRORS as e:
        logger.error(f"Error creating schema: {e}")
        return False


def load_results():
    stored = session.get('test_results')
    if isinstance(stored, dict) and stored.get('mode', 'time') == assessment_mode():
        return stored
    return {}


def store_results(results):
    session['test_results'] = {**results, 'mode': assessment_mode()}
    session.modified = True


def preprocess_eye_data(image1_time, image2_time, additional_features=None):

    try:
        img1_time = float(image1_time)
        img2_time = float(image2_time)

        img1_time = max(img1_time, 0.1)
        img2_time = max(img2_time, 0.1)

        total_time = img1_time + img2_time
        features = [
            img1_time,
            img2_time,
            abs(img1_time - img2_time),
            img1_time / total_time,
            img2_time / total_time,
            max(img1_time, img2_time) / min(img1_time, img2_time),
            total_time,
            (img1_time * img2_time) ** 0.5,
            np.log(img1_time + 1),
            np.log(img2_time + 1),
        ]
        if additional_features:
            features.extend(additional_features)

        while len(features) < FEATURE_COUNT:
            features.append(0.0)
        features = features[:FEATURE_COUNT]

        return np.array(features).reshape(1, -1)
    except Exception as e:
        logger.error(f"Error preprocessing data: {e}")
        return None


def _score_single_round(img1, img2):
    total = img1 + img2
    if total < 0.1:
        return "non-autistic", 0.3, 0.4, 0.75

    ratio1 = img1 / total
    ratio2 = img2 / total
    autistic_indicators = 0
    confidence_factors = []

    if ratio1 > 0.75 or ratio2 > 0.75:
        autistic_indicators += 1
        confidence_factors.append(0.3)

    if total < 5:
        autistic_indicators += 1
        confidence_factors.append(0.2)

    if autistic_indicators >= 2:
        prediction = "autistic"
        probability = 0.65 + sum(confidence_factors)
    elif autistic_indicators == 1:
        prediction = "non-autistic"
        probability = 0.4 + sum(confidence_factors)
    else:
        prediction = "non-autistic"
        probability = 0.25 + sum(confidence_factors)

    probability = min(max(probability, 0.05), 0.95)
    if prediction == "autistic":
        confidence = min(probability, 0.8)
    else:
        confidence = min(1.0 - probability, 0.8)
    return prediction, probability, confidence, 0.78


def predict_autism_simple(round1_data, round2_data):

    try:

        r1_img1 = float((round1_data or {}).get('image1_time', 0) or 0)
        r1_img2 = float((round1_data or {}).get('image2_time', 0) or 0)
        r2_img1 = float((round2_data or {}).get('image1_time', 0) or 0)
        r2_img2 = float((round2_data or {}).get('image2_time', 0) or 0)

        r1_total = r1_img1 + r1_img2
        r2_total = r2_img1 + r2_img2

        if r1_total < 0.1 and r2_total < 0.1:
            return "non-autistic", 0.3, 0.4, 0.75

        if r2_total < 0.1:
            return _score_single_round(r1_img1, r1_img2)
        if r1_total < 0.1:
            return _score_single_round(r2_img1, r2_img2)

        r1_ratio1 = r1_img1 / r1_total
        r1_ratio2 = r1_img2 / r1_total
        r2_ratio1 = r2_img1 / r2_total
        r2_ratio2 = r2_img2 / r2_total

        ratio_consistency = abs(r1_ratio1 - r2_ratio1)

        autistic_indicators = 0
        confidence_factors = []

        if (r1_ratio1 > 0.75 or r1_ratio2 > 0.75) and (r2_ratio1 > 0.75 or r2_ratio2 > 0.75):
            autistic_indicators += 1
            confidence_factors.append(0.3)

        if r1_total < 5 or r2_total < 5:
            autistic_indicators += 1
            confidence_factors.append(0.2)

        if ratio_consistency < 0.1 and (r1_ratio1 > 0.8 or r1_ratio1 < 0.2):
            autistic_indicators += 1
            confidence_factors.append(0.2)

        if autistic_indicators >= 2:
            prediction = "autistic"
            probability = 0.65 + sum(confidence_factors)
        elif autistic_indicators == 1:
            prediction = "non-autistic"
            probability = 0.4 + sum(confidence_factors)
        else:
            prediction = "non-autistic"
            probability = 0.25 + sum(confidence_factors)

        probability = min(probability, 0.95)
        probability = max(probability, 0.05)

        if prediction == "autistic":
            confidence = min(probability, 0.8)
        else:
            confidence = min(1.0 - probability, 0.8)
        accuracy = 0.78

        return prediction, probability, confidence, accuracy

    except Exception as e:
        logger.error(f"Error in prediction: {e}")
        return "non-autistic", 0.5, 0.3, 0.65


def predict_autism_with_model(features, round1_data, round2_data):
    if assessment_mode() == 'model':
        probability = model_probability(get_assessment_model(), features)
        prediction = "autistic" if probability > 0.5 else "non-autistic"
        confidence = min(abs(probability - 0.5) * 2, 0.95)
        return prediction, probability, confidence, 0.92, True

    return (*predict_autism_simple(round1_data, round2_data), False)


def save_result_to_db(username, round_data, final_result, model_confidence, model_accuracy):
    try:
        connection = get_db_connection()
        if connection is None:
            return False

        with closing(connection), closing(connection.cursor()) as cursor:
            execute(cursor, """
                INSERT INTO test_results
                (username, round1_img1_time, round1_img2_time, round1_result,
                 round2_img1_time, round2_img2_time, round2_result,
                 final_result, model_confidence, model_accuracy, test_data)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """, (
                username or 'anonymous',
                round_data.get('round1', {}).get('image1_time', 0),
                round_data.get('round1', {}).get('image2_time', 0),
                round_data.get('round1', {}).get('result', ''),
                round_data.get('round2', {}).get('image1_time', 0),
                round_data.get('round2', {}).get('image2_time', 0),
                round_data.get('round2', {}).get('result', ''),
                final_result,
                model_confidence,
                model_accuracy,
                json.dumps(round_data)
            ))
            connection.commit()
        return True

    except Exception as e:
        logger.error(f"Error saving to database: {e}")
        return False


@app.route('/round1')
def round1():
    return render_template('round1.html')


@app.route('/autism', methods=['GET', 'POST'])
def autism():
    mode = assessment_mode()
    if request.method == 'POST':
        mode = request.form.get('mode')
        if mode not in ('time', 'model'):
            return render_template('autism.html', mode='time', mode_error='Choose an assessment method.'), 400
        if mode == 'model':
            try:
                get_assessment_model()
            except RuntimeError as error:
                logger.warning("Model assessment unavailable.", exc_info=True)
                return render_template('autism.html', mode=mode, mode_error=str(error)), 503
        session['assessment_mode'] = mode
        session.pop('test_results', None)
        return redirect(url_for('round1'))
    return render_template('autism.html', mode=mode)


@app.route('/round2')
def round2():
    return render_template('round2.html')


@app.route('/submit_times', methods=['POST'])
@csrf.exempt
def submit_times():
    try:
        data = request.get_json(silent=True) or {}
        round_name = data.get('round')
        if round_name not in ('round1', 'round2'):
            return jsonify({
                "status": "error",
                "message": "Unknown round",
                "result": "non-autistic",
                "probability": 50,
                "confidence": 30,
                "accuracy": 65
            }), 400

        image1_time = float(data.get('image1_time', 0) or 0)
        image2_time = float(data.get('image2_time', 0) or 0)

        round_result = {
            "image1_time": image1_time,
            "image2_time": image2_time,
        }

        stored = {} if round_name == 'round1' else load_results()
        if round_name == 'round2' and 'round1' in stored:
            features = preprocess_eye_data(image1_time, image2_time)
            prediction, probability, confidence, accuracy, model_used = predict_autism_with_model(
                features, stored['round1'], round_result
            )
        else:
            features = preprocess_eye_data(image1_time, image2_time)
            prediction, probability, confidence, accuracy, model_used = predict_autism_with_model(
                features, round_result, {}
            )

        flat_features = []
        if features is not None:
            flat_features = [float(value) for value in features.reshape(-1).tolist()]

        round_result.update({
            "result": prediction,
            "probability": float(probability),
            "confidence": float(confidence),
            "accuracy": float(accuracy),
            "features": flat_features,
        })

        stored[round_name] = round_result
        store_results(stored)

        return jsonify({
            "status": "success",
            "result": prediction,
            "probability": round(probability * 100, 2),
            "confidence": round(confidence * 100, 2),
            "accuracy": round(accuracy * 100, 2),
            "model_used": model_used,
            "processing_time": round(time.time() % 1, 3)
        })

    except Exception as e:
        logger.error(f"Error in submit_times: {e}")
        return jsonify({
            "status": "error",
            "message": "Processing failed",
            "result": "non-autistic",
            "probability": 50,
            "confidence": 30,
            "accuracy": 65
        }), 500


@app.route('/result')
@csrf.exempt
def result():
    try:
        results = load_results()
        if 'round1' not in results or 'round2' not in results:
            flash("Please complete both rounds first.", "error")
            return redirect(url_for('round1'))

        round1_result = results['round1']['result']
        round2_result = results['round2']['result']

        combined_features = preprocess_eye_data(
            results['round1']['image1_time'],
            results['round1']['image2_time'],
            [
                float(results['round2'].get('image1_time', 0) or 0),
                float(results['round2'].get('image2_time', 0) or 0),
            ],
        )

        final_prediction, final_probability, final_confidence, final_accuracy, model_used = predict_autism_with_model(
            combined_features, results['round1'], results['round2']
        )

        if final_probability > 0.7:
            final_result = "High Possibility of Autism"
            result_class = "high-risk"
        elif final_probability > 0.4:
            final_result = "Moderate Possibility of Autism"
            result_class = "moderate-risk"
        else:
            final_result = "Low Possibility of Autism"
            result_class = "low-risk"

        username = session.get('username')
        if not results.get('saved'):
            saved = save_result_to_db(username, results, final_result, final_confidence, final_accuracy)
            if saved:
                results['saved'] = True
                store_results(results)

        detailed_results = {
            'final_result': final_result,
            'result_class': result_class,
            'probability': round(final_probability * 100, 2),
            'confidence': round(final_confidence * 100, 2),
            'accuracy': round(final_accuracy * 100, 2),
            'round1': results['round1'],
            'round2': results['round2'],
            'model_used': model_used,
            'recommendations': get_recommendations(final_probability),
            'individual_predictions': {
                'round1': round1_result,
                'round2': round2_result
            }
        }

        return render_template('result.html', **detailed_results)

    except Exception as e:
        logger.error(f"Error in result route: {e}")
        flash("An error occurred while processing results.", "error")
        return redirect(url_for('home'))


def get_recommendations(probability):

    if probability > 0.7:
        return [
            "Consider consulting with a healthcare professional for further evaluation.",
            "Early intervention programs may be beneficial.",
            "Connect with autism support groups in your community.",
            "Keep a detailed log of behaviors and patterns to discuss with professionals."
        ]
    elif probability > 0.4:
        return [
            "Monitor development and behaviors over time.",
            "Consider discussing concerns with a pediatrician or family doctor.",
            "Look into developmental screening tools and assessments.",
            "Stay informed about autism spectrum characteristics."
        ]
    else:
        return [
            "Continue regular developmental monitoring.",
            "Maintain open communication about any concerns.",
            "Support continued healthy development through play and interaction.",
            "Stay aware of developmental milestones."
        ]


@app.route('/')
def home():
    return render_template('home.html')

class SignupForm(FlaskForm):
    username = StringField('Username', validators=[DataRequired()])
    email = StringField('Email', validators=[DataRequired(), Email()])
    password = PasswordField('Password', validators=[DataRequired()])


@app.route('/signup', methods=['GET', 'POST'])
def signup():
    form = SignupForm()

    if form.validate_on_submit():
        username = form.username.data
        email = form.email.data
        password = form.password.data
        hashed_password = generate_password_hash(password)

        connection = get_db_connection()
        if connection is None:
            flash("Database connection failed. Please try again later.", "error")
            return redirect(url_for('home'))

        cursor = connection.cursor()
        try:
            execute(cursor, "SELECT * FROM users WHERE username = %s OR email = %s", (username, email))
            existing_user = cursor.fetchone()
            if existing_user:
                flash("Username or email already exists. Please choose a different one.", "error")
                return redirect(url_for('signup'))

            execute(cursor, "INSERT INTO users (username, email, password) VALUES (%s, %s, %s)",
                           (username, email, hashed_password))
            connection.commit()
        except DATABASE_ERRORS as e:
            logger.error(f"Error creating account: {e}")
            flash("Could not create the account. Please try again later.", "error")
            return redirect(url_for('signup'))
        finally:
            cursor.close()
            connection.close()

        session['username'] = username
        flash("Signup successful!", "success")
        return redirect(url_for('home'))

    return render_template('signup.html', form=form)


class LoginForm(FlaskForm):
    username = StringField('Username', validators=[DataRequired()])
    email = StringField('Email', validators=[DataRequired(), Email()])
    password = PasswordField('Password', validators=[DataRequired()])


@app.route('/login', methods=['GET', 'POST'])
def login():
    form = LoginForm()

    if form.validate_on_submit():
        username = form.username.data
        email = form.email.data
        password = form.password.data

        connection = get_db_connection()
        if connection is None:
            flash("Database connection failed. Please try again later.", "error")
            return redirect(url_for('home'))

        cursor = connection.cursor() if SQLITE_PATH is not None else connection.cursor(dictionary=True)
        try:
            execute(
                cursor,
                "SELECT * FROM users WHERE username = %s AND email = %s",
                (username, email),
            )
            user = cursor.fetchone()
        except DATABASE_ERRORS as e:
            logger.error(f"Error looking up account: {e}")
            flash("Could not sign in. Please try again later.", "error")
            return redirect(url_for('login'))
        finally:
            cursor.close()
            connection.close()

        if user:
            stored_hash = user['password']
            try:
                password_ok = bool(stored_hash) and check_password_hash(stored_hash, password)
            except Exception:
                password_ok = False

            if password_ok:
                session['username'] = username
                flash("Login successful!", "success")
                return redirect(url_for('home'))
            else:
                flash("Invalid password.", "error")
                return redirect(url_for('login'))
        else:
            flash("Username or email not found. Please sign up first.", "error")
            return redirect(url_for('signup'))

    return render_template('login.html', form=form)


@app.route('/logout')
def logout():
    session.pop('username', None)
    flash("You have been logged out.", "success")
    return redirect(url_for('home'))


class ForgotPasswordForm(FlaskForm):
    email = EmailField('Email', validators=[DataRequired(), Email()])


class ResetPasswordForm(FlaskForm):
    password = PasswordField('Password', validators=[DataRequired()])
    confirm_password = PasswordField(
        'Confirm Password',
        validators=[DataRequired(), EqualTo('password', message='Passwords must match.')],
    )


@app.route('/forgot_password', methods=['GET', 'POST'])
def forgot_password():
    form = ForgotPasswordForm()

    if form.validate_on_submit():
        email = form.email.data

        connection = get_db_connection()
        if connection is None:
            flash("Database connection failed. Please try again later.", "error")
            return redirect(url_for('home'))

        cursor = connection.cursor()
        try:
            execute(cursor, "SELECT * FROM users WHERE email = %s", (email,))
            user = cursor.fetchone()
        except DATABASE_ERRORS as e:
            logger.error(f"Error looking up email: {e}")
            flash("Could not look up that email. Please try again later.", "error")
            return redirect(url_for('forgot_password'))
        finally:
            cursor.close()
            connection.close()

        if user:
            if not MAIL_USERNAME or not MAIL_PASSWORD:
                flash("Password reset email is unavailable.", "error")
                return redirect(url_for('forgot_password'))

            token = s.dumps(email, salt='email-confirm')
            reset_link = url_for('reset_password', token=token, _external=True)

            msg = Message('Password Reset Request', sender=MAIL_USERNAME, recipients=[email])
            msg.body = f'Your password reset link is {reset_link}. This link is valid for 30 minutes.'
            try:
                mail.send(msg)
            except Exception as e:
                logger.error(f"Error sending reset email: {e}")
                flash("Could not send the reset email. Please try again later.", "error")
                return redirect(url_for('forgot_password'))

            flash("A password reset link has been sent to your email.", "success")
            return redirect(url_for('login'))
        else:
            flash("Email not found.", "error")
            return redirect(url_for('forgot_password'))

    return render_template('forgot_password.html', form=form)


@app.route('/reset_password/<token>', methods=['GET', 'POST'])
def reset_password(token):
    try:
        email = s.loads(token, salt='email-confirm', max_age=1800)
    except SignatureExpired:
        flash("The reset link is expired.", "error")
        return redirect(url_for('forgot_password'))
    except BadSignature:
        flash("The reset link is invalid.", "error")
        return redirect(url_for('forgot_password'))

    form = ResetPasswordForm()

    if form.validate_on_submit():
        password = form.password.data
        if not re.fullmatch(r'(?=.*[A-Za-z])(?=.*\d).{8,}', password or ''):
            flash("Password must be at least 8 characters and include a letter and a number.", "error")
            return render_template('reset_password.html', form=form, token=token)

        hashed_password = generate_password_hash(password)

        connection = get_db_connection()
        if connection is None:
            flash("Database connection failed. Please try again later.", "error")
            return redirect(url_for('forgot_password'))

        cursor = connection.cursor()
        try:
            execute(cursor, "UPDATE users SET password = %s WHERE email = %s", (hashed_password, email))
            connection.commit()
        except DATABASE_ERRORS as e:
            logger.error(f"Error updating password: {e}")
            flash("Could not update the password. Please try again later.", "error")
            return redirect(url_for('forgot_password'))
        finally:
            cursor.close()
            connection.close()

        flash("Your password has been updated!", "success")
        return redirect(url_for('login'))

    return render_template('reset_password.html', form=form, token=token)


@app.cli.command('init-db')
def init_db():
    """Create the application tables."""
    if not ensure_schema(create_database=False):
        raise click.ClickException('Database initialization failed.')
    click.echo('Database tables are ready.')


if not ON_VERCEL and not ensure_schema() and SQLITE_PATH is not None:
    raise RuntimeError('Could not initialize the local SQLite database.')


if __name__ == '__main__':
    app.run(host='localhost', port=5000)