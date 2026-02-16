#!/bin/bash
export FLASK_APP=app.py
export FLASK_ENV=development
export FLASK_RUN_PORT=5001
echo "Starting server at http://127.0.0.1:5001"
flask run