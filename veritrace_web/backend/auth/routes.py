# auth/routes.py

from flask import Blueprint, request, jsonify, current_app, url_for, redirect, render_template, make_response
from flask_login import login_user, logout_user, current_user
from datetime import datetime
import json
import traceback
from veritrace_web.extensions import db, csrf
from veritrace_web.backend.auth.models import User
import logging

bp = Blueprint('auth', __name__)

@bp.route('/login', methods=['GET'])
def login_page():
    """Handle GET requests to the login page"""
    current_app.logger.info(f'Login page request. Method: {request.method}')
    current_app.logger.info(f'Request path: {request.path}, full URL: {request.url}')
    current_app.logger.info(f'Query parameters: {request.args}')
    
    if current_user.is_authenticated:
        current_app.logger.info(f'User already authenticated, redirecting to index')
        return redirect(url_for('index'))
        
    next_url = request.args.get('next', '')
    current_app.logger.info(f'Login page request with next={next_url}')
    return render_template('landing.html')

@bp.route('/login', methods=['POST'])
@csrf.exempt
def login():
    """Handle POST requests for login"""
    current_app.logger.info('======= LOGIN ATTEMPT DETAILS =======')
    current_app.logger.info(f'Request method: {request.method}')
    current_app.logger.info(f'Content-Type: {request.headers.get("Content-Type")}')
    current_app.logger.info(f'Referrer: {request.headers.get("Referer")}')
    current_app.logger.info(f'User-Agent: {request.headers.get("User-Agent")}')
    current_app.logger.info(f'X-Forwarded-For: {request.headers.get("X-Forwarded-For")}')
    current_app.logger.info(f'X-Forwarded-Proto: {request.headers.get("X-Forwarded-Proto")}')
    current_app.logger.info(f'Request URL: {request.url}')
    current_app.logger.info(f'Query parameters: {request.args}')
    
    # Get the raw request data for debugging
    try:
        raw_data = request.get_data(as_text=True)
        current_app.logger.info(f'Raw request data: {raw_data}')
    except Exception as e:
        current_app.logger.error(f'Error getting raw data: {str(e)}')
    
    try:
        # Try to get JSON data
        data = request.get_json(silent=True)
        
        # If data is None, try to parse raw data
        if data is None and raw_data:
            try:
                data = json.loads(raw_data)
                current_app.logger.info(f'Parsed JSON from raw data: {data}')
            except json.JSONDecodeError:
                current_app.logger.error(f'Failed to parse JSON from raw data')
                # Try to get form data
                data = request.form.to_dict()
                if data:
                    current_app.logger.info(f'Got data from form: {data}')
        
        current_app.logger.info(f'Request data: {data}')
        
        if not data:
            current_app.logger.error('No data provided in login request')
            return jsonify({'error': 'No data provided', 'details': 'Request did not contain valid JSON or form data'}), 400
            
        email = data.get('email')
        password = data.get('password')
        
        current_app.logger.info(f'Login attempt for email: {email}')
        
        if not email or not password:
            current_app.logger.error('Missing email or password')
            return jsonify({'error': 'Email and password are required'}), 400
        
        user = User.query.filter_by(email=email).first()
        
        if user and user.check_password(password):
            current_app.logger.info(f'Login successful for user: {email}')
            login_user(user)
            user.last_login = datetime.utcnow()
            db.session.commit()
            
            # Get the next parameter if it exists
            next_url = request.args.get('next', 'index')
            
            # Remove leading slash if present to work with url_for
            if next_url.startswith('/'):
                next_url = next_url[1:]
            
            # Try to use url_for if it's a known endpoint
            try:
                redirect_path = url_for(next_url)
            except:
                # If url_for fails, use the original path
                redirect_path = "/" + next_url if not next_url.startswith('/') else next_url
            
            # Generate the full URL including scheme and host
            base_url = request.host_url.rstrip('/')
            full_redirect_url = base_url + redirect_path
            
            current_app.logger.info(f'Redirect URL after login: {full_redirect_url}')
            
            response_data = {
                'success': True,
                'user': {
                    'username': user.username,
                    'email': user.email,
                    'is_admin': user.is_admin
                },
                'redirect': full_redirect_url  # Use the full URL
            }
            
            current_app.logger.info(f'Response data: {response_data}')
            
            # Create response with CORS headers
            response = make_response(jsonify(response_data))
            response.headers['Access-Control-Allow-Origin'] = '*'
            response.headers['Access-Control-Allow-Methods'] = 'POST, GET, OPTIONS'
            response.headers['Access-Control-Allow-Headers'] = 'Content-Type, X-CSRFToken'
            
            return response
        
        current_app.logger.error(f'Login failed for email: {email}')
        return jsonify({'error': 'Invalid email or password', 'details': 'Authentication failed'}), 401
    except Exception as e:
        current_app.logger.error(f'Exception during login: {str(e)}')
        current_app.logger.error(traceback.format_exc())
        return jsonify({
            'error': f'Server error: {str(e)}',
            'details': traceback.format_exc()
        }), 500

@bp.route('/login', methods=['OPTIONS'])
def handle_options():
    """Handle OPTIONS requests for CORS preflight"""
    response = make_response('')
    response.headers['Access-Control-Allow-Origin'] = '*'
    response.headers['Access-Control-Allow-Methods'] = 'POST, GET, OPTIONS'
    response.headers['Access-Control-Allow-Headers'] = 'Content-Type, X-CSRFToken'
    return response

@bp.route('/logout', methods=['POST'])
@csrf.exempt
def logout():
    try:
        logout_user()
        # Add some logging
        current_app.logger.info(f'User logged out: {current_user.email if hasattr(current_user, "email") else "unknown"}')
        return jsonify({'success': True})
    except Exception as e:
        current_app.logger.error(f'Logout error: {str(e)}')
        return jsonify({'error': str(e)}), 500

@bp.route('/register', methods=['POST'])
@csrf.exempt  # Add CSRF exemption like login
def register():
    """Handle user registration"""
    current_app.logger.info('======= REGISTRATION ATTEMPT DETAILS =======')
    current_app.logger.info(f'Request method: {request.method}')
    current_app.logger.info(f'Content-Type: {request.headers.get("Content-Type")}')
    current_app.logger.info(f'Request URL: {request.url}')
    
    try:
        # Get the raw request data for debugging
        raw_data = request.get_data(as_text=True)
        current_app.logger.info(f'Raw request data: {raw_data}')
        
        # Try to get JSON data
        data = request.get_json(silent=True)
        
        # If data is None, try to parse raw data
        if data is None and raw_data:
            try:
                data = json.loads(raw_data)
                current_app.logger.info(f'Parsed JSON from raw data: {data}')
            except json.JSONDecodeError:
                current_app.logger.error(f'Failed to parse JSON from raw data')
                # Try to get form data
                data = request.form.to_dict()
                if data:
                    current_app.logger.info(f'Got data from form: {data}')
        
        current_app.logger.info(f'Registration data: {data}')
        
        if not data:
            current_app.logger.error('No data provided in registration request')
            return jsonify({'error': 'No data provided', 'details': 'Request did not contain valid JSON or form data'}), 400
            
        email = data.get('email')
        password = data.get('password')

        # Auto-generate username from email (part before @)
        username = email.split('@')[0] if email else None
        
        # Check if username already exists and make it unique if needed
        base_username = username
        counter = 1
        while User.query.filter_by(username=username).first():
            username = f"{base_username}{counter}"
            counter += 1

        current_app.logger.info(f'Final username: {username}')

        current_app.logger.info(f'Registration attempt for email: {email}, auto-generated username: {username}')

        # Validate required fields
        if not all([email, password]):
            current_app.logger.error('Missing required fields')
            return jsonify({'error': 'Email and password are required'}), 400

        if not username:
            return jsonify({'error': 'Invalid email format'}), 400
            
        # Basic validation
        if len(password) < 6:
            return jsonify({'error': 'Password must be at least 6 characters long'}), 400
            
        if '@' not in email:
            return jsonify({'error': 'Please enter a valid email address'}), 400
            
        # Check if user already exists
        # existing_user = User.query.filter_by(username=username).first()
        # if existing_user:
        #     current_app.logger.error(f'Username already exists: {username}')
        #     return jsonify({'error': 'Username already exists'}), 400
            
        existing_email = User.query.filter_by(email=email).first()
        if existing_email:
            current_app.logger.error(f'Email already registered: {email}')
            return jsonify({'error': 'Email already registered'}), 400
            
        # Create new user
        user = User(
            username=username,
            email=email,
            created_at=datetime.utcnow(),
            is_admin=False  # New users are never admin by default
        )
        user.set_password(password)
        
        # Save to database
        db.session.add(user)
        db.session.commit()
        
        current_app.logger.info(f'Successfully registered user: {username} ({email})')
        
        response_data = {
            'success': True,
            'message': 'Registration successful! You can now login.',
            'user': {
                'username': user.username,
                'email': user.email
            }
        }
        
        # Create response with CORS headers
        response = make_response(jsonify(response_data))
        response.headers['Access-Control-Allow-Origin'] = '*'
        response.headers['Access-Control-Allow-Methods'] = 'POST, GET, OPTIONS'
        response.headers['Access-Control-Allow-Headers'] = 'Content-Type, X-CSRFToken'
        
        return response
        
    except Exception as e:
        current_app.logger.error(f'Exception during registration: {str(e)}')
        current_app.logger.error(traceback.format_exc())
        db.session.rollback()
        return jsonify({
            'error': f'Server error: {str(e)}',
            'details': traceback.format_exc()
        }), 500

@bp.route('/register', methods=['OPTIONS'])
def register_options():
    """Handle OPTIONS requests for CORS preflight"""
    response = make_response('')
    response.headers['Access-Control-Allow-Origin'] = '*'
    response.headers['Access-Control-Allow-Methods'] = 'POST, GET, OPTIONS'
    response.headers['Access-Control-Allow-Headers'] = 'Content-Type, X-CSRFToken'
    return response