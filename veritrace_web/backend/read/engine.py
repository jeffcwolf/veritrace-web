"""
engine.py - General functions for the Read mode
"""
from veritrace_web.backend.database.es_client import ElasticsearchClient

def search_documents(query, size=20):
    """
    Search for documents by author in Elasticsearch using nested queries
    """
    try:
        # Create ES client using existing infrastructure
        es_client = ElasticsearchClient(index_type='basic_index')
        
        # More precise query with higher minimum_should_match
        search_query = {
            "query": {
                "nested": {
                    "path": "authors",
                    "query": {
                        "bool": {
                            "must": [
                                {
                                    "match": {
                                        "authors.name": {
                                            "query": query,
                                            "fuzziness": 0,  # No fuzziness for exact matches
                                            "operator": "and",  # All terms must match
                                            "minimum_should_match": "80%"  # At least 80% of terms must match
                                        }
                                    }
                                }
                            ]
                        }
                    },
                    "inner_hits": {
                        "size": 1
                    }
                }
            },
            "size": size,
            "timeout": "10s"
        }
        
        print(f"DEBUG: Executing nested search query: {search_query}")
        
        # Execute search using existing client
        result = es_client.search(search_query)
        
        # Format results
        documents = []
        if 'hits' in result and 'hits' in result['hits']:
            for hit in result['hits']['hits']:
                source = hit['_source']
                
                # Extract title from nested titles field
                title = ""
                if 'titles' in source and isinstance(source['titles'], list) and len(source['titles']) > 0:
                    title = source['titles'][0].get('text', '')
                
                # Extract author from nested authors field
                author = ""
                if 'authors' in source and isinstance(source['authors'], list) and len(source['authors']) > 0:
                    author = source['authors'][0].get('name', '')
                
                # Extract language from nested languages field
                language = ""
                if 'languages' in source and isinstance(source['languages'], list) and len(source['languages']) > 0:
                    language = source['languages'][0].get('text', '')
                
                # For testing, let's also create a manifest URL based on filename
                filename = source.get('filename', '')
                manifest_url = f"/static/manifests/{filename}.json"
                
                doc = {
                    "id": hit["_id"],
                    "title": title,
                    "author": author,
                    "language": language,
                    "date": source.get("date", ""),
                    "manifestUrl": manifest_url
                }
                
                documents.append(doc)
        
        total = result['hits']['total']['value'] if 'hits' in result and 'total' in result['hits'] else 0
        
        return {
            "documents": documents, 
            "total": total
        }
    
    except Exception as e:
        print(f"Error searching documents: {str(e)}")
        return {"documents": [], "total": 0, "error": str(e)}

def get_author_name_suggestions(prefix, max_suggestions=10):
    """
    Get author name suggestions for autocomplete
    
    Args:
        prefix (str): The prefix to search for
        max_suggestions (int): Maximum number of suggestions to return
        
    Returns:
        list: List of author name suggestions
    """
    try:
        es_client = ElasticsearchClient(index_type='basic_index')
        
        # Use a prefix query on author names
        query = {
            "size": 0,  # We don't want documents, just the aggregation
            "query": {
                "nested": {
                    "path": "authors",
                    "query": {
                        "prefix": {
                            "authors.name": prefix.lower()
                        }
                    }
                }
            },
            "aggs": {
                "authors": {
                    "nested": {
                        "path": "authors"
                    },
                    "aggs": {
                        "names": {
                            "terms": {
                                "field": "authors.name.keyword",
                                "size": max_suggestions,
                                "include": f"{prefix}.*"
                            }
                        }
                    }
                }
            }
        }
        
        result = es_client.search(query)
        
        suggestions = []
        if 'aggregations' in result and 'authors' in result['aggregations']:
            buckets = result['aggregations']['authors']['names']['buckets']
            suggestions = [bucket['key'] for bucket in buckets]
        
        return suggestions
    
    except Exception as e:
        print(f"Error getting author suggestions: {str(e)}")
        return []

def get_document_by_id(document_id):
    """
    Get a document by its ID
    
    Args:
        document_id (str): Document ID
        
    Returns:
        dict: Document details
    """
    try:
        # Create ES client using existing infrastructure
        es_client = ElasticsearchClient(index_type='basic_index')
        
        # Get document by ID
        query = {
            "query": {
                "ids": {
                    "values": [document_id]
                }
            }
        }
        
        result = es_client.search(query)
        
        if 'hits' in result and 'hits' in result['hits'] and len(result['hits']['hits']) > 0:
            hit = result['hits']['hits'][0]
            source = hit['_source']
            
            # Extract data from source, handling different field naming conventions
            return {
                "id": hit["_id"],
                "title": source.get("title", source.get("titles", "")),
                "author": source.get("author", source.get("authors", "")),
                "language": source.get("language", source.get("languages", "")),
                "date": source.get("date", ""),
                "manifestUrl": source.get("manifestUrl", source.get("manifest_url", ""))
            }
        else:
            return None
    
    except Exception as e:
        print(f"Error getting document {document_id}: {str(e)}")
        return None

def get_filter_options():
    """
    Get available filter options for documents
    
    Returns:
        dict: Filter options including languages, dates, and authors
    """
    try:
        # Create ES client using existing infrastructure
        es_client = ElasticsearchClient(index_type='basic_index')
        
        # Get unique languages
        language_query = {
            "size": 0,
            "aggs": {
                "languages": {
                    "terms": {
                        "field": "language.keyword", 
                        "size": 50
                    }
                }
            }
        }
        
        language_result = es_client.search(language_query)
        languages = []
        
        if 'aggregations' in language_result and 'languages' in language_result['aggregations']:
            languages = [bucket["key"] for bucket in language_result['aggregations']['languages']['buckets']]
        
        # Get unique date ranges
        date_query = {
            "size": 0,
            "aggs": {
                "dates": {
                    "terms": {
                        "field": "date.keyword", 
                        "size": 50
                    }
                }
            }
        }
        
        date_result = es_client.search(date_query)
        dates = []
        
        if 'aggregations' in date_result and 'dates' in date_result['aggregations']:
            dates = [bucket["key"] for bucket in date_result['aggregations']['dates']['buckets']]
        
        # Get unique authors
        author_query = {
            "size": 0,
            "aggs": {
                "authors": {
                    "terms": {
                        "field": "author.keyword", 
                        "size": 50
                    }
                }
            }
        }
        
        author_result = es_client.search(author_query)
        authors = []
        
        if 'aggregations' in author_result and 'authors' in author_result['aggregations']:
            authors = [bucket["key"] for bucket in author_result['aggregations']['authors']['buckets']]
        
        return {
            "languages": languages,
            "dates": dates,
            "authors": authors
        }
    
    except Exception as e:
        print(f"Error getting filter options: {str(e)}")
        return {
            "languages": [],
            "dates": [],
            "authors": []
        }