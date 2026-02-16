import requests
import json

def test_login():
    # Test credentials
    credentials = {
        "email": "jeffcwolf@gmail.com",
        "password": "thom2525"
    }
    
    try:
        # Make the login request
        response = requests.post(
            'http://localhost:5001/auth/login',
            json=credentials,
            headers={'Content-Type': 'application/json'}
        )
        
        # Print response details
        print(f"Status Code: {response.status_code}")
        try:
            print(f"Response: {json.dumps(response.json(), indent=2)}")
        except:
            print(f"Raw Response: {response.text}")
            
    except Exception as e:
        print(f"Error: {str(e)}")

if __name__ == "__main__":
    test_login()