# veritrace-web/wsgi.py
from veritrace_web.app import create_app

app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001)