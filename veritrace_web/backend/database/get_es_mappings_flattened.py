#%%
from elasticsearch import Elasticsearch
from veritrace_web.backend.backend_config import ES_CONFIG
import json

def get_flattened_mappings():
    """
    Extract and flatten Elasticsearch index mappings
    """
    try:
        # Connect to Elasticsearch
        es = Elasticsearch(
            [{'host': ES_CONFIG['host'], 
              'port': ES_CONFIG['port'], 
              'scheme': ES_CONFIG['scheme']}]
        )
        
        # Get the index mappings
        mappings = es.indices.get_mapping(index=ES_CONFIG['index'])
        
        # Extract the properties
        index_name = list(mappings.keys())[0]  # Get the first index name
        properties = mappings[index_name]['mappings'].get('properties', {})
        
        # Flatten the properties
        flattened = flatten_properties(properties)
        
        # Return as formatted JSON
        return json.dumps(flattened, indent=2)
    
    except Exception as e:
        return f"Error getting mappings: {str(e)}"

def flatten_properties(properties, prefix=''):
    """
    Recursively flatten nested properties
    """
    result = {}
    
    for key, value in properties.items():
        full_key = f"{prefix}.{key}" if prefix else key
        
        # Handle nested properties
        if 'properties' in value:
            nested = flatten_properties(value['properties'], full_key)
            result.update(nested)
        else:
            # Add the property type
            prop_type = value.get('type', 'unknown')
            if prop_type == 'object':
                result[full_key] = 'object'
            else:
                # Include dimensions for vector types
                if prop_type == 'dense_vector':
                    dims = value.get('dims', 'unknown')
                    result[full_key] = f"{prop_type} ({dims})"
                else:
                    result[full_key] = prop_type
    
    return result

if __name__ == '__main__':
    print(get_flattened_mappings())
# %%
