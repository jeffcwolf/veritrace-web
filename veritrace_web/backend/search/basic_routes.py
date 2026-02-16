from flask import Blueprint, request, jsonify, current_app
from veritrace_web.backend.database.es_client import ElasticsearchClient
from veritrace_web.backend.backend_config import logger, SEARCH_CONFIG, ES_CONFIG
from veritrace_web.backend.search.basic_engine import OptimizedSearchEngine
import math
import time
import random
from functools import wraps
import threading
import json
import traceback

# Create Flask Blueprint
bp = Blueprint('basic_search', __name__)

# Initialize search engine with the basic index
search_engine = OptimizedSearchEngine(index_type='basic_index')

# In-memory results cache with TTL
results_cache = {}
cache_lock = threading.RLock()
CACHE_TTL = 300  # 5 minutes
SLOW_QUERY_THRESHOLD = 1.0  # Log queries taking more than 1 second

def clear_expired_cache():
    """Clear expired cache entries"""
    current_time = time.time()
    to_delete = []
    
    with cache_lock:
        for key, (timestamp, _) in results_cache.items():
            if current_time - timestamp > CACHE_TTL:
                to_delete.append(key)
        
        for key in to_delete:
            del results_cache[key]

def performance_logger(f):
    """Decorator to log performance metrics"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        start_time = time.time()
        result = f(*args, **kwargs)
        execution_time = time.time() - start_time
        
        # Log if execution time is high
        if execution_time > SLOW_QUERY_THRESHOLD:
            logger.warning(f"{f.__name__} took {execution_time:.2f}s to execute")
        else:
            logger.info(f"{f.__name__} completed in {execution_time:.3f}s")
        
        # Attach performance data to response if it's JSON
        if isinstance(result, tuple) and len(result) > 0 and hasattr(result[0], 'get_json'):
            json_response = result[0].get_json()
            if isinstance(json_response, dict):
                json_response['execution_time'] = execution_time
                
        return result
    return decorated_function

def cached_results(ttl=CACHE_TTL):
    """Cache decorator with configurable TTL per endpoint"""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            # Generate cache key from request args
            cache_key = request.path + "?" + "&".join(f"{k}={v}" for k, v in sorted(request.args.items()))
            
            # Skip cache for certain requests
            skip_cache = request.args.get('skip_cache', 'false').lower() == 'true'
            if skip_cache:
                return f(*args, **kwargs)
            
            # Clean expired cache entries periodically
            if random.random() < 0.1:  # 10% chance of cleaning on each request
                clear_expired_cache()
            
            # Check if result is in cache
            with cache_lock:
                if cache_key in results_cache:
                    timestamp, cached_result = results_cache[cache_key]
                    # Check if cache is still valid
                    if time.time() - timestamp <= ttl:
                        logger.debug(f"Cache hit for {request.path}")
                        return jsonify(cached_result)
            
            # Execute function if not in cache
            result = f(*args, **kwargs)
            
            # Cache result if it's a successful JSON response
            if isinstance(result, tuple) and len(result) > 0 and hasattr(result[0], 'get_json'):
                json_response = result[0].get_json()
                if isinstance(json_response, dict) and ('error' not in json_response):
                    with cache_lock:
                        results_cache[cache_key] = (time.time(), json_response)
                        
            return result
        return decorated_function
    return decorator

@bp.route('/', methods=['GET'])
@performance_logger
@cached_results(ttl=180)  # 3 minutes TTL for search results
def search():
    """
    Optimized search endpoint for basic index using the improved engine
    """
    query = request.args.get('q', '')
    page = int(request.args.get('page', 1))
    per_page = int(request.args.get('per_page', SEARCH_CONFIG.get('results_per_page', 20)))
    return_all_results = request.args.get('all_results', 'false').lower() == 'true'
    
    # Check if user explicitly requested non-basic index
    requested_index = request.args.get('index')
    if requested_index and requested_index != 'basic_index':
        logger.warning(f"User requested {requested_index} on basic_index endpoint")
        # For simplicity, just continue with basic index but log the mismatch
    
    # For large indices, implement stricter limits (unless all_results is true)
    max_per_page = 100  # Maximum results per page for UI display
    if per_page > max_per_page and not return_all_results:
        logger.warning(f"Large page size requested: {per_page}, limiting to {max_per_page}")
        per_page = max_per_page
    
    # For large indices, limit deep pagination (unless all_results is true)
    max_page = 100  # 100 pages max with 50 per page = 5000 max results
    if page > max_page and not return_all_results:
        logger.warning(f"Deep pagination requested: page {page}, limiting to {max_page}")
        page = max_page
    
    try:
        # Get optional search parameters
        allow_fuzzy = request.args.get('fuzzy', 'false').lower() == 'true'
        allow_wildcard = request.args.get('wildcard', 'false').lower() == 'true'
        search_mode = request.args.get('mode', 'auto')  # 'auto', 'simple', or 'advanced'
        include_content = request.args.get('include_content', 'false').lower() == 'true'
        
        # Record start time for performance measurement
        start_time = time.time()
        
        # Get index info for the response
        index_name = search_engine.client.index
        
        # Get total document count in the index
        try:
            count_query = {"query": {"match_all": {}}}
            count_result = search_engine.client.search(count_query, size=0)
            total_index_docs = count_result.get('hits', {}).get('total', {}).get('value', 0)
        except Exception as e:
            logger.warning(f"Could not get total document count: {e}")
            total_index_docs = 0
        
        # Build the search query
        search_query = search_engine.build_query(query)
        search_query["track_total_hits"] = True
        
        # Set a reasonable size to retrieve all documents
        search_query["size"] = 500  # Reduced from 1000 to improve performance
        
        # Ensure we're getting plenty of highlights per document
        if "highlight" in search_query and "fields" in search_query["highlight"]:
            if "content" in search_query["highlight"]["fields"]:
                search_query["highlight"]["fields"]["content"]["number_of_fragments"] = 50
                search_query["highlight"]["fields"]["content"]["fragment_size"] = 150
        
        # Execute the search
        full_results = search_engine.client.search(search_query)
        
        # For exports, process differently to preserve all individual matches
        if return_all_results:
            # Get raw hits
            raw_hits = full_results.get('hits', {}).get('hits', [])
            
            # Create results structure
            processed_results = {
                'hits': [],
                'total_docs': 0,
                'total_hits': len(raw_hits),
                'all_results': True,
                'index_name': index_name,
                'total_index_docs': total_index_docs,
                'took': full_results.get('took', 0)
            }
            
            # Get max score for relative scoring
            max_score = 0
            for hit in raw_hits:
                score = hit.get('_score', 0)
                if score > max_score:
                    max_score = score
            
            processed_results['max_score'] = max_score if max_score > 0 else 1.0
            
            # Process each hit individually without grouping
            for hit in raw_hits:
                source = hit.get('_source', {})
                doc_id = source.get('doc_id', '') or source.get('filename', '')
                
                # Extract metadata using the engine's helper methods if available
                try:
                    title = search_engine._extract_title(source)
                    author = search_engine._extract_author(source)
                    language = search_engine._extract_language(source)
                except (AttributeError, TypeError):
                    # Fallback extraction if helper methods aren't available
                    title = source.get('title', 'Untitled')
                    author = source.get('author', 'Unknown')
                    language = source.get('language', 'Unknown')
                
                date = source.get('date', 'Unknown')
                
                # Get highlights (snippets) - field name might be different in basic index
                snippets = []
                if 'highlight' in hit:
                    # Try both 'content' and 'text' field names for highlights
                    if 'content' in hit['highlight']:
                        snippets = hit['highlight']['content']
                    elif 'text' in hit['highlight']:
                        snippets = hit['highlight']['text']
                
                # Create an entry for each match
                processed_hit = {
                    'doc_id': doc_id,
                    'filename': source.get('filename', 'Unknown'),
                    'title': title,
                    'author': author,
                    'date': date,
                    'language': language,
                    'score': hit.get('_score', 0),
                    'relative_score': round((hit.get('_score', 0) / processed_results['max_score'] * 100), 1) if max_score > 0 else 0,
                    'snippets': snippets,
                    'hit_count': len(snippets),
                    'path': source.get('path', doc_id),
                    'file_size': source.get('stats', {}).get('file_size', 0),
                    'word_count': source.get('stats', {}).get('word_count', 0)
                }
                
                processed_results['hits'].append(processed_hit)
            
            # Update statistics
            unique_docs = set()
            for hit in processed_results['hits']:
                doc_id = hit.get('filename', '') or hit.get('doc_id', '')
                if doc_id:
                    unique_docs.add(doc_id)
            
            processed_results['total_docs'] = len(unique_docs)
            
            # Add performance data to response
            search_execution_time = time.time() - start_time
            processed_results['performance'] = {
                'total_execution_time': search_execution_time,
                'es_time': processed_results.get('took', 0) / 1000,  # ES reports in ms
                'app_processing_time': search_execution_time - (processed_results.get('took', 0) / 1000)
            }
            
            # Log success
            logger.info(f"Exported {len(processed_results['hits'])} individual matches for query '{query}'")
            
            return jsonify(processed_results)
        else:
            # Regular search with document grouping - use existing functionality
            processed_results = search_engine.process_results(full_results, query)
            
            # Add index info to the response
            processed_results['index_name'] = index_name
            processed_results['total_index_docs'] = total_index_docs
            
            # Apply pagination to the processed results
            all_docs = processed_results['hits']
            total_docs = len(all_docs)
            
            # Calculate pagination indices
            start_idx = (page - 1) * per_page
            end_idx = start_idx + per_page
            
            # Slice the results for pagination
            processed_results['hits'] = all_docs[start_idx:end_idx]
            
            # Add pagination information
            processed_results['pagination'] = {
                'page': page,
                'per_page': per_page,
                'total_pages': math.ceil(total_docs / per_page) if total_docs > 0 else 0
            }
            
            # Add performance data to response
            search_execution_time = time.time() - start_time
            processed_results['performance'] = {
                'total_execution_time': search_execution_time,
                'es_time': processed_results.get('took', 0) / 1000,  # ES reports in ms
                'app_processing_time': search_execution_time - (processed_results.get('took', 0) / 1000),
                'search_features': {
                    'fuzzy': allow_fuzzy,
                    'wildcard': allow_wildcard,
                    'mode': search_mode
                }
            }
            
            # Add pagination warnings for large indices
            if page > 50:
                processed_results['warnings'] = [
                    "Deep pagination may affect performance. Consider refining your search query."
                ]
            
            return jsonify(processed_results)
        
    except Exception as e:
        # Log detailed error
        import traceback
        logger.error(f"Search error: {str(e)}")
        logger.error(traceback.format_exc())
        return jsonify({"error": str(e)}), 500

@bp.route('/all', methods=['GET'])
@performance_logger
@cached_results(ttl=600)  # 10 minutes TTL for listing all documents
def get_all_documents():
    """
    Optimized get all documents, with special handling for basic index
    """
    sort_field = request.args.get('sort', 'author')
    sort_order = request.args.get('order', 'desc')
    page = int(request.args.get('page', 1))
    per_page = int(request.args.get('per_page', SEARCH_CONFIG.get('results_per_page', 20)))
    
    try:
        # Get the actual index name
        index_name = search_engine.client.index
        logger.debug(f"Using index: {index_name}")
        
        # Determine if we're using the basic index (by checking for "10000" which appears in your log)
        is_basic_index = "10000" in index_name
        
        # Build the base query with collapse
        docs_query = {
            "query": {"match_all": {}},
            "collapse": {"field": "filename"},  # Using just filename, no .keyword suffix for safety
            "size": per_page,
            "from": (page - 1) * per_page,
            "track_total_hits": True,
            "_source": {
                "includes": ["filename", "path", "titles", "authors", "date", "languages", "stats"],
                "excludes": ["content"]
            },
            "timeout": "30s"
        }
        
        # Add sorting ONLY if not using basic index
        if not is_basic_index:
            if sort_field == 'author':
                docs_query["sort"] = [
                    {
                        "authors.name.keyword": {
                            "order": sort_order,
                            "nested": {"path": "authors"},
                            "missing": "_last"
                        }
                    }
                ]
            elif sort_field in ['filename', 'date']:
                docs_query["sort"] = [
                    {f"{sort_field}.keyword": {"order": sort_order, "missing": "_last"}}
                ]
            else:
                docs_query["sort"] = [
                    {"filename.keyword": {"order": "asc"}}
                ]
        
        # Log the query for debugging
        logger.debug(f"All documents query: {json.dumps(docs_query)}")
        
        # Execute the query with optimized client
        start_time = time.time()
        docs_result = search_engine.client.search(docs_query)
        query_time = time.time() - start_time
        
        # Get total count efficiently
        if 'hits' in docs_result and 'total' in docs_result['hits']:
            total_info = docs_result['hits']['total']
            if isinstance(total_info, dict):
                unique_file_count = total_info.get('value', 0)
            else:
                unique_file_count = total_info
        else:
            unique_file_count = 0
            
        # Process the hits efficiently
        processed_docs = []
        for hit in docs_result.get('hits', {}).get('hits', []):
            source = hit['_source']
            processed_doc = {
                'filename': source.get('filename', 'Unknown'),
                'path': source.get('path', ''),
                'title': search_engine._extract_title(source),
                'author': search_engine._extract_author(source),
                'date': source.get('date', 'Unknown'),
                'language': search_engine._extract_language(source),
                'file_size': source.get('stats', {}).get('file_size', 0),
                'word_count': source.get('stats', {}).get('word_count', 0),
                'score': 0,
                'hit_count': 0,
                'snippets': [],
                'relative_score': 0
            }
            processed_docs.append(processed_doc)
        
        # Create the results with pagination
        total_pages = math.ceil(unique_file_count / per_page) if unique_file_count > 0 else 0
        
        results = {
            'total_docs': unique_file_count,
            'total_hits': 0,
            'hits': processed_docs,
            'took': docs_result.get('took', 0),
            'query_time': query_time,
            'is_all_documents': True,
            'pagination': {
                'page': page,
                'per_page': per_page,
                'total_pages': total_pages
            }
        }
        
        return jsonify(results)
    except Exception as e:
        logger.error(f"Get all documents error: {str(e)}")
        return jsonify({"error": str(e)}), 500

@bp.route('/random-sample', methods=['GET'])
@performance_logger
@cached_results(ttl=300)
def random_sample():
    """Get random document samples with normalized field structure"""
    try:
        count = min(int(request.args.get('count', 20)), 50)
        
        query = {
            "size": count,
            "query": {
                "function_score": {
                    "query": {"match_all": {}},
                    "random_score": {"seed": int(time.time())}
                }
            },
            "_source": ["filename", "path", "titles", "authors", "date", "languages", "stats"]
        }
        
        results = search_engine.client.search(query)
        
        # Process into the normalized structure expected by frontend
        normalized_docs = []
        for hit in results.get('hits', {}).get('hits', []):
            source = hit.get('_source', {})
            
            normalized_doc = {
                'filename': source.get('filename', 'Unknown'),
                'path': source.get('path', ''),
                'title': search_engine._extract_title(source),  # Using existing extraction for basic index
                'author': search_engine._extract_author(source), # Using existing extraction for basic index
                'date': source.get('date', 'Unknown'),
                'language': search_engine._extract_language(source), # Using existing extraction for basic index
                
                # Fields needed for display but not related to sorting
                'score': 0,
                'hit_count': 0,
                'snippets': [],
                'relative_score': 0
            }
            
            normalized_docs.append(normalized_doc)
        
        # Return in format expected by frontend
        return jsonify({
            "hits": normalized_docs,  # Important: use "hits", not "samples"
            "total_docs": len(normalized_docs),
            "took": results.get('took', 0),
            "is_all_documents": True,
            "is_random": True
        })
    except Exception as e:
        logger.error(f"Random sample error: {str(e)}")
        return jsonify({"error": str(e)}), 500

@bp.route('/stats', methods=['GET'])
@performance_logger
@cached_results(ttl=1800)  # 30 minutes TTL for stats
def get_stats():
    """
    Get index stats with optimized performance and extended caching
    """
    try:
        # Use cached stats method
        start_time = time.time()
        stats = search_engine.client.get_stats()
        stats_time = time.time() - start_time
        
        # Get index name
        index_name = search_engine.client.index
        
        # Extract doc count efficiently, accounting for deleted documents
        doc_count = 0
        store_size = 0
        store_size_gb = 0
        
        if '_all' in stats and 'total' in stats['_all']:
            if 'docs' in stats['_all']['total']:
                total_docs = stats['_all']['total']['docs']['count']
                deleted_docs = stats['_all']['total']['docs'].get('deleted', 0)
                doc_count = total_docs - deleted_docs  # Only count live documents
                logger.info(f"Document count from stats: total={total_docs}, deleted={deleted_docs}, live={doc_count}")
            
            if 'store' in stats['_all']['total']:
                store_size = stats['_all']['total']['store']['size_in_bytes']
                store_size_gb = round(store_size / (1024 * 1024 * 1024), 2)
        
        # Verify document count with a direct query
        try:
            count_query = {"query": {"match_all": {}}}
            count_result = search_engine.client.search(count_query, size=0)
            count_from_query = count_result.get('hits', {}).get('total', {}).get('value', 0)
            
            logger.info(f"Document count from direct query: {count_from_query}")
            
            # If there's a significant difference, use the direct query result
            if abs(doc_count - count_from_query) > (doc_count * 0.1):  # >10% difference
                logger.warning(f"Large discrepancy between stats count ({doc_count}) and query count ({count_from_query}), using query count")
                doc_count = count_from_query
        except Exception as e:
            logger.warning(f"Failed to verify document count: {e}")
        
        # Get unique languages count - use more efficient cardinality aggregation
        unique_languages = 0
        estimated_vocab_size = 0
        
        try:
            # Use one combined aggregation for multiple metrics
            aggs_query = {
                "size": 0,
                "aggs": {
                    "unique_languages": {
                        "cardinality": {
                            "field": "languages.text.keyword" 
                        }
                    },
                    "content_stats": {
                        "stats": {
                            "field": "content.length"
                        }
                    },
                    "unique_filenames": {
                        "cardinality": {
                            "field": "filename"
                        }
                    }
                },
                "timeout": "30s"
            }
            
            # Execute single query for all aggregations
            aggs_result = search_engine.client.search(aggs_query)
            
            # Extract unique filename count (as a verification)
            unique_files = doc_count  # Default to doc_count
            if 'aggregations' in aggs_result and 'unique_filenames' in aggs_result['aggregations']:
                unique_filename_count = aggs_result['aggregations']['unique_filenames']['value']
                logger.info(f"Unique filename count from aggregation: {unique_filename_count}")
                
                # If close to doc_count (within 5%), use doc_count as it's more accurate
                # Otherwise, log the discrepancy but still use doc_count as per requirements
                if abs(unique_filename_count - doc_count) > (doc_count * 0.05):
                    logger.warning(f"Discrepancy between doc count ({doc_count}) and unique filename count ({unique_filename_count})")
            
            # Extract language count
            if 'aggregations' in aggs_result and 'unique_languages' in aggs_result['aggregations']:
                unique_languages = aggs_result['aggregations']['unique_languages']['value']
                
            # Estimate vocabulary size more efficiently
            if 'aggregations' in aggs_result and 'content_stats' in aggs_result['aggregations']:
                avg_length = aggs_result['aggregations']['content_stats'].get('avg', 0)
                if avg_length and doc_count:
                    # Use reasonable formula for vocabulary estimate
                    estimated_vocab_size = int(20 * (avg_length * doc_count) ** 0.4)
            
        except Exception as e:
            logger.warning(f"Failed to get aggregation stats: {e}")
            # Fallback estimates
            estimated_vocab_size = doc_count * 3
        
        # Get performance metrics
        performance_metrics = search_engine.client.get_performance_metrics()
            
        # Return optimized stats
        return jsonify({
            'index_name': index_name,
            'total_segments': doc_count,
            'unique_files': doc_count,  # Still use doc_count as per your confirmation
            'index_size_bytes': store_size,
            'index_size_gb': store_size_gb,
            'store_size_human': f"{store_size_gb:.2f} GB",
            'estimated_vocabulary_size': estimated_vocab_size,
            'unique_languages': int(unique_languages),
            'performance': {
                'stats_query_time': stats_time,
                'es_time': stats.get('took', 0) if isinstance(stats, dict) and 'took' in stats else 0,
                'avg_query_time': performance_metrics.get('avg_query_time', 0),
                'max_query_time': performance_metrics.get('max_query_time', 0),
                'total_queries': performance_metrics.get('total_queries', 0),
                'cache_stats': performance_metrics.get('cache_stats', {})
            }
        })
    except Exception as e:
        logger.error(f"Stats error: {str(e)}")
        return jsonify({"error": str(e)}), 500

@bp.route('/debug/full-stats', methods=['GET'])
def debug_full_stats():
    """Show the complete stats object for debugging"""
    try:
        # Get raw stats without caching
        stats = search_engine.client.es.indices.stats(index=search_engine.client.index)
        
        # Also add a direct count query
        count_query = {"query": {"match_all": {}}}
        count_result = search_engine.client.search(count_query, size=0)
        
        # Check both the raw count and the doc stats
        count_info = {}
        if '_all' in stats and 'total' in stats['_all'] and 'docs' in stats['_all']['total']:
            count_info["raw_doc_count"] = stats['_all']['total']['docs']['count']
            count_info["deleted_count"] = stats['_all']['total']['docs'].get('deleted', 0)
            count_info["live_count"] = count_info["raw_doc_count"] - count_info["deleted_count"]
        
        count_info["search_query_count"] = count_result.get('hits', {}).get('total', {}).get('value', 0)
        
        return jsonify({
            "count_info": count_info,
            "full_stats": stats
        })
    except Exception as e:
        return jsonify({"error": str(e)})

@bp.route('/document', methods=['GET'])
@performance_logger
@cached_results(ttl=600)  # 10 minutes TTL for document content
def get_document():
    """Get document content by filename with optimized caching"""
    filename = request.args.get('filename')
    if not filename:
        return jsonify({"error": "Filename parameter is required"}), 400
    
    try:
        # Use cached document method
        start_time = time.time()
        doc = search_engine.client.get_document_by_filename(filename)
        query_time = time.time() - start_time
        
        # Create optimized response
        return jsonify({
            "filename": filename,
            "title": doc.get("title", filename),
            "author": doc.get("author", "Unknown"),
            "date": doc.get("date", "Unknown"),
            "language": doc.get("language", "Unknown"),
            "content": doc.get("content", "Document content not available"),
            "file_size": doc.get("stats", {}).get("file_size", 0),
            "performance": {
                "query_time": query_time
            }
        })
    except Exception as e:
        logger.error(f"Error fetching document: {str(e)}")
        return jsonify({"error": str(e)}), 500

@bp.route('/debug/es-ping', methods=['GET'])
@performance_logger
def debug_es_ping():
    """Check if Elasticsearch is reachable with timeout protection"""
    try:
        start_time = time.time()
        is_alive = search_engine.client.ping()
        ping_time = time.time() - start_time
        
        return jsonify({
            "elasticsearch_alive": is_alive,
            "message": "Elasticsearch is responding" if is_alive else "Elasticsearch is not responding",
            "ping_time_ms": round(ping_time * 1000, 2),
            "host": ES_CONFIG['host'],
            "port": ES_CONFIG['port']
        })
    except Exception as e:
        return jsonify({
            "elasticsearch_alive": False,
            "error": str(e),
            "error_type": type(e).__name__
        })

@bp.route('/debug/query-analysis', methods=['GET'])
@performance_logger
def debug_query_analysis():
    """Analyze query performance with profiling"""
    query = request.args.get('q', '')
    if not query:
        return jsonify({"error": "Query parameter 'q' is required"}), 400
        
    try:
        # Build the query
        search_query = search_engine.build_query(query)
        
        # Add profile flag
        search_query["profile"] = True
        
        # Execute search with profiling
        start_time = time.time()
        results = search_engine.client.search(search_query, size=5)  # Small size for profiling
        query_time = time.time() - start_time
        
        # Extract profiling info
        profile_data = results.get('profile', {})
        
        # Parse execution time
        shards_time = []
        if 'shards' in profile_data:
            for shard in profile_data['shards']:
                if 'searches' in shard and len(shard['searches']) > 0:
                    if 'query' in shard['searches'][0] and 'time_in_nanos' in shard['searches'][0]['query']:
                        shards_time.append(shard['searches'][0]['query']['time_in_nanos'] / 1000000)  # Convert to ms
        
        # Extract query type and details
        query_details = {}
        if 'shards' in profile_data and len(profile_data['shards']) > 0:
            if 'searches' in profile_data['shards'][0] and len(profile_data['shards'][0]['searches']) > 0:
                search_info = profile_data['shards'][0]['searches'][0]
                if 'query' in search_info and 'type' in search_info['query']:
                    query_details = {
                        'type': search_info['query']['type'],
                        'description': search_info['query'].get('description', '')
                    }
        
        # Create a simplified query representation for logging (remove large parts)
        simplified_query = search_query.copy()
        if 'profile' in simplified_query:
            del simplified_query['profile']
        if 'highlight' in simplified_query:
            simplified_query['highlight'] = {'fields': list(simplified_query['highlight'].get('fields', {}).keys())}
        
        return jsonify({
            "query": query,
            "query_time_ms": round(query_time * 1000, 2),
            "es_took_ms": results.get('took', 0),
            "total_hits": results.get('hits', {}).get('total', {}).get('value', 0),
            "query_details": query_details,
            "shard_times_ms": shards_time,
            "average_shard_time_ms": sum(shards_time) / len(shards_time) if shards_time else 0,
            "query_structure": simplified_query,
            "recommendations": generate_query_recommendations(query, query_time, results)
        })
    except Exception as e:
        logger.error(f"Query analysis error: {str(e)}")
        return jsonify({"error": str(e)}), 500

def generate_query_recommendations(query, query_time, results):
    """Generate recommendations for improving query performance"""
    recommendations = []
    
    # Check query time
    if query_time > 1.0:
        recommendations.append("Query is slow (>1 second). Consider further optimizations.")
    
    # Check result count
    total_hits = results.get('hits', {}).get('total', {}).get('value', 0)
    if total_hits > 1000:
        recommendations.append(f"Large result set ({total_hits} hits). Consider adding more specific terms to narrow results.")
    
    # Check query complexity
    if len(query.split()) > 5:
        recommendations.append("Complex query. Consider simplifying or breaking into multiple searches.")
    
    # Check if using special operators
    if '*' in query or '?' in query:
        recommendations.append("Wildcard queries can be expensive. Consider using more specific terms.")
    if '~' in query:
        recommendations.append("Fuzzy/proximity searches can be expensive. Consider tightening proximity parameters.")
    
    return recommendations

@bp.route('/cache/clear', methods=['POST'])
@performance_logger
def clear_cache():
    """Clear all caches"""
    try:
        # Clear all caches
        search_engine.clear_query_cache()
        search_engine.client.clear_caches()
        
        with cache_lock:
            cache_size = len(results_cache)
            results_cache.clear()
        
        return jsonify({
            "status": "success",
            "message": "All caches cleared successfully",
            "cleared_items": {
                "results_cache": cache_size,
                "query_cache": "cleared",
                "client_caches": "cleared"
            }
        })
    except Exception as e:
        logger.error(f"Cache clear error: {str(e)}")
        return jsonify({"error": str(e)}), 500

@bp.route('/debug/index-info', methods=['GET'])
def debug_index_info():
    """Diagnose Elasticsearch index issues"""
    try:
        client = ElasticsearchClient(index_type='basic_index')
        index_name = client.index
        
        # Check if index exists - convert response to boolean
        exists_response = client.es.indices.exists(index=index_name)
        exists_result = bool(exists_response) if exists_response is not None else False
        
        # Get document count
        count_query = {"query": {"match_all": {}}}
        count_result = client.search(count_query, size=0)
        doc_count = count_result.get('hits', {}).get('total', {}).get('value', 0) if count_result else 0
        
        # Safely get settings and mappings
        settings = None
        mapping = None
        if exists_result:
            try:
                settings_response = client.es.indices.get_settings(index=index_name)
                settings = dict(settings_response) if settings_response else None
                
                mapping_response = client.es.indices.get_mapping(index=index_name)
                mapping = dict(mapping_response) if mapping_response else None
            except Exception as inner_e:
                settings = {"error": str(inner_e)}
                mapping = {"error": str(inner_e)}
        
        return jsonify({
            "index_exists": exists_result,
            "index_name": index_name,
            "document_count": doc_count,
            "index_settings": settings,
            "index_mapping": mapping,
            "es_connection": {
                "host": ES_CONFIG['host'],
                "port": ES_CONFIG['port']
            }
        })
    except Exception as e:
        return jsonify({
            "error": str(e),
            "error_type": type(e).__name__,
            "traceback": traceback.format_exc() 
        }), 500
        
@bp.route('/debug/compare-indices', methods=['GET'])
def debug_compare_indices():
    """Comprehensive diagnostic tool to compare both indices"""
    import traceback
    
    results = {
        "basic_index": {},
        "match_index": {},
        "comparison": {},
        "error": None
    }
    
    try:
        # Initialize clients for both indices
        basic_client = ElasticsearchClient(index_type='basic_index')
        match_client = ElasticsearchClient(index_type=None)  # Uses the default match index
        
        # Test 1: Check if indices exist
        for name, client in [("basic_index", basic_client), ("match_index", match_client)]:
            try:
                index_name = client.index
                results[name]["index_name"] = index_name
                
                # Convert HeadApiResponse to boolean
                exists_response = client.es.indices.exists(index=index_name)
                exists_result = bool(exists_response) if exists_response is not None else False
                results[name]["exists"] = exists_result
                
                if exists_result:
                    # Test 2: Get document count
                    count_query = {"query": {"match_all": {}}}
                    count_result = client.search(count_query, size=0)
                    doc_count = count_result.get('hits', {}).get('total', {}).get('value', 0)
                    results[name]["document_count"] = doc_count
                    
                    # Test 3: Get a sample document
                    if doc_count > 0:
                        sample_query = {
                            "query": {"match_all": {}},
                            "size": 1
                        }
                        sample_result = client.search(sample_query)
                        sample_doc = None
                        if (sample_result and 'hits' in sample_result and 
                           'hits' in sample_result['hits'] and sample_result['hits']['hits']):
                            sample_doc = sample_result['hits']['hits'][0]['_source']
                            # Just include a list of keys to avoid huge output
                            results[name]["sample_document_keys"] = list(sample_doc.keys())
                        else:
                            results[name]["sample_document_keys"] = None
                    
                    # Test 4: Check mapping - convert to dict to ensure JSON serializable
                    mapping_response = client.es.indices.get_mapping(index=index_name)
                    mapping = dict(mapping_response) if mapping_response else {}
                    
                    # Store field types and properties
                    if mapping and index_name in mapping:
                        properties = mapping[index_name]['mappings'].get('properties', {})
                        results[name]["field_count"] = len(properties)
                        results[name]["field_types"] = {k: properties[k].get('type', 'unknown') 
                                                      for k in list(properties.keys())[:20]}  # Limit to first 20
                        
                        # Check for important fields that queries might rely on
                        critical_fields = ["content", "filename", "path", "titles", "authors"]
                        results[name]["has_critical_fields"] = {field: field in properties for field in critical_fields}
                        
                    # Test 5: Check settings (like shards, replicas) - convert to dict
                    settings_response = client.es.indices.get_settings(index=index_name)
                    settings = dict(settings_response) if settings_response else {}
                    
                    if settings and index_name in settings:
                        index_settings = settings[index_name]['settings']['index']
                        results[name]["settings"] = {
                            "number_of_shards": index_settings.get('number_of_shards', 'unknown'),
                            "number_of_replicas": index_settings.get('number_of_replicas', 'unknown'),
                            "creation_date": index_settings.get('creation_date', 'unknown')
                        }
            except Exception as e:
                results[name]["error"] = f"{type(e).__name__}: {str(e)}"
                results[name]["error_traceback"] = traceback.format_exc()
        
        # Compare the indices
        if results["basic_index"].get("exists") and results["match_index"].get("exists"):
            # Document count comparison
            basic_count = results["basic_index"].get("document_count", 0)
            match_count = results["match_index"].get("document_count", 0)
            results["comparison"]["document_count_diff"] = basic_count - match_count
            
            # Field comparison
            if "field_types" in results["basic_index"] and "field_types" in results["match_index"]:
                basic_fields = set(results["basic_index"]["field_types"].keys())
                match_fields = set(results["match_index"]["field_types"].keys())
                
                results["comparison"]["common_fields"] = list(basic_fields.intersection(match_fields))
                results["comparison"]["only_in_basic"] = list(basic_fields.difference(match_fields))
                results["comparison"]["only_in_match"] = list(match_fields.difference(basic_fields))
                
                # Check field type differences
                field_type_diffs = {}
                for field in results["comparison"]["common_fields"]:
                    basic_type = results["basic_index"]["field_types"].get(field)
                    match_type = results["match_index"]["field_types"].get(field)
                    if basic_type != match_type:
                        field_type_diffs[field] = {
                            "basic_index_type": basic_type,
                            "match_index_type": match_type
                        }
                results["comparison"]["field_type_differences"] = field_type_diffs
        
        return jsonify(results)
    except Exception as e:
        results["error"] = f"{type(e).__name__}: {str(e)}"
        results["error_traceback"] = traceback.format_exc()
        return jsonify(results), 500

### PROFILE SPEED OF QUERIES - START ###

@bp.route('/profile-dashboard', methods=['GET'])
@performance_logger
def profile_dashboard():
    """Comprehensive search profiling dashboard optimized for large historical text indices"""
    query = request.args.get('q', '')
    if not query:
        return jsonify({"error": "Query parameter 'q' is required"}), 400
        
    try:
        # Get profiling configuration options
        size = int(request.args.get('size', '10'))
        include_raw = request.args.get('raw', 'false').lower() == 'true'
        
        # Build query with profile
        basic_query = search_engine.build_query(query)
        basic_query["profile"] = True
        basic_query["size"] = size  # Control result size for profiling
        
        # Execute query with timing
        start_time = time.time()
        results = search_engine.client.search(basic_query)
        total_time = time.time() - start_time
        
        # Detailed analysis
        bottleneck_analysis = analyze_profile_bottlenecks(results)
        optimization_recommendations = generate_recommendations(results, bottleneck_analysis, query)
        index_health = get_index_health()
        
        # Construct response
        response = {
            "query_summary": {
                "query_text": query,
                "execution_time_ms": results.get('took', 0),
                "total_time_ms": round(total_time * 1000, 2),
                "hit_count": results.get('hits', {}).get('total', {}).get('value', 0),
                "result_size_requested": size,
                "actual_results_returned": len(results.get('hits', {}).get('hits', [])),
                "query_type": get_query_type(query),
                "index_size_gb": index_health.get('size_gb', 'Unknown')
            },
            "bottleneck_analysis": bottleneck_analysis,
            "optimization_recommendations": optimization_recommendations,
            "index_health": index_health
        }
        
        # Only include raw profile data when requested to keep response size manageable
        if include_raw:
            response["raw_profile"] = results.get('profile', {})
        
        return jsonify(response)
    except Exception as e:
        logger.error(f"Profile dashboard error: {str(e)}")
        return jsonify({"error": str(e)}), 500

def get_query_type(query_string):
    """Determine the type of query for analysis"""
    import re 
    
    if not query_string or query_string.isspace():
        return "match_all"
    elif query_string.startswith('~"') and query_string.endswith('"'):
        return "approximate_phrase"
    elif query_string.startswith('"') and query_string.endswith('"'):
        return "phrase"
    elif re.search(r'"([^"]+)"\s*~\s*(\d+)', query_string):
        return "proximity"
    elif re.search(r'(\w+)~(\d)?$', query_string):
        return "fuzzy"
    elif '*' in query_string or '?' in query_string:
        return "wildcard"
    elif any(op in query_string.upper() for op in [' AND ', ' OR ', ' NOT ']):
        return "boolean"
    elif ':' in query_string:
        return "field_specific"
    elif ' ' not in query_string:
        return "single_term"
    else:
        return "multi_term"

def get_index_health():
    """Get index health metrics for context"""
    try:
        # Use client to get stats
        stats = search_engine.client.get_stats()
        
        # Extract key metrics
        doc_count = 0
        store_size = 0
        store_size_gb = 0
        segment_count = 0
        
        if '_all' in stats and 'total' in stats['_all']:
            if 'docs' in stats['_all']['total']:
                doc_count = stats['_all']['total']['docs']['count']
            if 'store' in stats['_all']['total']:
                store_size = stats['_all']['total']['store']['size_in_bytes']
                store_size_gb = round(store_size / (1024 * 1024 * 1024), 2)
            if 'segments' in stats['_all']['total']:
                segment_count = stats['_all']['total']['segments'].get('count', 0)
        
        # Get cache stats
        cache_size = 0
        if '_all' in stats and 'total' in stats['_all'] and 'query_cache' in stats['_all']['total']:
            cache_size = stats['_all']['total']['query_cache'].get('memory_size_in_bytes', 0)
            
        return {
            "doc_count": doc_count,
            "size_bytes": store_size,
            "size_gb": store_size_gb,
            "segment_count": segment_count,
            "cache_size_mb": round(cache_size / (1024 * 1024), 2),
            "docs_per_segment_avg": round(doc_count / segment_count if segment_count else 0, 0),
            "shards": stats.get('_shards', {}).get('total', 0)
        }
    except Exception as e:
        logger.error(f"Error getting index health: {str(e)}")
        return {"error": str(e)}

def analyze_profile_bottlenecks(results):
    """
    Enhanced bottleneck analyzer specifically designed for large historical text indices
    """
    profile_data = results.get('profile', {})
    hit_count = results.get('hits', {}).get('total', {}).get('value', 0)
    
    bottlenecks = {
        "io_bottlenecks": [],
        "index_structure_issues": [],
        "query_complexity_issues": [],
        "highlighting_issues": [],
        "result_processing_issues": [],
        "largest_time_components": [],
        "overall_assessment": "",
        "performance_summary": {
            "query_phase_ms": 0,
            "fetch_phase_ms": 0,
            "highlighting_ms": 0,
            "loading_content_ms": 0
        }
    }
    
    # Variables to track max times
    max_highlight_time = 0
    max_load_source_time = 0
    max_query_time = 0
    max_create_weight_time = 0
    max_rewrite_time = 0
    max_collector_time = 0
    
    # Track expensive operations
    operations = []
    
    # Process shards
    if 'shards' in profile_data:
        for shard in profile_data['shards']:
            # Check for fetch phase - critical for I/O bottlenecks
            if 'fetch' in shard:
                fetch = shard['fetch']
                fetch_time_ms = fetch.get('time_in_nanos', 0) / 1000000
                bottlenecks["performance_summary"]["fetch_phase_ms"] += fetch_time_ms
                
                operations.append({
                    "type": "fetch",
                    "shard": shard.get('id', 'unknown'),
                    "time_ms": fetch_time_ms
                })
                
                # Check for highlighting bottleneck - very common in large text corpora
                for child in fetch.get('children', []):
                    if child.get('type') == 'HighlightPhase':
                        highlight_time_ms = child.get('time_in_nanos', 0) / 1000000
                        bottlenecks["performance_summary"]["highlighting_ms"] += highlight_time_ms
                        
                        if highlight_time_ms > max_highlight_time:
                            max_highlight_time = highlight_time_ms
                        
                        operations.append({
                            "type": "highlighting",
                            "shard": shard.get('id', 'unknown'),
                            "time_ms": highlight_time_ms
                        })
                        
                        # Add bottleneck if significant
                        if highlight_time_ms > 500:  # More than 500ms is concerning
                            bottlenecks["highlighting_issues"].append(
                                f"Slow highlighting: {highlight_time_ms:.1f}ms in shard {shard.get('id', 'unknown')}"
                            )
                    
                    # Check for source loading bottleneck
                    elif child.get('type') == 'FetchSourcePhase':
                        source_time_ms = child.get('time_in_nanos', 0) / 1000000
                        bottlenecks["performance_summary"]["loading_content_ms"] += source_time_ms
                        
                        if source_time_ms > max_load_source_time:
                            max_load_source_time = source_time_ms
                        
                        operations.append({
                            "type": "loading_source",
                            "shard": shard.get('id', 'unknown'),
                            "time_ms": source_time_ms
                        })
                        
                        # Add bottleneck if significant
                        if source_time_ms > 1000:  # More than 1s is concerning
                            bottlenecks["io_bottlenecks"].append(
                                f"Slow document loading: {source_time_ms:.1f}ms in shard {shard.get('id', 'unknown')}"
                            )
                
                # Check breakdown for field loading (major I/O indicator)
                breakdown = fetch.get('breakdown', {})
                if breakdown:
                    load_fields_ms = breakdown.get('load_stored_fields', 0) / 1000000
                    if load_fields_ms > 1000:  # More than 1s is concerning
                        bottlenecks["io_bottlenecks"].append(
                            f"Slow field loading: {load_fields_ms:.1f}ms, suggesting I/O or disk issue"
                        )
            
            # Check for search phase bottlenecks
            if 'searches' in shard and shard['searches']:
                for search in shard['searches']:
                    # Check query components
                    if 'query' in search:
                        for query_part in search['query']:
                            query_time_ms = query_part.get('time_in_nanos', 0) / 1000000
                            bottlenecks["performance_summary"]["query_phase_ms"] += query_time_ms
                            
                            if query_time_ms > max_query_time:
                                max_query_time = query_time_ms
                            
                            # Check type and detect issues
                            query_type = query_part.get('type', '')
                            description = query_part.get('description', '')
                            
                            operations.append({
                                "type": f"query_{query_type}",
                                "shard": shard.get('id', 'unknown'),
                                "time_ms": query_time_ms,
                                "description": description
                            })
                            
                            # Check for MatchNoDocsQuery which indicates unmapped fields
                            if query_type == 'MatchNoDocsQuery' and 'unmapped fields' in description:
                                bottlenecks["query_complexity_issues"].append(
                                    f"Query references unmapped field: {description}"
                                )
                            
                            # Check for wildcard and regex queries which can be expensive
                            if query_type in ['WildcardQuery', 'RegexpQuery'] and query_time_ms > 100:
                                bottlenecks["query_complexity_issues"].append(
                                    f"Expensive {query_type}: {query_time_ms:.1f}ms. Consider alternatives to wildcards."
                                )
                            
                            # Check query component breakdown for issues
                            breakdown = query_part.get('breakdown', {})
                            if breakdown:
                                create_weight_ms = breakdown.get('create_weight', 0) / 1000000
                                if create_weight_ms > max_create_weight_time:
                                    max_create_weight_time = create_weight_ms
                                
                                if create_weight_ms > 100:  # More than 100ms is concerning
                                    bottlenecks["query_complexity_issues"].append(
                                        f"High create_weight time: {create_weight_ms:.1f}ms, suggesting complex query structure"
                                    )
                    
                    # Check rewrite time (IO-related)
                    rewrite_ms = search.get('rewrite_time', 0) / 1000000
                    if rewrite_ms > max_rewrite_time:
                        max_rewrite_time = rewrite_ms
                    
                    if rewrite_ms > 100:  # More than 100ms is concerning
                        bottlenecks["io_bottlenecks"].append(
                            f"High rewrite time: {rewrite_ms:.1f}ms, suggesting potential index fragmentation"
                        )
                    
                    # Check collector times
                    if 'collector' in search:
                        for collector in search['collector']:
                            collector_ms = collector.get('time_in_nanos', 0) / 1000000
                            if collector_ms > max_collector_time:
                                max_collector_time = collector_ms
                            
                            # Large result sets can cause collector bottlenecks
                            if collector_ms > 500 and hit_count > 10000:  # More than 500ms is concerning
                                bottlenecks["result_processing_issues"].append(
                                    f"Slow collector phase: {collector_ms:.1f}ms processing {hit_count} hits"
                                )
    
    # Sort operations by time to identify the largest bottlenecks
    operations.sort(key=lambda x: x['time_ms'], reverse=True)
    
    # Take top 5 most expensive operations
    bottlenecks["largest_time_components"] = operations[:5]
    
    # Determine overall assessment based on the most significant bottleneck
    if bottlenecks["highlighting_issues"] and max_highlight_time > max_load_source_time and max_highlight_time > max_query_time:
        bottlenecks["overall_assessment"] = "HIGHLIGHTING BOTTLENECK: The majority of query time is spent on generating highlighted snippets."
    elif bottlenecks["io_bottlenecks"] and (max_load_source_time > max_highlight_time or max_rewrite_time > max_query_time):
        bottlenecks["overall_assessment"] = "I/O BOTTLENECK: Document loading and field access is slowing execution."
    elif bottlenecks["query_complexity_issues"] and (max_query_time > max_highlight_time and max_query_time > max_load_source_time):
        bottlenecks["overall_assessment"] = "QUERY COMPLEXITY ISSUE: Complex query structure is slowing execution."
    elif bottlenecks["result_processing_issues"] and max_collector_time > 500:
        bottlenecks["overall_assessment"] = "LARGE RESULT SET ISSUE: Processing a large number of results is slowing execution."
    elif hit_count > 10000:
        bottlenecks["overall_assessment"] = "LARGE RESULT SET: Query matched many documents, consider refining to improve performance."
    else:
        bottlenecks["overall_assessment"] = "No significant bottlenecks identified in this profile."
    
    return bottlenecks

def generate_recommendations(results, bottleneck_analysis, query_string):
    """
    Generate specific optimization recommendations based on analysis
    """
    hit_count = results.get('hits', {}).get('total', {}).get('value', 0)
    largest_components = bottleneck_analysis.get('largest_time_components', [])
    query_type = get_query_type(query_string)
    
    recommendations = {
        "critical_fixes": [],
        "performance_optimizations": [],
        "query_improvements": [],
        "code_examples": {}
    }
    
    # Check for each bottleneck type and provide specific recommendations
    
    # 1. Highlighting issues
    if bottleneck_analysis.get('highlighting_issues'):
        recommendations["critical_fixes"].append(
            "Reduce highlighting load by limiting fragments and fragment size"
        )
        recommendations["performance_optimizations"].append(
            "Consider disabling highlighting for large result sets (>1000 hits)"
        )
        
        # Add code example
        recommendations["code_examples"]["optimized_highlight_config"] = {
            "fields": {
                "content": {
                    "fragment_size": 100,          # Reduce from current size
                    "number_of_fragments": 1,      # Limit to 1 fragment per match
                    "fragment_offset": 0,
                    "no_match_size": 100,
                    "boundary_scanner": "sentence",
                    "type": "unified"
                }
            },
            "require_field_match": True,
            "max_analyzed_offset": 100000          # Limit text analysis for highlighting
        }
    
    # 2. I/O bottlenecks
    if bottleneck_analysis.get('io_bottlenecks'):
        recommendations["critical_fixes"].append(
            "Reduce the number of fields being loaded from disk"
        )
        recommendations["performance_optimizations"].append(
            "Use _source filtering to only retrieve essential fields"
        )
        
        # Add code example
        recommendations["code_examples"]["source_filtering"] = {
            "_source": {
                "includes": ["filename", "path", "titles", "authors", "date", "languages"],
                "excludes": ["content"]  # Load content only when explicitly needed
            }
        }
        
        # If it's a large index, recommend caching
        recommendations["performance_optimizations"].append(
            "Enable request cache for frequently used queries"
        )
        
        # Suggest hardware improvements
        recommendations["performance_optimizations"].append(
            "Consider upgrading to SSD storage if currently using HDD"
        )
    
    # 3. Query complexity issues
    if bottleneck_analysis.get('query_complexity_issues'):
        if "unmapped field" in str(bottleneck_analysis.get('query_complexity_issues')):
            recommendations["critical_fixes"].append(
                "Fix query to use only mapped fields that exist in the index"
            )
            
            # Add code example for checking mappings
            recommendations["code_examples"]["check_mappings"] = "GET /veritrace_basic_search/_mapping"
        
        if query_type in ["wildcard", "fuzzy"]:
            recommendations["query_improvements"].append(
                f"Replace {query_type} query with more efficient alternatives"
            )
            
            if query_type == "wildcard":
                recommendations["code_examples"]["wildcard_alternative"] = {
                    "query": {
                        "match_phrase_prefix": {
                            "content": query_string.replace("*", "")
                        }
                    }
                }
    
    # 4. Large result set issues
    if hit_count > 10000 or bottleneck_analysis.get('result_processing_issues'):
        recommendations["critical_fixes"].append(
            f"Limit result set size (currently {hit_count} documents)"
        )
        recommendations["performance_optimizations"].append(
            "Use pagination and smaller page sizes (10-20 results per page)"
        )
        
        # Add example for result limiting
        recommendations["code_examples"]["result_limiting"] = {
            "size": 20,
            "from": 0,
            "terminate_after": 1000  # Stop collecting after 1000 matches
        }
        
        # Suggest query refinement
        if query_type == "single_term" and ' ' not in query_string and hit_count > 5000:
            recommendations["query_improvements"].append(
                f"Term '{query_string}' matches too many documents, add additional terms to narrow results"
            )
            
            # Example of a more specific query
            recommendations["code_examples"]["narrowed_query"] = {
                "query": {
                    "bool": {
                        "must": [
                            {"term": {"content": query_string}},
                            {"exists": {"field": "titles.text"}}  # Add a filter for documents with titles
                        ]
                    }
                }
            }
    
    # 5. Index structure issues
    if len(bottleneck_analysis.get('index_structure_issues', [])) > 0:
        recommendations["performance_optimizations"].append(
            "Consider running index optimization to reduce segment count"
        )
        
        # Add example for force merge
        recommendations["code_examples"]["force_merge"] = "POST /veritrace_basic_search/_forcemerge?max_num_segments=5"
    
    # 6. Special recommendations for historical texts
    recommendations["performance_optimizations"].append(
        "For historical text search, consider adding language-specific analyzers for better matching"
    )
    
    # Add examples for historical text optimization
    if query_type == "single_term" and hit_count > 1000:
        recommendations["query_improvements"].append(
            "Historical texts often have spelling variations, consider using synonyms or multi-match"
        )
        
        recommendations["code_examples"]["historical_text_query"] = {
            "query": {
                "multi_match": {
                    "query": query_string,
                    "fields": ["content^1.0", "titles.text^2.0"],
                    "fuzziness": "AUTO",
                    "prefix_length": 2
                }
            }
        }
    
    return recommendations

### PROFILE SPEED OF QUERIES - END ###

@bp.route('/debug/clear-all-caches', methods=['POST'])
def clear_all_caches():
    """Clear ALL caches - application and Elasticsearch"""
    try:
        # 1. Clear application query cache
        search_engine.clear_query_cache()
        
        # 2. Clear Flask results cache
        with cache_lock:
            results_cache.clear()
        
        # 3. Clear Elasticsearch caches
        search_engine.client.es.indices.clear_cache(
            index=search_engine.client.index,
            request=True,
            query=True,
            fielddata=True
        )
        
        return jsonify({
            "status": "success",
            "message": "All caches cleared",
            "cleared": {
                "query_cache": "cleared",
                "results_cache": "cleared", 
                "elasticsearch_cache": "cleared"
            }
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@bp.route('/debug/export-search', methods=['GET'])
def debug_export_search():
    """
    Debug endpoint to trace exactly what's happening with all_results search queries
    """
    # Get all the same parameters as the main search endpoint
    query = request.args.get('q', '')
    return_all_results = request.args.get('all_results', 'false').lower() == 'true'
    requested_index = request.args.get('index')
    
    debug_info = {
        "request": {
            "query": query,
            "all_results": return_all_results,
            "requested_index": requested_index,
            "all_args": {k: v for k, v in request.args.items()},
        },
        "current_engine": {
            "index_name": search_engine.client.index,
            "index_type": getattr(search_engine, 'index_type', None)
        },
        "steps": {}
    }
    
    try:
        # Step 1: Verify index selection is working
        debug_info["steps"]["1_index_selection"] = {
            "current_engine_index": search_engine.client.index,
        }
        
        # If requested index is basic_index, check if we're using it
        if requested_index == 'basic_index':
            # Check if there's a dedicated basic_index engine
            if 'search_engine_basic' in globals():
                debug_info["steps"]["1_index_selection"]["has_basic_engine"] = True
                debug_info["steps"]["1_index_selection"]["basic_engine_index"] = search_engine.client.index
            else:
                debug_info["steps"]["1_index_selection"]["has_basic_engine"] = False
        
        # Step 2: Build the search query
        search_query = search_engine.build_query(query)
        search_query["track_total_hits"] = True
        
        # Force size to be explicit for debugging
        search_query["size"] = 500  # Set to our target size
        
        debug_info["steps"]["2_query_built"] = {
            "search_query": search_query,
            "size_param": search_query.get("size"),
        }
        
        # Step 3: Execute the search against Elasticsearch
        full_results = search_engine.client.search(search_query)
        
        # Step 3b: Extract key metrics from raw ES response
        raw_hits_count = len(full_results.get('hits', {}).get('hits', []))
        total_matches = full_results.get('hits', {}).get('total', {})
        if isinstance(total_matches, dict):
            total_matches_count = total_matches.get('value', 0)
            is_exact = total_matches.get('relation') == 'eq'
        else:
            total_matches_count = total_matches or 0
            is_exact = True
            
        debug_info["steps"]["3_raw_search_results"] = {
            "raw_hits_count": raw_hits_count,
            "total_matches_count": total_matches_count,
            "is_exact_count": is_exact,
            "took_ms": full_results.get('took', 0),
            "first_few_hits": [hit.get('_id') for hit in full_results.get('hits', {}).get('hits', [])[:5]],
            "size_requested_in_query": search_query.get("size", "Not specified"),
        }
        
        # Step 4: Process results (this is where filtering might happen)
        # First make a deep copy so we can track what changes
        import copy
        results_before_processing = copy.deepcopy(full_results.get('hits', {}).get('hits', []))
        processed_results = search_engine.process_results(full_results, query)
        
        debug_info["steps"]["4_after_processing"] = {
            "processed_hits_count": len(processed_results.get('hits', [])),
            "first_few_processed_hits": [hit.get('filename', hit.get('doc_id', 'unknown')) 
                                         for hit in processed_results.get('hits', [])[:5]],
        }
        
        # Step 5: Check what pagination would do
        if not return_all_results:
            page = int(request.args.get('page', 1))
            per_page = int(request.args.get('per_page', 10))
            all_docs = processed_results['hits']
            total_docs = len(all_docs)
            start_idx = (page - 1) * per_page
            end_idx = start_idx + per_page
            
            # This is what normal pagination would return
            paginated_hits = all_docs[start_idx:end_idx]
            
            debug_info["steps"]["5_pagination"] = {
                "page": page,
                "per_page": per_page,
                "total_docs": total_docs,
                "start_idx": start_idx,
                "end_idx": end_idx,
                "paginated_hits_count": len(paginated_hits),
            }
        else:
            debug_info["steps"]["5_pagination"] = {
                "skipped": "all_results=true, no pagination applied"
            }
        
        # Step 6: Detailed analysis of any filtering that might be happening
        if raw_hits_count != len(processed_results.get('hits', [])):
            debug_info["steps"]["6_filtering_analysis"] = {
                "filtering_occurred": True,
                "raw_count": raw_hits_count,
                "processed_count": len(processed_results.get('hits', [])),
                "difference": raw_hits_count - len(processed_results.get('hits', [])),
            }
            
            # Try to identify where results might be getting filtered
            if hasattr(search_engine, 'process_results'):
                import inspect
                process_results_code = inspect.getsource(search_engine.process_results)
                debug_info["steps"]["6_filtering_analysis"]["process_results_code"] = process_results_code
        else:
            debug_info["steps"]["6_filtering_analysis"] = {
                "filtering_occurred": False,
                "counts_match": True
            }
        
        # Return the raw Elasticsearch query and first few results for detailed inspection
        return jsonify({
            "debug_info": debug_info,
            "raw_query": search_query,
            "first_raw_results": full_results.get('hits', {}).get('hits', [])[:5],
            "first_processed_results": processed_results.get('hits', [])[:5] if processed_results else [],
        })
        
    except Exception as e:
        import traceback
        debug_info["error"] = {
            "message": str(e),
            "traceback": traceback.format_exc()
        }
        return jsonify(debug_info), 500