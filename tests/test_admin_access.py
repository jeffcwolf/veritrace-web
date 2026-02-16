import requests
import json

def test_admin_access():
    session = requests.Session()
    
    # First, try to login
    credentials = {
        "email": "jeffcwolf@gmail.com",
        "password": "thom2525"
    }
    
    print("Attempting login...")
    login_response = session.post(
        'http://localhost:5001/auth/login',
        json=credentials,
        headers={'Content-Type': 'application/json'}
    )
    
    print(f"\nLogin Response Status: {login_response.status_code}")
    try:
        print(f"Login Response Body: {json.dumps(login_response.json(), indent=2)}")
    except:
        print(f"Raw Login Response: {login_response.text}")
    
    if login_response.status_code == 401:
        print("\nLogin failed! Please check credentials.")
        return
        
    print("\nAttempting to access admin dashboard...")
    dashboard_response = session.get('http://localhost:5001/admin')
    print(f"Dashboard Response Status: {dashboard_response.status_code}")
    print(f"Dashboard Response Body: {dashboard_response.text[:200]}")

if __name__ == "__main__":
    test_admin_access()