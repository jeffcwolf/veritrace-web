from elasticsearch import Elasticsearch
import time
import sys

print("Starting Elasticsearch connection test...")
max_retries = 30
retry_count = 0

while retry_count < max_retries:
    try:
        print(f"Attempt {retry_count+1}: Connecting to Elasticsearch...")
        es = Elasticsearch(
            ["http://elasticsearch:9200"],
            request_timeout=30,
            retry_on_timeout=True,
            max_retries=3
        )
        
        info = es.info()
        print(f"Successfully connected to Elasticsearch: {info}")
        
        # Check for indices - use keyword arguments format
        indices = es.indices.get_alias(index="*")
        print(f"Found indices: {list(indices.keys())}")
        
        sys.exit(0)  # Success
    except Exception as e:
        retry_count += 1
        print(f"Connection attempt {retry_count} failed: {str(e)}")
        time.sleep(5)  # Wait 5 seconds before retrying

print("Failed to connect to Elasticsearch after maximum retries.")
sys.exit(1)  # Failure