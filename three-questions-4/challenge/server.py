import random
import enum
import json
import hashlib
import urllib.parse
from pathlib import Path
from werkzeug.middleware import proxy_fix
from flask import Flask, render_template, url_for, make_response
from flask import request, redirect, flash, jsonify
import requests

# Form related
from flask_wtf import FlaskForm, CSRFProtect
from wtforms import StringField, PasswordField, SubmitField
from wtforms.validators import DataRequired, EqualTo, ValidationError, Regexp
from flask_wtf.csrf import CSRFError


# Login/Registration related
from flask_login import UserMixin, logout_user, login_user, LoginManager, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash

# Backend
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.orm import attributes
from sqlalchemy.exc import IntegrityError

# Flask App initialization
app = Flask(__name__)
app.wsgi_app = proxy_fix.ProxyFix(app.wsgi_app)
# Flask_login initialization
login_manager = LoginManager()
login_manager.init_app(app)


# Secret key, also used for CSRF token
app.secret_key = b'e61f36130df26e65799885a011e1ca123f1f331fa5f3771e244c865e0b02ba3a!'
csrf = CSRFProtect(app)

# Database setup
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///database.sqlite"
db = SQLAlchemy(app)

BASE_DIR = Path(__file__).resolve().parent

# To use with Web bot 
ADMIN_COOKIE_NAME = "admin"
ADMIN_COOKIE_VALUE = "32f734650197cbb407dfd25f9263ae1b67a1a6e293bd8ab0a90d72e4d993ab38"

with open(BASE_DIR / "questions.json", "r", encoding="utf-8") as question_file:
    QUESTION_KEYS = json.load(question_file)

QUESTION_TEXT = {
    "human": "Are they human?",
    "aliveAtEnd": "Are they alive at the end of the show?",
    "good": "Are they primarily a hero / good character?",
    "hasPowers": "Do they have supernatural or magical abilities?",
    "protagonist": "Are they the main protagonist?",
    "realWorld": "Is the musical set in the real (non-fantasy) world?",
}

QUESTIONS = []
for key in QUESTION_KEYS:
    if key not in QUESTION_TEXT:
        raise ValueError(f"Missing question text for key: {key}")
    QUESTIONS.append({"key": key, "text": QUESTION_TEXT[key]})

with open(BASE_DIR / "musical-characters.json", "r", encoding="utf-8") as character_file:
    CHARACTERS = json.load(character_file)

EXPECTED_ANSWER_LENGTH = len(QUESTIONS)
for character in CHARACTERS:
    answers = character.get("answers", [])
    if len(answers) != EXPECTED_ANSWER_LENGTH:
        raise ValueError(f"Character {character.get('name')} has invalid answer length.")

MAX_QUESTIONS = 3


def hash_user_id(user_id):
    return hashlib.sha1(str(user_id).encode("utf-8")).hexdigest()

# Game state 
class StateType(enum.Enum):
    NEW = 0
    INPROGRESS = 1
    WON = 2
    LOST = 3 

# User model 
class User(db.Model, UserMixin):
    __tablename__ = 'user'
    id = db.Column(db.Integer, primary_key=True, index=True)
    username = db.Column(db.String(50), nullable=False, unique=True)
    password_hash = db.Column(db.String(255), nullable=False)
    game_state =  db.Column(db.Enum(StateType), nullable=False,
                      default=StateType.NEW)

    def change_state(self, state):
        self.game_state = state

    def start_game(self):
        self.game_state = StateType.INPROGRESS

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def __repr__(self):
        return self.username

class Game(db.Model):
    __tablename__ = 'game'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, unique=True)
    character_index = db.Column(db.Integer, nullable=False)
    asked_questions = db.Column(db.JSON, nullable=False, default=list)

    def reset(self, character_index):
        self.character_index = character_index
        self.asked_questions = []


with app.app_context():
    db.create_all()

# Forms used by the application
class LoginForm(FlaskForm):
    class Meta:
        csrf = False
    username = StringField('Username', validators=[DataRequired(), Regexp(
        '^\\w+$', message="Username must be AlphaNumeric")])
    password = PasswordField('Password', validators=[DataRequired()])
    submit = SubmitField('Login')


class RegistrationForm(FlaskForm):
    class Meta:
        csrf = False
    username = StringField('Username', validators=[DataRequired(), Regexp(
        '^\\w+$', message="Username must be AlphaNumeric")])
    # email = StringField('Email Address', validators=[DataRequired(), Email()])
    password = PasswordField('New Password',
                             validators=[DataRequired()])
    confirm = PasswordField('Repeat Password', validators=[
                            DataRequired(), EqualTo('password', message='Passwords must match')])
    submit = SubmitField('Register')

    def validate_username(self, username):
        user = User.query.filter_by(username=username.data).first()
        if user is not None:
            raise ValidationError('Please use a different username.')


# CSP headers for the app 
@app.after_request
def apply_csp(response):
    # Weaker CSP for Admin message to allow XSSI
    if request.path == "/admin-message":
        response.headers["Content-Security-Policy"] = "default-src 'self';" \
            "script-src 'self' 'unsafe-inline';" \
            "connect-src *;" \
            "img-src * data:;" \
            "style-src-elem 'self' fonts.googleapis.com fonts.gstatic.com;" \
            "font-src 'self' fonts.gstatic.com fonts.googleapis.com"
        return response
    response.headers["Content-Security-Policy"] = "default-src 'self';" \
        "style-src-elem 'self' fonts.googleapis.com fonts.gstatic.com;" \
        "font-src 'self' fonts.gstatic.com fonts.googleapis.com"
    return response

# Application routes

# Login
@app.route('/')
@app.route('/login', methods=['GET', 'POST'])
@csrf.exempt
def login():
    form = LoginForm()
    if request.method == 'POST':
        if form.validate_on_submit():
            user = User.query.filter_by(username=form.username.data).first()
            if user is None or not user.check_password(form.password.data):
                flash('Invalid username or password', 'error')
                return redirect('/login')
            login_user(user)
            resp = make_response(redirect('/home'))
            resp.set_cookie('user_id', hash_user_id(user.id))
            return resp
    return render_template('login.html', form=form)

# Registration
@app.route('/register', methods=['GET', 'POST'])
@csrf.exempt
def register():
    form = RegistrationForm()
    if form.validate_on_submit():
        user = User(username=form.username.data)
        user.set_password(form.password.data)
        db.session.add(user)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash('That username is already taken. Please choose another one.', 'error')
            return render_template('register.html', form=form)
        flash('Thanks for registering')
        return redirect('/login')
    return render_template('register.html', form=form)


# Game landing page
@app.route('/home', methods=['GET'])
@login_required
def home():
    msg_arr = [
        "Starting new round.",
        "Ask a question, then make your guess.",
        "You got it!",
        "Not quite. Try a new round.",
    ]
    user = User.query.filter_by(id=current_user.id).one_or_none()
    if user is None:
        return "Invalid user", 200
    if user.game_state == StateType.NEW:
        start_game()
    game = Game.query.filter_by(user_id=current_user.id).one_or_none()
    if game is None:
        start_game()
        game = Game.query.filter_by(user_id=current_user.id).one_or_none()
    if game is None:
        return "Game state is invalid.", 200
    msg = msg_arr[user.game_state.value]
    asked_set = set(game.asked_questions)
    questions = [
        {"index": idx, "text": question["text"], "asked": idx in asked_set}
        for idx, question in enumerate(QUESTIONS)
    ]
    character = CHARACTERS[game.character_index]
    history = []
    for idx in game.asked_questions:
        if 0 <= idx < len(QUESTIONS):
            history.append({
                "text": QUESTIONS[idx]["text"],
                "answer": character["answers"][idx],
            })
    reveal = None
    if user.game_state == StateType.WON:
        reveal = "You are right, congrats!"
    elif user.game_state == StateType.LOST:
        reveal = "The answer was incorrect, please start a new game."
    flag = None
    if user.game_state == StateType.WON:
        flag = "Flag: CTF{g0tcast1ngca11back}"
    character_options = [
        {"index": idx, "name": character["name"], "show": character["show"]}
        for idx, character in enumerate(CHARACTERS)
    ]
    return render_template(
        'home.html',
        msg=msg,
        questions=questions,
        history=history,
        characters=character_options,
        game_state=user.game_state.name,
        reveal=reveal,
        flag=flag,
        asked_count=len(game.asked_questions),
        total_questions=len(QUESTIONS),
        max_questions=MAX_QUESTIONS,
    )

# to leak the index of the answer 
@app.route('/debug/game-state', methods=['GET'])
@login_required
def debug_game_state():
    user_id = request.args.get('user_id', type=int)
    if user_id is None:
        return jsonify({'error': 'Missing user_id.'}), 200
    if user_id != current_user.id:
        return jsonify({'error': 'Unauthorized.'}), 403
    game = Game.query.filter_by(user_id=user_id).one_or_none()
    if game is None:
        return jsonify({'error': 'Game not found.'}), 200
    return jsonify({
        'character_index in /characters.js': game.character_index,
    }), 200


# JSONP callback 
@app.route('/characters.js', methods=['GET'])
def characters_js():
    payload = "Only admins can view this file"
    if request.cookies.get(ADMIN_COOKIE_NAME) == ADMIN_COOKIE_VALUE:
        characters = [
            {"name": character["name"], "show": character["show"]}
            for character in CHARACTERS
        ]
        payload = {"characters": characters}
    callback = request.args.get('callback', default='loadCharacters', type=str)
    response = make_response(f"{callback}({json.dumps(payload)});")
    response.headers["Content-Type"] = "application/javascript; charset=utf-8"
    return response

# Contact admin form page
@app.route('/contact-admin', methods=['GET'])
@login_required
def contact_admin():
    return render_template('contact-admin.html')

# Admin endpoint, has XSS 
# Don't require login so webbot can work as is 
@app.route('/admin-message', methods=['POST', 'GET'])
@csrf.exempt
def adminMessage():
    message = "None" 
    ip_addr = "127.0.0.1"
    # Uncomment for local testing 
    # ip_addr = "192.168.50.49"
    if request.method == 'POST':
        message = request.form.get('message', '')
        requests.post('http://' + ip_addr + ':3000/submit', data={
            'url': request.base_url + "?message=" + urllib.parse.quote(message)
        })
    if request.method == 'GET' and request.cookies.get("admin") == ADMIN_COOKIE_VALUE:
        message = request.args.get('message', default="None", type=str)
        return render_template('admin-message.html', message=message)
    elif request.method == 'GET':
        app.logger.warning('GET request without valid admin cookie.')
        return render_template('error.html', error="Only POST requests allowed")
    return render_template('admin-sent.html')
    

# Ask a yes/no question
@app.route('/ask', methods=['GET'])
@login_required
def ask():
    user = User.query.filter_by(id=current_user.id).one_or_none()
    if user is None:
        return "Invalid user", 200
    if user.game_state != StateType.INPROGRESS:
        return jsonify({'reload': True, 'game': user.game_state.name.lower()}), 200
    question_index = request.args.get('question', type=int)
    if question_index is None or question_index < 0 or question_index >= len(QUESTIONS):
        return jsonify({'error': 'Invalid question.'}), 200
    game = Game.query.filter_by(user_id=current_user.id).one_or_none()
    if game is None:
        return jsonify({'reload': True, 'game': 'invalid'}), 200
    if len(game.asked_questions) >= MAX_QUESTIONS:
        return jsonify({'error': f'Question limit reached ({MAX_QUESTIONS}).'}), 200
    if question_index in game.asked_questions:
        return jsonify({'error': 'That question was already asked.'}), 200
    character = CHARACTERS[game.character_index]
    answer = character["answers"][question_index]
    game.asked_questions.append(question_index)
    attributes.flag_modified(game, "asked_questions")
    db.session.commit()
    return jsonify({
        'question_index': question_index,
        'question_text': QUESTIONS[question_index]["text"],
        'answer': answer,
    }), 200

# Make a final guess
@app.route('/guess', methods=['GET'])
@login_required
def guess():
    user = User.query.filter_by(id=current_user.id).one_or_none()
    if user is None:
        return "Invalid user", 200
    if user.game_state in (StateType.WON, StateType.LOST):
        return jsonify({'reload': True, 'game': user.game_state.name.lower()}), 200
    guess_value = request.args.get('guess', default="", type=str).strip()
    if not guess_value:
        return jsonify({'error': 'Type a character name before guessing.'}), 200
    guess_index = None
    normalized_guess = guess_value.casefold()
    for idx, character in enumerate(CHARACTERS):
        if character["name"].casefold() == normalized_guess:
            guess_index = idx
            break
    game = Game.query.filter_by(user_id=current_user.id).one_or_none()
    if game is None:
        return jsonify({'reload': True, 'game': 'invalid'}), 200
    if guess_index is not None and guess_index == game.character_index:
        user.change_state(StateType.WON)
    else:
        user.change_state(StateType.LOST)
    db.session.commit()
    return jsonify({'reload': True, 'game': user.game_state.name.lower()}), 200

# To start a new game 
@app.route('/new-game', methods=['GET'])
@login_required
def new_game():
    start_game()
    return redirect('/home')

def start_game():
    user = User.query.filter_by(id=current_user.id).one_or_none()
    if user is None:
        return None
    user.start_game()
    character_index = random.randrange(len(CHARACTERS))
    game = Game.query.filter_by(user_id=current_user.id).one_or_none()
    if game is None:
        game = Game(user_id=current_user.id, character_index=character_index, asked_questions=[])
        db.session.add(game)
    else:
        game.reset(character_index)
        attributes.flag_modified(game, "asked_questions")
    db.session.commit()
    return game

# Helper functions
@login_manager.user_loader
def load_user(id):
    return db.session.get(User, id)


@app.errorhandler(CSRFError)
def handle_csrf_error(e):
    return render_template('error.html', error=e.description), 400

@login_manager.unauthorized_handler
def unauthorized_callback():
    return redirect('/login')

@app.route('/logout')
@login_required
def logout():
    resp = make_response(redirect(url_for('login')))
    for cookie in request.cookies:
        resp.delete_cookie(cookie)
    return resp


app.run(host='0.0.0.0', port=8000)
app._static_folder = ''
