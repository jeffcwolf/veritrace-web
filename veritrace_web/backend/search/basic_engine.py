from veritrace_web.backend.database.es_client import ElasticsearchClient
from veritrace_web.backend.backend_config import logger, SEARCH_CONFIG, ES_CONFIG
import re
import time
import json
from typing import Dict, Any, List, Optional

class OptimizedSearchEngine:
    def __init__(self, index_type=None):
        self.client = ElasticsearchClient(index_type='basic_index')
        self.query_cache = {}  # Simple in-memory query cache
        
        # STANDARDIZED SCORING CONFIGURATION
        
        # Base field importance (these stay consistent across all query types)
        self.field_boosts = {
            "content": 1.0,
            "titles.text": 2.0,      # Titles are 2x more important
            "authors.name": 1.5,     # Authors are 1.5x more important  
            "date": 0.8,
            "languages.text": 0.7,
            "filename": 0.5
        }
        
        # Query pattern bonuses (applied consistently)
        self.pattern_boosts = {
            "exact_match": 2.0,      # Exact phrase matches get 2x bonus
            "near_match": 1.3,       # Near matches (slop 1-3) get 1.3x bonus
            "fuzzy_match": 0.9,      # Fuzzy matches get slight penalty
            "partial_match": 0.7     # Partial word matches get lower score
        }
        
        # Consistency factor for dis_max queries
        self.tie_breaker = 0.3
        
        # Default source fields to include
        self.default_source_fields = [
            "filename", "titles", "authors", 
            "date", "languages", "stats"
        ]
        
    def _create_standardized_field_query(self, field_path, query_text, query_type="standard"):
        """
        Create a standardized query component for any field with consistent scoring
        """
        base_boost = self.field_boosts.get(field_path, 1.0)
        
        # Choose query structure based on field and requirements
        if query_type == "exact":
            return {
                "match_phrase": {
                    field_path: {
                        "query": query_text,
                        "slop": 0,
                        "boost": base_boost * self.pattern_boosts["exact_match"]
                    }
                }
            }
        elif query_type == "near":
            return {
                "match_phrase": {
                    field_path: {
                        "query": query_text,
                        "slop": 2,
                        "boost": base_boost * self.pattern_boosts["near_match"]
                    }
                }
            }
        elif query_type == "fuzzy":
            return {
                "match": {
                    field_path: {
                        "query": query_text,
                        "fuzziness": "AUTO",
                        "prefix_length": 1,
                        "max_expansions": 50,
                        "boost": base_boost * self.pattern_boosts["fuzzy_match"]
                    }
                }
            }
        else:  # standard
            return {
                "match": {
                    field_path: {
                        "query": query_text,
                        "boost": base_boost
                    }
                }
            }

    def _build_standardized_query_structure(self, query_components):
        """
        Build a standardized dis_max query structure for consistent scoring
        """
        return {
            "query": {
                "dis_max": {
                    "queries": query_components,
                    "tie_breaker": self.tie_breaker
                }
            },
            "preference": "_local",
            "request_cache": True,
            "timeout": "30s"
        }
    
        
    def build_query(self, query_string: str):
        """
        Intelligently build an optimized query based on query type detection
        """
        # Check for empty query - optimize by returning match_all directly
        if not query_string or query_string.isspace():
            return {
                "query": {"match_all": {}},
                "track_total_hits": True
            }
            
        # Check if the query is already in the query cache [DISABLE FOR TESTING]
        # if query_string in self.query_cache:
        #     return self.query_cache[query_string]
        
        # Detect query type and use appropriate specialized query structure
        # Check in order of specificity and complexity
        
        # 1. Check for field-specific search first (important)
        field_search_match = re.search(r'^(\w+):\s*(.+)$', query_string.strip())
        if field_search_match:
            field_name, search_value = field_search_match.groups()
            query = self._build_field_search_query(field_name.lower(), search_value.strip())
            
            # Add the highlighting and other standard configs that field search queries need
            query["highlight"] = self._get_highlight_config()
            query["track_total_hits"] = True
            
            if "_source" not in query:
                query["_source"] = {
                    "includes": self.default_source_fields,
                    "excludes": ["content"]
                }
            
            if "timeout" not in query:
                query["timeout"] = "30s"
            
            query["request_cache"] = True
            
            # Cache and return immediately for field searches
            self.query_cache[query_string] = query
            return query
        
        # 2. Quoted phrase search (exact phrase)
        elif query_string.startswith('"') and query_string.endswith('"'):
            phrase = query_string[1:-1].strip()
            query = self._build_phrase_query(phrase)
        
        # 3. Approximate phrase search (like: ~"phrase to match")
        elif query_string.startswith('~"') and query_string.endswith('"'):
            phrase = query_string[2:-1].strip()
            logger.info(f"Using CONSERVATIVE approximate phrase query for: '{phrase}'") 
            query = self._build_approximate_phrase_query_conservative(phrase)
            
        # 4. Proximity search
        elif re.search(r'"([^"]+)"\s*~\s*(\d+)', query_string):
            proximity_match = re.search(r'"([^"]+)"\s*~\s*(\d+)', query_string)
            phrase, distance = proximity_match.groups()
            query = self._build_proximity_query(phrase, int(distance))
            
        # 5. Fuzzy search (add this new section)
        elif re.search(r'(\w+)~(\d)?$', query_string):
            fuzzy_match = re.search(r'(\w+)~(\d)?$', query_string)
            term, fuzziness = fuzzy_match.groups()
            # If fuzziness is not specified, default to 2
            fuzziness = int(fuzziness) if fuzziness else 2
            query = self._build_fuzzy_query(term, fuzziness)
            
        # 6. Wildcard search
        elif '*' in query_string or '?' in query_string:
            query = self._build_wildcard_query(query_string)
            
        # 7. Boolean search
        elif any(op in query_string.upper() for op in [' AND ', ' OR ', ' NOT ']):
            query = self._build_boolean_query(query_string)
            
        # 8. Single term (no spaces)
        elif ' ' not in query_string:
            query = self._build_single_term_query(query_string)
            
        # 9. Default multi-term
        else:
            query = self._build_multi_term_query(query_string)
        
        # Add highlighting configuration - with query placeholder replacement
        highlight_config = self._get_highlight_config()
        
        # Replace the _QUERY_ placeholder with appropriate highlight query based on query type
        query_type = self._determine_query_type(query_string)
        
        if "fields" in highlight_config and "content" in highlight_config["fields"]:
            if "highlight_query" in highlight_config["fields"]["content"]:
                # Modify highlight query based on query type
                if query_type == "phrase":
                    # For exact phrase queries, only highlight the exact phrase with zero slop
                    phrase = query_string.strip('"')
                    highlight_config["fields"]["content"]["highlight_query"] = {
                        "match_phrase": {
                            "content": {
                                "query": phrase,
                                "slop": 0  # Force exact phrase matching in highlights
                            }
                        }
                    }
                elif query_type == "approximate_phrase":
                    # For approximate phrase queries, extract the phrase without the leading ~
                    phrase = query_string[2:-1].strip()
                    terms = phrase.split()
                    term_count = len(terms)
                    
                    # Use consistent slop values with your search query
                    if term_count <= 2:
                        tight_slop = 1
                        moderate_slop = 2
                    elif term_count <= 4:
                        tight_slop = 1
                        moderate_slop = max(2, term_count // 3)
                    else:
                        tight_slop = 1
                        moderate_slop = max(3, term_count // 2)
                    
                    # Create highlighting that mirrors your search query structure
                    if hasattr(self, '_build_approximate_phrase_query_conservative'):
                        # If using conservative approach, use tight highlighting
                        highlight_config["fields"]["content"]["highlight_query"] = {
                            "dis_max": {
                                "queries": [
                                    # Exact phrase (highest priority for highlighting)
                                    {
                                        "match_phrase": {
                                            "content": {
                                                "query": phrase,
                                                "slop": 0
                                            }
                                        }
                                    },
                                    # Tight phrase matching
                                    {
                                        "match_phrase": {
                                            "content": {
                                                "query": phrase,
                                                "slop": tight_slop
                                            }
                                        }
                                    },
                                    # Moderate phrase matching
                                    {
                                        "match_phrase": {
                                            "content": {
                                                "query": phrase,
                                                "slop": moderate_slop
                                            }
                                        }
                                    },
                                    # OCR-tolerant matching (lowest priority)
                                    {
                                        "match": {
                                            "content": {
                                                "query": phrase,
                                                "operator": "and",
                                                "fuzziness": 1
                                            }
                                        }
                                    }
                                ],
                                "tie_breaker": 0.1
                            }
                        }
                    else:
                        # If using hierarchical approach, use more flexible highlighting
                        highlight_config["fields"]["content"]["highlight_query"] = {
                            "bool": {
                                "should": [
                                    # Exact phrase matching
                                    {
                                        "match_phrase": {
                                            "content": {
                                                "query": phrase,
                                                "slop": 0
                                            }
                                        }
                                    },
                                    # Near-exact phrase matching
                                    {
                                        "match_phrase": {
                                            "content": {
                                                "query": phrase,
                                                "slop": min(term_count // 2, 3)
                                            }
                                        }
                                    },
                                    # Moderate phrase matching
                                    {
                                        "match_phrase": {
                                            "content": {
                                                "query": phrase,
                                                "slop": min(term_count, 6)
                                            }
                                        }
                                    },
                                    # OCR-tolerant matching
                                    {
                                        "match": {
                                            "content": {
                                                "query": phrase,
                                                "fuzziness": "AUTO",
                                                "operator": "and"
                                            }
                                        }
                                    }
                                ]
                            }
                        }
                elif query_type == "proximity":
                    # For proximity queries, extract the phrase and use appropriate slop
                    match = re.search(r'"([^"]+)"\s*~\s*(\d+)', query_string)
                    if match:
                        phrase, distance = match.groups()
                        highlight_config["fields"]["content"]["highlight_query"] = {
                            "match_phrase": {
                                "content": {
                                    "query": phrase,
                                    "slop": int(distance)
                                }
                            }
                        }
                elif query_type == "fuzzy":
                    # For fuzzy queries, extract the term and use a match query for highlighting
                    match = re.search(r'(\w+)~(\d)?$', query_string)
                    if match:
                        term = match.group(1)
                        highlight_config["fields"]["content"]["highlight_query"] = {
                            "match": {
                                "content": {
                                    "query": term,
                                    "fuzziness": "auto"  # Use auto fuzziness for highlighting
                                }
                            }
                        }
                elif query_type == "boolean":
                    # For boolean queries, extract actual search terms, excluding operators
                    terms = []
                    parts = self._parse_boolean_query(query_string)
                    for term, operator in parts:
                        # Skip operators and NOT terms
                        if operator != "NOT" and term.upper() not in ["AND", "OR", "NOT"]:
                            # Remove quotes for phrase terms in boolean queries
                            if term.startswith('"') and term.endswith('"'):
                                term = term[1:-1]
                            # Extract phrase from proximity terms
                            elif re.search(r'"([^"]+)"\s*~\s*(\d+)', term):
                                prox_match = re.search(r'"([^"]+)"\s*~\s*(\d+)', term)
                                term = prox_match.group(1)
                            
                            terms.append(term)
                    
                    if terms:
                        highlight_config["fields"]["content"]["highlight_query"] = {
                            "bool": {
                                "should": [
                                    {"match_phrase": {"content": {"query": term}}} 
                                    for term in terms
                                ]
                            }
                        }
                elif query_type == "wildcard":
                    # For wildcard queries, create a more precise highlight query
                    # Extract the base term by removing wildcard characters
                    base_term = re.sub(r'[*?]', '', query_string).strip()
                    
                    if base_term:
                        # If there's a base term, use it for highlighting
                        highlight_config["fields"]["content"]["highlight_query"] = {
                            "wildcard": {
                                "content": {
                                    "value": query_string.lower(),
                                    "case_insensitive": True
                                }
                            }
                        }
                    else:
                        # If there's no base term (e.g., just * or ?), use a match_all
                        highlight_config["fields"]["content"]["highlight_query"] = {
                            "match_all": {}
                        }
                else:
                    # For other query types, use the default highlight query
                    highlight_query_str = json.dumps(highlight_config["fields"]["content"]["highlight_query"])
                    highlight_query_str = highlight_query_str.replace('"_QUERY_"', json.dumps(query_string))
                    highlight_config["fields"]["content"]["highlight_query"] = json.loads(highlight_query_str)
        
        query["highlight"] = highlight_config
        
        # Add track_total_hits
        query["track_total_hits"] = True
        
        # Add explicit source field filtering to reduce network traffic
        if "_source" not in query:
            query["_source"] = {
                "includes": self.default_source_fields,
                "excludes": ["content"]  # Exclude full content initially for performance
            }
        
        # Add timeout to all queries
        if "timeout" not in query:
            query["timeout"] = "30s"
        
        # Set request cache for better performance on repeated queries
        query["request_cache"] = True
            
        # Cache the query
        self.query_cache[query_string] = query
        
        return query
    
    def _build_single_term_query(self, term: str) -> Dict[str, Any]:
        """
        Optimized single term search with standardized scoring
        """
        # Build standardized field queries
        query_components = [
            # Standard matches in each field
            self._create_standardized_field_query("content", term, "standard"),
            
            # Nested field handling with same scoring logic
            {
                "nested": {
                    "path": "titles",
                    "query": self._create_standardized_field_query("titles.text", term, "standard"),
                    "score_mode": "max"
                }
            },
            {
                "nested": {
                    "path": "authors", 
                    "query": self._create_standardized_field_query("authors.name", term, "standard"),
                    "score_mode": "max"
                }
            },
            {
                "nested": {
                    "path": "languages",
                    "query": self._create_standardized_field_query("languages.text", term, "standard"),
                    "score_mode": "max"
                }
            },
            
            # Add fuzzy variants for OCR error tolerance
            self._create_standardized_field_query("content", term, "fuzzy"),
            {
                "nested": {
                    "path": "titles",
                    "query": self._create_standardized_field_query("titles.text", term, "fuzzy"),
                    "score_mode": "max"
                }
            },
            
            # Filename with exact term
            {
            "term": {
                "filename": {
                    "value": term,
                    "boost": self.field_boosts["filename"]
                    }
                }
            },
            # Additional wildcard for partial filename matches
            {
                "wildcard": {
                    "filename": {
                        "value": f"*{term.lower()}*",
                        "case_insensitive": True,
                        "boost": self.field_boosts["filename"] * 0.5  # Lower boost for partial
                    }
                }
            }
        ]
        
        return self._build_standardized_query_structure(query_components)

    def _build_field_search_query(self, field_name: str, search_value: str) -> Dict[str, Any]:
        """
        Build a query for searching within a specific field
        """
        logger.info(f"FIELD SEARCH DEBUG: field_name='{field_name}', search_value='{search_value}'")
        
        # Map user-friendly field names to actual field paths
        field_mapping = {
            'author': 'authors.name',
            'authors': 'authors.name', 
            'title': 'titles.text',
            'titles': 'titles.text',
            'language': 'languages.text',
            'languages': 'languages.text',
            'filename': 'filename',
            'file': 'filename',
            'date': 'date',
            'content': 'content'
        }
        
        # Check if field is supported
        if field_name not in field_mapping:
            # Fallback to regular search if field not recognized
            logger.warning(f"Unknown field '{field_name}', falling back to regular search")
            return self._build_single_term_query(search_value)
        
        actual_field = field_mapping[field_name]
        logger.info(f"FIELD SEARCH DEBUG: mapped to actual_field='{actual_field}'")
        
        # Determine if search_value has special syntax
        if search_value.startswith('"') and search_value.endswith('"'):
            logger.info("FIELD SEARCH DEBUG: Using phrase query")
            # Exact phrase search within field
            phrase = search_value[1:-1].strip()
            return self._build_field_phrase_query(actual_field, phrase)
        elif '*' in search_value or '?' in search_value:
            # Wildcard search within field  
            return self._build_field_wildcard_query(actual_field, search_value)
        elif search_value.endswith('~') or re.search(r'~\d+$', search_value):
            # Fuzzy search within field
            return self._build_field_fuzzy_query(actual_field, search_value)
        else:
            # Standard search within field
            logger.info("FIELD SEARCH DEBUG: Using standard query")
            query = self._build_field_standard_query(actual_field, search_value)
            
            # Log the actual query being generated
            logger.info(f"FIELD SEARCH DEBUG: Generated query: {json.dumps(query, indent=2)}")
            return query
    
    def _build_field_standard_query(self, field_path: str, search_value: str) -> Dict[str, Any]:
        """Build a standard search query for a specific field with field-specific matching rules"""
        
        logger.info(f"DEBUG _build_field_standard_query: field_path='{field_path}', search_value='{search_value}'")
        
        if field_path in ['authors.name', 'titles.text', 'languages.text']:
            # Handle nested fields
            path = field_path.split('.')[0]
            
            # FIELD-SPECIFIC MATCHING STRATEGIES
            
            if field_path == 'languages.text':
                # LANGUAGES: Case-insensitive using normalized matching
                search_value_lower = search_value.lower()
                
                return {
                    "query": {
                        "nested": {
                            "path": path,
                            "query": {
                                "bool": {
                                    "should": [
                                        # Match normalized value
                                        {
                                            "match": {
                                                field_path: {
                                                    "query": search_value_lower,
                                                    "operator": "and"
                                                }
                                            }
                                        },
                                        # Wildcard for true case-insensitive matching
                                        {
                                            "wildcard": {
                                                field_path: {
                                                    "value": search_value_lower,
                                                    "case_insensitive": True
                                                }
                                            }
                                        }
                                    ]
                                }
                            },
                            "score_mode": "max"
                        }
                    },
                    "preference": "_local",
                    "request_cache": True,
                    "timeout": "30s",
                    "track_total_hits": True
                }
                
            elif field_path == 'authors.name':
                # AUTHORS: Nearly exact matching with minimal OCR tolerance
                return {
                    "query": {
                        "nested": {
                            "path": path,
                            "query": {
                                "bool": {
                                    "should": [
                                        # Exact case-insensitive match (highest priority)
                                        {
                                            "term": {
                                                field_path: {
                                                    "value": search_value.lower(),
                                                    "boost": self.field_boosts.get(field_path, 1.0) * 20.0
                                                }
                                            }
                                        },
                                        # Match with NO fuzziness but with analysis
                                        {
                                            "match": {
                                                field_path: {
                                                    "query": search_value,
                                                    "operator": "and",
                                                    "fuzziness": "0",  # NO fuzziness
                                                    "boost": self.field_boosts.get(field_path, 1.0) * 10.0
                                                }
                                            }
                                        },
                                        # Very restrictive fuzzy match - only as last resort
                                        {
                                            "fuzzy": {
                                                field_path: {
                                                    "value": search_value.lower(),
                                                    "fuzziness": "1",
                                                    "prefix_length": 3,  # First 3 chars must match exactly
                                                    "transpositions": False,  # Don't allow transpositions
                                                    "boost": self.field_boosts.get(field_path, 1.0) * 0.1  # Very low boost
                                                }
                                            }
                                        }
                                    ],
                                    "minimum_should_match": 1
                                }
                            },
                            "score_mode": "max"
                        }
                    },
                    "preference": "_local",
                    "request_cache": True,
                    "timeout": "30s",
                    "track_total_hits": True
                }
                
            elif field_path == 'titles.text':
                # TITLES: More permissive fuzzy matching
                return {
                    "query": {
                        "nested": {
                            "path": path,
                            "query": {
                                "bool": {
                                    "should": [
                                        # Exact match (high priority)
                                        {
                                            "match": {
                                                field_path: {
                                                    "query": search_value,
                                                    "operator": "and",
                                                    "fuzziness": "0",
                                                    "boost": self.field_boosts.get(field_path, 1.0) * 5.0
                                                }
                                            }
                                        },
                                        # Fuzzy match for OCR and variations
                                        {
                                            "match": {
                                                field_path: {
                                                    "query": search_value,
                                                    "fuzziness": "AUTO",  # More permissive
                                                    "prefix_length": 1,
                                                    "max_expansions": 50,
                                                    "boost": self.field_boosts.get(field_path, 1.0)
                                                }
                                            }
                                        }
                                    ]
                                }
                            },
                            "score_mode": "max"
                        }
                    },
                    "preference": "_local",
                    "request_cache": True,
                    "timeout": "30s",
                    "track_total_hits": True
                }
        else:
            # Handle regular fields (content, filename, date)
            if field_path == 'date':
                # For dates, use exact matching only
                return {
                    "query": {
                        "term": {
                            field_path: {
                                "value": search_value,
                                "boost": self.field_boosts.get(field_path, 1.0)
                            }
                        }
                    },
                    "preference": "_local",
                    "request_cache": True,
                    "timeout": "30s",
                    "track_total_hits": True
                }
            elif field_path == 'filename':
                # For filenames, prefer exact matches but allow some fuzziness
                return {
                    "query": {
                        "bool": {
                            "should": [
                                # Exact term match (highest score)
                                {
                                    "term": {
                                        field_path: {
                                            "value": search_value,
                                            "boost": self.field_boosts.get(field_path, 1.0) * 3.0
                                        }
                                    }
                                },
                                # Wildcard match (medium score)
                                {
                                    "wildcard": {
                                        field_path: {
                                            "value": f"*{search_value.lower()}*",
                                            "case_insensitive": True,
                                            "boost": self.field_boosts.get(field_path, 1.0) * 1.5
                                        }
                                    }
                                },
                                # Fuzzy match (lowest score)
                                {
                                    "match": {
                                        field_path: {
                                            "query": search_value,
                                            "fuzziness": 1,
                                            "prefix_length": 2,
                                            "max_expansions": 20,
                                            "boost": self.field_boosts.get(field_path, 1.0) * 0.5
                                        }
                                    }
                                }
                            ]
                        }
                    },
                    "preference": "_local", 
                    "request_cache": True,
                    "timeout": "30s",
                    "track_total_hits": True
                }
            else:
                # For content, use more aggressive OCR tolerance
                return {
                    "query": {
                        "bool": {
                            "should": [
                                # Exact phrase match (highest score)
                                {
                                    "match_phrase": {
                                        field_path: {
                                            "query": search_value,
                                            "slop": 0,
                                            "boost": self.field_boosts.get(field_path, 1.0) * 2.0
                                        }
                                    }
                                },
                                # Fuzzy match (lower score)
                                {
                                    "match": {
                                        field_path: {
                                            "query": search_value,
                                            "fuzziness": "AUTO",
                                            "prefix_length": 1,
                                            "max_expansions": 50,
                                            "boost": self.field_boosts.get(field_path, 1.0) * 0.7
                                        }
                                    }
                                }
                            ]
                        }
                    },
                    "preference": "_local", 
                    "request_cache": True,
                    "timeout": "30s",
                    "track_total_hits": True
                }

    def _build_field_phrase_query(self, field_path: str, phrase: str) -> Dict[str, Any]:
        """Build an EXACT phrase query for a specific field - NO fuzziness allowed"""
        
        if field_path in ['authors.name', 'titles.text', 'languages.text']:
            path = field_path.split('.')[0]
            
            # For quoted field searches, we want EXACT matching only
            # This handles cases like author:"aratus" which should NOT match "aratuf"
            return {
                "query": {
                    "nested": {
                        "path": path,
                        "query": {
                            "match_phrase": {
                                field_path: {
                                    "query": phrase,
                                    "slop": 0,  # Exact phrase, no word reordering
                                    "boost": self.field_boosts.get(field_path, 1.0) * 2.0
                                }
                            }
                        },
                        "score_mode": "max"
                    }
                },
                "preference": "_local",
                "timeout": "30s",
                "track_total_hits": True
            }

    def _build_field_wildcard_query(self, field_path: str, pattern: str) -> Dict[str, Any]:
        """Build a wildcard query for a specific field"""
        
        if field_path in ['authors.name', 'titles.text', 'languages.text']:
            path = field_path.split('.')[0]
            return {
                "query": {
                    "nested": {
                        "path": path,
                        "query": {
                            "wildcard": {
                                field_path: {
                                    "value": pattern.lower(),
                                    "case_insensitive": True,
                                    "rewrite": "constant_score",
                                    "boost": self.field_boosts.get(field_path, 1.0)
                                }
                            }
                        },
                        "score_mode": "max"
                    }
                },
                "preference": "_local",
                "timeout": "45s",
                "track_total_hits": True
            }
        else:
            return {
                "query": {
                    "wildcard": {
                        field_path: {
                            "value": pattern.lower(),
                            "case_insensitive": True,
                            "rewrite": "constant_score",
                            "boost": self.field_boosts.get(field_path, 1.0)
                        }
                    }
                },
                "preference": "_local",
                "timeout": "45s",
                "track_total_hits": True
            }

    def _build_field_fuzzy_query(self, field_path: str, fuzzy_term: str) -> Dict[str, Any]:
        """Build a fuzzy query for a specific field"""
        
        # Extract fuzziness value
        if fuzzy_term.endswith('~'):
            term = fuzzy_term[:-1]
            fuzziness = 2
        else:
            match = re.search(r'(.+)~(\d+)$', fuzzy_term)
            if match:
                term, fuzz_val = match.groups()
                fuzziness = int(fuzz_val)
            else:
                term = fuzzy_term
                fuzziness = 2
        
        if field_path in ['authors.name', 'titles.text', 'languages.text']:
            path = field_path.split('.')[0]
            return {
                "query": {
                    "nested": {
                        "path": path,
                        "query": {
                            "fuzzy": {
                                field_path: {
                                    "value": term,
                                    "fuzziness": fuzziness,
                                    "prefix_length": 2,
                                    "max_expansions": 50,
                                    "transpositions": True,
                                    "boost": self.field_boosts.get(field_path, 1.0)
                                }
                            }
                        },
                        "score_mode": "max"
                    }
                },
                "preference": "_local",
                "timeout": "30s",
                "track_total_hits": True
            }
        else:
            return {
                "query": {
                    "fuzzy": {
                        field_path: {
                            "value": term,
                            "fuzziness": fuzziness,
                            "prefix_length": 2,
                            "max_expansions": 50,
                            "transpositions": True,
                            "boost": self.field_boosts.get(field_path, 1.0)
                        }
                    }
                },
                "preference": "_local",
                "timeout": "30s",
                "track_total_hits": True
            }
    
    def _build_phrase_query(self, phrase: str) -> Dict[str, Any]:
        """
        Strict exact phrase query with standardized scoring
        """
        query_components = [
            # Exact phrase matches get highest scores
            self._create_standardized_field_query("content", phrase, "exact"),
            {
                "nested": {
                    "path": "titles",
                    "query": self._create_standardized_field_query("titles.text", phrase, "exact"),
                    "score_mode": "max"
                }
            },
            {
                "nested": {
                    "path": "authors",
                    "query": self._create_standardized_field_query("authors.name", phrase, "exact"),
                    "score_mode": "max"
                }
            }
        ]
        
        return self._build_standardized_query_structure(query_components)
    
    def _build_proximity_query(self, phrase: str, distance: int) -> Dict[str, Any]:
        """
        Strict proximity query that only returns documents with the terms within the specified distance
        """
        return {
            "query": {
                "dis_max": {
                    "queries": [
                        # Proximity matching in content with exact specified slop
                        {"match_phrase": {
                            "content": {
                                "query": phrase,
                                "slop": distance,  # Use exact specified distance
                                "boost": self.field_boosts["content"] * 1.2
                            }
                        }},
                        # Proximity matching in titles with exact specified slop
                        {"nested": {
                            "path": "titles",
                            "query": {"match_phrase": {
                                "titles.text": {
                                    "query": phrase,
                                    "slop": distance,  # Use exact specified distance
                                    "boost": self.field_boosts["titles.text"] * 1.2
                                }
                            }},
                            "score_mode": "max"
                        }}
                    ],
                    "tie_breaker": 0.3
                }
            },
            "preference": "_local",
            "timeout": "45s"
        }
    
    def _build_fuzzy_query(self, term: str, fuzziness: int) -> Dict[str, Any]:
        """
        Build a query for fuzzy matching with specified fuzziness level
        """
        return {
            "query": {
                "dis_max": {
                    "queries": [
                        # Fuzzy matching in content
                        {"fuzzy": {
                            "content": {
                                "value": term,
                                "fuzziness": fuzziness,
                                "prefix_length": 2,  # Don't apply fuzziness to first n characters
                                "max_expansions": 50,  # Limit the number of terms to match
                                "transpositions": True,  # Count transposed characters as 1 change
                                "boost": self.field_boosts["content"]
                            }
                        }},
                        # Fuzzy matching in titles
                        {"nested": {
                            "path": "titles",
                            "query": {"fuzzy": {
                                "titles.text": {
                                    "value": term,
                                    "fuzziness": fuzziness,
                                    "prefix_length": 2,
                                    "max_expansions": 50,
                                    "transpositions": True,
                                    "boost": self.field_boosts["titles.text"]
                                }
                            }},
                            "score_mode": "max"
                        }},
                        # Fuzzy matching in authors
                        {"nested": {
                            "path": "authors",
                            "query": {"fuzzy": {
                                "authors.name": {
                                    "value": term,
                                    "fuzziness": fuzziness,
                                    "prefix_length": 1,
                                    "max_expansions": 50,
                                    "transpositions": True,
                                    "boost": self.field_boosts["authors.name"]
                                }
                            }},
                            "score_mode": "max"
                        }}
                    ],
                    "tie_breaker": 0.3
                }
            },
            "preference": "_local",
            "timeout": "30s",
            "request_cache": True
        }
    
    def _build_wildcard_query(self, pattern: str) -> Dict[str, Any]:
        """
        Optimized wildcard query with special handling for performance-intensive patterns
        """
        # Check for leading wildcard which is performance intensive
        has_leading_wildcard = pattern.startswith('*')
        
        # For leading wildcards, we can use a more efficient approach
        if has_leading_wildcard:
            # Extract the non-wildcard portion for more efficient query
            non_wildcard_part = pattern.replace('*', '').replace('?', '')
            
            return {
                "query": {
                    "bool": {
                        "should": [
                            # Use a match query on the extracted term for better performance
                            {"match": {
                                "content": {
                                    "query": non_wildcard_part,
                                    "operator": "and",
                                    "boost": 0.7  # Lower boost since this is less precise
                                }
                            }},
                            # Still include the wildcard but with lower cost
                            {"wildcard": {
                                "content": {
                                    "value": pattern.lower(),
                                    "case_insensitive": True,
                                    "rewrite": "constant_score",  # Critical for wildcard performance
                                    "boost": 1.0
                                }
                            }}
                        ],
                        "minimum_should_match": 1
                    }
                },
                "preference": "_local",
                "timeout": "45s"  # Longer timeout for wildcard searches
            }
        
        # For non-leading wildcards, use the optimized approach
        return {
            "query": {
                "dis_max": {
                    "queries": [
                        # Wildcard matching in content with performance optimization
                        {"wildcard": {
                            "content": {
                                "value": pattern.lower(),
                                "case_insensitive": True,
                                "rewrite": "constant_score"  # Critical for performance
                            }
                        }},
                        # Limit wildcard searches to most important fields
                        {"nested": {
                            "path": "titles",
                            "query": {"wildcard": {
                                "titles.text": {
                                    "value": pattern.lower(),
                                    "case_insensitive": True,
                                    "rewrite": "constant_score"
                                }
                            }},
                            "score_mode": "max"
                        }},
                        {"wildcard": {
                            "filename": {
                                "value": pattern.lower(),
                                "case_insensitive": True,
                                "rewrite": "constant_score"
                            }
                        }}
                    ],
                    "tie_breaker": 0.3
                }
            },
            "preference": "_local",
            "request_cache": True,  # Enable request caching
            "timeout": "45s"
        }
    
    def _build_approximate_phrase_query(self, phrase: str) -> Dict[str, Any]:
        """
        Build an improved approximate phrase query that better balances phrase structure
        with flexibility for OCR errors and multilingual content.
        """
        terms = phrase.split()
        term_count = len(terms)
        
        # Calculate dynamic parameters based on phrase length
        base_slop = min(term_count // 2, 3)  # More conservative base slop
        loose_slop = min(term_count, 8)      # Maximum slop for very loose matching
        wide_slop = term_count * 3           # Very wide window for partial phrase detection
        
        # Minimum phrase coverage requirements (more stringent)
        if term_count <= 2:
            min_phrase_terms = term_count  # All terms for short phrases
            min_phrase_percentage = "100%"
        elif term_count <= 4:
            min_phrase_terms = term_count - 1  # Allow missing 1 term
            min_phrase_percentage = "75%"
        elif term_count <= 6:
            min_phrase_terms = max(3, term_count - 2)  # Allow missing 2 terms
            min_phrase_percentage = "70%"
        else:
            min_phrase_terms = max(4, int(term_count * 0.6))  # Require 60% for long phrases
            min_phrase_percentage = "60%"
        
        # Create the hierarchical query structure
        query = {
            "query": {
                "bool": {
                    # CORE REQUIREMENT: Must have phrase-like structure
                    "must": [
                        {
                            "bool": {
                                "should": [
                                    # Exact phrase (highest priority)
                                    {
                                        "match_phrase": {
                                            "content": {
                                                "query": phrase,
                                                "slop": 0,
                                                "boost": 20.0
                                            }
                                        }
                                    },
                                    # Near-exact phrase with minimal slop
                                    {
                                        "match_phrase": {
                                            "content": {
                                                "query": phrase,
                                                "slop": base_slop,
                                                "boost": 15.0
                                            }
                                        }
                                    },
                                    # Phrase with moderate flexibility
                                    {
                                        "match_phrase": {
                                            "content": {
                                                "query": phrase,
                                                "slop": loose_slop,
                                                "boost": 10.0
                                            }
                                        }
                                    },
                                    # Partial phrase matching (for longer phrases)
                                    *self._create_partial_phrase_clauses(terms, min_phrase_terms),
                                    
                                    # OCR-tolerant phrase matching
                                    {
                                        "match": {
                                            "content": {
                                                "query": phrase,
                                                "operator": "and",
                                                "fuzziness": "AUTO",
                                                "prefix_length": 1,
                                                "max_expansions": 30,
                                                "boost": 5.0
                                            }
                                        }
                                    }
                                ],
                                "minimum_should_match": 1
                            }
                        }
                    ],
                    # ADDITIONAL SCORING: Boost documents with good phrase characteristics
                    "should": [
                        # Reward exact matches in titles
                        {
                            "nested": {
                                "path": "titles",
                                "query": {
                                    "match_phrase": {
                                        "titles.text": {
                                            "query": phrase,
                                            "slop": base_slop,
                                            "boost": 25.0
                                        }
                                    }
                                },
                                "score_mode": "max"
                            }
                        },
                        # Reward documents with multiple phrase-like occurrences
                        {
                            "match_phrase": {
                                "content": {
                                    "query": phrase,
                                    "slop": wide_slop,
                                    "boost": 3.0
                                }
                            }
                        },
                        # Slight boost for term density (but lower priority)
                        {
                            "match": {
                                "content": {
                                    "query": phrase,
                                    "operator": "or",
                                    "minimum_should_match": min_phrase_percentage,
                                    "boost": 1.0
                                }
                            }
                        }
                    ]
                }
            },
            "preference": "_local",
            "request_cache": True,
            "timeout": "120s",
            "track_total_hits": True
        }
        
        return query
    
    def _create_partial_phrase_clauses(self, terms: List[str], min_terms: int) -> List[Dict]:
        """
        Create phrase clauses for meaningful subsequences of the original phrase.
        This helps find documents where parts of the phrase appear together.
        """
        clauses = []
        
        # Only create partial phrases for longer queries
        if len(terms) < 4:
            return clauses
        
        # Create sliding windows of different sizes
        window_sizes = [
            min(len(terms) - 1, 5),  # Nearly full phrase
            min(len(terms) - 2, 4),  # Substantial portion
            max(3, min_terms)        # Minimum meaningful phrase
        ]
        
        for window_size in window_sizes:
            if window_size < 3:  # Don't create very short phrases
                continue
                
            # Create overlapping windows of this size
            for i in range(len(terms) - window_size + 1):
                subphrase = " ".join(terms[i:i + window_size])
                boost = 8.0 * (window_size / len(terms))  # Longer subphrases get higher boost
                
                clauses.append({
                    "match_phrase": {
                        "content": {
                            "query": subphrase,
                            "slop": min(2, window_size // 2),
                            "boost": boost
                        }
                    }
                })
        
        return clauses

    def _build_approximate_phrase_query_conservative(self, phrase: str) -> Dict[str, Any]:
        """
        Alternative conservative approach that prioritizes phrase structure over term coverage.
        Use this if the above approach is still too permissive.
        """
        logger.info(f"CONSERVATIVE PHRASE QUERY: Building query for '{phrase}'")
        terms = phrase.split()
        term_count = len(terms)
        
        # Very conservative slop calculations
        tight_slop = 1
        moderate_slop = max(2, term_count // 3) if term_count > 3 else 2
        loose_slop = max(3, term_count // 2) if term_count > 3 else 3
        
        logger.info(f"Conservative slop values: tight={tight_slop}, moderate={moderate_slop}, loose={loose_slop}")
        
        query = {
            "query": {
                "dis_max": {
                    "queries": [
                        # Exact phrase (highest score)
                        {
                            "match_phrase": {
                                "content": {
                                    "query": phrase,
                                    "slop": 0,
                                    "boost": 100.0
                                }
                            }
                        },
                        # Very tight phrase matching
                        {
                            "match_phrase": {
                                "content": {
                                    "query": phrase,
                                    "slop": tight_slop,
                                    "boost": 50.0
                                }
                            }
                        },
                        # Moderate phrase matching
                        {
                            "match_phrase": {
                                "content": {
                                    "query": phrase,
                                    "slop": moderate_slop,
                                    "boost": 25.0
                                }
                            }
                        },
                        # Loose phrase matching (only for longer phrases)
                        *([{
                            "match_phrase": {
                                "content": {
                                    "query": phrase,
                                    "slop": loose_slop,
                                    "boost": 10.0
                                }
                            }
                        }] if term_count > 3 else []),
                        
                        # OCR-tolerant matching (lowest score)
                        {
                            "bool": {
                                "must": [
                                    {
                                        "match": {
                                            "content": {
                                                "query": phrase,
                                                "operator": "and",
                                                "fuzziness": 1,
                                                "prefix_length": 2
                                            }
                                        }
                                    }
                                ],
                                "should": [
                                    {
                                        "match_phrase": {
                                            "content": {
                                                "query": phrase,
                                                "slop": loose_slop * 2
                                            }
                                        }
                                    }
                                ],
                                "boost": 5.0
                            }
                        }
                    ],
                    "tie_breaker": 0.1  # Lower tie breaker to favor the highest scoring clause
                }
            },
            "preference": "_local",
            "request_cache": True,
            "timeout": "120s",
            "track_total_hits": True
        }
        
        return query
    
    def _build_hybrid_approximate_phrase_query(self, phrase: str) -> Dict[str, Any]:
        """
        Hybrid approach inspired by Elasticsearch community best practices
        """
        terms = phrase.split()
        min_percentage = "70%" if len(terms) > 4 else "80%"
        
        return {
            "query": {
                "bool": {
                    "must": {
                        "match": {
                            "content": {
                                "query": phrase,
                                "minimum_should_match": min_percentage
                            }
                        }
                    },
                    "should": [
                        # Exact phrase gets highest boost
                        {
                            "match_phrase": {
                                "content": {
                                    "query": phrase,
                                    "slop": 0,
                                    "boost": 50.0
                                }
                            }
                        },
                        # Near phrase gets moderate boost
                        {
                            "match_phrase": {
                                "content": {
                                    "query": phrase,
                                    "slop": min(3, len(terms) // 2),
                                    "boost": 20.0
                                }
                            }
                        },
                        # Loose phrase gets small boost
                        {
                            "match_phrase": {
                                "content": {
                                    "query": phrase,
                                    "slop": min(6, len(terms)),
                                    "boost": 5.0
                                }
                            }
                        }
                    ]
                }
            }
        }

    # Additional helper method for testing phrase structure
    def _analyze_phrase_structure_in_results(self, highlights: List[str], phrase: str) -> Dict[str, Any]:
        """
        Analyze how well the highlights maintain phrase structure.
        Use this for debugging and tuning your approach.
        """
        terms = phrase.lower().split()
        analysis = {
            "total_highlights": len(highlights),
            "phrase_like_highlights": 0,
            "scattered_highlights": 0,
            "term_coverage": 0,
            "average_term_distance": 0
        }
        
        pre_tag = SEARCH_CONFIG['highlight_tags']['pre_tag']
        post_tag = SEARCH_CONFIG['highlight_tags']['post_tag']
        
        for highlight in highlights:
            # Remove HTML tags and analyze
            clean_text = highlight.replace(pre_tag, '').replace(post_tag, '').lower()
            
            # Check how many terms appear
            terms_found = sum(1 for term in terms if term in clean_text)
            analysis["term_coverage"] += terms_found
            
            # Check if terms appear close together (rough heuristic)
            if terms_found >= len(terms) * 0.7:  # At least 70% of terms
                # Find positions of terms
                positions = []
                for term in terms:
                    pos = clean_text.find(term)
                    if pos != -1:
                        positions.append(pos)
                
                if len(positions) > 1:
                    # Calculate average distance between consecutive term positions
                    distances = [positions[i+1] - positions[i] for i in range(len(positions)-1)]
                    avg_distance = sum(distances) / len(distances) if distances else 0
                    
                    # If average distance is reasonable, consider it phrase-like
                    if avg_distance < 50:  # Adjust threshold as needed
                        analysis["phrase_like_highlights"] += 1
                    else:
                        analysis["scattered_highlights"] += 1
                else:
                    analysis["phrase_like_highlights"] += 1
            else:
                analysis["scattered_highlights"] += 1
        
        return analysis
    
    
    
    def _build_boolean_query(self, query_string: str) -> Dict[str, Any]:
        """
        Optimized boolean query that uses filter context for better performance
        and properly handles boolean operators without including them as search terms
        """
        # Parse boolean operators
        query_parts = self._parse_boolean_query(query_string)
        
        bool_query = {
            "bool": {
                "must": [],
                "must_not": [],
                "should": [],
                "filter": []  # Use filter context for mandatory terms
            }
        }
        
        # Track if we have any "OR" clauses
        has_or_clause = False
        
        for term, operator in query_parts:
            # Skip if term is a boolean operator (should never happen with proper parsing)
            if term.upper() in ["AND", "OR", "NOT"]:
                continue
                    
            # Handle different term types
            if '"' in term and term.startswith('"') and term.endswith('"'):
                # Handle phrase terms in Boolean queries
                phrase = term[1:-1].strip()
                term_query = self._create_phrase_query_component(phrase)
            elif '"' in term and '~' in term and re.search(r'"([^"]+)"\s*~\s*(\d+)', term):
                # Handle proximity terms in Boolean queries
                match = re.search(r'"([^"]+)"\s*~\s*(\d+)', term)
                if match:
                    phrase, distance = match.groups()
                    term_query = self._create_proximity_query_component(phrase, int(distance))
                else:
                    # Fallback to regular term if regex fails
                    term_query = self._create_term_query_component(term)
            elif re.search(r'(\w+)~(\d)?$', term):
                # Handle fuzzy terms in Boolean queries
                term_query = self._create_fuzzy_query_component(term, None)
            elif '*' in term or '?' in term:
                # Handle wildcard terms in Boolean queries
                term_query = self._create_wildcard_query_component(term)
            else:
                # Handle regular terms
                term_query = self._create_term_query_component(term)
            
            if operator == "AND":
                # Use filter context for AND terms, which is much faster
                bool_query["bool"]["filter"].append(term_query)
            elif operator == "OR":
                bool_query["bool"]["should"].append(term_query)
                has_or_clause = True
            elif operator == "NOT":
                bool_query["bool"]["must_not"].append(term_query)
        
        # If we have OR clauses, ensure at least one matches
        if has_or_clause and not bool_query["bool"]["must"] and len(bool_query["bool"]["filter"]) == 0:
            bool_query["bool"]["minimum_should_match"] = 1
        
        return {
            "query": bool_query,
            "preference": "_local",
            "request_cache": True,  # Enable request cache for boolean queries
            "timeout": "45s"
        }
    
    def _parse_boolean_query(self, query: str):
        """
        Parse a boolean query string into (term, operator) pairs,
        properly handling quoted phrases and proximity searches
        """
        # First extract quoted phrases and proximity searches
        complex_terms = []
        replacements = {}
        
        # Find quoted phrases with or without proximity
        pattern = r'("[^"]+"(?:~\d+)?)'
        for i, match in enumerate(re.finditer(pattern, query)):
            term = match.group(1)
            placeholder = f"__TERM_{i}__"
            complex_terms.append((placeholder, term))
            replacements[placeholder] = term
        
        # Replace complex terms with placeholders to simplify parsing
        modified_query = query
        for placeholder, term in complex_terms:
            modified_query = modified_query.replace(term, placeholder)
        
        # Now parse the simplified query
        parts = re.split(r'\s+', modified_query.strip())
        result = []
        
        i = 0
        current_operator = "OR"  # Default operator
        
        while i < len(parts):
            part = parts[i]
            
            if part.upper() == "AND":
                current_operator = "AND"
                i += 1
            elif part.upper() == "OR":
                current_operator = "OR"
                i += 1
            elif part.upper() == "NOT":
                if i + 1 < len(parts):
                    next_term = parts[i+1]
                    # Replace placeholder with original term if needed
                    actual_term = replacements.get(next_term, next_term)
                    result.append((actual_term, "NOT"))
                    i += 2
                else:
                    i += 1
            else:
                # Replace placeholder with original term if needed
                actual_term = replacements.get(part, part)
                result.append((actual_term, current_operator))
                i += 1
        
        return result

    def _create_proximity_query_component(self, phrase, distance):
        """Create query component for proximity phrases in boolean queries"""
        return {
            "match_phrase": {
                "content": {
                    "query": phrase,
                    "slop": distance
                }
            }
        }

    # Add helper methods for creating query components
    def _create_phrase_query_component(self, phrase):
        """Updated to use standardized scoring"""
        query_components = [
            self._create_standardized_field_query("content", phrase, "exact"),
            {
                "nested": {
                    "path": "titles",
                    "query": self._create_standardized_field_query("titles.text", phrase, "exact"),
                    "score_mode": "max"
                }
            }
        ]
        
        return {
            "dis_max": {
                "queries": query_components,
                "tie_breaker": self.tie_breaker
            }
        }

    def _create_wildcard_query_component(self, pattern):
        """Updated to use standardized scoring"""
        return {
            "dis_max": {
                "queries": [
                    {
                        "wildcard": {
                            "content": {
                                "value": pattern.lower(),
                                "case_insensitive": True,
                                "boost": self.field_boosts["content"]
                            }
                        }
                    },
                    {
                        "nested": {
                            "path": "titles",
                            "query": {
                                "wildcard": {
                                    "titles.text": {
                                        "value": pattern.lower(),
                                        "case_insensitive": True,
                                        "boost": self.field_boosts["titles.text"]
                                    }
                                }
                            },
                            "score_mode": "max"
                        }
                    },
                    {
                        "wildcard": {
                            "filename": {
                                "value": pattern.lower(),
                                "case_insensitive": True,
                                "boost": self.field_boosts["filename"]
                            }
                        }
                    }
                ],
                "tie_breaker": self.tie_breaker
            }
        }

    def _create_term_query_component(self, term):
        """Updated to use standardized scoring"""
        query_components = [
            self._create_standardized_field_query("content", term, "standard"),
            {
                "nested": {
                    "path": "titles",
                    "query": self._create_standardized_field_query("titles.text", term, "standard"),
                    "score_mode": "max"
                }
            },
            {
                "nested": {
                    "path": "authors",
                    "query": self._create_standardized_field_query("authors.name", term, "standard"),
                    "score_mode": "max"
                }
            },
            # Add fuzzy for OCR tolerance
            self._create_standardized_field_query("content", term, "fuzzy")
        ]
        
        return {
            "dis_max": {
                "queries": query_components,
                "tie_breaker": self.tie_breaker
            }
        }
    
    def _parse_boolean_query(self, query: str):
        """
        Parse a boolean query string into (term, operator) pairs,
        properly handling quoted phrases, proximity searches, and fuzzy terms
        """
        # First extract complex terms (quoted phrases, proximity, fuzzy)
        complex_terms = []
        replacements = {}
        
        # Find quoted phrases with or without proximity
        phrase_pattern = r'("[^"]+"(?:~\d+)?)'
        for i, match in enumerate(re.finditer(phrase_pattern, query)):
            term = match.group(1)
            placeholder = f"__PHRASE_{i}__"
            complex_terms.append((placeholder, term))
            replacements[placeholder] = term
        
        # Find fuzzy terms
        fuzzy_pattern = r'(\w+~\d?)'
        for i, match in enumerate(re.finditer(fuzzy_pattern, query)):
            term = match.group(1)
            if ' ' not in term:  # Make sure it's a single term
                placeholder = f"__FUZZY_{i}__"
                complex_terms.append((placeholder, term))
                replacements[placeholder] = term
        
        # Replace complex terms with placeholders to simplify parsing
        modified_query = query
        for placeholder, term in complex_terms:
            modified_query = modified_query.replace(term, placeholder)
        
        # Now parse the simplified query
        parts = re.split(r'\s+', modified_query.strip())
        result = []
        
        i = 0
        current_operator = "OR"  # Default operator
        
        while i < len(parts):
            part = parts[i]
            
            if part.upper() == "AND":
                current_operator = "AND"
                i += 1
            elif part.upper() == "OR":
                current_operator = "OR"
                i += 1
            elif part.upper() == "NOT":
                if i + 1 < len(parts):
                    next_term = parts[i+1]
                    # Replace placeholder with original term if needed
                    actual_term = replacements.get(next_term, next_term)
                    result.append((actual_term, "NOT"))
                    i += 2
                else:
                    i += 1
            else:
                # Replace placeholder with original term if needed
                actual_term = replacements.get(part, part)
                result.append((actual_term, current_operator))
                i += 1
        
        return result
    
    def _extract_boolean_terms(self, query_string):
        """Extract the actual search terms from a boolean query, ignoring operators"""
        parts = self._parse_boolean_query(query_string)
        terms = []
        
        for term, operator in parts:
            # Skip NOT terms and boolean operators
            if operator != "NOT" and term.upper() not in ["AND", "OR", "NOT"]:
                # Clean up phrases
                if term.startswith('"') and term.endswith('"'):
                    term = term[1:-1]
                # Clean up proximity terms
                elif '~' in term and '"' in term:
                    match = re.search(r'"([^"]+)"', term)
                    if match:
                        term = match.group(1)
                
                terms.append(term)
        
        return terms
    
    def _create_fuzzy_query_component(self, term, fuzziness):
        """Updated to use standardized scoring"""
        # Extract the actual term and fuzziness value
        fuzzy_match = re.search(r'(\w+)~(\d)?', term)
        if fuzzy_match:
            term_value, fuzz_val = fuzzy_match.groups()
            fuzziness = int(fuzz_val) if fuzz_val else 2
        else:
            term_value = term
            fuzziness = fuzziness or 2
        
        return self._create_standardized_field_query("content", term_value, "fuzzy")
    
    def _build_multi_term_query(self, query_string: str) -> Dict[str, Any]:
        """
        Optimized multi-term query with standardized scoring and performance optimizations
        """
        terms = query_string.split()
        
        # Define field groups with standardized boosts
        primary_fields = [
            f"content^{self.field_boosts['content']}",
            f"titles.text^{self.field_boosts['titles.text']}"
        ]
        
        secondary_fields = [
            f"authors.name^{self.field_boosts['authors.name']}",
            f"filename^{self.field_boosts['filename']}"
        ]
        
        # For very short queries (2-3 terms), use your optimized structure
        if len(terms) <= 3:
            return {
                "query": {
                    "bool": {
                        "should": [
                            # Primary field search with fuzziness for OCR errors
                            {
                                "multi_match": {
                                    "query": query_string,
                                    "fields": primary_fields,
                                    "type": "best_fields",
                                    "operator": "or",
                                    "fuzziness": "AUTO",  # Add OCR tolerance
                                    "prefix_length": 1,
                                    "max_expansions": 50,
                                    "tie_breaker": self.tie_breaker,
                                    "boost": 1.0  # Use standardized base boost
                                }
                            },
                            # Exact phrase bonus (standardized)
                            {
                                "match_phrase": {
                                    "content": {
                                        "query": query_string,
                                        "slop": 0,
                                        "boost": self.field_boosts["content"] * self.pattern_boosts["exact_match"]
                                    }
                                }
                            },
                            # Near phrase bonus (standardized)
                            {
                                "match_phrase": {
                                    "content": {
                                        "query": query_string,
                                        "slop": 2,
                                        "boost": self.field_boosts["content"] * self.pattern_boosts["near_match"]
                                    }
                                }
                            },
                            # Secondary field search
                            {
                                "multi_match": {
                                    "query": query_string,
                                    "fields": secondary_fields,
                                    "type": "best_fields",
                                    "operator": "or",
                                    "fuzziness": 1,  # Lower fuzziness for names/filenames
                                    "tie_breaker": self.tie_breaker,
                                    "boost": 0.8  # Slight reduction for secondary fields
                                }
                            }
                        ],
                        "minimum_should_match": 1
                    }
                },
                "preference": "_local",
                "request_cache": True,
                "timeout": "30s"
            }
        
        # For longer queries, use your enhanced structure with standardized scoring
        return {
            "query": {
                "bool": {
                    "should": [
                        # Exact phrase match (highest priority with standardized boost)
                        {
                            "match_phrase": {
                                "content": {
                                    "query": query_string,
                                    "slop": 0,
                                    "boost": self.field_boosts["content"] * self.pattern_boosts["exact_match"]
                                }
                            }
                        },
                        # Exact phrase in titles (even higher priority)
                        {
                            "nested": {
                                "path": "titles",
                                "query": {
                                    "match_phrase": {
                                        "titles.text": {
                                            "query": query_string,
                                            "slop": 0,
                                            "boost": self.field_boosts["titles.text"] * self.pattern_boosts["exact_match"]
                                        }
                                    }
                                },
                                "score_mode": "max"
                            }
                        },
                        # Primary field multi-match with OCR tolerance
                        {
                            "multi_match": {
                                "query": query_string,
                                "fields": primary_fields,
                                "type": "best_fields",
                                "operator": "or",
                                "fuzziness": "AUTO",
                                "prefix_length": 1,
                                "max_expansions": 50,
                                "tie_breaker": self.tie_breaker,
                                "boost": 1.0
                            }
                        },
                        # Near phrase matching (standardized boost)
                        {
                            "match_phrase": {
                                "content": {
                                    "query": query_string,
                                    "slop": 2,
                                    "boost": self.field_boosts["content"] * self.pattern_boosts["near_match"]
                                }
                            }
                        },
                        # Secondary field search
                        {
                            "multi_match": {
                                "query": query_string,
                                "fields": secondary_fields,
                                "type": "best_fields",
                                "operator": "or",
                                "fuzziness": 1,
                                "tie_breaker": self.tie_breaker,
                                "boost": 0.8
                            }
                        }
                    ],
                    "minimum_should_match": 1
                }
            },
            "preference": "_local",
            "request_cache": True,
            "timeout": "30s"
        }
    
    def _get_highlight_config(self):
        """Get the optimized highlight configuration for search results"""
        return {
            "fields": {
                "content": {
                    "pre_tags": [SEARCH_CONFIG['highlight_tags']['pre_tag']],
                    "post_tags": [SEARCH_CONFIG['highlight_tags']['post_tag']],
                    "fragment_size": 150,
                    "number_of_fragments": 3,
                    "fragment_offset": 0,
                    "no_match_size": 150,
                    "boundary_scanner": "sentence",
                    "type": "unified",
                    "highlight_query": {  # This will be replaced with a specific query based on query type
                        "bool": {
                            "should": [
                                {"match_phrase": {"content": {"query": "_QUERY_"}}}
                            ]
                        }
                    }
                }
            },
            "require_field_match": True,
            "max_analyzed_offset": 1000000,
            "order": "score"
        }
        

    def search(self, query_string, page=1, size=None, per_page=None):
        """
        Execute search with comprehensive performance profiling to identify bottlenecks
        """
        logger.info(f"SEARCH METHOD CALLED WITH: query_string='{query_string}'")
        
        # Main timing
        overall_start_time = time.time()
        timings = {
            'preprocessing': 0,
            'query_building': 0,
            'es_execution': 0,
            'results_processing': {
                'total': 0,
                'document_grouping': 0,
                'match_counting': 0,
                'highlight_processing': 0,
                'results_sorting': 0,
                'score_calculation': 0
            },
            'total': 0
        }
        
        try:
            # Parameter handling
            param_start = time.time()
            if size is None and per_page is not None:
                size = per_page
            if size is None:
                size = SEARCH_CONFIG['results_per_page']
            param_time = time.time() - param_start
                
            # Record original query for logging
            logger.info(f"Original query: {query_string}")
            
            # Parse the query for specific search types - Time preprocessing
            preprocessing_start = time.time()
            parsed_query = self._preprocess_query(query_string)
            timings['preprocessing'] = time.time() - preprocessing_start
            
            print(f"🔍 ORIGINAL: '{query_string}'")
            print(f"🔍 PARSED: '{parsed_query}'")

            # Determine query type for analytics
            query_type = self._determine_query_type(parsed_query)
            print(f"🔍 DETECTED QUERY TYPE: '{query_type}'")
            
            # Build the Elasticsearch query - Time query building
            query_building_start = time.time()
            query = self.build_query(parsed_query)
            timings['query_building'] = time.time() - query_building_start
            
            # Size limit check
            if size > 100:
                logger.warning(f"Large page size requested: {size}, limiting to 100")
                size = 100
            
            # Log the query (truncated if needed)
            query_str = json.dumps(query)
            if len(query_str) > 1000:
                logger.debug(f"Search query (truncated): {query_str[:1000]}...")
            else:
                logger.debug(f"Search query: {query_str}")
                
            # Execute the search with timeout handling - Time ES execution
            es_execution_start = time.time()
            results = self.client.search(
                query, 
                page=page, 
                size=size
            )
            timings['es_execution'] = time.time() - es_execution_start
            
            # Process the results - Time detailed results processing
            results_processing_start = time.time()
            
            # Break down the processing steps with detailed timing
            # 1. Document grouping phase
            grouping_start = time.time()
            if 'hits' in results and 'total' in results['hits']:
                total_info = results['hits']['total']
                if isinstance(total_info, dict):
                    total_segments = total_info.get('value', 0)
                    is_exact = total_info.get('relation') == 'eq'
                else:
                    total_segments = total_info
                    is_exact = True
            else:
                total_segments = 0
                is_exact = True
            
            # Group results by document
            grouped_docs = {}
            total_matches = 0
            total_snippets = 0
            
            # Get max score for relative scoring
            max_score = results.get('hits', {}).get('max_score', 1.0) or 1.0
            timings['results_processing']['document_grouping'] = time.time() - grouping_start
            
            # 2. Match counting and highlight processing phase
            highlight_start = time.time()
            for hit in results['hits']['hits']:
                source = hit['_source']
                filename = source.get('filename', '')
                
                if not filename:
                    continue  # Skip items without a filename
                
                # Get highlights
                highlights = hit.get('highlight', {}).get('content', [])
                
                # Count matches based on query type
                match_count_start = time.time()
                match_count = self._count_matches(highlights, query_type, query_string)
                match_count_time = time.time() - match_count_start
                
                total_matches += match_count
                
                if filename not in grouped_docs:
                    # Extract metadata
                    title = self._extract_title(source)
                    author = self._extract_author(source)
                    language = self._extract_language(source)
                    date = source.get('date', 'Unknown')
                    
                    # Create a new document entry
                    grouped_docs[filename] = {
                        'filename': filename,
                        'path': source.get('path', ''),
                        'title': title,
                        'author': author,
                        'date': date,
                        'language': language,
                        'score': hit.get('_score', 0),
                        'matches': 0,
                        'snippets': [],
                        'snippet_count': 0,
                        'file_size': source.get('stats', {}).get('file_size', 0),
                        'word_count': source.get('stats', {}).get('word_count', 0),
                        'multilingual': source.get('language_metadata', {}).get('multilingual_content', False)
                    }
                
                # Add highlights to the document
                highlight_process_start = time.time()
                unique_snippets_added = self._add_highlights_to_doc(grouped_docs[filename], highlights)
                highlight_process_time = time.time() - highlight_process_start
                
                total_snippets += unique_snippets_added
                
                # Update document score if this hit has a higher score
                if hit.get('_score', 0) > grouped_docs[filename]['score']:
                    grouped_docs[filename]['score'] = hit.get('_score', 0)
                
                # Update match count
                grouped_docs[filename]['matches'] += match_count
                grouped_docs[filename]['snippet_count'] = len(grouped_docs[filename]['snippets'])
            
            timings['results_processing']['match_counting'] = match_count_time  # Using the last measurement as an approximation
            timings['results_processing']['highlight_processing'] = time.time() - highlight_start - match_count_time
            
            # 3. Results sorting phase
            sorting_start = time.time()
            docs_list = list(grouped_docs.values())
            docs_list.sort(key=lambda x: x['score'], reverse=True)
            timings['results_processing']['results_sorting'] = time.time() - sorting_start
            
            # 4. Score calculation phase
            score_calc_start = time.time()
            for doc in docs_list:
                doc['relative_score'] = round((doc['score'] / max_score * 100), 1)
                # For backward compatibility
                doc['hit_count'] = doc['matches']
            timings['results_processing']['score_calculation'] = time.time() - score_calc_start
            
            # Total results processing time
            timings['results_processing']['total'] = time.time() - results_processing_start
            
            # Calculate total time
            timings['total'] = time.time() - overall_start_time
            
            # Create processed results
            processed_results = {
                'total_docs': len(grouped_docs),
                'total_matches': total_matches,
                'total_hits': total_matches,  # For backward compatibility
                'total_snippets': total_snippets,
                'total_segments': total_segments,
                'took': results.get('took', 0),  # ES time in ms
                'hits': docs_list,
                'is_exact_count': is_exact,
                'max_score': max_score,
                'query_type': query_type
            }
            
            # Add comprehensive performance metrics to results
            processed_results['performance'] = {
                'query_time': timings['total'],  # Total search time
                'es_took_ms': results.get('took', 0),  # ES internal time in ms
                'detailed_timings': {
                    'preprocessing_ms': round(timings['preprocessing'] * 1000, 2),
                    'query_building_ms': round(timings['query_building'] * 1000, 2),
                    'es_execution_ms': round(timings['es_execution'] * 1000, 2),
                    'results_processing_ms': round(timings['results_processing']['total'] * 1000, 2),
                    'processing_breakdown': {
                        'document_grouping_ms': round(timings['results_processing']['document_grouping'] * 1000, 2),
                        'match_counting_ms': round(timings['results_processing']['match_counting'] * 1000, 2),
                        'highlight_processing_ms': round(timings['results_processing']['highlight_processing'] * 1000, 2),
                        'results_sorting_ms': round(timings['results_processing']['results_sorting'] * 1000, 2),
                        'score_calculation_ms': round(timings['results_processing']['score_calculation'] * 1000, 2)
                    },
                    'total_ms': round(timings['total'] * 1000, 2)
                },
                'percentages': {
                    'preprocessing': round((timings['preprocessing'] / timings['total']) * 100, 1),
                    'query_building': round((timings['query_building'] / timings['total']) * 100, 1),
                    'es_execution': round((timings['es_execution'] / timings['total']) * 100, 1),
                    'results_processing': round((timings['results_processing']['total'] / timings['total']) * 100, 1),
                    'processing_breakdown': {
                        'document_grouping': round((timings['results_processing']['document_grouping'] / timings['results_processing']['total']) * 100, 1),
                        'match_counting': round((timings['results_processing']['match_counting'] / timings['results_processing']['total']) * 100, 1),
                        'highlight_processing': round((timings['results_processing']['highlight_processing'] / timings['results_processing']['total']) * 100, 1),
                        'results_sorting': round((timings['results_processing']['results_sorting'] / timings['results_processing']['total']) * 100, 1),
                        'score_calculation': round((timings['results_processing']['score_calculation'] / timings['results_processing']['total']) * 100, 1)
                    }
                }
            }
            
            # Log comprehensive performance details
            logger.info(f"Search performance for '{query_string}' (type: {query_type}):")
            logger.info(f"  - Total time: {timings['total']:.3f}s, Found: {processed_results['total_docs']} docs with {processed_results['total_matches']} matches")
            logger.info(f"  - Breakdown: Preprocess: {timings['preprocessing']:.3f}s | Build: {timings['query_building']:.3f}s | ES: {timings['es_execution']:.3f}s | Process: {timings['results_processing']['total']:.3f}s")
            
            # For slow queries, provide detailed performance analysis
            if timings['total'] > 2.0:  # Slow query threshold
                logger.warning(f"SLOW QUERY DETECTED: '{query_string}' took {timings['total']:.3f}s")
                logger.warning(f"  Performance Analysis:")
                logger.warning(f"  - Query type: {query_type}")
                logger.warning(f"  - Result size: {processed_results['total_docs']} documents, {processed_results['total_matches']} matches, {processed_results['total_snippets']} snippets")
                
                # Identify the primary bottleneck
                component_times = [
                    ("Preprocessing", timings['preprocessing']),
                    ("Query building", timings['query_building']),
                    ("Elasticsearch execution", timings['es_execution']),
                    ("Results processing", timings['results_processing']['total'])
                ]
                
                main_bottleneck = max(component_times, key=lambda x: x[1])
                logger.warning(f"  - PRIMARY BOTTLENECK: {main_bottleneck[0]} - {main_bottleneck[1]:.3f}s ({round((main_bottleneck[1]/timings['total'])*100, 1)}% of total time)")
                
                # If results processing is the bottleneck, identify the sub-bottleneck
                if main_bottleneck[0] == "Results processing":
                    sub_times = [
                        ("Document grouping", timings['results_processing']['document_grouping']),
                        ("Match counting", timings['results_processing']['match_counting']),
                        ("Highlight processing", timings['results_processing']['highlight_processing']),
                        ("Results sorting", timings['results_processing']['results_sorting']),
                        ("Score calculation", timings['results_processing']['score_calculation'])
                    ]
                    sub_bottleneck = max(sub_times, key=lambda x: x[1])
                    logger.warning(f"    - Processing bottleneck: {sub_bottleneck[0]} - {sub_bottleneck[1]:.3f}s ({round((sub_bottleneck[1]/timings['results_processing']['total'])*100, 1)}% of processing time)")
                
                # Provide optimization suggestions based on bottleneck
                logger.warning(f"  - Optimization suggestions:")
                if main_bottleneck[0] == "Elasticsearch execution":
                    logger.warning(f"    * Consider simplifying the query structure")
                    logger.warning(f"    * Use filter context for non-scoring clauses")
                    logger.warning(f"    * Limit the number of fields being searched")
                    logger.warning(f"    * Enable request caching")
                elif main_bottleneck[0] == "Results processing":
                    if sub_bottleneck[0] == "Highlight processing":
                        logger.warning(f"    * Reduce highlight fragment size and count")
                        logger.warning(f"    * Use sentence boundary scanner for efficiency")
                        logger.warning(f"    * Limit maximum analyzed offset")
                    elif sub_bottleneck[0] == "Match counting":
                        logger.warning(f"    * Simplify match counting logic")
                        logger.warning(f"    * Use estimation for very large documents")
                elif main_bottleneck[0] == "Query building":
                    logger.warning(f"    * Simplify query construction")
                    logger.warning(f"    * Add more query caching")
            
            return processed_results
        except Exception as e:
            execution_time = time.time() - overall_start_time
            logger.error(f"Search engine error: {str(e)}, query: {query_string}, execution time: {execution_time:.2f}s")
            # Include available timing information in error report
            timings_info = f"Preprocessing: {timings['preprocessing']:.3f}s, Query building: {timings['query_building']:.3f}s, "
            timings_info += f"ES execution: {timings['es_execution']:.3f}s, "
            if isinstance(timings['results_processing'], dict):
                timings_info += f"Results processing: {timings['results_processing'].get('total', 0):.3f}s"
            logger.error(f"Partial timings before error: {timings_info}")
            raise
    
    def _preprocess_query(self, query_string):
        """
        Preprocess the query string with optimized handling
        """
        print(f"🔍 PREPROCESS INPUT: '{query_string}'")
        
        # Handle empty queries
        if not query_string or query_string.isspace():
            return "*"
        
        # Limit query length for performance
        if len(query_string) > 500:
            logger.warning(f"Query too long ({len(query_string)} chars), truncating")
            query_string = query_string[:500]
        
        # Validate proximity search parameters efficiently
        if '"' in query_string and '~' in query_string:
            proximity_pattern = r'"([^"]+)"\s*~\s*(\d+)'
            for match in re.finditer(proximity_pattern, query_string):
                phrase, distance = match.groups()
                if int(distance) > SEARCH_CONFIG.get('max_proximity_distance', 50):
                    logger.warning(f"Proximity distance {distance} exceeds maximum {SEARCH_CONFIG.get('max_proximity_distance', 50)}")
                    # Replace with the maximum allowed distance
                    query_string = query_string.replace(f'"{phrase}"~{distance}', f'"{phrase}"~{SEARCH_CONFIG.get("max_proximity_distance", 50)}')
        
        # Clean up extra whitespace
        query_string = re.sub(r'\s+', ' ', query_string).strip()
        
        print(f"🔍 PREPROCESS OUTPUT: '{query_string}'")
        return query_string
    
    def process_results(self, results, query_string=None, query_type=None):
        """
        Process Elasticsearch results with accurate match counting based on query type
        """
        print(f"🔍 PROCESS_RESULTS - query_string: '{query_string}' (type: {type(query_string)})")
        
        # Get the total documents count from Elasticsearch response
        if 'hits' in results and 'total' in results['hits']:
            total_info = results['hits']['total']
            if isinstance(total_info, dict):
                # For Elasticsearch 7.x+ and 8.x
                total_segments = total_info.get('value', 0)
                is_exact = total_info.get('relation') == 'eq'
            else:
                # For older Elasticsearch versions
                total_segments = total_info
                is_exact = True
        else:
            total_segments = 0
            is_exact = True
        
        # Determine query type for accurate match counting
        query_type = self._determine_query_type(query_string) if query_string else "unknown"
        print(f"🔍 PROCESS_RESULTS - detected query_type: '{query_type}'")
        
        # Group results by document
        grouped_docs = {}
        total_matches = 0
        total_snippets = 0
        
        # Get max score for relative scoring
        max_score = results.get('hits', {}).get('max_score', 1.0) or 1.0
        
        for hit in results['hits']['hits']:
            source = hit['_source']
            # For basic index, use filename as the document identifier
            filename = source.get('filename', '')
            
            if not filename:
                continue  # Skip items without a filename
            
            # For basic index, highlight is on 'content' field instead of 'text'
            highlights = hit.get('highlight', {}).get('content', [])
            
            # Count matches based on query type
            match_count = self._count_matches(highlights, query_type, query_string)
            total_matches += match_count
            
            if filename not in grouped_docs:
                # Extract metadata using existing helper methods
                title = self._extract_title(source)
                author = self._extract_author(source)
                language = self._extract_language(source)
                date = source.get('date', 'Unknown')
                
                # Create a new document entry
                grouped_docs[filename] = {
                    'filename': filename,
                    'path': source.get('path', ''),
                    'title': title,
                    'author': author,
                    'date': date,
                    'language': language,
                    'score': hit.get('_score', 0),
                    'matches': 0,          # Count of search query matches
                    'snippets': [],        # List of highlighted snippets
                    'snippet_count': 0,    # Count of contextual excerpts
                    'file_size': source.get('stats', {}).get('file_size', 0),
                    'word_count': source.get('stats', {}).get('word_count', 0),
                    'multilingual': source.get('language_metadata', {}).get('multilingual_content', False)
                }
            
            # Add highlights to the document
            unique_snippets_added = self._add_highlights_to_doc(grouped_docs[filename], highlights)
            total_snippets += unique_snippets_added
            
            # Update document score if this hit has a higher score
            if hit.get('_score', 0) > grouped_docs[filename]['score']:
                grouped_docs[filename]['score'] = hit.get('_score', 0)
            
            # Update match count
            grouped_docs[filename]['matches'] += match_count
            grouped_docs[filename]['snippet_count'] = len(grouped_docs[filename]['snippets'])
        
        # Convert to list and sort by score
        docs_list = list(grouped_docs.values())
        docs_list.sort(key=lambda x: x['score'], reverse=True)
        
        # Add relative scores
        for doc in docs_list:
            doc['relative_score'] = round((doc['score'] / max_score * 100), 1)
            # For backward compatibility
            doc['hit_count'] = doc['matches']
        
        # Return processed results with accurate statistics
        processed = {
            'total_docs': len(grouped_docs),         # Count of unique documents matching the query
            'total_matches': total_matches,          # Total number of query matches
            'total_hits': total_matches,             # For backward compatibility
            'total_snippets': total_snippets,        # Total number of unique snippets/excerpts
            'total_segments': total_segments,        # Total segments matching (from ES)
            'took': results.get('took', 0),          # Query execution time in ms
            'hits': docs_list,                       # Processed hit objects
            'is_exact_count': is_exact,              # Whether the counts are exact or estimates
            'max_score': max_score,                  # Maximum score for relative calculations
            'query_type': query_type                 # Type of query performed
        }
        
        return processed

    def _add_highlights_to_doc(self, doc, highlights):
        """Add highlights to document, avoiding duplicates and returning count of added snippets"""
        existing_snippets = set(doc['snippets'])
        added_count = 0
        
        for highlight in highlights:
            if highlight not in existing_snippets:
                doc['snippets'].append(highlight)
                existing_snippets.add(highlight)
                added_count += 1
        
        return added_count

    def _determine_query_type(self, query_string):
        """Determine the type of query for accurate match counting"""
        
        # Debug - check what we're actually receiving
        tilde_quote = '~"'
        print(f"🔍 QUERY TYPE CHECK: '{query_string}' | starts with {tilde_quote}: {query_string.startswith(tilde_quote)}")
    
        if not query_string or query_string.isspace():
            return "match_all"
        elif re.search(r'^(\w+):\s*(.+)$', query_string.strip()):
            return "field_search"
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
        elif ' ' not in query_string:
            return "single_term"
        else:
            return "multi_term"

    def _count_matches(self, highlights, query_type, query_string):
        """
        Count matches based on query type for accurate reporting
        """
        match_count = 0
        
        # Get the highlight tags from configuration
        pre_tag = SEARCH_CONFIG['highlight_tags']['pre_tag']
        post_tag = SEARCH_CONFIG['highlight_tags']['post_tag']
        
        if not highlights:
            return 0  # No highlights, no matches
        
        if query_type in ["phrase", "proximity", "approximate_phrase"]:
            # Extract the search phrase based on query type
            if query_type == "approximate_phrase":
                # For approximate phrase, extract the phrase without the ~" prefix and " suffix
                phrase = query_string[2:-1].strip()
            elif query_type == "proximity":
                # For proximity, extract the phrase without quotes and proximity operator
                phrase = query_string.replace('"', '').split('~')[0].strip()
            else:  # Regular phrase query
                phrase = query_string.strip('"').strip()
            
            phrase_parts = phrase.lower().split()
            
            for highlight in highlights:
                # Look for highlighted sections containing the full phrase
                current_pos = 0
                while current_pos < len(highlight):
                    start_pos = highlight.find(pre_tag, current_pos)
                    if start_pos == -1:
                        break
                        
                    end_pos = highlight.find(post_tag, start_pos)
                    if end_pos == -1:
                        break
                    
                    # Get the highlighted text
                    highlighted_text = highlight[start_pos + len(pre_tag):end_pos].lower()
                    
                    # Different matching logic based on query type
                    if query_type == "approximate_phrase":
                        # For approximate phrase, be more lenient - check if majority of parts are present
                        # Count how many parts of the phrase are in the highlighted text
                        parts_found = sum(1 for part in phrase_parts if part in highlighted_text)
                        if parts_found >= max(1, len(phrase_parts) * 0.7):  # Lower is more permissive
                            match_count += 1
                    else:
                        # For exact phrase and proximity, require all parts
                        if all(part in highlighted_text for part in phrase_parts):
                            match_count += 1
                    
                    current_pos = end_pos + len(post_tag)
        
        # Rest of the method handling other query types...
        elif query_type == "wildcard":
            # Special handling for wildcard queries
            # Count each highlighted section as a match
            for highlight in highlights:
                highlight_count = highlight.count(pre_tag)
                if highlight_count > 0:
                    match_count += highlight_count
                else:
                    # If somehow there's a snippet with no highlight tags,
                    # still count it as at least one match
                    match_count += 1
        
        else:  # Default case for all other query types
            # Count highlighted sections
            for highlight in highlights:
                highlight_count = highlight.count(pre_tag)
                match_count += max(1, highlight_count)  # At least 1 match per snippet
        
        # Ensure we have at least as many matches as there are snippets
        return max(match_count, len(highlights))
    
    def _count_term_occurrences(self, highlights):
        """
        Count actual term occurrences in highlights by counting highlight tags
        """
        term_count = 0
        
        # Get highlight tags from config
        pre_tag = SEARCH_CONFIG['highlight_tags']['pre_tag']
        
        for highlight in highlights:
            # Count number of highlight tags in the snippet
            term_count += highlight.count(pre_tag)
        
        return term_count
    
    def _extract_title(self, source):
        """Extract title efficiently"""
        if 'titles' in source and isinstance(source['titles'], list) and source['titles']:
            title_obj = source['titles'][0]
            if isinstance(title_obj, dict):
                return title_obj.get('text', 'Untitled')
        return "Untitled"
    
    def _extract_author(self, source):
        """Extract author efficiently"""
        if 'authors' in source and isinstance(source['authors'], list) and source['authors']:
            author_obj = source['authors'][0]
            if isinstance(author_obj, dict):
                return author_obj.get('name', 'Unknown')
        return "Unknown"
    
    def _extract_language(self, source):
        """Extract language efficiently"""
        if 'languages' in source and isinstance(source['languages'], list) and source['languages']:
            language_obj = source['languages'][0]
            if isinstance(language_obj, dict):
                return language_obj.get('text', 'Unknown')
        return "Unknown"
    
    def clear_query_cache(self):
        """Clear the query cache"""
        self.query_cache.clear()
        return {"status": "success", "message": "Query cache cleared"}
    
    def diagnose_search_results(self, results, query_string):
        """
        Diagnostic function to analyze search results and highlight any anomalies
        """
        query_type = self._determine_query_type(query_string)
        
        # Process results normally
        processed = self.process_results(results, query_string)
        
        # Check for anomalies
        anomalies = []
        if processed['total_snippets'] > processed['total_matches']:
            anomalies.append(f"More snippets ({processed['total_snippets']}) than matches ({processed['total_matches']})")
        
        # Check individual documents
        for doc in processed['hits']:
            if doc['snippet_count'] > 0 and doc['matches'] == 0:
                anomalies.append(f"Document {doc['filename']} has {doc['snippet_count']} snippets but 0 matches")
        
        # Log anomalies
        if anomalies:
            logger.warning(f"Search result anomalies for query '{query_string}' (type: {query_type}):")
            for anomaly in anomalies:
                logger.warning(f"  - {anomaly}")
        
        return processed