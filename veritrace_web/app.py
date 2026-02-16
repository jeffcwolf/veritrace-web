from flask import Flask, render_template, redirect, url_for, make_response, request
from flask_cors import CORS
import os
from flask_login import login_required, current_user
from flask_wtf.csrf import CSRFProtect, generate_csrf
from pathlib import Path
from flask.cli import with_appcontext
import click
from werkzeug.middleware.proxy_fix import ProxyFix 

# Import extensions
from veritrace_web.extensions import db, login_manager, migrate, csrf

# Import your blueprints
from veritrace_web.backend.search import routes as search_routes
from veritrace_web.backend.match import routes as match_routes
from veritrace_web.backend.match.routes import bp as match_bp
from veritrace_web.backend.analyse.routes import bp as analytics_bp
from veritrace_web.backend.explore.routes import bp as explore_bp
from veritrace_web.backend.search import basic_routes
from veritrace_web.backend.document.routes import bp as document_bp
from veritrace_web.backend.read.routes import bp as read_bp

# Import the config
from veritrace_web.config import config

def create_app(config_name=None):
    if config_name is None:
        config_name = os.environ.get('FLASK_CONFIG', 'development')
    
    # Set template directory
    template_dir = Path(__file__).resolve().parent / 'frontend' / 'templates'
    static_dir = Path(__file__).resolve().parent / 'frontend' / 'static'
    app = Flask(__name__, 
                template_folder=str(template_dir),
                static_folder=str(static_dir),
                static_url_path='/static') 

    # Load the config
    app.config.from_object(config[config_name])
        

    
    # Add these session cookie settings
    app.config['SESSION_COOKIE_SECURE'] = True  # Now using HTTPS
    app.config['SESSION_COOKIE_HTTPONLY'] = True
    app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
    
    if config_name == 'production':
        app.config['SESSION_COOKIE_DOMAIN'] = 'research.veritrace.eu'
         #     app.config['SESSION_COOKIE_DOMAIN'] = '193.190.80.59'
    
    # Set MongoDB URI from environment if available
    if os.environ.get('MONGODB_URI'):
        app.config['MONGODB_URI'] = os.environ.get('MONGODB_URI')
    
    # Fix for proxy middleware - this is critical for redirects behind a proxy
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)
    
    # Set preferred URL scheme for production
    if config_name == 'production':
        app.config['PREFERRED_URL_SCHEME'] = 'https'
    
    # Disable CSRF when testing
    app.config['WTF_CSRF_ENABLED'] = not app.config.get('TESTING', False)
    
    # Initialize extensions
    CORS(app)
    db.init_app(app)
    login_manager.init_app(app)
    migrate.init_app(app, db)
    csrf.init_app(app)
    
    # Setup login manager
    login_manager.login_view = 'auth.login'
    login_manager.login_message_category = 'info'
    
    # Register blueprints with unique names
    app.register_blueprint(search_routes.bp, url_prefix='/api/search')
    app.register_blueprint(match_routes.bp, url_prefix='/api/match')
    app.register_blueprint(analytics_bp, url_prefix='/api/analytics')
    app.register_blueprint(explore_bp, url_prefix='/api/explore')
    app.register_blueprint(basic_routes.bp, url_prefix='/api/basic_search')
    app.register_blueprint(document_bp, url_prefix='/api/document')
    app.register_blueprint(read_bp, url_prefix='/api/read')
    
    # app.register_blueprint(system_routes.bp, url_prefix='/api/system')
    from veritrace_web.backend.auth import routes as auth_routes
    app.register_blueprint(auth_routes.bp, url_prefix='/auth')
    
    # Apply CSRF exemption after registering blueprints
    from veritrace_web.backend.match.routes import match_text, corpus_batch_compare
    csrf.exempt(match_text)
    csrf.exempt(corpus_batch_compare)
    
    
    # Register CLI commands - Add debug print
    print("Registering CLI commands...")
    from veritrace_web.commands import create_admin
    app.cli.add_command(create_admin)
    print("CLI commands registered")

    # Add these CLI commands
    @app.cli.command("create-user")
    @click.argument("username")
    @click.argument("email")
    @click.argument("password")
    @click.option("--admin", is_flag=True, default=False, help="Make the user an admin")
    def create_user(username, email, password, admin):
        """Create a new user"""
        from veritrace_web.backend.auth.models import User
        
        try:
            user = User(
                username=username,
                email=email,
                is_admin=admin
            )
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            click.echo(f"Created {'admin' if admin else 'standard'} user: {username}")
        except Exception as e:
            click.echo(f"Error creating user: {str(e)}")
            db.session.rollback()

    # Landing page route
    @app.route('/')
    def landing():
        if current_user.is_authenticated:
            return redirect(url_for('index'))
        return render_template('landing.html')

    @app.route('/index')
    @login_required
    def index():
        return render_template('index.html')

    @app.route('/user/profile')
    @login_required
    def user_profile():
        return render_template('user/profile.html')

    @app.route('/basic-search')
    def basic_search_interface():
        return render_template('search_int/index.html')
    
    @app.route('/admin')
    @login_required
    def admin_dashboard():
        if not current_user.is_admin:
            return redirect(url_for('index'))
            
        from veritrace_web.backend.auth.models import User
        users = User.query.all()
        total_users = len(users)
        active_sessions = 0
        total_searches = 0
        
        return render_template('admin/dashboard.html',
                             users=users,
                             total_users=total_users,
                             active_sessions=active_sessions,
                             total_searches=total_searches)

    @app.route('/register')
    def register():
        if current_user.is_authenticated:
            return redirect(url_for('index'))
        return render_template('user/register.html')

    # Modified after_request handler
    @app.after_request
    def after_request(response):
        if 'csrf_token' not in request.cookies:
            response.set_cookie('csrf_token', generate_csrf())
        return response
    
    # Add this after your route definitions
    @app.route('/static/<path:filename>')
    def custom_static(filename):
        """Custom static file serving for debugging"""
        print(f"Attempting to serve static file: {filename}")
        try:
            return app.send_static_file(filename)
        except Exception as e:
            print(f"Error serving static file {filename}: {str(e)}")
            return f"File not found: {filename}", 404

    return app

if __name__ == '__main__':
    app = create_app()
    app.run(host='127.0.0.1', port=5001, debug=True)