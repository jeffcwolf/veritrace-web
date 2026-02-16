from veritrace_web.backend.database.es_client import ElasticsearchClient
from veritrace_web.backend.backend_config import logger, SEARCH_CONFIG
import re

class SearchEngine:
    def __init__(self, index_type=None):
        self.client = ElasticsearchClient(index_type=index_type)
        
    def build_query(self, query_string):
        """
        Build a query that handles various search types:
        - Simple keyword search
        - Exact phrase search
        - Wildcard search
        - Fuzzy search
        - Boolean operators (AND, OR, NOT)
        - Proximity search
        - Nested queries
        - Metadata field searches
        """
        # Check if the query is already a complex query
        if self._is_complex_query(query_string):
            # Transform the user's query into Elasticsearch Query DSL
            return self._build_complex_query(query_string)
        # Check if query contains metadata field specifications
        elif ':' in query_string:
            # Handle metadata search
            return self._build_metadata_query(query_string)
        else:
            # For simple queries, use the multi-match approach
            return self._build_simple_query(query_string)
        
    def _build_simple_query(self, query_string):
        """Build a query that handles metadata field specifications"""
        # Check if query contains field specifications like author:kepler
        if ':' in query_string:
            return self._build_metadata_query(query_string)
        
        # Otherwise build a standard query
        return {
            "query": {
                "bool": {
                    "should": [
                        # Search in the main text content
                        {
                            "match": {
                                "text": {
                                    "query": query_string,
                                    "boost": 2.0
                                }
                            }
                        },
                        # Search in titles (nested field)
                        {
                            "nested": {
                                "path": "bib_metadata.titles",
                                "query": {
                                    "match": {
                                        "bib_metadata.titles.text": {
                                            "query": query_string,
                                            "boost": 3.0  # Higher boost for title matches
                                        }
                                    }
                                },
                                "score_mode": "max"
                            }
                        },
                        # Search in authors (nested field)
                        {
                            "nested": {
                                "path": "bib_metadata.authors",
                                "query": {
                                    "match": {
                                        "bib_metadata.authors.name": {
                                            "query": query_string,
                                            "boost": 1.5  # Medium boost for author matches
                                        }
                                    }
                                },
                                "score_mode": "max"
                            }
                        },
                        # Phrase matching in text for higher relevance
                        {
                            "match_phrase": {
                                "text": {
                                    "query": query_string,
                                    "boost": 2.5  # Higher boost for exact phrase matches
                                }
                            }
                        }
                    ]
                }
            },
            "highlight": self._get_highlight_config()
        }

    def _build_metadata_query(self, query_string):
        """Build a query with specific metadata field filters that handles nested objects properly"""
        # Parse the query to extract field:term specifications
        import re
        
        # Capture field:term patterns, handling quoted strings
        field_pattern = r'(\w+):("[^"]+"|[^\s]+)'
        field_terms = re.findall(field_pattern, query_string)
        
        # Remove field specifications from query to get the general search terms
        general_query = re.sub(field_pattern, '', query_string).strip()
        
        # Build query clauses
        must_clauses = []
        for field, term in field_terms:
            # Remove quotes if present
            term = term.strip('"')
            
            # Skip empty terms
            if not term:
                continue
                
            # Special handling based on field type
            if field.lower() == 'author':
                # Create a combined approach:
                # 1. Search in nested field properly (for precision)
                # 2. Also search in text field (for recall)
                author_queries = [{
                    "nested": {
                        "path": "bib_metadata.authors",
                        "query": {
                            "bool": {
                                "should": [
                                    {"match": {"bib_metadata.authors.name": term}},
                                    {"match": {"bib_metadata.authors.name.folding": term}}
                                ],
                                "minimum_should_match": 1
                            }
                        },
                        "score_mode": "max"
                    }
                }, {
                    "match": {
                        "text": {
                            "query": term,
                            "boost": 0.7  # Lower boost for text field to prioritize exact metadata matches
                        }
                    }
                }]
                
                # Use a should clause to match either approach
                must_clauses.append({
                    "bool": {
                        "should": author_queries,
                        "minimum_should_match": 1
                    }
                })
                
                logger.info(f"Using combined nested and text search for author:{term}")
                
            elif field.lower() == 'title':
                # Similar combined approach for title
                title_queries = [{
                    "nested": {
                        "path": "bib_metadata.titles",
                        "query": {
                            "bool": {
                                "should": [
                                    {"match": {"bib_metadata.titles.text": term}},
                                    {"match": {"bib_metadata.titles.text.folding": term}}
                                ],
                                "minimum_should_match": 1
                            }
                        },
                        "score_mode": "max"
                    }
                }, {
                    "match": {
                        "text": {
                            "query": term,
                            "boost": 0.7  # Lower boost for text field
                        }
                    }
                }]
                
                must_clauses.append({
                    "bool": {
                        "should": title_queries,
                        "minimum_should_match": 1
                    }
                })
            elif field.lower() == 'language':
                # Language field is searchable directly
                must_clauses.append({
                    "match": {
                        "language_metadata.primary_language": term
                    }
                })
            elif field.lower() == 'date':
                # Date might be in the text and in bib_metadata.date
                date_queries = [{
                    "match": {
                        "bib_metadata.date": term
                    }
                }, {
                    "match": {
                        "text": term
                    }
                }]
                
                must_clauses.append({
                    "bool": {
                        "should": date_queries,
                        "minimum_should_match": 1
                    }
                })
            elif field.lower() == 'filename':
                # Filename field is searchable directly
                must_clauses.append({
                    "match": {
                        "filename": term
                    }
                })
            else:
                # For any other fields, add to general query
                general_query += f" {field}:{term}"
        
        # Add general query if present
        if general_query:
            must_clauses.append({
                "multi_match": {
                    "query": general_query,
                    "fields": ["text^2", "bib_metadata.titles.text^3", "bib_metadata.authors.name^1.5"]
                }
            })
                
        # If no clauses (empty query), match all documents
        if not must_clauses:
            return {
                "query": {
                    "match_all": {}
                },
                "highlight": self._get_highlight_config()
            }
        
        # Build the final query
        query = {
            "query": {
                "bool": {
                    "must": must_clauses
                }
            },
            "highlight": self._get_highlight_config()
        }
        
        # Log the query for debugging
        logger.info(f"Metadata search query: {query}")
        
        return query
            
    def _is_complex_query(self, query_string):
        """Check if the query contains special operators or syntax"""
        # Check for quotes, boolean operators, wildcards, fuzzy, proximity
        complex_patterns = [
            r'".*?"~?\d*',  # Phrase queries with optional proximity
            r'\b(AND|OR|NOT)\b',  # Boolean operators
            r'\w+~\d*',  # Fuzzy search
            r'\w+\*',  # Wildcard search
            r'\w+\?',  # Single character wildcard
            r'\(.*?\)'  # Parentheses for grouping
        ]
        
        for pattern in complex_patterns:
            if re.search(pattern, query_string):
                return True
        return False
        
    # def _build_simple_query(self, query_string):
    #     """Build a simple query for basic keyword searches"""
    #     return {
    #         "query": {
    #             "bool": {
    #                 "should": [
    #                     # Search in the main text content
    #                     {
    #                         "match": {
    #                             "text": {
    #                                 "query": query_string,
    #                                 "boost": 2.0
    #                             }
    #                         }
    #                     },
    #                     # Search in titles (nested field)
    #                     {
    #                         "nested": {
    #                             "path": "bib_metadata.titles",
    #                             "query": {
    #                                 "match": {
    #                                     "bib_metadata.titles.text": {
    #                                         "query": query_string,
    #                                         "boost": 3.0  # Higher boost for title matches
    #                                     }
    #                                 }
    #                             },
    #                             "score_mode": "max"
    #                         }
    #                     },
    #                     # Search in authors (nested field)
    #                     {
    #                         "nested": {
    #                             "path": "bib_metadata.authors",
    #                             "query": {
    #                                 "match": {
    #                                     "bib_metadata.authors.name": {
    #                                         "query": query_string,
    #                                         "boost": 1.5  # Medium boost for author matches
    #                                     }
    #                                 }
    #                             },
    #                             "score_mode": "max"
    #                         }
    #                     },
    #                     # Phrase matching in text for higher relevance
    #                     {
    #                         "match_phrase": {
    #                             "text": {
    #                                 "query": query_string,
    #                                 "boost": 2.5  # Higher boost for exact phrase matches
    #                             }
    #                         }
    #                     }
    #                 ]
    #             }
    #         },
    #         "highlight": self._get_highlight_config()
    #     }
        
    def _build_complex_query(self, query_string):
        """
        Transform user's complex query into Elasticsearch Query DSL
        Handles quotes, boolean operators, wildcards, fuzzy, proximity
        """
        # Parse the query string into Elasticsearch Query DSL
        query_dsl = self._parse_query_string_to_dsl(query_string)
        
        return {
            "query": query_dsl,
            "highlight": self._get_highlight_config()
        }
        
    def _parse_query_string_to_dsl(self, query_string):
        """
        Parse the user's query string into an Elasticsearch Query DSL
        This handles the full query syntax including operators and special characters
        
        Note: You can't use both default_field and fields parameters together in query_string
        """
        return {
            "query_string": {
                "query": query_string,
                "fields": [
                    "text^2",
                    "bib_metadata.titles.text^3",
                    "bib_metadata.authors.name^1.5"
                ],
                "default_operator": "OR",
                "allow_leading_wildcard": False,
                "fuzziness": "AUTO",
                "fuzzy_max_expansions": 50,
                "fuzzy_prefix_length": 2,
                "phrase_slop": 0,
                "boost": 1.0,
                "analyze_wildcard": True
            }
        }
    
    def _get_highlight_config(self):
        """Get the highlight configuration for search results"""
        return {
            "fields": {
                "text": {
                    "pre_tags": [SEARCH_CONFIG['highlight_tags']['pre_tag']],
                    "post_tags": [SEARCH_CONFIG['highlight_tags']['post_tag']],
                    "fragment_size": 200,
                    "number_of_fragments": 3,
                    "type": "unified"
                }
            },
            "require_field_match": False
        }
        
    def search(self, query_string, page=1, size=None):
        """
        Execute search with the given query string and page number
        
        Parameters:
            query_string (str): The search query
            page (int): Page number for pagination (starts at 1)
            size (int): Number of results per page (uses default from config if None)
        """
        try:
            # Use default size from config if not specified
            if size is None:
                size = SEARCH_CONFIG['results_per_page']
                
            # Parse the query for specific search types
            parsed_query = self._preprocess_query(query_string)
            
            # Build the Elasticsearch query
            query = self.build_query(parsed_query)
            
            # Log the query for debugging
            logger.debug(f"Elasticsearch query: {query}")
            
            # Execute the search
            results = self.client.search(
                query, 
                page=page, 
                size=size
            )
            
            # Process the results
            return self.process_results(results)
        except Exception as e:
            logger.error(f"Search engine error: {str(e)}")
            raise
    
    def _preprocess_query(self, query_string):
        """
        Preprocess the query string to ensure it works with Elasticsearch
        - Validate proximity search parameters
        - Add explicit operators for AND, OR, NOT
        - Handle special characters and escaping
        """
        # Handle empty queries
        if not query_string or query_string.isspace():
            return "*"
        
        # Validate proximity search parameters
        proximity_pattern = r'"([^"]+)"\s*~\s*(\d+)'
        for match in re.finditer(proximity_pattern, query_string):
            phrase, distance = match.groups()
            if int(distance) > SEARCH_CONFIG.get('max_proximity_distance', 50):
                logger.warning(f"Proximity distance {distance} exceeds maximum {SEARCH_CONFIG.get('max_proximity_distance', 50)}")
                # Replace with the maximum allowed distance
                query_string = query_string.replace(f'"{phrase}"~{distance}', f'"{phrase}"~{SEARCH_CONFIG.get("max_proximity_distance", 50)}')
        
        # Make sure boolean operators are treated as such
        query_string = re.sub(r'\b(AND|OR|NOT)\b', lambda m: m.group(0), query_string)
        
        return query_string
            
    def process_results(self, results):
        """
        Process Elasticsearch results with document-level grouping and metadata extraction
        """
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
        
        # Group results by document
        grouped_docs = {}
        total_matches = 0
        
        for hit in results['hits']['hits']:
            source = hit['_source']
            doc_id = source.get('doc_id', '') or source.get('filename', '')
            
            if not doc_id:
                continue  # Skip items without a document ID
            
            highlights = hit.get('highlight', {}).get('text', [])
            match_count = len(highlights)
            total_matches += match_count
            
            if doc_id not in grouped_docs:
                # Extract metadata from the first hit for this document
                title, author, date, language = self._extract_metadata(source)
                
                # Create a new document entry
                grouped_docs[doc_id] = {
                    'doc_id': doc_id,
                    'filename': source.get('filename', 'Unknown'),
                    'title': title,
                    'author': author,
                    'date': date,
                    'language': language,
                    'score': hit.get('_score', 0),
                    'snippets': [],
                    'hit_count': 0,
                    'multilingual': source.get('language_metadata', {}).get('multilingual_content', False)
                }
            
            # Add highlights to the document and update match count
            self._add_highlights_to_doc(grouped_docs[doc_id], highlights)
            
            # Update document score if this hit has a higher score
            if hit.get('_score', 0) > grouped_docs[doc_id]['score']:
                grouped_docs[doc_id]['score'] = hit.get('_score', 0)
            
            # Update hit count
            grouped_docs[doc_id]['hit_count'] += match_count
        
        # Convert to list and sort by score
        docs_list = list(grouped_docs.values())
        docs_list.sort(key=lambda x: x['score'], reverse=True)
        
        # Calculate max score for relative scoring
        max_score = max([doc['score'] for doc in docs_list]) if docs_list else 1.0
        
        # Add relative scores
        for doc in docs_list:
            doc['relative_score'] = round((doc['score'] / max_score * 100), 1)
        
        # Return processed results with accurate statistics
        processed = {
            'total_docs': len(grouped_docs),       # Count of unique documents matching the query
            'total_hits': total_matches,           # Total number of matches/snippets
            'total_segments': total_segments,      # Total segments matching (from ES)
            'took': results.get('took', 0),        # Query execution time in ms
            'hits': docs_list,                     # Processed hit objects
            'is_exact_count': is_exact,            # Whether the counts are exact or estimates
            'max_score': max_score                 # Maximum score for relative calculations
        }
        
        return processed

    def _extract_metadata(self, source):
        """Extract metadata fields from source document"""
        # CRITICAL FIX: Check if bib_metadata exists in source
        bib_metadata = source.get('bib_metadata', {})
        
        # Extract title with better error handling
        title = "Untitled"
        if bib_metadata and 'titles' in bib_metadata:
            titles = bib_metadata['titles']
            if isinstance(titles, list) and len(titles) > 0:
                if isinstance(titles[0], dict) and 'text' in titles[0]:
                    title = titles[0]['text']
            elif isinstance(titles, dict) and 'text' in titles:
                title = titles['text']
        
        # Extract author with similar careful handling
        author = "Unknown"
        if bib_metadata and 'authors' in bib_metadata:
            authors = bib_metadata['authors']
            if isinstance(authors, list) and len(authors) > 0:
                if isinstance(authors[0], dict) and 'name' in authors[0]:
                    author = authors[0]['name']
            elif isinstance(authors, dict) and 'name' in authors:
                author = authors['name']
        
        # Extract date - simpler as it's not nested
        date = "Unknown"
        if bib_metadata and 'date' in bib_metadata:
            date = bib_metadata['date']
        
        # Extract language
        language = "Unknown"
        if 'language_metadata' in source and 'primary_language' in source['language_metadata']:
            language = source['language_metadata']['primary_language']
        
        return title, author, date, language

    def _add_highlights_to_doc(self, doc, highlights):
        """Add highlights to document, avoiding duplicates"""
        existing_snippets = set(doc['snippets'])
        for highlight in highlights:
            if highlight not in existing_snippets:
                doc['snippets'].append(highlight)
                existing_snippets.add(highlight)