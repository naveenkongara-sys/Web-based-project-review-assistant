from flask import Flask, render_template, request, redirect, url_for, flash, send_from_directory
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from datetime import datetime
import os
app = Flask(__name__)
app.config['SECRET_KEY'] = os.urandom(24)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///projects.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size
ALLOWED_EXTENSIONS = {'pdf', 'doc', 'docx', 'zip', 'rar'}
db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# Models
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(120), nullable=False)
    role = db.Column(db.String(20), nullable=False)
    projects = db.relationship('Project', backref='owner', lazy=True)
    answers = db.relationship('Answer', backref='user', lazy=True)

class Project(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    deadline = db.Column(db.DateTime, nullable=False)
    status = db.Column(db.String(20), default='In Progress')
    owner_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    file_name = db.Column(db.String(255))
    upload_date = db.Column(db.DateTime, default=datetime.utcnow)
    questions = db.relationship('Question', backref='project', lazy=True)

class Question(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    content = db.Column(db.Text, nullable=False)
    project_id = db.Column(db.Integer, db.ForeignKey('project.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    answers = db.relationship('Answer', backref='question', lazy=True)

class Answer(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    content = db.Column(db.Text, nullable=False)
    question_id = db.Column(db.Integer, db.ForeignKey('question.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    submitted_at = db.Column(db.DateTime, default=datetime.utcnow)

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# Authentication routes
@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
        
    if request.method == 'POST':
        user = User.query.filter_by(username=request.form['username']).first()
        if user and check_password_hash(user.password_hash, request.form['password']):
            login_user(user)
            return redirect(url_for('dashboard'))
        flash('Invalid username or password')
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
        
    if request.method == 'POST':
        if User.query.filter_by(username=request.form['username']).first():
            flash('Username already exists')
            return redirect(url_for('register'))
            
        if User.query.filter_by(email=request.form['email']).first():
            flash('Email already registered')
            return redirect(url_for('register'))
            
        user = User(
            username=request.form['username'],
            email=request.form['email'],
            password_hash=generate_password_hash(request.form['password']),
            role=request.form['role']
        )
        db.session.add(user)
        db.session.commit()
        
        flash('Registration successful! Please login.')
        return redirect(url_for('login'))
    return render_template('register.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('index'))

# Existing routes
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/dashboard')
@login_required
def dashboard():
    if current_user.role == 'admin':
        projects = Project.query.all()
        return render_template('admin/dashboard.html', projects=projects)
    else:
        projects = Project.query.filter_by(owner_id=current_user.id).all()
        return render_template('dashboard.html', projects=projects)

@app.route('/upload_project', methods=['GET', 'POST'])
@login_required
def upload_project():
    if request.method == 'POST':
        if 'project_file' not in request.files:
            flash('No file selected')
            return redirect(request.url)
            
        file = request.files['project_file']
        if file.filename == '':
            flash('No file selected')
            return redirect(request.url)
            
        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            
            if not os.path.exists(app.config['UPLOAD_FOLDER']):
                os.makedirs(app.config['UPLOAD_FOLDER'])
                
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
            
            project = Project(
                title=request.form['title'],
                description=request.form['description'],
                deadline=datetime.strptime(request.form['deadline'], '%Y-%m-%d'),
                owner_id=current_user.id,
                file_name=filename
            )
            
            db.session.add(project)
            db.session.commit()
            
            flash('Project uploaded successfully!')
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid file type')
            return redirect(request.url)
            
    return render_template('upload_project.html')

@app.route('/admin/questions/<int:project_id>', methods=['GET', 'POST'])
@login_required
def manage_questions(project_id):
    if current_user.role != 'admin':
        flash('Access denied')
        return redirect(url_for('dashboard'))
        
    project = Project.query.get_or_404(project_id)
    
    if request.method == 'POST':
        # Add multiple questions if they exist in the form
        if 'question' in request.form and request.form['question'].strip():
            question = Question(
                content=request.form['question'],
                project_id=project_id
            )
            db.session.add(question)
            db.session.commit()
            flash('Question added successfully!')
            
        # Handle additional questions if they exist
        for key, value in request.form.items():
            if key.startswith('additional_question_') and value.strip():
                question_num = key.replace('additional_question_', '')
                question = Question(
                    content=value,
                    project_id=project_id
                )
                db.session.add(question)
        
        db.session.commit()
        
    questions = Question.query.filter_by(project_id=project_id).all()
    return render_template('admin/questions.html', project=project, questions=questions)

@app.route('/project/<int:project_id>')
@login_required
def project_details(project_id):
    project = Project.query.get_or_404(project_id)
    questions = Question.query.filter_by(project_id=project_id).all()
    return render_template('project_details.html', project=project, questions=questions)

@app.route('/answer_question/<int:question_id>', methods=['POST'])
@login_required
def answer_question(question_id):
    question = Question.query.get_or_404(question_id)
    
    answer = Answer(
        content=request.form['content'],
        question_id=question_id,
        user_id=current_user.id
    )
    
    db.session.add(answer)
    db.session.commit()
    
    flash('Answer submitted successfully!')
    return redirect(url_for('project_details', project_id=question.project_id))

@app.route('/admin/view_project/<int:project_id>')
@login_required
def admin_view_project(project_id):
    if current_user.role != 'admin':
        flash('Access denied')
        return redirect(url_for('dashboard'))
        
    project = Project.query.get_or_404(project_id)
    questions = Question.query.filter_by(project_id=project_id).all()
    return render_template('admin/view_project.html', project=project, questions=questions)

@app.route('/admin/answer_questions/<int:project_id>', methods=['GET', 'POST'])
@login_required
def admin_answer_questions(project_id):
    if current_user.role != 'admin':
        flash('Access denied')
        return redirect(url_for('dashboard'))
        
    project = Project.query.get_or_404(project_id)
    questions = Question.query.filter_by(project_id=project_id).all()
    
    if request.method == 'POST':
        for key, value in request.form.items():
            if key.startswith('answer_') and value.strip():
                question_id = int(key.replace('answer_', ''))
                
                # Check if admin already answered this question
                existing_answer = Answer.query.filter_by(
                    question_id=question_id, 
                    user_id=current_user.id
                ).first()
                
                if existing_answer:
                    # Update existing answer
                    existing_answer.content = value
                    existing_answer.submitted_at = datetime.utcnow()
                else:
                    # Create new answer
                    answer = Answer(
                        content=value,
                        question_id=question_id,
                        user_id=current_user.id
                    )
                    db.session.add(answer)
                
        db.session.commit()
        flash('Answers submitted successfully!')
        return redirect(url_for('admin_view_project', project_id=project_id))
        
    return render_template('admin/answer_questions.html', project=project, questions=questions)

@app.route('/download/<filename>')
@login_required
def download_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename, as_attachment=True)

if __name__ == '__main__':
    with app.app_context():
        db.drop_all()
        db.create_all()
        
        # Create admin user
        
        admin = User(
            username='admin',
            email='admin@example.com',
            password_hash=generate_password_hash('admin123'),
            role='admin'
        )
        db.session.add(admin)
        db.session.commit()
        
    app.run(debug=True)