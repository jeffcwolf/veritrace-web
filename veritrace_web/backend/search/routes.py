from flask import Blueprint, request, jsonify, current_app
from veritrace_web.backend.database.es_client import ElasticsearchClient
from veritrace_web.backend.backend_config import logger, SEARCH_CONFIG, ES_CONFIG
from veritrace_web.backend.search.engine import SearchEngine
import math
import time

bp = Blueprint('search', __name__)
search_engine = SearchEngine(index_type=None) 


def safe_get(obj, path, default=None):
    """Safely access nested dictionary keys without raising KeyError"""
    current = obj
    for key in path.split('.'):
        if isinstance(current, dict) and key in current:
            current = current[key]
        else:
            return default
    return current

@bp.route('/', methods=['GET'])
def search():
    query = request.args.get('q', '')
    page = int(request.args.get('page', 1))
    per_page = int(request.args.get('per_page', SEARCH_CONFIG['results_per_page']))
    return_all_results = request.args.get('all_results', 'false').lower() == 'true'
    
    # Check if the user is requesting the basic index
    requested_index = request.args.get('index')
    if requested_index == 'basic_index':
        # We're on the routes.py handler which uses the match index
        logger.warning(f"User requested basic_index on match index endpoint")
        # For simplicity, just continue with match index but log the mismatch
    
    try:
        # Build search query
        search_query = search_engine.build_query(query)
        search_query["track_total_hits"] = True
        
        # Set size to retrieve all documents for export
        search_query["size"] = 500  # Reduced from 1000 to improve performance
        
        # Ensure we're getting plenty of highlights per document
        if "highlight" in search_query:
            try:
                if isinstance(search_query["highlight"], dict) and "fields" in search_query["highlight"]:
                    if "text" in search_query["highlight"]["fields"]:
                        search_query["highlight"]["fields"]["text"]["number_of_fragments"] = 50
                        search_query["highlight"]["fields"]["text"]["fragment_size"] = 150
            except (KeyError, TypeError) as e:
                logger.warning(f"Could not update highlight configuration: {e}")
        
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
                    # Title extraction
                    title = source.get('title', 'Untitled')
                    if not title and 'bib_metadata' in source and 'titles' in source['bib_metadata']:
                        titles = source['bib_metadata']['titles']
                        if isinstance(titles, list) and titles and isinstance(titles[0], dict):
                            title = titles[0].get('text', 'Untitled')
                    
                    # Author extraction
                    author = source.get('author', 'Unknown')
                    if not author and 'bib_metadata' in source and 'authors' in source['bib_metadata']:
                        authors = source['bib_metadata']['authors']
                        if isinstance(authors, list) and authors and isinstance(authors[0], dict):
                            author = authors[0].get('name', 'Unknown')
                    
                    # Language extraction
                    language = source.get('language', 'Unknown')
                    if not language and 'language_metadata' in source:
                        language = source['language_metadata'].get('primary_language', 'Unknown')
                
                # Date is typically directly accessible
                date = source.get('date', 'Unknown')
                
                # Get highlights (snippets)
                snippets = []
                if 'highlight' in hit:
                    # Try both common field names for highlights
                    if 'text' in hit['highlight']:
                        snippets = hit['highlight']['text']
                    elif 'content' in hit['highlight']:
                        snippets = hit['highlight']['content']
                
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
                    'path': source.get('path', doc_id)
                }
                
                processed_results['hits'].append(processed_hit)
            
            # Update statistics
            unique_docs = set()
            for hit in processed_results['hits']:
                doc_id = hit.get('filename', '') or hit.get('doc_id', '')
                if doc_id:
                    unique_docs.add(doc_id)
            
            processed_results['total_docs'] = len(unique_docs)
            
            # Log success
            logger.info(f"Exported {len(processed_results['hits'])} individual matches for query '{query}'")
            
            return jsonify(processed_results)
        else:
            # Regular search with document grouping - maintain normal functionality
            processed_results = search_engine.process_results(full_results)
            
            # Add index info to the response
            processed_results['index_name'] = index_name
            processed_results['total_index_docs'] = total_index_docs
            
            # Apply pagination to the processed results
            paginated_results = processed_results.copy()
            all_docs = processed_results['hits']
            
            # Calculate pagination parameters
            total_docs = len(all_docs)
            start_idx = (page - 1) * per_page
            end_idx = start_idx + per_page
            
            # Apply pagination
            paginated_results['hits'] = all_docs[start_idx:end_idx]
            
            # Add pagination info
            paginated_results['pagination'] = {
                'page': page,
                'per_page': per_page,
                'total_pages': math.ceil(total_docs / per_page) if total_docs > 0 else 0
            }
            
            return jsonify(paginated_results)
            
    except Exception as e:
        # Log detailed error
        import traceback
        logger.error(f"Search error: {str(e)}")
        logger.error(traceback.format_exc())
        return jsonify({"error": str(e)}), 500

@bp.route('/all', methods=['GET'])
def get_all_documents():
    """Get all unique documents using cardinality aggregation"""
    sort_field = request.args.get('sort', 'author')
    sort_order = request.args.get('order', 'asc')
    page = int(request.args.get('page', 1))
    per_page = int(request.args.get('per_page', SEARCH_CONFIG['results_per_page']))
    
    try:
        # First, get a count of unique files using cardinality aggregation
        unique_files_query = {
            "size": 0,
            "aggs": {
                "unique_files": {
                    "cardinality": {
                        "field": "filename"  # Use directly since it's already a keyword field
                    }
                }
            }
        }
        
        # Execute cardinality query
        unique_files_result = search_engine.client.search(unique_files_query)
        
        # Get unique file count
        unique_file_count = 0
        if 'aggregations' in unique_files_result and 'unique_files' in unique_files_result['aggregations']:
            unique_file_count = unique_files_result['aggregations']['unique_files']['value']
        
        logger.info(f"Found {unique_file_count} unique files using cardinality aggregation")
        
        # Now get the actual documents with one representative per filename
        # We'll use the collapse feature to ensure we get unique filenames
        docs_query = {
            "query": {
                "match_all": {}
            },
            "collapse": {
                "field": "filename"
            },
            "size": per_page,
            "from": (page - 1) * per_page,
            "track_total_hits": True
        }
        
        # Add sorting
        if sort_field == 'author':
            # For nested fields like author, we need special handling
            docs_query["sort"] = [
                {
                    "bib_metadata.authors.name.keyword": {
                        "order": sort_order,
                        "nested": {
                            "path": "bib_metadata.authors"
                        },
                        "missing": "_last"
                    }
                }
            ]
        elif sort_field:
            # For regular fields
            docs_query["sort"] = [
                {f"{sort_field}.keyword": {"order": sort_order, "missing": "_last"}}
            ]
        
        # Execute the docs query
        logger.info(f"Executing docs query with collapse on filename")
        docs_result = search_engine.client.search(docs_query)
        
        # Process the hits into our standard format
        processed_docs = []
        
        for hit in docs_result.get('hits', {}).get('hits', []):
            source = hit['_source']
            filename = source.get('filename', 'Unknown')
            
            # Extract title
            title = "Untitled"
            if 'bib_metadata' in source and 'titles' in source['bib_metadata'] and source['bib_metadata']['titles']:
                if isinstance(source['bib_metadata']['titles'], list) and len(source['bib_metadata']['titles']) > 0:
                    title_obj = source['bib_metadata']['titles'][0]
                    title = title_obj.get('text', 'Untitled')
            
            # Extract author
            author = "Unknown"
            if 'bib_metadata' in source and 'authors' in source['bib_metadata'] and source['bib_metadata']['authors']:
                if isinstance(source['bib_metadata']['authors'], list) and len(source['bib_metadata']['authors']) > 0:
                    author_obj = source['bib_metadata']['authors'][0]
                    author = author_obj.get('name', 'Unknown')
            
            # Extract language
            language = "Unknown"
            if 'language_metadata' in source and 'primary_language' in source['language_metadata']:
                language = source['language_metadata']['primary_language']
            
            # Extract date
            date = "Unknown"
            if 'bib_metadata' in source and 'date' in source['bib_metadata']:
                date = source['bib_metadata']['date']
            
            doc_id = source.get('doc_id', '')
            
            # Create the processed document
            processed_doc = {
                'filename': filename,
                'path': doc_id or filename,
                'title': title,
                'author': author,
                'date': date,
                'language': language,
                'doc_id': doc_id,
                'multilingual': source.get('language_metadata', {}).get('multilingual_content', False),
                
                # Set these to zero/empty for "show all" mode
                'score': 0,
                'hit_count': 0,
                'snippets': [],
                'relative_score': 0
            }
            
            processed_docs.append(processed_doc)
        
        # Create the results
        total_pages = math.ceil(unique_file_count / per_page) if unique_file_count > 0 else 0
        
        results = {
            'total_docs': unique_file_count,
            'total_hits': 0,  # No hits in "show all" mode
            'hits': processed_docs,
            'took': docs_result.get('took', 0),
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
def random_sample():
    """Get random document samples with normalized field structure"""
    try:
        count = min(int(request.args.get('count', 10)), 50)
        
        query = {
            "size": count,
            "query": {
                "function_score": {
                    "query": {"match_all": {}},
                    "random_score": {"seed": int(time.time())}
                }
            }
        }
        
        results = search_engine.client.search(query)
        
        # Process into a normalized structure
        normalized_docs = []
        for hit in results.get('hits', {}).get('hits', []):
            source = hit.get('_source', {})
            
            # Extract fields in a way that matches the frontend expectations
            # This is the key part - normalize to the expected fields regardless of source structure
            normalized_doc = {
                'filename': source.get('filename', 'Unknown'),
                'path': source.get('file_path', '') or source.get('path', '') or source.get('doc_id', ''),
                'title': _extract_match_index_title(source),  # Custom extraction for match index
                'author': _extract_match_index_author(source), # Custom extraction for match index
                'date': _extract_match_index_date(source), # Custom extraction for match index
                'language': _extract_match_index_language(source), # Custom extraction for match index
                
                # Fields needed for display but not related to sorting
                'score': 0,
                'hit_count': 0,
                'snippets': [],
                'relative_score': 0
            }
            
            normalized_docs.append(normalized_doc)
        
        # Return in the format expected by frontend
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

# Custom extraction functions for match index
def _extract_match_index_title(source):
    """Extract title from match index document structure"""
    # Try the bib_metadata path first
    if 'bib_metadata' in source and 'titles' in source['bib_metadata']:
        titles = source['bib_metadata']['titles']
        if isinstance(titles, list) and len(titles) > 0:
            if isinstance(titles[0], dict) and 'text' in titles[0]:
                return titles[0]['text']
    
    # Fallbacks
    return source.get('title', 'Untitled')

def _extract_match_index_author(source):
    """Extract author from match index document structure"""
    # Try the bib_metadata path first
    if 'bib_metadata' in source and 'authors' in source['bib_metadata']:
        authors = source['bib_metadata']['authors']
        if isinstance(authors, list) and len(authors) > 0:
            if isinstance(authors[0], dict) and 'name' in authors[0]:
                return authors[0]['name']
    
    # Fallbacks
    return source.get('author', 'Unknown')

def _extract_match_index_date(source):
    """Extract date from match index document structure"""
    # Try bib_metadata path first
    if 'bib_metadata' in source and 'date' in source['bib_metadata']:
        return source['bib_metadata']['date']
    
    # Fallbacks
    return source.get('date', 'Unknown')

def _extract_match_index_language(source):
    """Extract language from match index document structure"""
    # Try language_metadata path first
    if 'language_metadata' in source and 'primary_language' in source['language_metadata']:
        return source['language_metadata']['primary_language']
    
    # Fallbacks
    return source.get('language', 'Unknown')

@bp.route('/debug/document-test', methods=['GET'])
def debug_document_test():
    """Comprehensive document retrieval test with multiple query approaches"""
    results = {}
    
    try:
        # 1. Test basic connectivity and index existence
        results["connection"] = {
            "ping_successful": search_engine.client.ping(),
            "index_name": search_engine.client.index,
            "index_type": search_engine.client.index_type
        }
        
        index_exists = search_engine.client.es.indices.exists(index=search_engine.client.index)
        results["connection"]["index_exists"] = bool(index_exists)
        
        # 2. Get basic stats (document count)
        try:
            stats = search_engine.client.get_stats()
            doc_count = 0
            
            if '_all' in stats and 'total' in stats['_all'] and 'docs' in stats['_all']['total']:
                doc_count = stats['_all']['total']['docs']['count']
            
            results["index_stats"] = {
                "document_count": doc_count
            }
        except Exception as e:
            results["index_stats"] = {
                "error": str(e)
            }
        
        # 3. Test simple match_all query
        try:
            simple_query = {
                "query": {"match_all": {}},
                "size": 1
            }
            
            simple_result = search_engine.client.search(simple_query)
            
            # Get total hits
            total_info = simple_result.get('hits', {}).get('total', {})
            if isinstance(total_info, dict):
                total_hits = total_info.get('value', 0)
            else:
                total_hits = total_info or 0
                
            # Check if we got any hits
            hits = simple_result.get('hits', {}).get('hits', [])
            
            results["simple_query"] = {
                "total_hits": total_hits,
                "hits_returned": len(hits),
                "hit_sample": hits[0] if hits else None,
                "query_used": simple_query
            }
        except Exception as e:
            results["simple_query"] = {
                "error": str(e),
                "query_used": simple_query
            }
        
        # 4. Test doc_id field specifically  
        try:
            doc_id_query = {
                "query": {
                    "exists": {
                        "field": "doc_id"
                    }
                },
                "size": 1
            }
            
            doc_id_result = search_engine.client.search(doc_id_query)
            
            # Get total hits
            total_info = doc_id_result.get('hits', {}).get('total', {})
            if isinstance(total_info, dict):
                total_hits = total_info.get('value', 0)
            else:
                total_hits = total_info or 0
                
            # Check if we got any hits
            hits = doc_id_result.get('hits', {}).get('hits', [])
            
            results["doc_id_query"] = {
                "total_hits": total_hits,
                "hits_returned": len(hits),
                "hit_sample": hits[0]['_source']['doc_id'] if hits else None,
                "query_used": doc_id_query
            }
        except Exception as e:
            results["doc_id_query"] = {
                "error": str(e),
                "query_used": doc_id_query
            }
        
        # 5. Test cardinality aggregation  
        try:
            cardinality_query = {
                "size": 0,
                "aggs": {
                    "unique_docs": {
                        "cardinality": {
                            "field": "doc_id"
                        }
                    }
                }
            }
            
            cardinality_result = search_engine.client.search(cardinality_query)
            
            unique_count = 0
            if 'aggregations' in cardinality_result and 'unique_docs' in cardinality_result['aggregations']:
                unique_count = cardinality_result['aggregations']['unique_docs']['value']
                
            results["cardinality_query"] = {
                "unique_count": unique_count,
                "query_used": cardinality_query,
                "raw_result": cardinality_result
            }
        except Exception as e:
            results["cardinality_query"] = {
                "error": str(e),
                "query_used": cardinality_query
            }
        
        # 6. Test the same query but with a specific size and pagination  
        try:
            paginated_query = {
                "query": {"match_all": {}},
                "size": 10,
                "from": 0,
                "_source": ["doc_id", "filename"]
            }
            
            paginated_result = search_engine.client.search(paginated_query)
            
            # Get sample of docs
            hits = paginated_result.get('hits', {}).get('hits', [])
            hit_samples = []
            
            for hit in hits:
                hit_samples.append({
                    "doc_id": hit.get('_source', {}).get('doc_id'),
                    "filename": hit.get('_source', {}).get('filename')
                })
                
            results["paginated_query"] = {
                "hits_returned": len(hits),
                "hit_samples": hit_samples,
                "query_used": paginated_query
            }
        except Exception as e:
            results["paginated_query"] = {
                "error": str(e),
                "query_used": paginated_query
            }
        
        # 7. Test the exact calls we'd use in the /all route
        try:
            all_route_query = {
                "query": {"match_all": {}},
                "_source": [
                    "doc_id", "filename", "file_path", 
                    "bib_metadata.titles", "bib_metadata.authors", 
                    "bib_metadata.date", "language_metadata"
                ],
                "size": 10,
                "from": 0
            }
            
            all_route_result = search_engine.client.search(all_route_query)
            
            # Get total hits
            total_info = all_route_result.get('hits', {}).get('total', {})
            if isinstance(total_info, dict):
                total_hits = total_info.get('value', 0)
            else:
                total_hits = total_info or 0
                
            # Check if we got any hits
            hits = all_route_result.get('hits', {}).get('hits', [])
            
            # Process a sample following the same logic as the all route
            processed_docs = []
            for hit in hits[:3]:  # Process just a few for the debugging sample
                source = hit.get('_source', {})
                doc_id = source.get('doc_id', '')
                
                # Extract title
                title = "Untitled"
                if 'bib_metadata' in source and 'titles' in source['bib_metadata']:
                    titles = source['bib_metadata']['titles']
                    if isinstance(titles, list) and len(titles) > 0:
                        if isinstance(titles[0], dict) and 'text' in titles[0]:
                            title = titles[0]['text']
                
                # Extract author
                author = "Unknown"
                if 'bib_metadata' in source and 'authors' in source['bib_metadata']:
                    authors = source['bib_metadata']['authors']
                    if isinstance(authors, list) and len(authors) > 0:
                        if isinstance(authors[0], dict) and 'name' in authors[0]:
                            author = authors[0]['name']
                
                processed_docs.append({
                    'doc_id': doc_id,
                    'title': title,
                    'author': author
                })
            
            results["all_route_simulation"] = {
                "total_hits": total_hits,
                "hits_returned": len(hits),
                "processed_sample": processed_docs,
                "query_used": all_route_query
            }
        except Exception as e:
            results["all_route_simulation"] = {
                "error": str(e),
                "query_used": all_route_query
            }
        
        # 8. Get performance metrics from the client
        try:
            metrics = search_engine.client.get_performance_metrics()
            results["performance_metrics"] = metrics
        except Exception as e:
            results["performance_metrics"] = {
                "error": str(e)
            }
        
        # 9. Check if our result processing is working
        try:
            # Create a mock result with a basic structure
            mock_result = {
                "took": 5,
                "hits": {
                    "total": {"value": 100, "relation": "eq"},
                    "hits": [
                        {
                            "_score": 1.0,
                            "_source": {
                                "doc_id": "test_doc_1",
                                "filename": "test.txt",
                                "bib_metadata": {
                                    "titles": [{"text": "Test Document"}],
                                    "authors": [{"name": "Test Author"}],
                                    "date": "2023"
                                },
                                "language_metadata": {
                                    "primary_language": "english"
                                }
                            }
                        }
                    ]
                }
            }
            
            # Process with the SearchEngine's process_results method
            try:
                processed = search_engine.process_results(mock_result)
                results["result_processing"] = {
                    "success": True,
                    "processed_count": len(processed.get('hits', [])),
                    "processed_sample": processed.get('hits', [])[:1]
                }
            except Exception as e:
                results["result_processing"] = {
                    "error": str(e),
                    "engine_processing_failed": True
                }
        except Exception as e:
            results["result_processing"] = {
                "error": str(e)
            }
            
        return jsonify(results)
    except Exception as e:
        import traceback
        tb = traceback.format_exc()
        return jsonify({
            "error": str(e),
            "traceback": tb,
            "partial_results": results
        }), 500

@bp.route('/stats', methods=['GET'])
def get_stats():
    try:
        # Get basic index stats
        stats = search_engine.client.get_stats()
        
        # Get index name for better logging
        index_name = search_engine.client.index
        logger.info(f"Getting stats for index: {index_name}")
        
        # Extract doc count
        if '_all' in stats and 'total' in stats['_all'] and 'docs' in stats['_all']['total']:
            doc_count = stats['_all']['total']['docs']['count']
        else:
            doc_count = 0
            logger.warning("Could not find document count in stats")
        
        # Get index size (in bytes)
        if '_all' in stats and 'total' in stats['_all'] and 'store' in stats['_all']['total']:
            store_size = stats['_all']['total']['store']['size_in_bytes']
            # Convert to GB for display
            store_size_gb = round(store_size / (1024 * 1024 * 1024), 2)
        else:
            store_size = 0
            store_size_gb = 0
            logger.warning("Could not find store size in stats")
        
        # Get indexing operations
        if '_all' in stats and 'total' in stats['_all'] and 'indexing' in stats['_all']['total']:
            index_operations = stats['_all']['total']['indexing'].get('index_total', 0)
        else:
            index_operations = 0
            logger.warning("Could not find indexing operations in stats")
            
        # Calculate average document size in MB
        avg_doc_size_mb = round((store_size / doc_count) / (1024 * 1024), 4) if doc_count > 0 else 0
        
        # Get unique files count using the filename field (which is already a keyword type)
        try:
            unique_files_query = {
                "size": 0,
                "aggs": {
                    "unique_files": {
                        "cardinality": {
                            "field": "filename"  # Use directly since it's already a keyword field
                        }
                    }
                }
            }
            
            unique_files_result = search_engine.client.search(unique_files_query)
            if 'aggregations' in unique_files_result and 'unique_files' in unique_files_result['aggregations']:
                unique_files = unique_files_result['aggregations']['unique_files']['value']
                logger.info(f"Found {unique_files} unique files using field 'filename'")
            else:
                unique_files = 0
                logger.warning("No aggregations found in unique files query result")
                
        except Exception as e:
            logger.warning(f"Failed to get unique files count: {e}")
            unique_files = 0
            
            # Fallback: try a terms aggregation
            try:
                terms_query = {
                    "size": 0,
                    "aggs": {
                        "filenames": {
                            "terms": {
                                "field": "filename",
                                "size": 1000  # Get up to 1000 unique filenames
                            }
                        }
                    }
                }
                
                terms_result = search_engine.client.search(terms_query)
                if 'aggregations' in terms_result and 'filenames' in terms_result['aggregations']:
                    unique_files = len(terms_result['aggregations']['filenames']['buckets'])
                    logger.info(f"Found {unique_files} unique files using terms aggregation")
            except Exception as e:
                logger.warning(f"Failed to get unique files count with terms aggregation: {e}")
        
        # Get term statistics (estimated vocabulary size) - try a different approach
        estimated_vocab_size = 0
        try:
            # Try to get statistics about text field
            field_stats_query = {
                "size": 0,
                "aggs": {
                    "text_stats": {
                        "stats": {
                            "field": "text.length"  # Try text length if available
                        }
                    }
                }
            }
            
            field_stats_result = search_engine.client.search(field_stats_query)
            if 'aggregations' in field_stats_result and 'text_stats' in field_stats_result['aggregations']:
                # Use a formula to estimate vocabulary size based on Heaps' Law
                # V ≈ K * N^β where K ≈ 10-100 and β ≈ 0.4-0.6 for English text
                avg_length = field_stats_result['aggregations']['text_stats'].get('avg', 0)
                total_tokens = avg_length * doc_count  # Rough estimate of total tokens
                estimated_vocab_size = int(40 * (total_tokens ** 0.5))  # K=40, β=0.5
                logger.info(f"Estimated vocabulary size: {estimated_vocab_size} based on Heaps' Law")
        except Exception as e:
            logger.warning(f"Failed to estimate vocabulary size with text.length: {e}")
        
        # If the above method failed, try a simpler approach
        if estimated_vocab_size == 0:
            try:
                # Use a sample of documents to estimate
                sample_query = {
                    "query": {"match_all": {}},
                    "_source": ["text"],
                    "size": 5  # Get just a few documents
                }
                
                sample_result = search_engine.client.search(sample_query)
                
                # Count unique words in the sample
                all_words = set()
                for hit in sample_result.get('hits', {}).get('hits', []):
                    text = hit.get('_source', {}).get('text', '')
                    if text:
                        words = text.split()
                        all_words.update(words)
                
                # Extrapolate to full corpus
                sample_size = len(sample_result.get('hits', {}).get('hits', []))
                if sample_size > 0:
                    words_per_doc = len(all_words) / sample_size
                    estimated_vocab_size = int(words_per_doc * unique_files * 0.6)  # Apply Heaps' Law factor
                    logger.info(f"Estimated vocabulary size: {estimated_vocab_size} based on sample")
            except Exception as e:
                logger.warning(f"Failed to estimate vocabulary size with sampling: {e}")
                # Last resort - just use a reasonable estimate based on corpus size
                estimated_vocab_size = doc_count * 5  # Very rough estimate
            
        # Get unique languages count
        unique_languages = 0
        try:
            lang_query = {
                "size": 0,
                "aggs": {
                    "unique_languages": {
                        "cardinality": {
                            "field": "language.keyword"  # Adjust field name if needed
                        }
                    }
                }
            }
            
            lang_result = search_engine.client.search(lang_query)
            if 'aggregations' in lang_result and 'unique_languages' in lang_result['aggregations']:
                unique_languages = lang_result['aggregations']['unique_languages']['value']
                logger.info(f"Found {unique_languages} unique languages")
            else:
                logger.warning("No language aggregations found in result")
        except Exception as e:
            logger.warning(f"Failed to get unique languages count: {e}")
            
        # Get unique term occurrences (vocabulary size)
        # Using an alternative approach to what you already have
        term_stats = {}
        try:
            # Get index stats with term statistics
            index_stats = search_engine.client.es.indices.stats(index=index_name, metric=["store", "docs", "fielddata", "terms"])
            
            # Check if terms stats are available
            if 'indices' in index_stats and index_name in index_stats['indices']:
                # Extract total terms count
                if 'total' in index_stats['indices'][index_name] and 'segments' in index_stats['indices'][index_name]['total']:
                    segments_stats = index_stats['indices'][index_name]['total']['segments']
                    if 'terms_memory_in_bytes' in segments_stats:
                        term_stats['memory_bytes'] = segments_stats['terms_memory_in_bytes']
                    
                    # Some versions of Elasticsearch expose term count directly
                    if 'term_count' in segments_stats:
                        term_stats['count'] = segments_stats['term_count']
                        logger.info(f"Found {term_stats['count']} unique terms from segments stats")
            
            # If we couldn't get the term count directly, use the vocabulary estimate
            if 'count' not in term_stats and estimated_vocab_size > 0:
                term_stats['count'] = estimated_vocab_size
                logger.info(f"Using estimated vocabulary size: {estimated_vocab_size}")
        except Exception as e:
            logger.warning(f"Failed to get term statistics: {e}")
            # Use the existing vocabulary estimate as fallback
            if estimated_vocab_size > 0:
                term_stats['count'] = estimated_vocab_size
        
        # Return comprehensive stats
        return jsonify({
            'index_name': index_name,
            'total_segments': doc_count,
            'unique_files': int(unique_files),  # Ensure it's an integer
            'index_size_bytes': store_size,
            'index_size_gb': store_size_gb,
            'indexing_operations': index_operations,
            'avg_doc_size_mb': avg_doc_size_mb,
            'estimated_vocabulary_size': estimated_vocab_size,
            'store_size_human': f"{store_size_gb:.2f} GB",
            'unique_languages': int(unique_languages),  # New field
            'unique_terms': term_stats.get('count', 0)  # New field
        })
    except Exception as e:
        logger.error(f"Stats error: {str(e)}")
        return jsonify({"error": str(e)}), 500

@bp.route('/debug/es-ping', methods=['GET'])
def debug_es_ping():
    """Check if Elasticsearch is reachable"""
    try:
        is_alive = search_engine.client.es.ping()
        return jsonify({
            "elasticsearch_alive": is_alive,
            "message": "Elasticsearch is responding" if is_alive else "Elasticsearch is not responding"
        })
    except Exception as e:
        return jsonify({
            "elasticsearch_alive": False,
            "error": str(e)
        })

@bp.route('/debug/es-index', methods=['GET'])
def debug_es_index():
    """Check index existence"""
    try:
        # Check if index exists without converting the response
        index_exists = bool(search_engine.client.es.indices.exists(index=search_engine.client.index))
        
        # Get indices list
        indices_response = search_engine.client.es.indices.get_alias(index="*")
        indices = list(dict(indices_response).keys())
        
        return jsonify({
            "index_name": search_engine.client.index,
            "index_exists": index_exists,
            "all_indices": indices
        })
    except Exception as e:
        return jsonify({
            "error": str(e),
            "error_type": type(e).__name__
        })

@bp.route('/debug/index-access', methods=['GET'])
def debug_index_access():
    """Test direct index access without complex queries"""
    try:
        # Create clients for both indices
        match_client = ElasticsearchClient(index_type=None)  # Primary/match index
        basic_client = ElasticsearchClient(index_type='basic_index')  # Basic index
        
        # Get index names
        match_index = match_client.index
        basic_index = basic_client.index
        
        # Try the simplest possible check on each
        match_exists = match_client.es.indices.exists(index=match_index)
        basic_exists = basic_client.es.indices.exists(index=basic_index)
        
        # If both exist, try the simplest possible query on each
        match_count = 0
        basic_count = 0
        match_error = None
        basic_error = None
        
        try:
            match_result = match_client.es.count(index=match_index)
            match_count = match_result.get('count', 0)
        except Exception as e:
            match_error = str(e)
            
        try:
            basic_result = basic_client.es.count(index=basic_index)
            basic_count = basic_result.get('count', 0)
        except Exception as e:
            basic_error = str(e)
        
        return jsonify({
            "match_index": {
                "name": match_index,
                "exists": bool(match_exists),
                "count": match_count,
                "error": match_error
            },
            "basic_index": {
                "name": basic_index,
                "exists": bool(basic_exists),
                "count": basic_count,
                "error": basic_error
            }
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@bp.route('/debug/client-config', methods=['GET'])
def debug_client_config():
    """Compare the ES client configurations for both indices"""
    try:
        # Create clients for both indices
        match_client = ElasticsearchClient(index_type=None)
        basic_client = ElasticsearchClient(index_type='basic_index')
        
        # Get client configurations (exclude sensitive info)
        match_config = {
            "host": ES_CONFIG.get('host'),
            "port": ES_CONFIG.get('port'),
            "index": match_client.index,
            "scheme": ES_CONFIG.get('scheme'),
            "timeout": ES_CONFIG.get('timeout')
        }
        
        # Get client status
        match_ping = match_client.ping()
        basic_ping = basic_client.ping()
        
        return jsonify({
            "match_client": {
                "config": match_config,
                "ping_successful": match_ping
            },
            "basic_client": {
                "config": {"index": basic_client.index},
                "ping_successful": basic_ping
            }
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@bp.route('/debug/routes', methods=['GET'])
def debug_routes():
    """List all registered routes"""
    routes = []
    for rule in current_app.url_map.iter_rules():
        routes.append({
            "endpoint": rule.endpoint,
            "methods": list(rule.methods),
            "path": str(rule)
        })
    return jsonify({"routes": routes})

@bp.route('/debug/document-count', methods=['GET'])
def debug_document_count():
    """Get document count from index"""
    try:
        query = {"query": {"match_all": {}}}
        results = search_engine.client.search(query, size=0)
        
        # Get total document count
        total = results.get('hits', {}).get('total', {})
        count = total.get('value', 0) if isinstance(total, dict) else total
        
        return jsonify({
            "document_count": count,
            "index_name": search_engine.client.index
        })
    except Exception as e:
        return jsonify({
            "error": str(e)
        })

@bp.route('/debug/index-mapping', methods=['GET'])
def debug_index_mapping():
    """Get the mapping of the index"""
    try:
        mapping = search_engine.client.es.indices.get_mapping(index=search_engine.client.index)
        return jsonify({
            "index_name": search_engine.client.index,
            "mapping": dict(mapping)
        })
    except Exception as e:
        logger.error(f"Get mapping error: {str(e)}")
        return jsonify({
            "error": str(e),
            "error_type": type(e).__name__
        })

# Add a diagnostic route to check author field handling
@bp.route('/debug/author/<name>', methods=['GET'])
def debug_author_field(name):
    """Debug author field search for a specific name"""
    try:
        # Try several different query approaches and compare results
        
        # 1. General text search query
        general_query = {
            "query": {
                "multi_match": {
                    "query": name,
                    "fields": ["text^1", "bib_metadata.titles.text^1", "bib_metadata.authors.name^1"]
                }
            },
            "size": 100,
            "_source": ["filename", "bib_metadata.authors", "bib_metadata.titles"]
        }
        
        # 2. Specific author field query - nested approach
        nested_query = {
            "query": {
                "nested": {
                    "path": "bib_metadata.authors",
                    "query": {
                        "match": {
                            "bib_metadata.authors.name": name
                        }
                    }
                }
            },
            "size": 100,
            "_source": ["filename", "bib_metadata.authors", "bib_metadata.titles"]
        }
        
        # 3. Direct field query without nested
        direct_query = {
            "query": {
                "match": {
                    "bib_metadata.authors.name": name
                }
            },
            "size": 100,
            "_source": ["filename", "bib_metadata.authors", "bib_metadata.titles"]
        }
        
        # 4. Term query to check exact field values
        term_query = {
            "query": {
                "term": {
                    "bib_metadata.authors.name.keyword": name
                }
            },
            "size": 100,
            "_source": ["filename", "bib_metadata.authors", "bib_metadata.titles"]
        }
        
        # 5. Prefix query to check beginning-of-field matches
        prefix_query = {
            "query": {
                "nested": {
                    "path": "bib_metadata.authors",
                    "query": {
                        "prefix": {
                            "bib_metadata.authors.name": name.lower()
                        }
                    }
                }
            },
            "size": 100,
            "_source": ["filename", "bib_metadata.authors", "bib_metadata.titles"]
        }
        
        # Execute all queries
        general_results = search_engine.client.search(general_query)
        nested_results = search_engine.client.search(nested_query)
        direct_results = search_engine.client.search(direct_query)
        term_results = search_engine.client.search(term_query)
        prefix_results = search_engine.client.search(prefix_query)
        
        # Extract results
        def extract_hits(results):
            hits = []
            for hit in results.get('hits', {}).get('hits', []):
                source = hit.get('_source', {})
                authors = []
                
                # Extract authors to see exact format
                if 'bib_metadata' in source and 'authors' in source['bib_metadata']:
                    authors_data = source['bib_metadata']['authors']
                    if isinstance(authors_data, list):
                        for author in authors_data:
                            if isinstance(author, dict) and 'name' in author:
                                authors.append(author['name'])
                            else:
                                authors.append(str(author))
                
                hits.append({
                    'filename': source.get('filename', 'Unknown'),
                    'authors': authors,
                    'score': hit.get('_score')
                })
            return hits
        
        # Process all results
        general_hits = extract_hits(general_results)
        nested_hits = extract_hits(nested_results)
        direct_hits = extract_hits(direct_results)
        term_hits = extract_hits(term_results)
        prefix_hits = extract_hits(prefix_results)
        
        # Return diagnostic information
        return jsonify({
            'debug_info': {
                'name_searched': name,
                'general_query_count': len(general_hits),
                'nested_query_count': len(nested_hits),
                'direct_query_count': len(direct_hits),
                'term_query_count': len(term_hits),
                'prefix_query_count': len(prefix_hits)
            },
            'general_hits': general_hits[:10],  # Limit to first 10 for brevity
            'nested_hits': nested_hits[:10],
            'direct_hits': direct_hits[:10],
            'term_hits': term_hits[:10],
            'prefix_hits': prefix_hits[:10]
        })
        
    except Exception as e:
        logger.error(f"Author debug error: {str(e)}")
        return jsonify({"error": str(e)}), 500

@bp.route('/test-author/<name>', methods=['GET'])
def test_author_search(name):
    """
    Test route for direct author search using different methods
    """
    try:
        # 1. Simple direct query against author field
        simple_query = {
            "query": {
                "multi_match": {
                    "query": name,
                    "fields": ["bib_metadata.authors.name", "bib_metadata.authors.name.folding"],
                }
            },
            "size": 100,
            "_source": ["filename", "bib_metadata.authors", "bib_metadata.titles"]
        }
        
        # Execute the query
        results = search_engine.client.search(simple_query)
        
        # Extract authors from results to see full structure
        hits = []
        for hit in results.get('hits', {}).get('hits', []):
            source = hit.get('_source', {})
            filename = source.get('filename', 'Unknown')
            
            # Extract raw author data
            authors_data = source.get('bib_metadata', {}).get('authors', [])
            
            hits.append({
                'filename': filename,
                'raw_authors': authors_data,
                'score': hit.get('_score')
            })
        
        # Return diagnostic information
        return jsonify({
            'query_used': simple_query,
            'total_hits': results.get('hits', {}).get('total', {}).get('value', 0),
            'hits': hits
        })
        
    except Exception as e:
        logger.error(f"Author test error: {str(e)}")
        return jsonify({"error": str(e)}), 500

@bp.route('/index-debug', methods=['GET'])
def index_debug():
    """
    Comprehensive index debugging to examine field structure
    """
    try:
        # Helper function to convert Elasticsearch responses to dictionaries
        def convert_es_response(response):
            if hasattr(response, 'body'):
                return response.body if isinstance(response.body, dict) else dict(response.body)
            elif hasattr(response, 'meta'):
                return dict(response)
            else:
                return response
        
        # 1. Get mapping to see actual field structure
        mapping_response = search_engine.client.es.indices.get_mapping(index=search_engine.client.index)
        mapping = convert_es_response(mapping_response)
        
        # 2. Get a sample document to see how data is structured
        sample_query = {
            "query": {
                "match_all": {}
            },
            "size": 1,
            "_source": True  # Get full source
        }
        sample_result_response = search_engine.client.search(sample_query)
        sample_result = convert_es_response(sample_result_response)
        
        # 3. Run a simple query against known text fields
        text_query = {
            "query": {
                "match": {
                    "text": "newton"
                }
            },
            "size": 5,
            "_source": ["filename", "bib_metadata"]
        }
        text_results_response = search_engine.client.search(text_query)
        text_results = convert_es_response(text_results_response)
        
        # 4. Try query directly against author name without nesting
        direct_query = {
            "query": {
                "match": {
                    "bib_metadata.authors.name": "newton"
                }
            },
            "size": 5,
            "_source": ["filename", "bib_metadata"]
        }
        direct_results_response = search_engine.client.search(direct_query)
        direct_results = convert_es_response(direct_results_response)
        
        # 5. Check if document has author field
        exists_query = {
            "query": {
                "exists": {
                    "field": "bib_metadata.authors.name"
                }
            },
            "size": 5,
            "_source": ["filename", "bib_metadata"]
        }
        exists_results_response = search_engine.client.search(exists_query)
        exists_results = convert_es_response(exists_results_response)
        
        # Extract sample document with authors
        sample_with_authors = None
        for hit in exists_results.get('hits', {}).get('hits', []):
            source = hit.get('_source', {})
            if 'bib_metadata' in source and 'authors' in source['bib_metadata']:
                sample_with_authors = source
                break
                
        # Compile results - with extra care for what we return
        return jsonify({
            'index_name': search_engine.client.index,
            'has_mapping': bool(mapping),
            'sample_document_available': bool(sample_result.get('hits', {}).get('hits')),
            'newton_in_text_count': text_results.get('hits', {}).get('total', {}).get('value', 0),
            'newton_in_text_sample_count': len(text_results.get('hits', {}).get('hits', [])),
            'direct_author_query_count': direct_results.get('hits', {}).get('total', {}).get('value', 0),
            'direct_author_query_sample_count': len(direct_results.get('hits', {}).get('hits', [])),
            'exists_authors_count': exists_results.get('hits', {}).get('total', {}).get('value', 0),
            'sample_with_authors': sample_with_authors is not None,
            
            # Include simplified versions of key data
            'author_structure': sample_with_authors.get('bib_metadata', {}).get('authors', []) if sample_with_authors else None,
            'first_hit_with_newton': [{'filename': hit.get('_source', {}).get('filename'), 
                                      'authors': hit.get('_source', {}).get('bib_metadata', {}).get('authors')}
                                     for hit in text_results.get('hits', {}).get('hits', [])[:1]]
        })
        
    except Exception as e:
        logger.error(f"Index debug error: {str(e)}")
        return jsonify({"error": str(e), "error_type": type(e).__name__}), 500
    
@bp.route('/field-analysis', methods=['GET'])
def field_analysis():
    """Analyze which fields are searchable in the Elasticsearch index"""
    try:
        # Get the complete mapping for the index
        mapping_response = search_engine.client.es.indices.get_mapping(index=search_engine.client.index)
        
        # Extract mapping in a way that handles ES response objects
        mapping = {}
        if hasattr(mapping_response, 'body'):
            mapping = mapping_response.body
        else:
            mapping = dict(mapping_response)
            
        # Extract field information
        index_name = search_engine.client.index
        field_info = {}
        
        # Navigate through the mapping structure to find fields
        if index_name in mapping:
            mappings = mapping[index_name].get('mappings', {})
            properties = mappings.get('properties', {})
            
            # Recursively extract field info
            def extract_fields(props, prefix=''):
                fields = {}
                for field_name, field_config in props.items():
                    full_path = f"{prefix}{field_name}"
                    
                    # Check if this is a field or an object with properties
                    if 'properties' in field_config:
                        # It's an object or nested type
                        field_type = field_config.get('type', 'object')
                        fields[full_path] = {
                            'type': field_type,
                            'searchable': field_type != 'nested',  # Nested fields need special handling
                            'has_subfields': True
                        }
                        
                        # Process sub-fields
                        sub_fields = extract_fields(field_config['properties'], f"{full_path}.")
                        fields.update(sub_fields)
                    else:
                        # It's a regular field
                        field_type = field_config.get('type', 'unknown')
                        is_indexed = field_config.get('index', True)  # Default is True in ES
                        analyzer = field_config.get('analyzer', None)
                        
                        fields[full_path] = {
                            'type': field_type,
                            'searchable': is_indexed and field_type not in ('binary', 'geo_point', 'geo_shape'),
                            'analyzer': analyzer,
                            'has_keyword': 'fields' in field_config and 'keyword' in field_config['fields']
                        }
                        
                        # Check for sub-fields like keyword
                        if 'fields' in field_config:
                            for subfield_name, subfield_config in field_config['fields'].items():
                                sub_path = f"{full_path}.{subfield_name}"
                                sub_type = subfield_config.get('type', 'unknown')
                                sub_indexed = subfield_config.get('index', True)
                                
                                fields[sub_path] = {
                                    'type': sub_type,
                                    'searchable': sub_indexed,
                                    'analyzer': subfield_config.get('analyzer', None)
                                }
                
                return fields
            
            field_info = extract_fields(properties)
        
        # Now let's test some key fields with small queries
        test_fields = [
            'text',
            'filename',
            'bib_metadata.authors.name',
            'bib_metadata.titles.text',
            'language_metadata.primary_language'
        ]
        
        field_tests = {}
        for field in test_fields:
            # Skip fields not in the mapping
            if field not in field_info and not any(f.startswith(f"{field}.") for f in field_info):
                field_tests[field] = {
                    'exists_in_mapping': False,
                    'searchable': False,
                    'test_query_count': 0
                }
                continue
                
            # Create a simple term query for this field
            test_query = {
                "size": 0,
                "query": {
                    "match_all": {}  # Start with match_all to check if field exists
                },
                "aggs": {
                    "field_values": {
                        "terms": {
                            "field": f"{field}.keyword" if field_info.get(field, {}).get('has_keyword', False) else field,
                            "size": 5
                        }
                    }
                }
            }
            
            try:
                # Try to execute the query
                test_result = search_engine.client.search(test_query)
                
                # Check if we got any values
                values = []
                if 'aggregations' in test_result and 'field_values' in test_result['aggregations']:
                    buckets = test_result['aggregations']['field_values'].get('buckets', [])
                    values = [bucket['key'] for bucket in buckets]
                
                # Now try a real search with the first value if we have any
                search_count = 0
                if values:
                    search_query = {
                        "size": 0,
                        "query": {
                            "match": {
                                field: values[0]
                            }
                        }
                    }
                    
                    search_result = search_engine.client.search(search_query)
                    if 'hits' in search_result and 'total' in search_result['hits']:
                        total = search_result['hits']['total']
                        if isinstance(total, dict):
                            search_count = total.get('value', 0)
                        else:
                            search_count = total
                
                field_tests[field] = {
                    'exists_in_mapping': True,
                    'searchable': search_count > 0,
                    'sample_values': values,
                    'test_query_count': search_count
                }
            except Exception as e:
                field_tests[field] = {
                    'exists_in_mapping': True,
                    'searchable': False,
                    'error': str(e)
                }
        
        # Return the analysis
        return jsonify({
            'index_name': index_name,
            'field_count': len(field_info),
            'nested_fields': [f for f, info in field_info.items() if info.get('type') == 'nested'],
            'text_fields': [f for f, info in field_info.items() if info.get('type') == 'text'],
            'keyword_fields': [f for f, info in field_info.items() if info.get('type') == 'keyword'],
            'field_tests': field_tests
        })
        
    except Exception as e:
        logger.error(f"Field analysis error: {str(e)}")
        return jsonify({"error": str(e), "error_type": type(e).__name__}), 500
    
@bp.route('/debug/minimal-test', methods=['GET'])
def debug_minimal_test():
    """Minimal test to identify where the match index access fails"""
    try:
        # Create client specifically for the match index
        client = ElasticsearchClient(index_type=None)  # This should use the match index
        
        # Log the exact index name being used
        index_name = client.index
        
        # Step 1: Just check if the connection and client are working
        connection_result = {"connection_ok": client.ping(), "index_name": index_name}
        
        # Step 2: Try a simple existence check for the index
        index_exists = client.es.indices.exists(index=index_name)
        exists_result = {"index_exists": bool(index_exists)}
        
        # Step 3: Try the simplest possible query 
        count_query = {"query": {"match_all": {}}, "size": 0}
        count_result = client.search(count_query)
        doc_count = count_result.get('hits', {}).get('total', {}).get('value', 0) if count_result else 0
        
        # Return all diagnostic information
        return jsonify({
            "stage1_connection": connection_result,
            "stage2_index_exists": exists_result,
            "stage3_document_count": doc_count,
            "config": {
                "host": ES_CONFIG['host'],
                "port": ES_CONFIG['port'],
                "index": ES_CONFIG['index'],
                "basic_index": ES_CONFIG['basic_index']
            }
        })
    except Exception as e:
        # Return the exact exception with line number and full traceback
        import traceback
        return jsonify({
            "error": str(e),
            "error_type": type(e).__name__,
            "traceback": traceback.format_exc()
        }), 500
        
@bp.route('/debug/search-execution', methods=['GET'])
def debug_search_execution():
    """Step-by-step execution of the search process to find where it fails"""
    import traceback
    results = {
        "steps": {}
    }
    
    try:
        # Step 1: Initialize client
        results["steps"]["1_create_client"] = "Starting"
        client = ElasticsearchClient(index_type=None)  # Match index
        results["steps"]["1_create_client"] = "Success"
        
        # Step 2: Build a simple query
        results["steps"]["2_build_query"] = "Starting"
        query = {
            "query": {"match_all": {}},
            "size": 10,  # Small size for testing
            "_source": True  # Request full document
        }
        results["steps"]["2_build_query"] = "Success"
        
        # Step 3: Execute search
        results["steps"]["3_execute_search"] = "Starting"
        search_result = client.search(query)
        results["steps"]["3_execute_search"] = "Success"
        
        # Step 4: Extract hits
        results["steps"]["4_extract_hits"] = "Starting"
        hits = search_result.get('hits', {}).get('hits', [])
        results["steps"]["4_extract_hits"] = f"Success - found {len(hits)} documents"
        
        # Step 5: Extract document fields
        results["steps"]["5_extract_fields"] = "Starting"
        sample_docs = []
        for hit in hits[:2]:  # Just look at 2 docs max
            source = hit.get('_source', {})
            
            # Check for key fields to understand structure
            doc_info = {
                "has_text": "text" in source,
                "has_bib_metadata": "bib_metadata" in source,
                "has_language_metadata": "language_metadata" in source,
                "top_level_fields": list(source.keys())[:10],  # First 10 fields
                "available_title": None,
                "available_author": None
            }
            
            # Try to extract title using different paths
            if "bib_metadata" in source and "titles" in source["bib_metadata"]:
                titles = source["bib_metadata"]["titles"]
                if isinstance(titles, list) and titles and "text" in titles[0]:
                    doc_info["available_title"] = titles[0]["text"]
            
            # Try to extract author using different paths
            if "bib_metadata" in source and "authors" in source["bib_metadata"]:
                authors = source["bib_metadata"]["authors"]
                if isinstance(authors, list) and authors and "name" in authors[0]:
                    doc_info["available_author"] = authors[0]["name"]
            
            sample_docs.append(doc_info)
        
        results["steps"]["5_extract_fields"] = "Success"
        results["sample_docs"] = sample_docs
        
        # Return full diagnostics
        return jsonify(results)
    except Exception as e:
        # Capture which step failed
        results["error"] = {
            "message": str(e),
            "type": type(e).__name__,
            "traceback": traceback.format_exc()
        }
        return jsonify(results), 500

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
        processed_results = search_engine.process_results(full_results)
        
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