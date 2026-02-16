# metadata_helpers.py
import re
from datetime import datetime

def build_metadata_search_query(query_text, filters, page, size, sort_field, sort_order):
    """Build comprehensive ES query for metadata search - updated to match actual index structure"""
    
    # Calculate offset
    from_offset = (page - 1) * size
    
    # Base query structure
    query = {
        "size": size,
        "from": from_offset,
        "query": {"bool": {"must": [], "filter": []}},
        "sort": [],
        "_source": {
            "excludes": ["content"]  # Exclude large content field for performance
        }
    }
    
    # Text search across ACTUAL fields (matching your Search mode)
    if query_text:
        multi_match = {
            "multi_match": {
                "query": query_text,
                "fields": [
                    "content^1.0",             # Full text content
                    "titles.text^2.0",         # Boost titles (nested)
                    "authors.name^1.5",        # Boost authors (nested)
                    "filename^0.5",            # Filename
                    "languages.text^0.7"       # Languages (nested)
                ],
                "type": "best_fields",
                "fuzziness": "AUTO",
                "prefix_length": 1,
                "max_expansions": 50,
                "tie_breaker": 0.3
            }
        }
        query["query"]["bool"]["must"].append(multi_match)
    else:
        query["query"]["bool"]["must"].append({"match_all": {}})
    
    # Apply filters using ACTUAL field structure
    for filter_field, filter_value in filters.items():
        if filter_field == 'date_range':
            # Handle date range filtering
            date_filter = build_date_range_filter(filter_value)
            if date_filter:
                query["query"]["bool"]["filter"].append(date_filter)
        elif filter_field == 'authors':
            # Handle nested author filtering
            query["query"]["bool"]["filter"].append({
                "nested": {
                    "path": "authors",
                    "query": {"match": {"authors.name": filter_value}}
                }
            })
        elif filter_field == 'languages':
            # Handle nested language filtering
            query["query"]["bool"]["filter"].append({
                "nested": {
                    "path": "languages", 
                    "query": {"term": {"languages.text": filter_value}}
                }
            })
        elif filter_field == 'titles':
            # Handle nested title filtering
            query["query"]["bool"]["filter"].append({
                "nested": {
                    "path": "titles",
                    "query": {"match": {"titles.text": filter_value}}
                }
            })
        elif filter_field == 'filename':
            # Handle filename filtering
            query["query"]["bool"]["filter"].append({
                "wildcard": {
                    "filename": {
                        "value": f"*{filter_value.lower()}*",
                        "case_insensitive": True
                    }
                }
            })
        else:
            # Handle other potential filters
            if filter_field in ['format', 'original_data_source']:
                keyword_field = get_keyword_field(filter_field)
                query["query"]["bool"]["filter"].append({
                    "term": {keyword_field: filter_value}
                })
    
    # FIXED: Robust sorting with fallback options
    if sort_field:
        sort_config = get_robust_sort_config(sort_field, sort_order)
        if sort_config:
            query["sort"].append(sort_config)
    else:
        # Default sort by relevance if search query, filename if no query
        if not query_text:
            # Try different filename field options
            default_sort = get_robust_sort_config('filename', 'asc')
            if default_sort:
                query["sort"].append(default_sort)
    
    return query

def get_robust_sort_config(sort_field, sort_order):
    """
    Create sort configuration that tries multiple field variations
    Returns the first valid sort config, or None if none work
    """
    
    # Define field variations to try for each sort field
    field_variations = {
        'author': [
            "authors.name.keyword",     # Nested with keyword
            "authors.name",             # Nested without keyword  
            "author.keyword",           # Non-nested with keyword
            "author",                   # Non-nested without keyword
            "_score"                    # Fallback to relevance
        ],
        'title': [
            "titles.text.keyword",      # Nested with keyword
            "titles.text",              # Nested without keyword
            "title.keyword",            # Non-nested with keyword
            "title",                    # Non-nested without keyword
            "_score"                    # Fallback to relevance
        ],
        'filename': [
            "filename.keyword",         # With keyword subfield
            "filename",                 # Without keyword subfield
            "path.keyword",             # Alternative field name
            "path",                     # Alternative without keyword
            "_score"                    # Fallback to relevance
        ],
        'date': [
            "date.year",                # Year subfield
            "date",                     # Direct date field
            "year",                     # Alternative field name
            "_score"                    # Fallback to relevance
        ]
    }
    
    # Get the field variations for this sort field
    fields_to_try = field_variations.get(sort_field, [sort_field, "_score"])
    
    # Try each field variation
    for field_name in fields_to_try:
        try:
            if field_name == "_score":
                # Special case for relevance scoring
                return {"_score": {"order": sort_order}}
            elif field_name.startswith("authors."):
                # Nested author field
                return {
                    field_name: {
                        "order": sort_order,
                        "nested": {"path": "authors"},
                        "missing": "_last"
                    }
                }
            elif field_name.startswith("titles."):
                # Nested title field
                return {
                    field_name: {
                        "order": sort_order,
                        "nested": {"path": "titles"},
                        "missing": "_last"
                    }
                }
            else:
                # Regular field
                return {
                    field_name: {
                        "order": sort_order,
                        "missing": "_last"
                    }
                }
        except Exception:
            continue
    
    # If all field variations fail, return None
    return None

def build_browse_all_query(page, size, sort_field, sort_order):
    """Build query for browsing all documents with pagination"""
    
    from_offset = (page - 1) * size
    
    # Simple query without collapse for now - we'll add it back once we know the field structure
    query = {
        "query": {"match_all": {}},
        "size": size,
        "from": from_offset,
        "track_total_hits": True,
        "_source": {
            "includes": ["filename", "path", "titles", "authors", "date", "languages", "stats"],
            "excludes": ["content"]
        },
        "timeout": "30s"
    }
    
    # Add robust sorting
    sort_config = get_robust_sort_config(sort_field, sort_order)
    if sort_config:
        query["sort"] = [sort_config]
    else:
        # Fallback to basic sort by score
        query["sort"] = [{"_score": {"order": "desc"}}]
    
    return query

def get_keyword_field(field):
    """Map display fields to their keyword equivalents - with fallbacks"""
    keyword_mappings = {
        'format': ['format.keyword', 'format'],
        'original_data_source': ['original_data_source.keyword', 'original_data_source'],
        'filename': ['filename.keyword', 'filename'],
        'path': ['path.keyword', 'path']
    }
    
    # Return the first option for now, but this could be enhanced
    # to actually test which field exists
    options = keyword_mappings.get(field, [field])
    return options[0]

def build_date_range_filter(date_range_value):
    """Build date range filter for Elasticsearch query"""
    try:
        # Handle different date range formats
        if isinstance(date_range_value, str):
            # Parse formats like "1500-1600" or "1500"
            if '-' in date_range_value and not date_range_value.startswith('-'):
                start_year, end_year = date_range_value.split('-', 1)
                start_year = int(start_year.strip())
                end_year = int(end_year.strip())
            else:
                # Single year
                start_year = end_year = int(date_range_value.strip())
        elif isinstance(date_range_value, dict):
            # Handle format like {"start": 1500, "end": 1600}
            start_year = date_range_value.get('start')
            end_year = date_range_value.get('end')
        else:
            return None
            
        # Build the range query - try different date field structures
        range_filter = {
            "bool": {
                "should": [
                    # Try date.year field
                    {
                        "range": {
                            "date.year": {}
                        }
                    },
                    # Try direct date field
                    {
                        "range": {
                            "date": {}
                        }
                    },
                    # Try year field
                    {
                        "range": {
                            "year": {}
                        }
                    }
                ]
            }
        }
        
        # Add the actual range values
        if start_year:
            range_filter["bool"]["should"][0]["range"]["date.year"]["gte"] = start_year
            range_filter["bool"]["should"][1]["range"]["date"]["gte"] = start_year
            range_filter["bool"]["should"][2]["range"]["year"]["gte"] = start_year
        if end_year:
            range_filter["bool"]["should"][0]["range"]["date.year"]["lte"] = end_year
            range_filter["bool"]["should"][1]["range"]["date"]["lte"] = end_year
            range_filter["bool"]["should"][2]["range"]["year"]["lte"] = end_year
            
        return range_filter
        
    except (ValueError, AttributeError):
        # Invalid date format, skip filter
        return None
    
# Helper functions to extract metadata (similar to Search mode)
def extract_title(self, source):
        """Extract title efficiently"""
        if 'titles' in source and isinstance(source['titles'], list) and source['titles']:
            title_obj = source['titles'][0]
            if isinstance(title_obj, dict):
                return title_obj.get('text', 'Untitled')
        return "Untitled"
    
def extract_author(self, source):
    """Extract author efficiently"""
    if 'authors' in source and isinstance(source['authors'], list) and source['authors']:
        author_obj = source['authors'][0]
        if isinstance(author_obj, dict):
            return author_obj.get('name', 'Unknown')
    return "Unknown"

def extract_language(self, source):
    """Extract language efficiently"""
    if 'languages' in source and isinstance(source['languages'], list) and source['languages']:
        language_obj = source['languages'][0]
        if isinstance(language_obj, dict):
            return language_obj.get('text', 'Unknown')
    return "Unknown"

def extract_date(source):
    """Extract date from source document"""
    date_value = source.get('date', 'Unknown')
    if isinstance(date_value, dict):
        return date_value.get('year', date_value.get('text', 'Unknown'))
    return str(date_value)