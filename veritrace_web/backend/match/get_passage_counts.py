#%%
from elasticsearch import Elasticsearch
import json

# Configure your Elasticsearch connection
ES_CONFIG = {
    'host': 'localhost',
    'port': 9201,
    'scheme': 'http',
    'index': "veritrace_2025_q2" # prototype_tub (10), prototype_small
}

# Connect to Elasticsearch
es = Elasticsearch([{'host': ES_CONFIG['host'], 'port': ES_CONFIG['port'], 'scheme': ES_CONFIG['scheme']}])

# Run the aggregation query
query = {
    "size": 0,
    "aggs": {
        "documents": {
            "terms": {
                "field": "filename",
                "size": 1000
            },
            "aggs": {
                "passage_count": {
                    "filter": {
                        "exists": {
                            "field": "segment_type"
                        }
                    }
                },
                "segment_types": {
                    "terms": {
                        "field": "segment_type",
                        "size": 10
                    }
                }
            }
        }
    }
}

# Execute the query
response = es.search(index="veritrace_2025_q2", body=query)

# Process and display results
documents = []
if 'aggregations' in response and 'documents' in response['aggregations']:
    for bucket in response['aggregations']['documents']['buckets']:
        filename = bucket['key']
        passage_count = bucket['passage_count']['doc_count']
        
        # Get segment type breakdown
        segment_types = {}
        for segment_type in bucket['segment_types']['buckets']:
            segment_types[segment_type['key']] = segment_type['doc_count']
        
        documents.append({
            'filename': filename,
            'passage_count': passage_count,
            'segment_types': segment_types
        })

# Sort by filename
documents.sort(key=lambda x: x['filename'])

# Print summary
print(f"Found {len(documents)} documents with passages")
total_passages = sum(doc['passage_count'] for doc in documents)
print(f"Total passages across all documents: {total_passages}")
print(f"Average passages per document: {total_passages / len(documents) if documents else 0:.2f}")

# Print detailed breakdown
print("\nPassage count per document:")
for doc in documents:
    print(f"{doc['filename']}: {doc['passage_count']} passages")
    for segment_type, count in doc['segment_types'].items():
        print(f"  - {segment_type}: {count}")
    print()

# Save to file
with open('document_passage_counts.json', 'w') as f:
    json.dump(documents, f, indent=2)
print("Detailed results saved to document_passage_counts.json")
# %%
