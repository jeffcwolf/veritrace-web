import requests

def test_server():
    try:
        response = requests.get('http://localhost:5000/')
        print(f"Status Code: {response.status_code}")
        print(f"Content Type: {response.headers.get('content-type', 'unknown')}")
        print("\nResponse Content:")
        print(response.text[:500])  # Print first 500 characters
    except requests.exceptions.ConnectionError:
        print("Could not connect to server. Is Flask running?")
    except Exception as e:
        print(f"Error: {str(e)}")

if __name__ == "__main__":
    test_server()