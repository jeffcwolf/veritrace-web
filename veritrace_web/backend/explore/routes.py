# routes.py for Explore mode with index parameter support

from datetime import datetime, timedelta
from flask import Blueprint, request, jsonify, current_app
from veritrace_web.backend.backend_config import logger
from veritrace_web.backend.backend_config import logger, EXPLORE_STATS_DIR
from veritrace_web.backend.explore.corpus_stats import get_veritrace_stats, get_elasticsearch_stats
from veritrace_web.backend.database.es_client import ElasticsearchClient
from veritrace_web.backend.explore.metadata_helpers import (
    build_metadata_search_query, 
    build_browse_all_query,
    get_keyword_field, 
    build_date_range_filter, 
    extract_author, 
    extract_date, 
    extract_language, 
    extract_title
)
import traceback
import os
import re
import json
import time
import math
import traceback
import logging
logger = logging.getLogger(__name__)


bp = Blueprint('explore', __name__)


def get_index_type_from_id(index_id):
    """Maps frontend index ID to ElasticsearchClient index_type parameter"""
    
    # Handle various index identifiers
    index_mapping = {
        'basic_index_explore': 'basic_index',
        'veritrace_basic_index': 'basic_index',  # Use default/primary index
        'index_explore': 'basic_index',          # Default to basic_index
        'basic_index': 'basic_index',
        'veritrace_basic_search': 'basic_index',
        # Add default fallback
        None: 'basic_index'
    }
    
    return index_mapping.get(index_id, None)  # Default to primary index if not found

@bp.route('/corpus-stats/veritrace', methods=['GET'])
def veritrace_corpus_stats():
    logger.info("veritrace_corpus_stats endpoint called")
    try:
        # Path to pre-generated stats file
        stats_file = os.path.join(EXPLORE_STATS_DIR, 'veritrace_stats.json')
        
        # Check if the pre-generated file exists
        if os.path.exists(stats_file):
            logger.info(f"Using pre-generated stats from {stats_file}")
            try:
                with open(stats_file, 'r') as f:
                    stats_data = json.load(f)
                
                # Return just the data part, not the wrapper with timestamp
                if 'data' in stats_data:
                    logger.info("Successfully loaded stats data from file")
                    return jsonify(stats_data.get('data', {}))
                else:
                    logger.error(f"Stats file exists but has no 'data' key: {stats_file}")
                    return jsonify({"error": "Invalid stats file format", "total_documents": 0})
            except Exception as e:
                logger.error(f"Error reading stats file {stats_file}: {str(e)}")
                return jsonify({"error": f"Error reading stats file: {str(e)}", "total_documents": 0})
        else:
            # If file doesn't exist, return error
            logger.error(f"Pre-generated stats file not found: {stats_file}")
            return jsonify({"error": f"Stats file not found: {stats_file}", "total_documents": 0})
    except Exception as e:
        logger.error(f"Veritrace corpus stats error: {str(e)}")
        return jsonify({"error": str(e), "total_documents": 0})

@bp.route('/corpus-stats/info', methods=['GET'])
def corpus_stats_info():
    """Get information about when the corpus stats were generated"""
    try:
        veritrace_file = os.path.join(EXPLORE_STATS_DIR, 'veritrace_stats.json')
        elasticsearch_file = os.path.join(EXPLORE_STATS_DIR, 'elasticsearch_stats.json')
        
        # Check if stats directory exists, create if not
        if not os.path.exists(EXPLORE_STATS_DIR):
            logger.warning(f"Stats directory does not exist: {EXPLORE_STATS_DIR}, creating it")
            os.makedirs(EXPLORE_STATS_DIR, exist_ok=True)
        
        info = {
            "veritrace": {
                "exists": os.path.exists(veritrace_file),
                "generated_at": None,
                "file_size": 0
            },
            "elasticsearch": {
                "exists": os.path.exists(elasticsearch_file),
                "generated_at": None,
                "file_size": 0
            },
            "stats_dir": EXPLORE_STATS_DIR
        }
        
        if info["veritrace"]["exists"]:
            info["veritrace"]["file_size"] = os.path.getsize(veritrace_file)
            try:
                with open(veritrace_file, 'r') as f:
                    stats_data = json.load(f)
                    info["veritrace"]["generated_at"] = stats_data.get('generated_at')
                    info["veritrace"]["keys"] = list(stats_data.get('data', {}).keys())
            except Exception as e:
                logger.error(f"Error reading veritrace stats file: {str(e)}")
                info["veritrace"]["error"] = str(e)
        
        if info["elasticsearch"]["exists"]:
            info["elasticsearch"]["file_size"] = os.path.getsize(elasticsearch_file)
            try:
                with open(elasticsearch_file, 'r') as f:
                    stats_data = json.load(f)
                    info["elasticsearch"]["generated_at"] = stats_data.get('generated_at')
            except Exception as e:
                logger.error(f"Error reading elasticsearch stats file: {str(e)}")
                info["elasticsearch"]["error"] = str(e)
                
        return jsonify(info)
    except Exception as e:
        logger.error(f"Error retrieving corpus stats info: {str(e)}")
        return jsonify({"error": str(e)}), 500
    
@bp.route('/corpus-stats/elasticsearch', methods=['GET'])
def elasticsearch_corpus_stats():
    logger.info("elasticsearch_corpus_stats endpoint called")
    try:
        # Path to pre-generated stats file
        stats_file = os.path.join(EXPLORE_STATS_DIR, 'elasticsearch_stats.json')
        
        # Check if the pre-generated file exists
        if os.path.exists(stats_file):
            logger.info(f"Using pre-generated stats from {stats_file}")
            with open(stats_file, 'r') as f:
                stats_data = json.load(f)
            
            # Return just the data part, not the wrapper with timestamp
            return jsonify(stats_data.get('data', {}))
        else:
            # If file doesn't exist, fall back to generating stats on the fly
            logger.warning(f"Pre-generated stats not found at {stats_file}, generating on-demand")
            stats = get_elasticsearch_stats()
            return jsonify(stats)
    except Exception as e:
        logger.error(f"Elasticsearch corpus stats error: {str(e)}")
        return jsonify({"error": str(e)}), 500

@bp.route('/es-index-stats', methods=['GET'])
def get_es_index_stats():
    """Get statistics about the Elasticsearch index"""
    try:
        # Get the requested index identifier from query parameters
        index_id = request.args.get('index', 'index_explore')
        
        # Map to index_type for ElasticsearchClient
        index_type = get_index_type_from_id(index_id)
        
        # Create the client with the specified index type
        client = ElasticsearchClient(index_type=index_type)
        
        # The actual index name is now available in client.index
        index_name = client.index
        
        # Get basic info about the index
        basic_info = {}
        try:
            info = client.es.info()
            if hasattr(info, 'body'):
                info = info.body
            basic_info = {
                "cluster_name": info.get("cluster_name", "veritrace"),
                "version": info.get("version", {}).get("number", "N/A")
            }
        except Exception as e:
            logger.warning(f"Could not get cluster info: {str(e)}")
            basic_info = {"cluster_name": "veritrace", "version": "N/A"}
        
        # Get count of documents
        try:
            count_result = client.es.count(index=index_name)
            if hasattr(count_result, 'body'):
                count_result = count_result.body
            doc_count = count_result.get('count', 0)
        except Exception as e:
            logger.warning(f"Could not get document count: {str(e)}")
            doc_count = 0
        
        # Get basic index stats
        try:
            index_stats = client.es.indices.stats(index=index_name)
            if hasattr(index_stats, 'body'):
                index_stats = index_stats.body
            
            # Extract key information
            indices = index_stats.get('indices', {})
            index_data = indices.get(index_name, {})
            
            # Extract useful stats if available
            primaries = index_data.get('primaries', {})
            store_size = primaries.get('store', {}).get('size_in_bytes', 0)
            store_size_human = primaries.get('store', {}).get('size', 'Unknown')
            
            # Calculate size in MB for display
            store_size_mb = round(store_size / (1024 * 1024), 2) if store_size > 0 else 0
            
            # Get indexing operations
            index_operations = primaries.get('indexing', {}).get('index_total', 0)
            
            # Calculate average document size if possible
            avg_doc_size_mb = round((store_size / doc_count) / (1024 * 1024), 4) if doc_count > 0 else 0
        except Exception as e:
            logger.warning(f"Could not get full index stats: {str(e)}")
            store_size = 0
            store_size_mb = 0
            store_size_human = "Unknown"
            index_operations = 0
            avg_doc_size_mb = 0
        
        # Get unique files count
        unique_files = 0
        try:
            unique_files_query = {
                "size": 0,
                "aggs": {
                    "unique_files": {
                        "cardinality": {
                            "field": "filename"
                        }
                    }
                }
            }
            
            unique_files_result = client.search(unique_files_query)
            if 'aggregations' in unique_files_result and 'unique_files' in unique_files_result['aggregations']:
                unique_files = unique_files_result['aggregations']['unique_files']['value']
                logger.info(f"Found {unique_files} unique files using field 'filename'")
        except Exception as e:
            logger.warning(f"Failed to get unique files count: {e}")
            # Try alternative field name if needed
            try:
                unique_files_query = {
                    "size": 0,
                    "aggs": {
                        "unique_files": {
                            "cardinality": {
                                "field": "doc_id"
                            }
                        }
                    }
                }
                
                unique_files_result = client.search(unique_files_query)
                if 'aggregations' in unique_files_result and 'unique_files' in unique_files_result['aggregations']:
                    unique_files = unique_files_result['aggregations']['unique_files']['value']
                    logger.info(f"Found {unique_files} unique files using field 'doc_id'")
            except Exception as e2:
                logger.warning(f"Also failed with alternative field: {e2}")
                
        # Get unique languages count
        unique_languages = 0
        try:
            lang_query = {
                "size": 0,
                "aggs": {
                    "unique_languages": {
                        "cardinality": {
                            "field": "language_metadata.primary_language"
                        }
                    }
                }
            }
            
            lang_result = client.search(lang_query)
            if 'aggregations' in lang_result and 'unique_languages' in lang_result['aggregations']:
                unique_languages = lang_result['aggregations']['unique_languages']['value']
                logger.info(f"Found {unique_languages} unique languages")
        except Exception as e:
            logger.warning(f"Failed to get unique languages count: {e}")
            # Try alternative field
            try:
                lang_query = {
                    "size": 0,
                    "aggs": {
                        "unique_languages": {
                            "cardinality": {
                                "field": "language.keyword"
                            }
                        }
                    }
                }
                
                lang_result = client.search(lang_query)
                if 'aggregations' in lang_result and 'unique_languages' in lang_result['aggregations']:
                    unique_languages = lang_result['aggregations']['unique_languages']['value']
            except Exception as e2:
                logger.warning(f"Also failed with alternative language field: {e2}")
        
        # Build response
        response = {
            **basic_info,
            "index_name": index_name,
            "doc_count": doc_count,
            "unique_files": int(unique_files),
            "store_size_bytes": store_size,
            "store_size_mb": store_size_mb,
            "store_size_human": store_size_human if store_size_human != "Unknown" else f"{store_size_mb:.2f} MB",
            "avg_doc_size_mb": avg_doc_size_mb,
            "unique_languages": int(unique_languages),
            "indexing_operations": index_operations,
            "search_stats": {
                "query_total": primaries.get('search', {}).get('query_total', 0),
                "query_time_ms": primaries.get('search', {}).get('query_time_in_millis', 0)
            },
            "indexing_stats": {
                "index_total": primaries.get('indexing', {}).get('index_total', 0),
                "index_time_ms": primaries.get('indexing', {}).get('index_time_in_millis', 0),
                "delete_total": primaries.get('indexing', {}).get('delete_total', 0)
            },
            "docs": {
                "count": doc_count,
                "deleted": primaries.get('docs', {}).get('deleted', 0)
            }
        }
        
        return jsonify(response)
    except Exception as e:
        logger.error(f"Error retrieving ES index stats: {str(e)}")
        import traceback
        return jsonify({"error": str(e), "traceback": traceback.format_exc()}), 500

@bp.route('/es-index-mapping', methods=['GET'])
def get_es_index_mapping():
    """Get the mapping (field structure) of the Elasticsearch index"""
    try:
        # Get the requested index identifier from query parameters
        index_id = request.args.get('index', 'index_explore')
        
        # Map to index_type for ElasticsearchClient
        index_type = get_index_type_from_id(index_id)
        
        # Create the client with the specified index type
        client = ElasticsearchClient(index_type=index_type)
        
        # The actual index name is now available in client.index
        index_name = client.index
        
        # Get the index mapping
        mapping = client.es.indices.get_mapping(index=index_name)
        
        # Return just the mapping part for the index
        field_mapping = mapping[index_name]['mappings']
        
        return jsonify(field_mapping)
    except Exception as e:
        logger.error(f"Error retrieving ES index mapping: {str(e)}")
        return jsonify({"error": str(e)}), 500

@bp.route('/es-fields-stats', methods=['GET'])
def get_es_fields_stats():
    """Get statistics about fields in the Elasticsearch index"""
    try:
        # Get the requested index identifier from query parameters
        index_id = request.args.get('index', 'index_explore')
        
        # Map to index_type for ElasticsearchClient
        index_type = get_index_type_from_id(index_id)
        
        # Create the client with the specified index type
        client = ElasticsearchClient(index_type=index_type)
        
        # Define the fields to analyze based on your schema
        field_mappings = {
            # Regular fields
            "ocr_metadata.quality_category": "OCR Quality",
            "language_metadata.primary_language": "Primary Language",
            "complexity_metadata.layout_complexity": "Layout Complexity",
            
            # For nested fields, we'll use a slightly different aggregation
            "bib_metadata.titles.text.keyword": "Title Keywords",
            "bib_metadata.authors.name.keyword": "Author Names",
            "bib_metadata.format": "Document Format",
            "bib_metadata.pub_place.keyword": "Publication Place"
        }
        
        field_stats = {}
        
        for field, display_name in field_mappings.items():
            try:
                # Check if field is nested
                is_nested = "." in field and not field.endswith(".keyword")
                
                if is_nested and not field.endswith(".keyword"):
                    # For nested fields, we need a nested aggregation
                    nested_path = field.split(".")[0]
                    if field.count(".") > 1:
                        nested_path = ".".join(field.split(".")[:2])
                    
                    agg_query = {
                        "size": 0,
                        "aggs": {
                            f"{display_name}_nested": {
                                "nested": {
                                    "path": nested_path
                                },
                                "aggs": {
                                    f"{display_name}_values": {
                                        "terms": {
                                            "field": field,
                                            "size": 20
                                        }
                                    }
                                }
                            }
                        }
                    }
                    
                    result = client.search(agg_query)
                    
                    # Extract the buckets from the nested aggregation
                    if ('aggregations' in result and 
                        f"{display_name}_nested" in result['aggregations'] and 
                        f"{display_name}_values" in result['aggregations'][f"{display_name}_nested"]):
                        
                        buckets = result['aggregations'][f"{display_name}_nested"][f"{display_name}_values"]['buckets']
                        field_stats[display_name] = [
                            {"value": bucket['key'], "count": bucket['doc_count']}
                            for bucket in buckets
                        ]
                else:
                    # Regular field aggregation
                    agg_query = {
                        "size": 0,
                        "aggs": {
                            f"{display_name}_values": {
                                "terms": {
                                    "field": field,
                                    "size": 20
                                }
                            }
                        }
                    }
                    
                    result = client.search(agg_query)
                    
                    # Extract the buckets
                    if 'aggregations' in result and f'{display_name}_values' in result['aggregations']:
                        buckets = result['aggregations'][f'{display_name}_values']['buckets']
                        field_stats[display_name] = [
                            {"value": bucket['key'], "count": bucket['doc_count']}
                            for bucket in buckets
                        ]
            except Exception as e:
                logger.warning(f"Error getting stats for field {field}: {str(e)}")
                field_stats[display_name] = []
        
        return jsonify(field_stats)
    except Exception as e:
        logger.error(f"Error retrieving ES field stats: {str(e)}")
        import traceback
        return jsonify({"error": str(e), "traceback": traceback.format_exc()}), 500

@bp.route('/es-sample-records', methods=['GET'])
def get_es_sample_records():
    """Get a sample of records from the index"""
    try:
        # Get query parameters
        size = request.args.get('size', default=10, type=int)
        offset = request.args.get('offset', default=0, type=int)
        
        # Get the requested index identifier from query parameters
        index_id = request.args.get('index', 'index_explore')
        
        # Map to index_type for ElasticsearchClient
        index_type = get_index_type_from_id(index_id)
        
        # Create the client with the specified index type
        client = ElasticsearchClient(index_type=index_type)
        
        # Modify the query to use a from parameter for pagination
        query = {
            "size": size,
            "from": offset,
            "query": {
                "function_score": {
                    "query": {"match_all": {}},
                    "random_score": {}
                }
            }
        }
        
        response = client.search(query)
        
        # Extract just the documents
        documents = [hit['_source'] for hit in response['hits']['hits']]
        
        return jsonify(documents)
    except Exception as e:
        logger.error(f"Error retrieving sample records: {str(e)}")
        return jsonify({"error": str(e)}), 500

@bp.route('/es-record/<path:document_path>', methods=['GET'])
def get_es_record(document_path):
    """Get a specific record by its path"""
    try:
        # Get the requested index identifier from query parameters
        index_id = request.args.get('index', 'index_explore')
        
        # Map to index_type for ElasticsearchClient
        index_type = get_index_type_from_id(index_id)
        
        # Create the client with the specified index type
        client = ElasticsearchClient(index_type=index_type)
        
        document = client.get_document(document_path)
        
        # Extract the actual document from the search results
        if document['hits']['total']['value'] > 0:
            return jsonify(document['hits']['hits'][0]['_source'])
        else:
            return jsonify({"error": "Document not found"}), 404
    except Exception as e:
        logger.error(f"Error retrieving document by path: {str(e)}")
        return jsonify({"error": str(e)}), 500

@bp.route('/es-raw-stats', methods=['GET'])
def get_es_raw_stats():
    """Get raw statistics from Elasticsearch for debugging"""
    try:
        # Get the requested index identifier from query parameters
        index_id = request.args.get('index', 'index_explore')
        
        # Map to index_type for ElasticsearchClient
        index_type = get_index_type_from_id(index_id)
        
        # Create the client with the specified index type
        client = ElasticsearchClient(index_type=index_type)
        
        stats = client.get_stats()
        return jsonify(stats)
    except Exception as e:
        logger.error(f"Error retrieving raw ES stats: {str(e)}")
        return jsonify({"error": str(e), "traceback": traceback.format_exc()}), 500

@bp.route('/es-test', methods=['GET'])
def test_es_connection():
    """Test Elasticsearch connection"""
    try:
        # Get the requested index identifier from query parameters
        index_id = request.args.get('index', 'index_explore')
        
        # Map to index_type for ElasticsearchClient
        index_type = get_index_type_from_id(index_id)
        
        # Create the client with the specified index type
        client = ElasticsearchClient(index_type=index_type)
        
        ping_result = client.ping()
        return jsonify({
            "connected": ping_result,
            "host": client.es.transport.hosts[0],
            "index": client.index,
            "index_type": client.index_type
        })
    except Exception as e:
        logger.error(f"ES connection test error: {str(e)}")
        return jsonify({"error": str(e)}), 500

@bp.route('/stats-debug', methods=['GET'])
def stats_debug():
    import os
    stats_file = os.path.join(EXPLORE_STATS_DIR, 'veritrace_stats.json')
    return jsonify({
        'stats_dir': EXPLORE_STATS_DIR,
        'stats_file_exists': os.path.exists(stats_file),
        'stats_file_size': os.path.getsize(stats_file) if os.path.exists(stats_file) else 0,
        'dir_contents': os.listdir(EXPLORE_STATS_DIR) if os.path.exists(EXPLORE_STATS_DIR) else []
    })

@bp.route('/metadata-tabulator', methods=['GET'])
def metadata_tabulator_simple():
    """
    Simple Tabulator endpoint - just return basic metadata
    """
    try:
        
        # Get the requested index identifier from query parameters
        index_id = request.args.get('index', 'basic_index')
        
        # Map to index_type for ElasticsearchClient
        index_type = get_index_type_from_id(index_id)
        
        # Create the client with the specified index type
        client = ElasticsearchClient(index_type=index_type)
        
        # Simple query to get first 1000 records
        query = {
            "size": 1000,
            "query": {"match_all": {}},
            "sort": [{"filename": {"order": "asc"}}]
        }
        
        result = client.search(query)
        
        hits = []
        for hit in result['hits']['hits']:
            source = hit['_source']
            
            # Debug: Log the first document structure
            if len(hits) == 0:
                print(f"=== DEBUG: Sample document keys: {list(source.keys())}")
                logger.info(f"Sample document keys: {list(source.keys())}")
                print(f"=== DEBUG: Using index: {client.index}")
                logger.info(f"Using index: {client.index}")
                # Log the titles and languages structure we found
                if 'titles' in source:
                    print(f"=== DEBUG: Titles field type: {type(source['titles'])}, value: {source['titles']}")
                    logger.info(f"Titles field type: {type(source['titles'])}, value: {source['titles']}")
                if 'languages' in source:
                    print(f"=== DEBUG: Languages field type: {type(source['languages'])}, value: {source['languages']}")
                    logger.info(f"Languages field type: {type(source['languages'])}, value: {source['languages']}")
            
            # Use the same extraction methods as the working /all route
            try:
                # Import the search engine to use its extraction methods
                from veritrace_web.backend.search.search_engine import SearchEngine
                search_engine = SearchEngine()
                
                processed_doc = {
                    'filename': source.get('filename', 'Unknown'),
                    'title': search_engine._extract_title(source),
                    'author': search_engine._extract_author(source),
                    'date': source.get('date', 'Unknown'),
                    'language': search_engine._extract_language(source),
                    'word_count': source.get('stats', {}).get('word_count', 0)
                }
                
                print(f"=== DEBUG: Extracted data: {processed_doc}")
                hits.append(processed_doc)
                
            except Exception as e:
                print(f"=== DEBUG: Error using search engine extraction: {e}")
                # Fallback to manual extraction if search engine isn't available
                fallback_doc = {
                    'filename': source.get('filename', 'Unknown'),
                    'title': 'Untitled',
                    'author': 'Unknown', 
                    'date': source.get('date', 'Unknown'),
                    'language': 'Unknown',
                    'word_count': source.get('stats', {}).get('word_count', 0)
                }
                print(f"=== DEBUG: Fallback data: {fallback_doc}")
                hits.append(fallback_doc)
        
        print(f"=== DEBUG: Final hits count: {len(hits)}")
        print(f"=== DEBUG: Sample final data: {hits[:2] if hits else 'No hits'}")
        
        response_data = {
            'hits': hits,
            'total': len(hits),
            'took': result.get('took', 0)
        }
        
        print(f"=== DEBUG: Final response data: {response_data}")
        return jsonify(response_data)
        
        return jsonify({
            "data": hits,
            "total": len(hits),
            "last_page": True
        })
        
    except Exception as e:
        logger.error(f"Simple tabulator error: {str(e)}")
        return jsonify({
            "data": [],
            "total": 0,
            "last_page": True,
            "error": str(e)
        }), 500
        
# def metadata_tabulator():
#     """Single endpoint that handles ALL table functionality for Tabulator"""
#     try:
#         # Get Tabulator's parameters
#         page = int(request.args.get('page', 1))
#         size = int(request.args.get('size', 50))
        
#         # Tabulator sends filters as filter[field][type]=value
#         filters = {}
#         for key, value in request.args.items():
#             if key.startswith('filter[') and value:
#                 # Parse filter[field][type] format
#                 field_match = re.search(r'filter\[([^\]]+)\]\[([^\]]+)\]', key)
#                 if field_match:
#                     field_name = field_match.group(1)
#                     filter_type = field_match.group(2)
#                     filters[field_name] = {'type': filter_type, 'value': value}
        
#         # Tabulator sends sorting as sort[field]=direction
#         sort_field = None
#         sort_order = 'asc'
#         for key, value in request.args.items():
#             if key.startswith('sort[') and value:
#                 field_match = re.search(r'sort\[([^\]]+)\]', key)
#                 if field_match:
#                     sort_field = field_match.group(1)
#                     sort_order = value
        
#         # Get index
#         index_id = request.args.get('index', 'veritrace_search_10000')
#         index_type = get_index_type_from_id(index_id)
#         client = ElasticsearchClient(index_type=index_type)
        
#         # Build simple ES query
#         query = {
#             "query": {"match_all": {}},
#             "from": (page - 1) * size,
#             "size": size,
#             "_source": ["filename", "path", "titles", "authors", "date", "languages", "stats"]
#         }
        
#         # Add global search if provided
#         search_term = request.args.get('search', '').strip()
#         if search_term:
#             query["query"] = {
#                 "multi_match": {
#                     "query": search_term,
#                     "fields": ["content", "titles.text", "authors.name", "filename"]
#                 }
#             }
        
#         # Add filters (simplified)
#         if filters:
#             bool_query = {"bool": {"must": []}}
#             if search_term:
#                 bool_query["bool"]["must"].append(query["query"])
            
#             for field, filter_data in filters.items():
#                 if filter_data['type'] == 'like':
#                     bool_query["bool"]["must"].append({
#                         "wildcard": {field: f"*{filter_data['value']}*"}
#                     })
#                 elif filter_data['type'] == '=':
#                     bool_query["bool"]["must"].append({
#                         "term": {f"{field}.keyword": filter_data['value']}
#                     })
            
#             query["query"] = bool_query
        
#         # Add sorting
#         if sort_field:
#             # Map sort fields to actual ES fields
#             sort_mapping = {
#                 'filename': 'filename',
#                 'author': 'authors.name.keyword',
#                 'title': 'titles.text.keyword',
#                 'date': 'date.keyword'
#             }
            
#             es_field = sort_mapping.get(sort_field, sort_field)
#             if sort_field in ['author', 'title']:
#                 # Handle nested fields
#                 query["sort"] = [{
#                     es_field: {
#                         "order": sort_order,
#                         "nested": {"path": sort_field + "s"},
#                         "missing": "_last"
#                     }
#                 }]
#             else:
#                 query["sort"] = [{es_field: {"order": sort_order}}]
        
#         # Execute search
#         response = client.search(query)
        
#         # Format for Tabulator (simple!)
#         data = []
#         max_score = response.get('hits', {}).get('max_score', 1) or 1
        
#         for hit in response['hits']['hits']:
#             source = hit['_source']
#             data.append({
#                 'filename': source.get('filename', 'Unknown'),
#                 'path': source.get('path', ''),
#                 'title': extract_title(source),
#                 'author': extract_author(source),
#                 'date': extract_date(source),
#                 'language': extract_language(source),
#                 'word_count': source.get('stats', {}).get('word_count', 0),
#                 'relative_score': round((hit.get('_score', 0) / max_score) * 100, 1) if search_term else 0
#             })
        
#         # Return Tabulator format
#         return jsonify({
#             'data': data,
#             'last_page': len(data) < size,  # Simple pagination check
#             'total': response['hits']['total']['value']
#         })
        
#     except Exception as e:
#         logger.error(f"Tabulator endpoint error: {str(e)}")
#         return jsonify({'data': [], 'error': str(e)}), 500