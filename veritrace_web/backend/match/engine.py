# backend/match/engine.py

from veritrace_web.backend.database.es_client import ElasticsearchClient
from veritrace_web.backend.backend_config import logger
import numpy as np
from scipy.spatial.distance import cosine
import time
import math
import json
import threading

from veritrace_web.backend.match.match_config import (
    SEMANTIC_MATCHING, 
    LEXICAL_MATCHING, 
    HYBRID_MATCHING,
    CORPUS_MATCHING,
    VECTOR_FIELDS,
    QUERY_SETTINGS,
    get_config
)


class CancellableMatch:
    def __init__(self):
        self.cancelled = threading.Event()
    
    def cancel(self):
        self.cancelled.set()
        
    def is_cancelled(self):
        return self.cancelled.is_set()

class TextMatchEngine:
    """
    Engine for matching text between documents using vector embeddings
    """
    def __init__(self, mode="standard"):
        self.es_client = ElasticsearchClient()
        # Default vector field to use for embeddings
        from veritrace_web.backend.match.match_config import VECTOR_FIELDS
        self.vector_field = VECTOR_FIELDS["default"]
        # Set the matching mode (standard, comprehensive, or selective)
        self.mode = mode
        logger.info(f"Match engine initialized with mode: {self.mode}, using vector field: {self.vector_field}")
    
    def set_matching_mode(self, mode):
        """
        Set the matching mode to use (standard, comprehensive, or selective)
        
        Args:
            mode: One of 'standard', 'comprehensive', or 'selective'
        """
        if mode in ('standard', 'comprehensive', 'selective'):
            self.mode = mode
            logger.info(f"Set matching mode to {mode}")
        else:
            logger.warning(f"Invalid matching mode: {mode}. Using standard.")
            self.mode = "standard"
    
    def set_vector_field(self, field_name):
        """
        Set the vector field to use for embeddings
        
        Available options:
        - vector_default (768 dimensions)
        - vector_intfloat_multilingual-e5-large (1024 dimensions)
        - vector_labse (768 dimensions)
        - vector_setu4993/labse (768 dimensions)
        - vector_xlm-roberta-large (1024 dimensions)
        
        Args:
            field_name: Name of the vector field
        """
        valid_fields = VECTOR_FIELDS["available"]
        
        if field_name in valid_fields:
            self.vector_field = field_name
            logger.info(f"Set vector field to {field_name}")
        else:
            logger.warning(f"Invalid vector field: {field_name}. Using default: {self.vector_field}")
    
    def get_document_passages(self, doc_id, mode=None):
        """
        Retrieve document passages with their embeddings by document ID
        
        Args:
            doc_id: Document ID or path
            
        Returns:
            dict: Document info with passages and their embeddings
        """
        try:
            
            # Use provided mode or instance mode
            active_mode = mode or self.mode
            
            # Initialize variables for pagination
            all_passages = []
            from_index = 0
            page_size = get_config("query", active_mode)["passage_query_size"]  # Use configured page size
            doc_info = {
                "id": doc_id,
                "title": "",
                "filename": ""
            }
            
            # Use pagination to retrieve all passages
            while True:
                # Query to get passages for a document with pagination
                query = {
                    "query": {
                        "bool": {
                            "must": [
                                {
                                    "term": {
                                        "doc_id.keyword": doc_id
                                    }
                                },
                                {
                                    "exists": {
                                        "field": self.vector_field
                                    }
                                }
                            ]
                        }
                    },
                    "from": from_index,
                    "size": page_size,
                    "_source": [
                        "passage_id",
                        "parent_passage_id",
                        "text",
                        self.vector_field,
                        "start_char",
                        "end_char",
                        "segment_type",
                        "filename",
                        "doc_id"
                    ]
                }
                
                response = self.es_client.search(query)
                hits = response.get('hits', {}).get('hits', [])
                
                # If no more results, break the loop
                if not hits:
                    break
                    
                # Process this batch of passages
                batch_passages = []
                for hit in hits:
                    source = hit['_source']
                    
                    # Update document info if not set
                    if not doc_info["filename"] and "filename" in source:
                        doc_info["filename"] = source["filename"]
                        doc_info["title"] = source.get("title", source["filename"])
                    
                    # Extract passage data
                    passage = {
                        "id": source.get("passage_id", hit["_id"]),
                        "text": source.get("text", ""),
                        "embedding": source.get(self.vector_field),
                        "start_char": source.get("start_char", 0),
                        "end_char": source.get("end_char", 0),
                        "segment_type": source.get("segment_type", "passage")
                    }
                    
                    # Only add passages with text and embeddings
                    if passage["text"] and passage["embedding"]:
                        batch_passages.append(passage)
                
                # Add batch to all passages
                all_passages.extend(batch_passages)
                logger.info(f"Retrieved {len(all_passages)} passages so far for document {doc_id}")
                
                # Move to next page
                from_index += page_size
                
                # Check if we've retrieved all passages
                total = response.get('hits', {}).get('total', {}).get('value', 0)
                if from_index >= total:
                    logger.info(f"Retrieved all {total} passages for document {doc_id}")
                    break
            
            # Return document info with all passages
            return {
                "doc_info": doc_info,
                "passages": all_passages,
                "total_passages": len(all_passages)
            }
            
        except Exception as e:
            logger.error(f"Error retrieving document passages: {str(e)}")
            raise
    
    def get_document_content(self, doc_id):
        """
        Retrieve the full document content by document ID
        
        Args:
            doc_id: Document ID or path
            
        Returns:
            dict: Document content
        """
        try:
            # If doc_id is a path, use it directly
            if '/' in doc_id:
                query = {
                    "query": {
                        "term": {
                            "file_path.keyword": doc_id
                        }
                    }
                }
            else:
                # Otherwise, query by ID
                query = {
                    "query": {
                        "term": {
                            "doc_id.keyword": doc_id
                        }
                    }
                }
            
            response = self.es_client.search(query)
            
            # Extract the document from the response
            if response.get('hits', {}).get('total', {}).get('value', 0) > 0:
                doc = response['hits']['hits'][0]['_source']
                return {
                    'id': doc.get('doc_id', response['hits']['hits'][0]['_id']),
                    'title': doc.get('bib_metadata', {}).get('titles', [{}])[0].get('text', ''),
                    'filename': doc.get('filename', ''),
                    'content': doc.get('text', ''),
                    'metadata': self._extract_metadata(doc)
                }
            
            return None
        
        except Exception as e:
            logger.error(f"Error retrieving document content: {str(e)}")
            raise
    
    def _extract_metadata(self, doc):
        """
        Extract metadata from document
        
        Args:
            doc: Document object from Elasticsearch
            
        Returns:
            dict: Document metadata
        """
        metadata = {}
        
        # Extract basic metadata
        if 'bib_metadata' in doc:
            bib = doc['bib_metadata']
            
            # Authors
            if 'authors' in bib and isinstance(bib['authors'], list) and len(bib['authors']) > 0:
                metadata['author'] = bib['authors'][0].get('name', '')
            
            # Date
            metadata['date'] = bib.get('date', '')
            
            # Language
            if 'languages' in bib and isinstance(bib['languages'], list) and len(bib['languages']) > 0:
                metadata['language'] = bib['languages'][0].get('text', '')
        
        # Extract language metadata if not in bib_metadata
        if 'language' not in metadata and 'language_metadata' in doc:
            lang_meta = doc['language_metadata']
            metadata['language'] = lang_meta.get('primary_language', '')
        
        # Add path
        metadata['path'] = doc.get('file_path', '')
        
        return metadata
    
    def lexical_match_documents(self, source_file, comparison_file, min_similarity_score=None, max_results=None, page=1, page_size=20, mode=None):
        """
        Match text between two files using lexical similarity (BM25 + term overlap)
        
        Args:
            source_file: Source file name
            comparison_file: Comparison file name
            min_similarity_score: Minimum similarity score threshold (0.0 to 1.0)
            max_results: Maximum number of results to return
            page: Page number for pagination (starting from 1)
            page_size: Number of results per page
            
        Returns:
            dict: Match results with document information and similarity scores
        """
        start_time = time.time()
        
        # Use provided mode or instance mode
        active_mode = mode or self.mode
        
        # Get the appropriate configuration for the current mode
        lexical_config = get_config("lexical", active_mode)
        
        # Use provided parameters or defaults from config
        min_similarity_score = min_similarity_score if min_similarity_score is not None else lexical_config["min_similarity_score"]
        max_results = max_results if max_results is not None else lexical_config["max_results"]
        
        # Ensure filenames have .txt extension
        if not source_file.endswith('.txt'):
            source_file = f"{source_file}.txt"
        
        if not comparison_file.endswith('.txt'):
            comparison_file = f"{comparison_file}.txt"
        
        logger.info(f"Lexical matching documents: {source_file} and {comparison_file}")
        logger.info(f"Using mode: {active_mode}, min_score: {min_similarity_score}, max_results: {max_results}")
        
        try:
            # Get basic file info
            source_info = self._get_file_info(source_file, mode=active_mode)
            comparison_info = self._get_file_info(comparison_file, mode=active_mode)
            
            # Calculate pagination offsets
            from_index = (page - 1) * page_size
            
            # Get all passages from source file
            source_passages = self.get_file_passages(source_file, mode=active_mode)
            
            if not source_passages:
                return {
                    'matches': [],
                    'source_doc': source_info,
                    'comparison_doc': comparison_info,
                    'query_time_ms': 0,
                    'total_matches': 0,
                    'page': page,
                    'page_size': page_size,
                    'total_pages': 0,
                    'match_type': 'lexical',
                    'mode': active_mode,
                    'status': 'No source passages found'
                }
            
            # Track progress and matches
            progress = 0
            all_matches = []
            total_source_passages = len(source_passages)
            processed_passages = 0
            skipped_passages = 0
            total_potential_matches = 0  # Track total potential matches
            
            # Process source passages in batches to show progress
            batch_size = get_config("corpus", active_mode)["batch_size"]  # Use configured batch size
            for i in range(0, total_source_passages, batch_size):
                batch_passages = source_passages[i:i+batch_size]
                batch_matches = []
                
                for source_passage in batch_passages:
                    # Check if passage is too short to meaningfully match
                    words = [w for w in source_passage.get('text', '').split() if len(w) > lexical_config["min_word_length"]]
                    if len(words) < 3:
                        skipped_passages += 1
                        continue
                    
                    # Use BM25 to find similar passages
                    bm25_result = self._bm25_search(
                        comparison_file, 
                        source_passage, 
                        min_similarity_score,
                        max_results,
                        lexical_config,
                        active_mode
                    )
                    
                    processed_passages += 1
                    batch_matches.extend(bm25_result['matches'])
                    
                    # Add to the total potential matches count
                    total_potential_matches += bm25_result['total_potential_matches']
                
                # Add batch results to all matches
                all_matches.extend(batch_matches)
                
                # Update progress
                progress = min(100, int((i + len(batch_passages)) / total_source_passages * 100))
                logger.info(f"Lexical matching progress: {progress}% ({i + len(batch_passages)}/{total_source_passages})")
            
            # Sort matches by similarity score (descending)
            all_matches.sort(key=lambda x: x['similarity_score'], reverse=True)
            
            # Calculate average similarity across ALL matches, not just this page
            average_similarity = sum(match['similarity_score'] for match in all_matches) / len(all_matches) if all_matches else 0
            
            # Collect all similarity scores for distribution calculation
            all_similarity_scores = [match['similarity_score'] for match in all_matches]
            
            # Import the calculate_score_distribution function
            from veritrace_web.backend.match.match_metrics import calculate_score_distribution
            
            # Calculate distribution for all similarity scores we've collected
            # If we don't have enough scores, we'll estimate the distribution
            # total_potential_matches = len(all_matches)  # For lexical, we usually have all matches
            
            if len(all_similarity_scores) < total_potential_matches * 0.5:
                # We have less than half of the potential matches' scores
                # Use what we have but note it's an estimation
                logger.info(f"Calculating estimated score distribution from {len(all_similarity_scores)} scores out of {total_potential_matches} potential matches")
                is_estimated_distribution = True
            else:
                logger.info(f"Calculating score distribution from {len(all_similarity_scores)} scores")
                is_estimated_distribution = False
                
            # Calculate the distribution
            score_distribution_all = calculate_score_distribution(all_similarity_scores)
            
            # Apply max_results limit if specified
            if max_results > 0 and len(all_matches) > max_results:
                limited_matches = all_matches[:max_results]
                logger.info(f"Limiting matches to max_results: {max_results} (from {len(all_matches)} total)")
            else:
                limited_matches = all_matches
            
            # Calculate total pages
            total_matches = len(limited_matches)
            total_pages = math.ceil(total_matches / page_size) if total_matches > 0 else 0
            
            # Apply pagination
            from_index = (page - 1) * page_size
            paginated_matches = limited_matches[from_index:from_index + page_size]
            
            # Count actual source and comparison documents
            source_passage_count = len(source_passages)
            comparison_passage_count = self._count_document_passages(comparison_file, mode=active_mode)
            total_comparisons = source_passage_count * comparison_passage_count
            
            query_time = time.time() - start_time
            
            return {
                'matches': paginated_matches,
                'source_doc': source_info,
                'comparison_doc': comparison_info,
                'query_time_ms': round(query_time * 1000, 2),
                'total_matches': total_matches,
                'total_potential_matches': total_potential_matches,  # Add the total potential matches count
                'page': page,
                'page_size': page_size,
                'total_pages': total_pages,
                'match_type': 'lexical',
                'mode': active_mode,
                'processed_passages': processed_passages,
                'skipped_passages': skipped_passages,
                'source_passage_count': source_passage_count,
                'comparison_passage_count': comparison_passage_count,
                'total_comparisons': total_comparisons,
                'average_similarity': average_similarity,
                'max_results_limit': max_results,
                'matching_details': 'Term overlap + BM25 ranking',
                'score_distribution_all': score_distribution_all,  # Add the distribution
                'score_distribution_estimated': is_estimated_distribution  # Flag if it's estimated
            }
            
        except Exception as e:
            logger.error(f"Error lexical matching documents: {str(e)}")
            return {
                'error': str(e),
                'matches': [],
                'source_doc': None,
                'comparison_doc': None,
                'query_time_ms': 0,
                'match_type': 'lexical',
                'mode': active_mode
            }

    def _bm25_search(self, comparison_file, source_passage, min_similarity_score, max_results, lexical_config=None, mode=None):
        """
        Perform BM25 search to find similar passages
        
        Args:
            comparison_file: Comparison file name
            source_passage: Source passage with text
            min_similarity_score: Minimum similarity score threshold
            max_results: Maximum number of results to return
            lexical_config: Lexical matching configuration (optional)
            
        Returns:
            dict: Dictionary containing matches and total potential matches count
        """
        try:
            # Use provided mode or instance mode
            active_mode = mode or self.mode
            
            # Use provided config or get from current mode
            if lexical_config is None:
                lexical_config = get_config("lexical", active_mode)
                    
            source_text = source_passage.get('text', '')
            
            if not source_text:
                return {'matches': [], 'total_potential_matches': 0}
            
            # Special case: check if the exact same text exists in the comparison document
            # This ensures identical passages get 100% similarity
            exact_match_query = {
                "query": {
                    "bool": {
                        "must": [
                            {
                                "term": {
                                    "filename": comparison_file
                                }
                            },
                            {
                                "match_phrase": {
                                    "text": {
                                        "query": source_text.strip(),  # ADD .strip()
                                        "slop": 0                      # ADD this line
                                    }
                                }
                            }
                        ]
                    }
                },
                "size": 1,
                "_source": ["passage_id", "text", "start_char", "end_char", "segment_type"]
            }
            
            exact_match_response = self.es_client.search(exact_match_query)
            exact_matches = exact_match_response.get('hits', {}).get('hits', [])
            
            if exact_matches:
                logger.info(f"Found exact match for passage")
                exact_match = exact_matches[0]
                
                # Create a 100% similarity match for identical text
                exact_match_obj = {
                    'source_passage_id': source_passage.get('id', ''),
                    'comparison_passage_id': exact_match['_id'],
                    'source_passage': source_text,
                    'comparison_passage': exact_match['_source'].get('text', ''),
                    'similarity_score': 1.0,  # 100% similarity
                    'is_exact_match': True
                }
                
                # Add highlighting for exact match
                _, _, highlighting_info = self.highlight_matching_terms(
                    exact_match_obj['source_passage'], 
                    exact_match_obj['comparison_passage'],
                    'lexical'
                )
                exact_match_obj['highlighting'] = highlighting_info
                
                logger.info(f"Added highlighting to exact match: {json.dumps(highlighting_info)}")
                
                return {'matches': [exact_match_obj], 'total_potential_matches': 1}
            
            # Skip very short passages (less than 3 words)
            words = [w for w in source_text.split() if len(w) > lexical_config["min_word_length"]]
            if len(words) < 3:
                logger.info(f"Skipping very short passage: '{source_text}'")
                return {'matches': [], 'total_potential_matches': 0}
            
            # Extract meaningful terms for the query (filter out very short terms)
            terms = [term for term in words if len(term) > lexical_config["min_term_length"]]
            if not terms:
                return {'matches': [], 'total_potential_matches': 0}
            
            # PHASE 1: Estimate total potential matches
            # Create a query to count potential matches
            should_clauses = []
            for term in terms:
                should_clauses.append({
                    "term": {
                        "text": {
                            "value": term,
                            "boost": 1.0
                        }
                    }
                })
            
            # Add a fuzzy match component to catch near-matches with spelling variations
            should_clauses.append({
                "match": {
                    "text": {
                        "query": source_text,
                        "fuzziness": "AUTO",
                        "boost": 0.5  # Lower boost to avoid overwhelming term matches
                    }
                }
            })
            
            # Build a count query with more relaxed parameters to estimate total matches
            min_should_match = max(1, int(len(terms) * (lexical_config["minimum_should_match_percent"] - 10) / 100))
            count_query = {
                "query": {
                    "bool": {
                        "must": [
                            {
                                "term": {
                                    "filename": comparison_file
                                }
                            }
                        ],
                        "should": should_clauses,
                        "minimum_should_match": min_should_match  # More relaxed for estimation
                    }
                }
            }
            
            # Execute count query
            count_response = self.es_client.count(count_query)
            total_potential_matches = count_response.get('count', 0)
            
            # PHASE 2: Get actual matches with filtering
            # Build a more sophisticated BM25 query
            query = {
                "query": {
                    "bool": {
                        "must": [
                            {
                                "term": {
                                    "filename": comparison_file
                                }
                            }
                        ],
                        "should": should_clauses,
                        "minimum_should_match": max(1, int(len(terms) * lexical_config["minimum_should_match_percent"] / 100)) 
                    }
                },
                "min_score": lexical_config["min_score"],
                "size": max(max_results * 2, 100),  # Get more results to filter
                "_source": ["passage_id", "text", "start_char", "end_char", "segment_type"]
            }
            
            # Execute search
            response = self.es_client.search(query)
            
            # Process results
            matches = []
            if response.get('hits', {}).get('hits'):
                max_score = response['hits']['max_score'] or 1.0
                
                for hit in response['hits']['hits']:
                    # Extract comparison text
                    comparison_text = hit['_source'].get('text', '')
                    
                    # Calculate a more realistic similarity score based on term overlap
                    raw_score = hit.get('_score', 0)
                    
                    # Calculate a more meaningful similarity based on Jaccard similarity of terms
                    source_terms = set(term.lower() for term in source_text.split() if len(term) > 2)
                    comparison_terms = set(term.lower() for term in comparison_text.split() if len(term) > 2)
                    
                    if not source_terms or not comparison_terms:
                        continue
                    
                    # Get the minimum word length from config
                    overlap_min_length = lexical_config["overlap_min_word_length"]

                    # Filter out short words for overlap calculation
                    source_terms_filtered = set(term.lower() for term in source_text.split() 
                                            if len(term) > overlap_min_length)
                    comparison_terms_filtered = set(term.lower() for term in comparison_text.split() 
                                                if len(term) > overlap_min_length)

                    # Calculate intersection and union of filtered terms
                    intersection = source_terms_filtered.intersection(comparison_terms_filtered)
                    union = source_terms_filtered.union(comparison_terms_filtered)

                    # Calculate Jaccard similarity with filtered terms
                    jaccard_similarity = len(intersection) / len(union) if union else 0
                    
                    bm25_normalized = min(1.0, raw_score / max_score)
                    # Combine BM25 and Jaccard for a better score
                    combined_score = (jaccard_similarity * lexical_config["jaccard_weight"]) + (bm25_normalized * lexical_config["bm25_weight"])
                    
                    # Only include matches with a reasonable score
                    if combined_score >= min_similarity_score and len(intersection) >= lexical_config["min_terms_overlap"]:
                        matches.append({
                            'source_passage_id': source_passage.get('id', ''),
                            'comparison_passage_id': hit['_id'],
                            'source_passage': source_text,
                            'comparison_passage': comparison_text,
                            'similarity_score': float(combined_score),
                            'common_terms': len(intersection),
                            'total_terms': len(union)
                        })
                
                # Sort by similarity score
                matches.sort(key=lambda x: x['similarity_score'], reverse=True)
                
                # Add highlighting to each match
                for match in matches:
                    _, _, highlighting_info = self.highlight_matching_terms(
                        match['source_passage'], 
                        match['comparison_passage'],
                        'lexical'
                    )
                    match['highlighting'] = highlighting_info
                    logger.info(f"Added highlighting to match with similarity {match['similarity_score']}")
                
                # Limit to max_results
                matches = matches[:max_results]
                
                # Ensure we have a reasonable count (especially if estimation failed)
                if total_potential_matches < len(matches):
                    total_potential_matches = len(matches)
                elif total_potential_matches == 0 and len(matches) > 0:
                    # If estimation completely failed but we found matches, estimate conservatively
                    total_potential_matches = len(matches) * 2
                    
                # If our estimation is unreasonably high, cap it based on comparison document size
                if total_potential_matches > 10000:  # Arbitrary large number
                    logger.warning(f"Potential match count seems unreasonably high: {total_potential_matches}, capping estimate")
                    total_potential_matches = min(total_potential_matches, 10000)
                    
                logger.info(f"Found {len(matches)} BM25 matches after filtering, estimated {total_potential_matches} total potential matches")
                    
                return {'matches': matches, 'total_potential_matches': total_potential_matches}
            
            return {'matches': [], 'total_potential_matches': total_potential_matches}
        except Exception as e:
            logger.error(f"Error in BM25 search: {str(e)}")
            return {'matches': [], 'total_potential_matches': 0}

    # Add this helper method to calculate character-level similarity
    def _calculate_character_similarity(self, text1, text2):
        """Calculate character-level similarity between two texts"""
        # Remove spaces, punctuation, and case for comparison
        def normalize(text):
            return ''.join(c.lower() for c in text if c.isalnum())
        
        norm1 = normalize(text1)
        norm2 = normalize(text2)
        
        if not norm1 or not norm2:
            return 0.0
        
        # Ensure the shorter text is first
        if len(norm1) > len(norm2):
            norm1, norm2 = norm2, norm1
        
        # Calculate Levenshtein distance
        m, n = len(norm1), len(norm2)
        
        # Initialize the distance matrix
        d = [[0 for j in range(n+1)] for i in range(m+1)]
        
        # Fill the matrix
        for i in range(m+1):
            d[i][0] = i
        for j in range(n+1):
            d[0][j] = j
        
        for j in range(1, n+1):
            for i in range(1, m+1):
                if norm1[i-1] == norm2[j-1]:
                    d[i][j] = d[i-1][j-1]
                else:
                    d[i][j] = min(d[i-1][j], d[i][j-1], d[i-1][j-1]) + 1
        
        # Calculate similarity as 1 - normalized_distance
        max_len = max(len(norm1), len(norm2))
        distance = d[m][n]
        similarity = 1.0 - (distance / max_len)
        
        return similarity

    
    def highlight_matching_terms(self, source_text, comparison_text, match_type='lexical', mode=None):
        """
        Identify and highlight matching terms between two passages
        
        Args:
            source_text: Source passage text
            comparison_text: Comparison passage text
            match_type: Type of matching ('lexical', 'semantic', or 'hybrid')
            
        Returns:
            tuple: (highlighted_source, highlighted_comparison, matching_terms)
        """
        
        # Use provided mode or instance mode
        active_mode = mode or self.mode
        
        # Get appropriate lexical configuration
        lexical_config = get_config("lexical", active_mode)
        
        # Don't highlight for pure semantic matching
        if match_type == 'semantic':
            return source_text, comparison_text, {
                "single_terms": [],  # Return empty arrays with consistent structure
                "phrases": []
            }
        
        # For lexical or hybrid matching, identify significant overlapping terms
        source_terms = set([term.lower() for term in source_text.split() 
                        if len(term) > lexical_config["min_term_length"]])
        comparison_terms = set([term.lower() for term in comparison_text.split() 
                            if len(term) > lexical_config["min_term_length"]])
        
        # Find common terms
        common_terms = source_terms.intersection(comparison_terms)
        
        # Filter out very short words (configurable threshold)
        min_significant_length = 4  # Minimum length for term to be considered significant
        significant_terms = [term for term in common_terms 
                            if len(term) > min_significant_length]
        
        # Ensure terms are strings for serialization
        significant_terms = [str(term) for term in significant_terms]
        
        # Limit to most significant terms (longest ones first)
        max_terms = 15  # Maximum number of single terms to highlight
        significant_terms.sort(key=len, reverse=True)
        significant_terms = significant_terms[:max_terms]
        
        # For lexical matching, also attempt to find multi-word phrases
        matching_phrases = []
        if match_type == 'lexical' or match_type == 'hybrid':
            # Clean and tokenize text for phrase matching
            source_words = [w.lower() for w in source_text.split() 
                        if len(w) > lexical_config["min_word_length"]]
            comparison_words = [w.lower() for w in comparison_text.split() 
                            if len(w) > lexical_config["min_word_length"]]
            
            # Look for phrases (sequences of 3+ words)
            min_phrase_length = 3
            for i in range(len(source_words) - min_phrase_length + 1):
                for j in range(len(comparison_words) - min_phrase_length + 1):
                    phrase_length = 0
                    while (i + phrase_length < len(source_words) and 
                        j + phrase_length < len(comparison_words) and 
                        source_words[i + phrase_length] == comparison_words[j + phrase_length]):
                        phrase_length += 1
                    
                    if phrase_length >= min_phrase_length:
                        matching_phrase = " ".join(source_words[i:i+phrase_length])
                        # Only include if phrase is long enough
                        if len(matching_phrase) >= 10:  # Minimum character length for phrases
                            matching_phrases.append({
                                "phrase": str(matching_phrase),
                                "length": int(phrase_length),
                                "highlight_type": "phrase"  # Specify this is a phrase highlight
                            })
            
            # Limit number of phrases to highlight
            max_phrases = 10  # Maximum number of phrases to highlight
            matching_phrases.sort(key=lambda x: x["length"], reverse=True)
            matching_phrases = matching_phrases[:max_phrases]
        
        # Add metadata to terms too
        significant_terms_with_metadata = []
        for term in significant_terms:
            significant_terms_with_metadata.append({
                "term": term,
                "highlight_type": "term"  # Specify this is a term highlight
            })
        
        # Prepare highlight data
        highlight_info = {
            "terms": significant_terms_with_metadata,
            "phrases": matching_phrases,
            "config": {
                "term_color": "rgba(173, 216, 230, 0.5)",  # Light blue for single terms
                "phrase_color": "rgba(173, 216, 230, 0.5)",  # Gold for phrases as another option: "rgba(255, 215, 0, 0.7)"
                "max_terms": max_terms,
                "max_phrases": max_phrases
            }
        }
        
        try:
            # Test serialization to catch any JSON issues early
            json_test = json.dumps(highlight_info)
            logger.debug(f"Successfully serialized highlighting info: {json_test[:100]}...")
        except Exception as e:
            logger.error(f"JSON serialization error in highlighting info: {str(e)}")
            # Return a safe fallback if serialization fails
            return source_text, comparison_text, {"terms": [], "phrases": [], "config": {}}
        
        return source_text, comparison_text, highlight_info
    
    def corpus_match_documents(self, source_doc_id, min_similarity_score=None, max_results=None, vector_field=None, page=1, page_size=20, match_type='semantic', semantic_weight=None, mode=None):
        """
        Match text between source document and all other documents in the corpus
        
        Args:
            source_doc_id: Source document ID
            min_similarity_score: Minimum similarity threshold
            max_results: Maximum results to return
            vector_field: Vector field to use
            page: Page number
            page_size: Results per page
            match_type: Type of matching (semantic, lexical, hybrid)
            semantic_weight: Weight for semantic component in hybrid matching
            
        Returns:
            dict: Match results across corpus
        """
        start_time = time.time()
        
        # Use provided mode or instance mode
        active_mode = mode or self.mode
        
        # Get appropriate configuration based on match type and mode
        if match_type == 'lexical':
            config = get_config("lexical", active_mode)
            min_similarity_score = min_similarity_score if min_similarity_score is not None else config["min_similarity_score"]
            max_results = max_results if max_results is not None else config["max_results"]
        elif match_type == 'hybrid':
            config = get_config("hybrid", active_mode)
            min_similarity_score = min_similarity_score if min_similarity_score is not None else config["min_similarity_score"]
            max_results = max_results if max_results is not None else config["max_results"]
            semantic_weight = semantic_weight if semantic_weight is not None else config["default_semantic_weight"]
        else:  # semantic
            config = get_config("semantic", active_mode)
            min_similarity_score = min_similarity_score if min_similarity_score is not None else config["min_similarity_score"]
            max_results = max_results if max_results is not None else config["max_results"]
        
        corpus_config = get_config("corpus", active_mode)
        
        try:
            # Get list of all documents
            all_documents = self._list_all_documents()
            
            # Remove source document from the list
            corpus_documents = [doc for doc in all_documents if doc != source_doc_id]
            
            # Get source document info
            source_info = self._get_file_info(source_doc_id, mode=active_mode)
            
            logger.info(f"Comparing {source_doc_id} against {len(corpus_documents)} documents in corpus")
            logger.info(f"Using mode: {active_mode}, match_type: {match_type}, min_score: {min_similarity_score}")
            
            # Check if there are any documents to compare against
            if not corpus_documents:
                logger.warning(f"No corpus documents to compare against {source_doc_id}")
                return {
                    'error': "No other documents found in corpus for comparison",
                    'matches': [],
                    'source_doc': source_info,
                    'comparison_doc': {'id': '__CORPUS__', 'title': 'Entire Corpus', 'filename': 'corpus'},
                    'query_time_ms': round((time.time() - start_time) * 1000, 2),
                    'vector_field_used': vector_field or self.vector_field,
                    'match_type': match_type,
                    'mode': active_mode,
                    'corpus_comparison': True,
                    'processed_documents': 0,
                    'total_documents': 0,
                    'total_matches': 0,
                    'total_potential_matches': 0
                }
            
            # Store all matches
            all_matches = []
            processed_documents = 0
            total_potential_matches = 0  # Track total potential matches across corpus
            
            # Process documents in batches to show progress
            batch_size = corpus_config["batch_size"]
            
            for i in range(0, len(corpus_documents), batch_size):
                batch_docs = corpus_documents[i:i+batch_size]
                
                for comparison_doc_id in batch_docs:
                    try:
                        # Perform matching based on the match type
                        if match_type == 'lexical':
                            result = self.lexical_match_documents(
                                source_doc_id, 
                                comparison_doc_id,
                                min_similarity_score,
                                max_results // 2,  # Divide max_results to avoid too many matches
                                1,  # First page
                                max_results // 2,   # Use as page size to get all in one request
                                mode=active_mode
                            )
                        elif match_type == 'hybrid':
                            result = self.hybrid_match_documents(
                                source_doc_id, 
                                comparison_doc_id,
                                min_similarity_score,
                                max_results // 2,
                                vector_field,
                                1,
                                max_results // 2,
                                semantic_weight,
                                mode=active_mode
                            )
                        else:  # Default to semantic
                            result = self.match_documents(
                                source_doc_id, 
                                comparison_doc_id,
                                min_similarity_score,
                                max_results // 2,
                                vector_field,
                                1,
                                max_results // 2,
                                mode=active_mode
                            )
                        
                        # Get comparison document info
                        comparison_info = result.get('comparison_doc', self._get_file_info(comparison_doc_id, mode=active_mode))
                        
                        # Extract matches and add document info
                        matches = result.get('matches', [])
                        for match in matches:
                            # Add document info to each match
                            match['doc_info'] = comparison_info
                            all_matches.append(match)
                        
                        # Add to total potential matches
                        total_potential_matches += result.get('total_potential_matches', len(matches))
                        
                        processed_documents += 1
                        
                    except Exception as e:
                        logger.warning(f"Error processing document {comparison_doc_id}: {str(e)}")
                        processed_documents += 1
                        continue
                
                # Log progress
                progress = min(100, int((processed_documents / len(corpus_documents)) * 100))
                logger.info(f"Corpus comparison progress: {progress}% ({processed_documents}/{len(corpus_documents)})")
            
            # Sort all matches by similarity score
            all_matches.sort(key=lambda x: x['similarity_score'], reverse=True)
            
            # Apply max results limit
            if max_results > 0 and len(all_matches) > max_results:
                limited_matches = all_matches[:max_results]
                logger.info(f"Limiting corpus matches to max_results: {max_results} (from {len(all_matches)} total)")
            else:
                limited_matches = all_matches
            
            # Calculate total pages
            total_matches = len(limited_matches)
            total_pages = math.ceil(total_matches / page_size) if total_matches > 0 else 0
            
            # Apply pagination
            from_index = (page - 1) * page_size
            paginated_matches = limited_matches[from_index:from_index + page_size]
            
            # Calculate average similarity
            average_similarity = sum(match['similarity_score'] for match in all_matches) / len(all_matches) if all_matches else 0
            
            # Prepare the response
            query_time = time.time() - start_time
            
            return {
                'matches': paginated_matches,
                'source_doc': source_info,
                'comparison_doc': {'id': '__CORPUS__', 'title': 'Entire Corpus', 'filename': 'corpus'},
                'query_time_ms': round(query_time * 1000, 2),
                'total_matches': total_matches,
                'total_potential_matches': total_potential_matches,  # Add total potential matches
                'page': page,
                'page_size': page_size,
                'total_pages': total_pages,
                'vector_field_used': vector_field or self.vector_field,
                'match_type': match_type,
                'mode': active_mode,
                'corpus_comparison': True,
                'processed_documents': processed_documents,
                'total_documents': len(corpus_documents),
                'skipped_documents': len(corpus_documents) - processed_documents,
                'average_similarity': average_similarity,
                'max_results_limit': max_results,
                'matches_found_count': len(all_matches),  # Total matches found before limiting
                'matches_returned_count': len(paginated_matches)  # Matches actually returned
            }
            
        except Exception as e:
            logger.error(f"Error in corpus matching: {str(e)}")
            return {
                'error': str(e),
                'matches': [],
                'source_doc': None,
                'comparison_doc': None,
                'query_time_ms': round((time.time() - start_time) * 1000, 2),
                'vector_field_used': vector_field or self.vector_field,
                'match_type': match_type,
                'mode': active_mode,
                'corpus_comparison': True,
                'total_potential_matches': 0
            }
            
    
    def process_corpus_batch(self, source_doc_id, min_similarity_score=None, max_results=None, vector_field=None, match_type='semantic', semantic_weight=None, batch_index=0, batch_size=None, mode=None):
        """
        Process a batch of documents for corpus comparison
        
        Args:
            source_doc_id: Source document ID
            min_similarity_score: Minimum similarity threshold
            max_results: Maximum results to return
            vector_field: Vector field to use
            match_type: Type of matching (semantic, lexical, hybrid)
            semantic_weight: Weight for semantic component in hybrid matching
            batch_index: Starting index of the batch
            batch_size: Number of documents to process in this batch
            
        Returns:
            dict: Match results for this batch
        """
        start_time = time.time()
        
        # Use provided mode or instance mode
        active_mode = mode or self.mode
        
        # Get appropriate configuration based on match type and mode
        if match_type == 'lexical':
            config = get_config("lexical", active_mode)
            min_similarity_score = min_similarity_score if min_similarity_score is not None else config["min_similarity_score"]
            max_results = max_results if max_results is not None else config["max_results"]
        elif match_type == 'hybrid':
            config = get_config("hybrid", active_mode)
            min_similarity_score = min_similarity_score if min_similarity_score is not None else config["min_similarity_score"]
            max_results = max_results if max_results is not None else config["max_results"]
            semantic_weight = semantic_weight if semantic_weight is not None else config["default_semantic_weight"]
        else:  # semantic
            config = get_config("semantic", active_mode)
            min_similarity_score = min_similarity_score if min_similarity_score is not None else config["min_similarity_score"]
            max_results = max_results if max_results is not None else config["max_results"]
        
        corpus_config = get_config("corpus", active_mode)
        batch_size = batch_size if batch_size is not None else corpus_config["batch_size"]
        
        try:
            # Get list of all documents
            all_documents = self._list_all_documents()
            
            # Remove source document from the list
            corpus_documents = [doc for doc in all_documents if doc != source_doc_id]
            
            # Get source document info
            source_info = self._get_file_info(source_doc_id, mode=active_mode)
            
            # Calculate batch boundaries
            batch_start = min(batch_index, len(corpus_documents))
            batch_end = min(batch_start + batch_size, len(corpus_documents))
            
            if batch_start >= len(corpus_documents):
                return {
                    'matches': [],
                    'source_doc': source_info,
                    'batch_processed': 0,
                    'total_documents': len(corpus_documents),
                    'batch_index': batch_index,
                    'batch_size': batch_size,
                    'batch_complete': True,
                    'query_time_ms': 0,
                    'mode': active_mode
                }
            
            # Get the documents for this batch
            batch_documents = corpus_documents[batch_start:batch_end]
            
            logger.info(f"Processing batch {batch_start}-{batch_end} of {len(corpus_documents)} documents")
            logger.info(f"Using mode: {active_mode}, match_type: {match_type}, min_score: {min_similarity_score}")
            
            # Store all matches
            all_matches = []
            processed_documents = 0
            
            for comparison_doc_id in batch_documents:
                try:
                    # Perform matching based on the match type
                    if match_type == 'lexical':
                        result = self.lexical_match_documents(
                            source_doc_id, 
                            comparison_doc_id,
                            min_similarity_score,
                            max_results // 2,  # Divide max_results to avoid too many matches
                            1,  # First page
                            max_results // 2, # Use as page size to get all in one request
                            mode=active_mode 
                        )
                    elif match_type == 'hybrid':
                        result = self.hybrid_match_documents(
                            source_doc_id, 
                            comparison_doc_id,
                            min_similarity_score,
                            max_results // 2,
                            vector_field,
                            1,
                            max_results // 2,
                            semantic_weight,
                            mode=active_mode
                        )
                    else:  # Default to semantic
                        result = self.match_documents(
                            source_doc_id, 
                            comparison_doc_id,
                            min_similarity_score,
                            max_results // 2,
                            vector_field,
                            1,
                            max_results // 2,
                            mode=active_mode
                        )
                    
                    # Get comparison document info
                    comparison_info = result.get('comparison_doc', self._get_file_info(comparison_doc_id, mode=active_mode))
                    
                    # Extract matches and add document info
                    matches = result.get('matches', [])
                    for match in matches:
                        # Add document info to each match
                        match['doc_info'] = comparison_info
                        all_matches.append(match)
                    
                    processed_documents += 1
                    
                except Exception as e:
                    logger.warning(f"Error processing document {comparison_doc_id} in batch: {str(e)}")
                    processed_documents += 1
                    continue
            
            # Sort matches by similarity score
            all_matches.sort(key=lambda x: x['similarity_score'], reverse=True)
            
            # Prepare the response
            query_time = time.time() - start_time
            
            return {
                'matches': all_matches,
                'source_doc': source_info,
                'query_time_ms': round(query_time * 1000, 2),
                'batch_processed': processed_documents,
                'total_documents': len(corpus_documents),
                'batch_index': batch_index,
                'batch_size': batch_size,
                'batch_complete': batch_end >= len(corpus_documents),
                'vector_field_used': vector_field or self.vector_field,
                'match_type': match_type,
                'mode': active_mode
            }
            
        except Exception as e:
            logger.error(f"Error in corpus batch processing: {str(e)}")
            return {
                'error': str(e),
                'matches': [],
                'batch_processed': 0,
                'total_documents': 0,
                'batch_complete': True,
                'mode': active_mode
            }
    
    def _calculate_ocr_corruption_score(self, text):
        """
        Balanced OCR corruption detection - comprehensive but not over-aggressive
        Returns score 0.0-1.0, higher = more corrupted
        """
        if not text or len(text.strip()) < 5:
            return 0.8  # Short text is suspicious but not necessarily corrupt
        
        text_clean = text.strip()
        total_chars = len(text_clean)
        words = text_clean.split()
        
        if total_chars == 0:
            return 0.8
        
        corruption_indicators = 0
        total_possible = total_chars
        
        # 1. SEVERE corruption patterns (strong indicators)
        severe_patterns = [
            r'[‚„""''«»¿¡§¨°±²³µ¶·¸¹º»¼½¾]',  # Weird punctuation
            r'[А-Я][a-z]|[a-z][А-Я]',  # Mixed Cyrillic-Latin within words
            r'[^\w\s\.\,\;\:\!\?\-\(\)\'\"]{2,}',  # Multiple special chars together
            r'\b[a-zA-ZА-Я]\s[a-zA-ZА-Я]\s[a-zA-ZА-Я]\b',  # Broken words: "w o r d"
            r'[xX]{3,}|[lI1|]{4,}',  # OCR confusion patterns
        ]
        
        # 2. MODERATE corruption patterns (weaker indicators)  
        moderate_patterns = [
            r'[0-9][a-zA-Z]{1,2}[0-9]',  # Mixed numbers/letters: "3a7"
            r'\b[a-zA-Z]{1,2}[0-9]+[a-zA-Z]*\b',  # "a7", "x12b"
            r'[^\x00-\x7F]',  # Non-ASCII characters (but weighted less)
            r'[l1I|]{3}',  # Common OCR confusion (but shorter sequences)
        ]
        
        # Count severe patterns (high weight)
        import re
        severe_matches = 0
        for pattern in severe_patterns:
            matches = len(re.findall(pattern, text_clean))
            severe_matches += matches * 3  # High weight
        
        # Count moderate patterns (lower weight)
        moderate_matches = 0
        for pattern in moderate_patterns:
            matches = len(re.findall(pattern, text_clean))
            moderate_matches += matches * 1  # Lower weight
        
        # 3. Statistical indicators (balanced)
        
        # Ratio of single-character "words" (but not too aggressive)
        if len(words) > 0:
            single_chars = sum(1 for w in words if len(w) == 1 and w.isalpha())
            single_char_ratio = single_chars / len(words)
            if single_char_ratio > 0.4:  # Only penalize if very high
                corruption_indicators += total_chars * (single_char_ratio - 0.4) * 2
        
        # Very short words that aren't common English/Latin
        common_short = {'a', 'an', 'at', 'be', 'by', 'do', 'go', 'he', 'I', 'if', 'in', 'is', 'it', 'my', 'no', 'of', 'on', 'or', 'so', 'to', 'up', 'we'}
        suspicious_short = sum(1 for w in words if 1 <= len(w) <= 2 and w.lower() not in common_short and not w.isdigit())
        if len(words) > 0 and suspicious_short / len(words) > 0.3:
            corruption_indicators += suspicious_short * 2
        
        # Mixed character sets (but allow some mixing for multilingual texts)
        ascii_count = sum(1 for c in text_clean if ord(c) < 128)
        non_ascii_count = total_chars - ascii_count
        if total_chars > 0 and non_ascii_count > 0:
            mixing_ratio = min(ascii_count, non_ascii_count) / total_chars
            if mixing_ratio > 0.2:  # Only penalize significant mixing
                corruption_indicators += total_chars * mixing_ratio * 0.5  # Moderate penalty
        
        # Combine all indicators
        total_corruption = severe_matches + moderate_matches + corruption_indicators
        
        # Calculate final score (capped at 1.0)
        corruption_ratio = min(1.0, total_corruption / total_chars)
        
        # Apply sigmoid-like curve to avoid extreme penalties for borderline cases
        if corruption_ratio < 0.2:
            final_score = corruption_ratio * 0.5  # Light penalty for low corruption
        elif corruption_ratio < 0.5:
            final_score = 0.1 + (corruption_ratio - 0.2) * 1.0  # Moderate scaling
        else:
            final_score = 0.4 + (corruption_ratio - 0.5) * 1.2  # Stronger penalty for high corruption
        
        return min(1.0, final_score)

    def _apply_ocr_corruption_penalty(self, similarity_score, source_text, comparison_text):
        """
        Apply OCR corruption penalty to ACTUAL similarity score (affects thresholding)
        This is the key fix - we modify the similarity score itself, not just ranking
        """
        source_corruption = self._calculate_ocr_corruption_score(source_text)
        comparison_corruption = self._calculate_ocr_corruption_score(comparison_text)
        avg_corruption = (source_corruption + comparison_corruption) / 2
        
        # RELAXED PENALTIES - Less aggressive than before
        if avg_corruption > 0.7:  # Only very high corruption (was 0.6)
            penalty_factor = 0.5  # Less severe penalty (was 0.3)
        elif avg_corruption > 0.5:  # Moderate corruption (was 0.4)
            penalty_factor = 0.7  # More generous (was 0.5-0.6 range)
        elif avg_corruption > 0.3:  # Light corruption (was 0.2)
            penalty_factor = 0.85  # More generous (was 0.8-0.9 range)
        else:
            penalty_factor = 1.0  # No penalty for clean text
        
        adjusted_similarity = similarity_score * penalty_factor
        
        return adjusted_similarity, avg_corruption, penalty_factor

    def _calculate_enhanced_substantiveness_score(self, text):
        """
        Enhanced substantiveness that includes OCR corruption detection
        """
        base_substantiveness = self._calculate_substantiveness_score(text)
        corruption_score = self._calculate_ocr_corruption_score(text)
        
        # Heavily penalize corrupted text
        if corruption_score > 0.3:  # High corruption
            # Reduce substantiveness based on corruption level
            penalty = 1.0 - corruption_score
            adjusted_substantiveness = base_substantiveness * penalty
        else:
            adjusted_substantiveness = base_substantiveness
        
        return max(0.0, adjusted_substantiveness)
    
    def _calculate_substantiveness_score(self, text):
        """
        Calculate how substantive/meaningful a text passage is
        Returns score 0.0-1.0, higher = more substantive
        """
        if not text or len(text.strip()) < 10:
            return 0.0
        
        words = text.split()
        if len(words) < 3:
            return 0.1
        
        # Count different types of content
        letters = sum(1 for c in text if c.isalpha())
        digits = sum(1 for c in text if c.isdigit())
        total_chars = len(text.replace(' ', ''))
        
        if total_chars == 0:
            return 0.0
        
        # Penalize mostly numbers
        number_ratio = digits / total_chars
        if number_ratio > 0.7:  # More than 70% numbers
            return 0.2
        
        # Count meaningful words (> 3 characters, not all numbers)
        meaningful_words = [w for w in words if len(w) > 3 and not w.isdigit() and not w.replace('.', '').replace(',', '').isdigit()]
        
        if len(meaningful_words) < 2:
            return 0.3
        
        # Boost score for more meaningful words
        meaningful_ratio = len(meaningful_words) / len(words)
        base_score = min(0.9, meaningful_ratio * 1.2)
        
        # Boost for longer meaningful content
        if len(text) > 50 and len(meaningful_words) > 5:
            base_score += 0.1
        
        return min(1.0, base_score)
    
    def hybrid_match_documents(self, source_file, comparison_file, min_similarity_score=None, max_results=None, vector_field=None, page=1, page_size=20, semantic_weight=None, mode=None):
        """
        Match text between two files using both lexical (BM25) and semantic (vector) similarity

        Args:
            source_file: Source file name
            comparison_file: Comparison file name
            min_similarity_score: Minimum similarity score threshold (0.0 to 1.0)
            max_results: Maximum number of results to return
            vector_field: Vector field to use for embeddings
            page: Page number for pagination (starting from 1)
            page_size: Number of results per page
            semantic_weight: Weight to give semantic results (0.0 to 1.0)
            mode: Matching mode (standard, comprehensive, or selective)
                    
        Returns:
            dict: Match results with document information and similarity scores
        """

        start_time = time.time()
        
        # Use provided mode or instance mode
        active_mode = mode or self.mode
        
        # Get the hybrid configuration for current mode
        hybrid_config = get_config("hybrid", active_mode)
        
        # Use provided parameters or defaults from config
        min_similarity_score = min_similarity_score if min_similarity_score is not None else hybrid_config["min_similarity_score"]
        max_results = max_results if max_results is not None else hybrid_config["max_results"]
        semantic_weight = semantic_weight if semantic_weight is not None else hybrid_config["default_semantic_weight"]
        
        # Ensure weights are valid
        lexical_weight = 1.0 - semantic_weight
        
        # Set vector field if provided
        if vector_field:
            self.set_vector_field(vector_field)
        
        # Log settings
        logger.info(f"Hybrid matching documents: {source_file} and {comparison_file}")
        logger.info(f"Using mode: {active_mode}, semantic weight: {semantic_weight}, lexical weight: {lexical_weight}")
        logger.info(f"Using vector field: {self.vector_field}")
        
        try:
            # Run both matching methods with lowered thresholds to get more results to combine
            semantic_results = self.match_documents(
                source_file, comparison_file, 
                min_similarity_score=hybrid_config["semantic_threshold"],
                max_results=max_results * 2,
                vector_field=vector_field,
                page=1,
                page_size=max_results * 2,
                mode=active_mode
            )
            
            lexical_results = self.lexical_match_documents(
                source_file, comparison_file,
                min_similarity_score=hybrid_config["lexical_threshold"],
                max_results=max_results * 2,
                page=1,
                page_size=max_results * 2,
                mode=active_mode
            )
            
            # Check if either result is None or doesn't have 'matches'
            if semantic_results is None or 'matches' not in semantic_results:
                semantic_results = {'matches': [], 'source_doc': None, 'comparison_doc': None, 'total_potential_matches': 0}
            
            if lexical_results is None or 'matches' not in lexical_results:
                lexical_results = {'matches': [], 'source_doc': None, 'comparison_doc': None, 'total_potential_matches': 0}
            
            # Get source and comparison document info
            source_info = semantic_results.get('source_doc') or lexical_results.get('source_doc')
            comparison_info = semantic_results.get('comparison_doc') or lexical_results.get('comparison_doc')
            
            # Track processing stats from both methods
            processed_passages = (semantic_results.get('processed_passages', 0) + 
                                lexical_results.get('processed_passages', 0)) // 2  # Average
            skipped_passages = (semantic_results.get('skipped_passages', 0) + 
                            lexical_results.get('skipped_passages', 0)) // 2  # Average
            
            # Get total potential matches from both methods
            semantic_potential_matches = semantic_results.get('total_potential_matches', 0)
            lexical_potential_matches = lexical_results.get('total_potential_matches', 0)
            
            # Calculate a weighted total of potential matches
            total_potential_matches = int(
                (semantic_potential_matches * semantic_weight) + 
                (lexical_potential_matches * lexical_weight)
            )
            
            # Check if we have matches from either method
            has_semantic_matches = len(semantic_results.get('matches', [])) > 0
            has_lexical_matches = len(lexical_results.get('matches', [])) > 0
            
            logger.info(f"Semantic matches: {len(semantic_results.get('matches', []))}, Lexical matches: {len(lexical_results.get('matches', []))}")
            logger.info(f"Semantic potential: {semantic_potential_matches}, Lexical potential: {lexical_potential_matches}")
            
            # Combine and score the results
            combined_matches = {}
            
            # Process semantic matches
            for match in semantic_results.get('matches', []):
                key = f"{match['source_passage_id']}:{match['comparison_passage_id']}"
                combined_matches[key] = {
                    'source_passage_id': match['source_passage_id'],
                    'comparison_passage_id': match['comparison_passage_id'],
                    'source_passage': match['source_passage'],
                    'comparison_passage': match['comparison_passage'],
                    'semantic_score': match['similarity_score'],
                    'lexical_score': 0.0,
                    'similarity_score': match['similarity_score'] * semantic_weight if has_lexical_matches else match['similarity_score']
                }
            
            # Process lexical matches
            for match in lexical_results.get('matches', []):
                key = f"{match['source_passage_id']}:{match['comparison_passage_id']}"
                if key in combined_matches:
                    # Update existing entry
                    combined_matches[key]['lexical_score'] = match['similarity_score']
                    
                    # Recalculate combined score based on our logic
                    if combined_matches[key]['semantic_score'] == 1.0 or match['similarity_score'] == 1.0:
                        # Exact matches always get highest priority
                        combined_matches[key]['similarity_score'] = 1.0
                    else:
                        # Normal weighted combination
                        combined_matches[key]['similarity_score'] = (
                            combined_matches[key]['semantic_score'] * semantic_weight + 
                            match['similarity_score'] * lexical_weight
                        )
                else:
                    # Add new entry - if no semantic matches exist, use full lexical score
                    combined_matches[key] = {
                        'source_passage_id': match['source_passage_id'],
                        'comparison_passage_id': match['comparison_passage_id'],
                        'source_passage': match['source_passage'],
                        'comparison_passage': match['comparison_passage'],
                        'semantic_score': 0.0,
                        'lexical_score': match['similarity_score'],
                        'similarity_score': match['similarity_score'] * lexical_weight if has_semantic_matches else match['similarity_score']
                    }
            
            # Handle special case for identical passages - ensure they get 100% score
            if hybrid_config["prioritize_exact_matches"]:
                for key, match in combined_matches.items():
                    if match['source_passage'] == match['comparison_passage'] and match['source_passage'].strip():
                        match['semantic_score'] = 1.0
                        match['lexical_score'] = 1.0
                        match['similarity_score'] = 1.0
                        match['is_exact_match'] = True
            
            # Apply hybrid-specific adjustments based on config
            if hybrid_config["boost_high_semantic_matches"]:
                for key, match in combined_matches.items():
                    if match['semantic_score'] >= hybrid_config["high_semantic_threshold"]:
                        # Boost high semantic matches even if lexical score is low
                        adjusted_score = match['semantic_score'] * 0.9 + match['lexical_score'] * 0.1
                        # Only apply if it would increase the score
                        if adjusted_score > match['similarity_score']:
                            match['similarity_score'] = adjusted_score
            
            # Add highlighting information
            for key, match in combined_matches.items():
                try:
                    _, _, highlighting_info = self.highlight_matching_terms(
                        match['source_passage'], 
                        match['comparison_passage'],
                        'hybrid',
                        mode=active_mode
                    )
                    match['highlighting'] = highlighting_info
                except Exception as e:
                    logger.error(f"Error adding highlighting to hybrid match: {str(e)}")
                    match['highlighting'] = {"terms": [], "phrases": []}
            
            # Convert to list and filter by threshold
            all_matches = [match for match in combined_matches.values() 
                        if match['similarity_score'] >= min_similarity_score]
            
            # Sort by combined score
            all_matches.sort(key=lambda x: x['similarity_score'], reverse=True)
            
            # Calculate average similarity
            average_similarity = sum(match['similarity_score'] for match in all_matches) / len(all_matches) if all_matches else 0
            
            # Collect all similarity scores for distribution calculation
            all_similarity_scores = [match['similarity_score'] for match in all_matches]
            
            # Import the calculate_score_distribution function
            from veritrace_web.backend.match.match_metrics import calculate_score_distribution
            
            # # For hybrid, we need to estimate total potential matches
            # # This could be based on the semantic or lexical results, or a combination
            # total_potential_matches = max(len(all_matches), semantic_results.get('total_potential_matches', 0))
            
            # Calculate distribution for all similarity scores we've collected
            if len(all_similarity_scores) < total_potential_matches * 0.5:
                # We have less than half of the potential matches' scores
                # Use what we have but note it's an estimation
                logger.info(f"Calculating estimated score distribution from {len(all_similarity_scores)} scores out of {total_potential_matches} potential matches")
                is_estimated_distribution = True
            else:
                logger.info(f"Calculating score distribution from {len(all_similarity_scores)} scores")
                is_estimated_distribution = False
                
            # Calculate the distribution
            score_distribution_all = calculate_score_distribution(all_similarity_scores)
                
            # Apply max_results limit if specified
            if max_results > 0 and len(all_matches) > max_results:
                limited_matches = all_matches[:max_results]
                logger.info(f"Limiting matches to max_results: {max_results} (from {len(all_matches)} total)")
            else:
                limited_matches = all_matches
            
            # Calculate total pages
            total_matches = len(limited_matches)
            total_pages = math.ceil(total_matches / page_size) if total_matches > 0 else 0
            
            # Calculate pagination
            from_index = (page - 1) * page_size
            paginated_matches = limited_matches[from_index:from_index + page_size]
            
            # Count document stats
            source_passage_count = semantic_results.get('source_passage_count', 0) or lexical_results.get('source_passage_count', 0)
            comparison_passage_count = semantic_results.get('comparison_passage_count', 0) or lexical_results.get('comparison_passage_count', 0)
            total_comparisons = source_passage_count * comparison_passage_count
            
            query_time = time.time() - start_time
            
            return {
                'matches': paginated_matches,
                'source_doc': source_info,
                'comparison_doc': comparison_info,
                'query_time_ms': round(query_time * 1000, 2),
                'total_matches': total_matches,
                'total_potential_matches': total_potential_matches,  # Add the total potential matches
                'page': page,
                'page_size': page_size,
                'total_pages': total_pages,
                'vector_field_used': vector_field or self.vector_field,
                'match_type': 'hybrid',
                'mode': active_mode,
                'semantic_weight': semantic_weight,
                'lexical_weight': lexical_weight,
                'processed_passages': processed_passages,
                'skipped_passages': skipped_passages,
                'source_passage_count': source_passage_count,
                'comparison_passage_count': comparison_passage_count,
                'total_comparisons': total_comparisons,
                'average_similarity': average_similarity,
                'max_results_limit': max_results,
                'matching_details': 'Combined semantic and lexical similarity',
                'has_semantic_matches': has_semantic_matches,
                'has_lexical_matches': has_lexical_matches,
                'semantic_potential_matches': semantic_potential_matches,
                'lexical_potential_matches': lexical_potential_matches,
                'score_distribution_all': score_distribution_all,  # Add the distribution
                'score_distribution_estimated': is_estimated_distribution  # Flag if it's estimated
            }
            
        except Exception as e:
            logger.error(f"Error in hybrid matching: {str(e)}")
            return {
                'error': str(e),
                'matches': [],
                'source_doc': None,
                'comparison_doc': None,
                'query_time_ms': 0,
                'vector_field_used': vector_field or self.vector_field,
                'match_type': 'hybrid',
                'mode': active_mode
            }
    
    def match_documents(self, source_file, comparison_file, min_similarity_score=None, 
               max_results=None, vector_field=None, page=1, page_size=20, mode=None):
        """
        Match text between two files using vector embeddings and Elasticsearch KNN search
        
        Args:
            source_file: Source file name
            comparison_file: Comparison file name
            min_similarity_score: Minimum similarity score threshold (0.0 to 1.0)
            max_results: Maximum number of results to return
            vector_field: Vector field to use for embeddings (optional)
            page: Page number for pagination (starting from 1)
            page_size: Number of results per page
            mode: Matching mode (standard, comprehensive, or selective)
            
        Returns:
            dict: Match results with document information and similarity scores
        """
        start_time = time.time()
        
        # Use provided mode or instance mode
        active_mode = mode or self.mode
        
        # Get the semantic configuration for active mode
        semantic_config = get_config("semantic", active_mode)
        
        # Use provided parameters or defaults from config
        min_similarity_score = min_similarity_score if min_similarity_score is not None else semantic_config["min_similarity_score"]
        max_results = max_results if max_results is not None else semantic_config["max_results"]
        
        # Ensure filenames have .txt extension
        if not source_file.endswith('.txt'):
            source_file = f"{source_file}.txt"
        
        if not comparison_file.endswith('.txt'):
            comparison_file = f"{comparison_file}.txt"
        
        logger.info(f"Matching documents: {source_file} and {comparison_file}")
        logger.info(f"Using mode: {active_mode}, min_score: {min_similarity_score}, max_results: {max_results}")
        
        # Set vector field if provided
        if vector_field:
            self.set_vector_field(vector_field)
        
        # Log the current vector field
        logger.info(f"Using vector field: {self.vector_field}")
        
        try:
            # Get basic file info
            source_info = self._get_file_info(source_file, mode=active_mode)
            comparison_info = self._get_file_info(comparison_file, mode=active_mode)
            
            # Get source and comparison document metadata
            source_metadata = self._get_document_metadata(source_file, mode=active_mode)
            comparison_metadata = self._get_document_metadata(comparison_file, mode=active_mode)
            
            # Calculate pagination offsets
            from_index = (page - 1) * page_size
            
            # Get all passages from source file with their embeddings
            source_passages = self.get_file_passages(source_file, mode=active_mode)
            
            if not source_passages:
                return {
                    'matches': [],
                    'source_doc': source_info,
                    'comparison_doc': comparison_info,
                    'query_time_ms': 0,
                    'total_matches': 0,
                    'page': page,
                    'page_size': page_size,
                    'total_pages': 0,
                    'vector_field_used': self.vector_field,
                    'match_type': 'semantic',
                    'mode': active_mode,
                    'status': 'No source passages found'
                }
            
            # Track progress and matches
            progress = 0
            all_matches = []
            total_source_passages = len(source_passages)
            processed_passages = 0
            skipped_passages = 0
            total_potential_matches = 0  # Track total potential matches
            
            # NEW: Create a list to store all similarity scores for distribution calculation
            all_similarity_scores = []
            
            # Process source passages in batches to show progress
            batch_size = get_config("corpus", active_mode)["batch_size"]  # Use configured batch size
            for i in range(0, total_source_passages, batch_size):
                batch_passages = source_passages[i:i+batch_size]
                batch_matches = []
                
                for source_passage in batch_passages:
                    # Skip passages that don't have embeddings or are too short
                    if not source_passage.get('embedding') or not source_passage.get('text'):
                        skipped_passages += 1
                        continue
                    
                    # Use Elasticsearch KNN search to find similar passages
                    knn_result = self._knn_search(
                        comparison_file, 
                        source_passage, 
                        min_similarity_score,
                        max_results,
                        semantic_config,
                        active_mode
                    )
                    
                    processed_passages += 1
                    batch_matches.extend(knn_result['matches'])
                    
                    # Add to the total potential matches count
                    total_potential_matches += knn_result['total_potential_matches']
                    
                    # NEW: Collect similarity scores for all matches in this batch
                    for match in knn_result['matches']:
                        all_similarity_scores.append(match['similarity_score'])
                    
                    # NEW: If knn_result contains estimated scores for potential matches, add those too
                    if 'estimated_scores' in knn_result and knn_result['estimated_scores']:
                        all_similarity_scores.extend(knn_result['estimated_scores'])
                
                # Add batch results to all matches
                all_matches.extend(batch_matches)
                
                # Update progress
                progress = min(100, int((i + len(batch_passages)) / total_source_passages * 100))
                logger.info(f"Matching progress: {progress}% ({i + len(batch_passages)}/{total_source_passages})")
            
            # Sort matches by similarity score (descending)
            all_matches.sort(key=lambda x: x['similarity_score'], reverse=True)
            
            # Calculate average similarity across ALL matches, not just this page
            average_similarity = sum(match['similarity_score'] for match in all_matches) / len(all_matches) if all_matches else 0
            
            # Import the calculate_score_distribution function
            from veritrace_web.backend.match.match_metrics import calculate_score_distribution
            
            # Calculate distribution for all similarity scores we've collected
            # If we don't have enough scores, we'll estimate the distribution
            if len(all_similarity_scores) < total_potential_matches * 0.5:
                # We have less than half of the potential matches' scores
                # Use what we have but note it's an estimation
                logger.info(f"Calculating estimated score distribution from {len(all_similarity_scores)} scores out of {total_potential_matches} potential matches")
                is_estimated_distribution = True
            else:
                logger.info(f"Calculating score distribution from {len(all_similarity_scores)} scores")
                is_estimated_distribution = False
                
            # Calculate the distribution
            score_distribution_all = calculate_score_distribution(all_similarity_scores)
            
            # Apply a max results limit if specified (default to max_results parameter)
            if max_results > 0 and len(all_matches) > max_results:
                limited_matches = all_matches[:max_results]
                logger.info(f"Limiting matches to max_results: {max_results} (from {len(all_matches)} total)")
            else:
                limited_matches = all_matches
                
            # Calculate total pages on the limited set
            total_matches = len(limited_matches)
            total_pages = math.ceil(total_matches / page_size) if total_matches > 0 else 0
            
            # Apply pagination
            from_index = (page - 1) * page_size
            paginated_matches = limited_matches[from_index:from_index + page_size]
            
            # Count actual source and comparison documents
            source_passage_count = len(source_passages)
            comparison_passage_count = self._count_document_passages(comparison_file, mode=active_mode)
            total_comparisons = source_passage_count * comparison_passage_count
            
            query_time = time.time() - start_time
            
            return {
                'matches': paginated_matches,
                'source_doc': source_info,
                'comparison_doc': comparison_info,
                'query_time_ms': round(query_time * 1000, 2),
                'total_matches': total_matches,
                'total_potential_matches': total_potential_matches,  # Add the total potential matches count
                'page': page,
                'page_size': page_size,
                'total_pages': total_pages,
                'vector_field_used': self.vector_field,
                'match_type': 'semantic',
                'mode': active_mode,
                'processed_passages': processed_passages,
                'skipped_passages': skipped_passages,
                'source_passage_count': source_passage_count,
                'comparison_passage_count': comparison_passage_count,
                'total_comparisons': total_comparisons,
                'average_similarity': average_similarity,
                'max_results_limit': max_results,
                'score_distribution_all': score_distribution_all,  # Add the distribution
                'score_distribution_estimated': is_estimated_distribution  # Flag if it's estimated
            }
            
        except Exception as e:
            logger.error(f"Error matching documents: {str(e)}")
            return {
                'error': str(e),
                'matches': [],
                'source_doc': None,
                'comparison_doc': None,
                'query_time_ms': 0,
                'vector_field_used': self.vector_field,
                'match_type': 'semantic',
                'mode': active_mode
            }
    
    # Add a helper method to count passages
    def _count_document_passages(self, filename, mode=None):
        """Count the number of passages in a document"""
        try:
            active_mode = mode or self.mode
            passages = self.get_file_passages(filename, mode=active_mode)
            return len(passages)
        except Exception as e:
            logger.error(f"Error counting passages: {str(e)}")
            return 0

    def _get_document_metadata(self, doc_id, mode=None):
        """Get core metadata for a document"""
        try:
            doc_info = self._get_file_info(doc_id)
            metadata = {}
            
            # Try to get additional metadata if available
            query = {
                "query": {
                    "term": {
                        "filename": doc_id
                    }
                },
                "size": 1,
                "_source": ["bib_metadata", "language_metadata"]
            }
            
            response = self.es_client.search(query)
            
            if response.get('hits', {}).get('total', {}).get('value', 0) > 0:
                source = response['hits']['hits'][0]['_source']
                
                # Extract author
                if 'bib_metadata' in source and 'authors' in source['bib_metadata']:
                    authors = source['bib_metadata']['authors']
                    if authors and len(authors) > 0:
                        metadata['author'] = authors[0].get('name', '')
                
                # Extract title
                if 'bib_metadata' in source and 'titles' in source['bib_metadata']:
                    titles = source['bib_metadata']['titles']
                    if titles and len(titles) > 0:
                        metadata['title'] = titles[0].get('text', '')
                
                # Extract date
                if 'bib_metadata' in source and 'date' in source['bib_metadata']:
                    metadata['date'] = source['bib_metadata'].get('date', '')
                    
                # Extract language
                if 'language_metadata' in source:
                    metadata['language'] = source['language_metadata'].get('primary_language', '')
            
            return metadata
        except Exception as e:
            logger.error(f"Error getting document metadata: {str(e)}")
            return {}
    
    def _get_file_info(self, filename, mode=None):
        """Get basic file information"""
        try:
            query = {
                "query": {
                    "term": {
                        "filename": filename
                    }
                },
                "size": 1,
                "_source": ["filename", "title", "bib_metadata"]
            }
            
            response = self.es_client.search(query)
            
            if response.get('hits', {}).get('total', {}).get('value', 0) > 0:
                source = response['hits']['hits'][0]['_source']
                return {
                    'id': filename,
                    'filename': filename,
                    'title': source.get('title', filename)
                }
            
            return {
                'id': filename,
                'filename': filename,
                'title': filename
            }
        except Exception as e:
            logger.error(f"Error getting file info: {str(e)}")
            return {
                'id': filename,
                'filename': filename,
                'title': filename
            }

    def _knn_search(self, comparison_file, source_passage, min_similarity_score, max_results, semantic_config=None, mode=None):
        """
        Perform KNN search to find similar passages
        
        Args:
            comparison_file: Comparison file name
            source_passage: Source passage with embedding
            min_similarity_score: Minimum similarity score threshold
            max_results: Maximum number of results to return
            semantic_config: Semantic matching configuration (optional)
            
        Returns:
            dict: Dictionary containing matches and total potential matches count
        """
        try:
            # Use provided mode or instance mode
            active_mode = mode or self.mode
            
            # Use provided config or get from current mode
            if semantic_config is None:
                semantic_config = get_config("semantic", active_mode)
                    
            # Extract the source passage embedding
            source_embedding = source_passage.get('embedding')
            source_text = source_passage.get('text', '')
            
            if not source_embedding or not source_text:
                return {'matches': [], 'total_potential_matches': 0, 'estimated_scores': []}
            
            # For very short passages, increase the similarity threshold
            word_count = len(source_text.split())
            dynamic_threshold = min_similarity_score
            if word_count < semantic_config["short_passage_threshold"]:
                dynamic_threshold = max(min_similarity_score, semantic_config["short_passage_min_score"])
                logger.info(f"Short passage ({word_count} words) - using higher similarity threshold: {dynamic_threshold}")
            
            # PHASE 1: Get an estimate of total potential matches
            # We'll use a larger k value to get a better estimate
            estimation_k = max(max_results * 5, 100)  # Use at least 100 for estimation
            
            estimation_query = {
                "knn": {
                    "field": self.vector_field,
                    "query_vector": source_embedding,
                    "k": estimation_k,
                    "num_candidates": estimation_k * 2,
                    "filter": {
                        "term": {
                            "filename": comparison_file
                        }
                    }
                },
                "_source": ["passage_id"]  # Minimal fields for estimation
            }
            
            estimation_response = self.es_client.search(estimation_query)
            
            # Count how many results exceed our threshold
            total_potential_matches = 0
            estimated_scores = []  # NEW: Collect estimated scores
            
            if estimation_response.get('hits', {}).get('hits'):
                for hit in estimation_response['hits']['hits']:
                    # For estimation phase, use the ES score directly
                    # This is an approximation, but will help us get a count
                    es_score = hit.get('_score', 0)
                    # Convert ES score to approximate similarity
                    # This conversion is approximate and may need tuning
                    approx_similarity = min(1.0, es_score / 10.0)  # Normalize to 0-1 range
                    
                    if approx_similarity >= dynamic_threshold:
                        total_potential_matches += 1
                        # NEW: Add to estimated scores list (for distribution calculation)
                        estimated_scores.append(approx_similarity)
            
            # PHASE 2: Get the actual matches with full processing
            knn_query = {
                "knn": {
                    "field": self.vector_field,
                    "query_vector": source_embedding,
                    "k": max_results * 2,  # Request more results to filter
                    "num_candidates": max_results * 4,  # Even more candidates to ensure quality
                    "filter": {
                        "term": {
                            "filename": comparison_file
                        }
                    }
                },
                "min_score": semantic_config["min_score"],
                "_source": ["passage_id", "text", "start_char", "end_char", "segment_type", self.vector_field]
            }
            
            # Execute KNN search
            response = self.es_client.search(knn_query)
            
            # Process results
            matches = []
            actual_scores = []  # NEW: Collect actual calculated scores
            
            if response.get('hits', {}).get('hits'):
                for hit in response['hits']['hits']:
                    comparison_text = hit['_source'].get('text', '')
                    comparison_embedding = hit['_source'].get(self.vector_field)
                    
                    # Skip if no text or embedding
                    if not comparison_text or not comparison_embedding:
                        continue
                    
                    # Calculate a more reliable cosine similarity ourselves
                    if not isinstance(source_embedding, np.ndarray):
                        source_embedding_array = np.array(source_embedding)
                    else:
                        source_embedding_array = source_embedding
                        
                    if not isinstance(comparison_embedding, np.ndarray):
                        comparison_embedding_array = np.array(comparison_embedding)
                    else:
                        comparison_embedding_array = comparison_embedding
                    
                    # Calculate cosine similarity directly
                    similarity_score = self._vector_similarity(source_embedding_array, comparison_embedding_array, semantic_config)
                    
                    # NEW: Add to actual scores list
                    actual_scores.append(similarity_score)
                    
                    # Apply dynamic threshold based on passage length
                    if similarity_score >= dynamic_threshold:
                        # Skip if the comparison passage is much smaller or larger than the source
                        source_length = len(source_text.split())
                        comparison_length = len(comparison_text.split())
                        
                        # If there's a big length discrepancy, require higher similarity
                        length_ratio = min(source_length, comparison_length) / max(source_length, comparison_length)
                        
                        # If passages are very different in length, require higher similarity
                        adjusted_threshold = dynamic_threshold
                        if length_ratio < semantic_config["length_ratio_threshold"]:
                            adjusted_threshold = dynamic_threshold + (semantic_config["length_ratio_factor"] * (1 - length_ratio))
                            logger.info(f"Length ratio: {length_ratio} - adjusted threshold: {adjusted_threshold}")
                        
                        if similarity_score >= adjusted_threshold:
                            matches.append({
                                'source_passage_id': source_passage.get('id', ''),
                                'comparison_passage_id': hit['_id'],
                                'source_passage': source_text,
                                'comparison_passage': comparison_text,
                                'similarity_score': float(similarity_score),
                                'length_ratio': float(length_ratio)
                            })
                
                # Sort by similarity score
                matches.sort(key=lambda x: x['similarity_score'], reverse=True)
                
                # Take the top matches
                matches = matches[:max_results]
                
                logger.info(f"Found {len(matches)} KNN matches after filtering, estimated {total_potential_matches} total potential matches")
            
            # If our estimate seems too low based on what we found, adjust it
            if total_potential_matches < len(matches):
                total_potential_matches = len(matches)
                
            # NEW: Combine actual and estimated scores, removing duplicates
            # We prioritize actual scores over estimated ones
            combined_scores = actual_scores.copy()
            
            # Only add estimated scores that aren't too close to actual scores
            # to avoid double-counting
            if len(actual_scores) < total_potential_matches:
                # Sort both lists
                actual_scores.sort()
                estimated_scores.sort()
                
                # Find how many more scores we need
                needed_scores = min(total_potential_matches - len(actual_scores), len(estimated_scores))
                
                # Add estimated scores that are most different from actual scores
                if needed_scores > 0 and estimated_scores:
                    # Simple approach: just take scores from the estimated list
                    # that we don't already have enough of
                    combined_scores.extend(estimated_scores[:needed_scores])
            
            return {
                'matches': matches,
                'total_potential_matches': total_potential_matches,
                'estimated_scores': combined_scores  # NEW: Return combined scores for distribution
            }
        except Exception as e:
            logger.error(f"Error in KNN search: {str(e)}")
            return {
                'matches': [],
                'total_potential_matches': 0,
                'estimated_scores': []
            }
    
    def get_file_passages(self, filename, mode=None):
        try:
            # Add .txt extension if not present
            if not filename.endswith('.txt'):
                filename_with_ext = f"{filename}.txt"
            else:
                filename_with_ext = filename
                
            # Use provided mode or instance mode
            active_mode = mode or self.mode
                
            # Check if the file exists in the index - using correct field type
            check_file_query = {
                "query": {
                    "bool": {
                        "should": [
                            {"term": {"filename": filename_with_ext}},
                            {"term": {"filename": filename}}
                        ]
                    }
                },
                "size": 1,
                "_source": ["filename", "doc_id"]
            }
            
            file_check_response = self.es_client.search(check_file_query)
            file_exists = file_check_response.get('hits', {}).get('total', {}).get('value', 0) > 0
            
            if not file_exists:
                logger.error(f"File not found in index: {filename} or {filename_with_ext}")
                return []
            
            # Get the actual filename from the document
            actual_filename = file_check_response['hits']['hits'][0]['_source'].get('filename', filename_with_ext)
            logger.info(f"File exists in index: {actual_filename}")
            
            # Check if there are any passages/segments for this file
            segments_query = {
                "query": {
                    "bool": {
                        "must": [
                            {"term": {"filename": actual_filename}},
                            {"exists": {"field": "segment_type"}}
                        ]
                    }
                },
                "size": 0,
                "aggs": {
                    "segment_types": {
                        "terms": {
                            "field": "segment_type",
                            "size": 10
                        }
                    }
                }
            }
            
            segments_response = self.es_client.search(segments_query)
            total_segments = segments_response.get('hits', {}).get('total', {}).get('value', 0)
            
            logger.info(f"Found {total_segments} segments for file: {actual_filename}")
            
            if total_segments == 0:
                logger.warning(f"No segments found for file: {actual_filename}. Checking if it's a single document.")
                
                # Check if the vector field exists in the document
                vector_check_query = {
                    "query": {
                        "bool": {
                            "must": [
                                {"term": {"filename": actual_filename}},
                                {"exists": {"field": self.vector_field}}
                            ]
                        }
                    },
                    "size": 1,
                    "_source": ["doc_id", "filename", self.vector_field, "text"]
                }
                
                vector_check_response = self.es_client.search(vector_check_query)
                has_vector = vector_check_response.get('hits', {}).get('total', {}).get('value', 0) > 0
                
                if has_vector:
                    logger.info(f"Document has vector field but no segments. Using whole document.")
                    
                    # Get all documents with the vector field
                    full_docs_query = {
                        "query": {
                            "bool": {
                                "must": [
                                    {"term": {"filename": actual_filename}},
                                    {"exists": {"field": self.vector_field}}
                                ]
                            }
                        },
                        "size": 100,  # Get up to 100 documents
                        "_source": ["doc_id", "filename", "text", self.vector_field]
                    }
                    
                    full_docs_response = self.es_client.search(full_docs_query)
                    docs_with_vectors = full_docs_response.get('hits', {}).get('total', {}).get('value', 0)
                    
                    if docs_with_vectors > 0:
                        passages = []
                        for hit in full_docs_response['hits']['hits']:
                            source = hit['_source']
                            
                            if self.vector_field in source:
                                passages.append({
                                    'id': hit['_id'],
                                    'text': source.get('text', ''),
                                    'start_char': 0,
                                    'end_char': len(source.get('text', '')),
                                    'segment_type': 'document',
                                    'embedding': source.get(self.vector_field)
                                })
                        
                        logger.info(f"Created {len(passages)} passages from whole documents")
                        return passages
                
                # If we couldn't find documents with the requested vector field,
                # try with vector_setu4993/labse since you mentioned that's what you used
                if not has_vector:
                    alternative_vector_field = "vector_setu4993/labse"
                    logger.info(f"Trying alternative vector field: {alternative_vector_field}")
                    
                    alt_vector_query = {
                        "query": {
                            "bool": {
                                "must": [
                                    {"term": {"filename": actual_filename}},
                                    {"exists": {"field": alternative_vector_field}}
                                ]
                            }
                        },
                        "size": 100,
                        "_source": ["doc_id", "filename", alternative_vector_field, "text"]
                    }
                    
                    alt_vector_response = self.es_client.search(alt_vector_query)
                    alt_docs_with_vectors = alt_vector_response.get('hits', {}).get('total', {}).get('value', 0)
                    
                    if alt_docs_with_vectors > 0:
                        passages = []
                        for hit in alt_vector_response['hits']['hits']:
                            source = hit['_source']
                            
                            if alternative_vector_field in source:
                                passages.append({
                                    'id': hit['_id'],
                                    'text': source.get('text', ''),
                                    'start_char': 0,
                                    'end_char': len(source.get('text', '')),
                                    'segment_type': 'document',
                                    'embedding': source.get(alternative_vector_field)
                                })
                        
                        # Temporarily override the vector field for this operation
                        original_vector_field = self.vector_field
                        self.vector_field = alternative_vector_field
                        logger.info(f"Temporarily using vector field: {alternative_vector_field}")
                        
                        return passages
                    
                # If we reach here, let's check what fields are available
                sample_doc_query = {
                    "query": {
                        "term": {
                            "filename": actual_filename
                        }
                    },
                    "size": 1
                }
                
                sample_doc_response = self.es_client.search(sample_doc_query)
                if sample_doc_response.get('hits', {}).get('total', {}).get('value', 0) > 0:
                    sample_doc = sample_doc_response['hits']['hits'][0]['_source']
                    logger.info(f"Sample document fields: {list(sample_doc.keys())}")
                    
                    # Check if any vector fields exist
                    vector_fields = [field for field in sample_doc.keys() if field.startswith('vector_')]
                    if vector_fields:
                        logger.info(f"Vector fields found in document: {vector_fields}")
                        
                        # Try the first available vector field
                        if vector_fields:
                            available_vector_field = vector_fields[0]
                            logger.info(f"Trying first available vector field: {available_vector_field}")
                            
                            available_vector_query = {
                                "query": {
                                    "bool": {
                                        "must": [
                                            {"term": {"filename": actual_filename}},
                                            {"exists": {"field": available_vector_field}}
                                        ]
                                    }
                                },
                                "size": 100,
                                "_source": ["doc_id", "filename", available_vector_field, "text"]
                            }
                            
                            available_vector_response = self.es_client.search(available_vector_query)
                            
                            passages = []
                            for hit in available_vector_response['hits']['hits']:
                                source = hit['_source']
                                
                                if available_vector_field in source:
                                    passages.append({
                                        'id': hit['_id'],
                                        'text': source.get('text', ''),
                                        'start_char': 0,
                                        'end_char': len(source.get('text', '')),
                                        'segment_type': 'document',
                                        'embedding': source.get(available_vector_field)
                                    })
                            
                            if passages:
                                # Temporarily override the vector field
                                self.vector_field = available_vector_field
                                logger.info(f"Using available vector field: {available_vector_field}")
                                return passages
                    else:
                        logger.error(f"No vector fields found in document")
                
                logger.error(f"No vectors found for file: {actual_filename}")
                return []
            
            # If we have segments, query for them with their embeddings
            for segment_type in ['passage', 'paragraph', 'sentence']:
                logger.info(f"Trying to find segments of type: {segment_type} for file: {actual_filename}")
                
                segment_query = {
                    "query": {
                        "bool": {
                            "must": [
                                {"term": {"filename": actual_filename}},
                                {"term": {"segment_type": segment_type}},
                                {"exists": {"field": self.vector_field}}
                            ]
                        }
                    },
                    "_source": ["passage_id", "text", "start_char", "end_char", "segment_type", self.vector_field],
                    "size": get_config("query", active_mode)["passage_query_size"]
                }
                
                segment_response = self.es_client.search(segment_query)
                segments_count = segment_response.get('hits', {}).get('total', {}).get('value', 0)
                
                logger.info(f"Found {segments_count} segments of type {segment_type} with vector field {self.vector_field}")
                
                if segments_count > 0:
                    passages = []
                    for hit in segment_response['hits']['hits']:
                        source = hit['_source']
                        
                        embedding = source.get(self.vector_field)
                        if not embedding:
                            continue
                        
                        passages.append({
                            'id': hit['_id'],
                            'text': source.get('text', ''),
                            'start_char': source.get('start_char', 0),
                            'end_char': source.get('end_char', 0),
                            'segment_type': source.get('segment_type', segment_type),
                            'embedding': embedding
                        })
                    
                    logger.info(f"Found {len(passages)} passages with embeddings")
                    return passages
            
            # If we reach here, we couldn't find any suitable segments with the requested vector field
            # Try segments with any vector field
            logger.warning(f"No segments found with vector field {self.vector_field}. Trying with any vector field.")
            
            # Get a sample document to check available vector fields
            sample_doc_query = {
                "query": {
                    "term": {
                        "filename": actual_filename
                    }
                },
                "size": 1
            }
            
            sample_doc_response = self.es_client.search(sample_doc_query)
            if sample_doc_response.get('hits', {}).get('total', {}).get('value', 0) > 0:
                sample_doc = sample_doc_response['hits']['hits'][0]['_source']
                
                # Check if any vector fields exist
                vector_fields = [field for field in sample_doc.keys() if field.startswith('vector_')]
                if vector_fields:
                    logger.info(f"Vector fields found in document: {vector_fields}")
                    
                    # Try each vector field
                    for vector_field in vector_fields:
                        logger.info(f"Trying with vector field: {vector_field}")
                        
                        # Look for segments with this vector field
                        for segment_type in ['passage', 'paragraph', 'sentence']:
                            segment_query = {
                                "query": {
                                    "bool": {
                                        "must": [
                                            {"term": {"filename": actual_filename}},
                                            {"term": {"segment_type": segment_type}},
                                            {"exists": {"field": vector_field}}
                                        ]
                                    }
                                },
                                "_source": ["passage_id", "text", "start_char", "end_char", "segment_type", vector_field],
                                "size": get_config("query", active_mode)["passage_query_size"]
                            }
                            
                            segment_response = self.es_client.search(segment_query)
                            segments_count = segment_response.get('hits', {}).get('total', {}).get('value', 0)
                            
                            if segments_count > 0:
                                logger.info(f"Found {segments_count} segments of type {segment_type} with vector field {vector_field}")
                                
                                passages = []
                                for hit in segment_response['hits']['hits']:
                                    source = hit['_source']
                                    
                                    embedding = source.get(vector_field)
                                    if not embedding:
                                        continue
                                    
                                    passages.append({
                                        'id': hit['_id'],
                                        'text': source.get('text', ''),
                                        'start_char': source.get('start_char', 0),
                                        'end_char': source.get('end_char', 0),
                                        'segment_type': source.get('segment_type', segment_type),
                                        'embedding': embedding
                                    })
                                
                                if passages:
                                    # Temporarily override the vector field
                                    self.vector_field = vector_field
                                    logger.info(f"Using vector field {vector_field} with {len(passages)} passages")
                                    return passages
            
            logger.error(f"No passages with vectors found for file: {actual_filename}")
            return []
        except Exception as e:
            logger.error(f"Error getting file passages: {str(e)}")
            return []
    
    def _find_similar_passages(self, source_passages, comparison_passages, min_similarity_score, semantic_config=None, mode=None):
        """
        Find similar passages between two documents using vector embeddings
        
        Args:
            source_passages: List of source document passages with embeddings
            comparison_passages: List of comparison document passages with embeddings
            min_similarity_score: Minimum similarity score threshold
            semantic_config: Semantic matching configuration (optional)
            
        Returns:
            list: List of matching passages with similarity scores
        """
        matches = []
        
        # Use provided mode or instance mode
        active_mode = mode or self.mode
        
        # Use provided config or get from current mode
        if semantic_config is None:
            semantic_config = get_config("semantic", active_mode)
            
        # Validate inputs
        if not source_passages or not comparison_passages:
            logger.warning("Empty passages list in similarity comparison")
            return matches
        
        try:
            for source_passage in source_passages:
                source_embedding = source_passage.get('embedding')
                source_text = source_passage.get('text', '')
                
                # Skip passages without embeddings or text
                if not source_embedding or not source_text:
                    continue
                
                # Convert embedding to numpy array if it's not already
                if not isinstance(source_embedding, np.ndarray):
                    source_embedding = np.array(source_embedding)
                
                for comparison_passage in comparison_passages:
                    comparison_embedding = comparison_passage.get('embedding')
                    comparison_text = comparison_passage.get('text', '')
                    
                    # Skip passages without embeddings or text
                    if not comparison_embedding or not comparison_text:
                        continue
                    
                    # Convert embedding to numpy array if it's not already
                    if not isinstance(comparison_embedding, np.ndarray):
                        comparison_embedding = np.array(comparison_embedding)
                    
                    # Calculate cosine similarity
                    similarity = self._vector_similarity(source_embedding, comparison_embedding, semantic_config)
                    
                    # Only include matches above the threshold
                    if similarity >= min_similarity_score:
                        matches.append({
                            'source_passage_id': source_passage.get('id', ''),
                            'comparison_passage_id': comparison_passage.get('id', ''),
                            'source_passage': source_text,
                            'comparison_passage': comparison_text,
                            'similarity_score': float(similarity)
                        })
            
            return matches
        except Exception as e:
            logger.error(f"Error finding similar passages: {str(e)}")
            return []
    
    def filter_quality_passages(self, passages, min_word_count=5, min_char_count=20):
        """Filter out low-quality passages that shouldn't be matched"""
        filtered_passages = []
        
        for passage in passages:
            text = passage.get('text', '').strip()
            
            # Skip empty or very short passages
            if len(text) < min_char_count:
                continue
                
            # Count actual words (not just single characters)
            words = [word for word in text.split() if len(word) > 1]
            if len(words) < min_word_count:
                continue
                
            # Skip passages that are mostly repeated characters
            if len(set(text.replace(' ', ''))) < 3:  # Too few unique characters
                continue
                
            # Skip passages that look like OCR artifacts (mostly single letters)
            single_chars = sum(1 for word in words if len(word) == 1)
            if single_chars > len(words) * 0.7:  # More than 70% single characters
                continue
                
            filtered_passages.append(passage)
        
        return filtered_passages
    
    def get_file_passages_with_filtering(self, filename, mode=None):
        """Get file passages with quality filtering and proper vector field handling"""
        try:
            if not filename.endswith('.txt'):
                filename = f"{filename}.txt"
            
            active_mode = mode or self.mode
            
            # Auto-detect the correct vector field for this document
            correct_vector_field = self.auto_detect_vector_field(filename)
            if not correct_vector_field:
                logger.error(f"No vector field found for document: {filename}")
                return []
            
            # Use the detected vector field (but don't modify the instance variable)
            vector_field_to_use = correct_vector_field
            
            logger.info(f"Using vector field: {vector_field_to_use} for document: {filename}")
            
            # Try to get segmented passages first
            for segment_type in ['passage', 'paragraph', 'sentence']:
                segment_query = {
                    "query": {
                        "bool": {
                            "must": [
                                {"term": {"filename": filename}},
                                {"term": {"segment_type": segment_type}},
                                {"exists": {"field": vector_field_to_use}}
                            ]
                        }
                    },
                    "size": get_config("query", active_mode)["passage_query_size"],
                    "_source": ["passage_id", "text", "start_char", "end_char", "segment_type", vector_field_to_use]
                }
                
                response = self.es_client.search(segment_query)
                
                if response.get('hits', {}).get('total', {}).get('value', 0) > 0:
                    passages = []
                    for hit in response['hits']['hits']:
                        source = hit['_source']
                        embedding = source.get(vector_field_to_use)
                        text = source.get('text', '')
                        
                        if embedding and text.strip():
                            passages.append({
                                'id': hit['_id'],
                                'text': text,
                                'start_char': source.get('start_char', 0),
                                'end_char': source.get('end_char', 0),
                                'segment_type': segment_type,
                                'embedding': embedding,
                                'vector_field_used': vector_field_to_use  # Track which field was used
                            })
                    
                    if passages:
                        # Apply quality filtering
                        filtered_passages = self.filter_quality_passages(passages)
                        logger.info(f"Found {len(passages)} {segment_type} passages, {len(filtered_passages)} after filtering")
                        
                        if filtered_passages:
                            return filtered_passages
            
            logger.error(f"No quality passages found for document: {filename}")
            return []
            
        except Exception as e:
            logger.error(f"Error in get_file_passages_with_filtering: {str(e)}")
            return []
    
    def auto_detect_vector_field(self, doc_id):
        """Automatically detect the correct vector field for a document"""
        try:
            # Get a sample document to check available vector fields
            query = {
                "query": {"term": {"filename": doc_id}},
                "size": 1
            }
            
            response = self.es_client.search(query)
            if not response.get('hits', {}).get('hits'):
                return None
                
            doc = response['hits']['hits'][0]['_source']
            available_vectors = [field for field in doc.keys() if field.startswith('vector_')]
            
            # Prefer the configured field if available
            if self.vector_field in available_vectors:
                return self.vector_field
                
            # Otherwise, use the first available vector field
            if available_vectors:
                logger.warning(f"Configured vector field {self.vector_field} not found. Using {available_vectors[0]}")
                return available_vectors[0]
                
            return None
            
        except Exception as e:
            logger.error(f"Error detecting vector field: {str(e)}")
            return None

    
    # 1. Fix the get_file_passages method to be more reliable
    def get_file_passages_fixed(self, filename, mode=None):
        """Fixed version of get_file_passages with better error handling"""
        try:
            if not filename.endswith('.txt'):
                filename = f"{filename}.txt"
            
            active_mode = mode or self.mode
            
            # Store original vector field to restore later
            original_vector_field = self.vector_field
            
            # First, verify the document exists
            doc_check_query = {
                "query": {"term": {"filename": filename}},
                "size": 1,
                "_source": ["filename"]
            }
            
            doc_response = self.es_client.search(doc_check_query)
            if doc_response.get('hits', {}).get('total', {}).get('value', 0) == 0:
                logger.error(f"Document not found: {filename}")
                return []
            
            # Find available vector fields for this document
            sample_query = {
                "query": {"term": {"filename": filename}},
                "size": 1
            }
            
            sample_response = self.es_client.search(sample_query)
            if not sample_response.get('hits', {}).get('hits'):
                return []
            
            sample_doc = sample_response['hits']['hits'][0]['_source']
            available_vectors = [field for field in sample_doc.keys() if field.startswith('vector_')]
            
            if not available_vectors:
                logger.error(f"No vector fields found in document: {filename}")
                return []
            
            # Use the requested vector field if available, otherwise use first available
            target_vector_field = self.vector_field if self.vector_field in available_vectors else available_vectors[0]
            
            if target_vector_field != self.vector_field:
                logger.warning(f"Vector field {self.vector_field} not available, using {target_vector_field}")
            
            # Try to get segmented passages first
            for segment_type in ['passage', 'paragraph', 'sentence']:
                segment_query = {
                    "query": {
                        "bool": {
                            "must": [
                                {"term": {"filename": filename}},
                                {"term": {"segment_type": segment_type}},
                                {"exists": {"field": target_vector_field}}
                            ]
                        }
                    },
                    "size": get_config("query", active_mode)["passage_query_size"],
                    "_source": ["passage_id", "text", "start_char", "end_char", "segment_type", target_vector_field]
                }
                
                segment_response = self.es_client.search(segment_query)
                
                if segment_response.get('hits', {}).get('total', {}).get('value', 0) > 0:
                    passages = []
                    for hit in segment_response['hits']['hits']:
                        source = hit['_source']
                        embedding = source.get(target_vector_field)
                        text = source.get('text', '')
                        
                        if embedding and text.strip():
                            passages.append({
                                'id': hit['_id'],
                                'text': text,
                                'start_char': source.get('start_char', 0),
                                'end_char': source.get('end_char', 0),
                                'segment_type': segment_type,
                                'embedding': embedding
                            })
                    
                    if passages:
                        logger.info(f"Found {len(passages)} {segment_type} passages with {target_vector_field}")
                        # Don't modify the instance vector field - create a temporary engine if needed
                        return passages
            
            # If no segments, try whole document
            doc_query = {
                "query": {
                    "bool": {
                        "must": [
                            {"term": {"filename": filename}},
                            {"exists": {"field": target_vector_field}}
                        ]
                    }
                },
                "size": 100,
                "_source": ["doc_id", "filename", "text", target_vector_field]
            }
            
            doc_response = self.es_client.search(doc_query)
            
            if doc_response.get('hits', {}).get('total', {}).get('value', 0) > 0:
                passages = []
                for hit in doc_response['hits']['hits']:
                    source = hit['_source']
                    embedding = source.get(target_vector_field)
                    text = source.get('text', '')
                    
                    if embedding and text.strip():
                        passages.append({
                            'id': hit['_id'],
                            'text': text,
                            'start_char': 0,
                            'end_char': len(text),
                            'segment_type': 'document',
                            'embedding': embedding
                        })
                
                if passages:
                    logger.info(f"Found {len(passages)} document passages with {target_vector_field}")
                    return passages
            
            logger.error(f"No passages found for document: {filename}")
            return []
            
        except Exception as e:
            logger.error(f"Error in get_file_passages_fixed: {str(e)}")
            return []

    # 2. Fix the vector similarity calculation to be consistent
    def _vector_similarity_fixed(self, vector1, vector2, semantic_config=None, mode=None):
        """Fixed vector similarity calculation with consistent approach"""
        try:
            # Ensure vectors are numpy arrays
            if not isinstance(vector1, np.ndarray):
                vector1 = np.array(vector1)
            if not isinstance(vector2, np.ndarray):
                vector2 = np.array(vector2)
            
            # Check for identical vectors
            if np.array_equal(vector1, vector2):
                logger.info("IDENTICAL VECTORS - returning 1.0 - using vector_similarity_fixed")
                return 1.0
            
            # Check vector shapes
            if vector1.shape != vector2.shape:
                logger.error(f"Vector shape mismatch: {vector1.shape} vs {vector2.shape}")
                return 0.0
            
            # Calculate norms
            norm1 = np.linalg.norm(vector1)
            norm2 = np.linalg.norm(vector2)
            
            if norm1 == 0 or norm2 == 0:
                return 0.0
            
            # Use simple cosine similarity for consistency
            dot_product = np.dot(vector1, vector2)
            cosine_sim = dot_product / (norm1 * norm2)
            
            # Ensure result is in [0, 1] range
            similarity = max(0.0, min(1.0, cosine_sim))
            
            logger.info(f"Vector similarity calculated: {similarity:.4f} - using vector_similarity_fixed")
            return float(similarity)
            
        except Exception as e:
            logger.error(f"Error calculating vector similarity: {str(e)}")
            return 0.0

    # 3. Simplified KNN search without the complex estimation
    def _knn_search_fixed(self, comparison_file, source_passage, min_similarity_score, max_results, semantic_config=None, mode=None):
        """Simplified KNN search without complex estimation"""
        try:
            source_embedding = source_passage.get('embedding')
            source_text = source_passage.get('text', '')
            
            if not source_embedding or not source_text:
                return {'matches': [], 'total_potential_matches': 0}
            
            # Single KNN query
            knn_query = {
                "knn": {
                    "field": self.vector_field,
                    "query_vector": source_embedding,
                    "k": max_results * 3,  # Get more candidates than needed
                    "num_candidates": max_results * 6,
                    "filter": {
                        "term": {"filename": comparison_file}
                    }
                },
                "_source": ["passage_id", "text", "start_char", "end_char", "segment_type", self.vector_field]
            }
            
            response = self.es_client.search(knn_query)
            
            matches = []
            if response.get('hits', {}).get('hits'):
                for hit in response['hits']['hits']:
                    comparison_text = hit['_source'].get('text', '')
                    comparison_embedding = hit['_source'].get(self.vector_field)
                    
                    if not comparison_text or not comparison_embedding:
                        continue
                    
                    # Calculate similarity directly
                    similarity = self._vector_similarity_fixed(
                        np.array(source_embedding),
                        np.array(comparison_embedding)
                    )
                    
                    if similarity >= min_similarity_score:
                        matches.append({
                            'source_passage_id': source_passage.get('id', ''),
                            'comparison_passage_id': hit['_id'],
                            'source_passage': source_text,
                            'comparison_passage': comparison_text,
                            'similarity_score': float(similarity)
                        })
            
            # Sort by similarity
            matches.sort(key=lambda x: x['similarity_score'], reverse=True)
            
            # Limit results
            matches = matches[:max_results]
            
            return {
                'matches': matches,
                'total_potential_matches': len(matches)  # Simplified - just return actual matches found
            }
            
        except Exception as e:
            logger.error(f"Error in fixed KNN search: {str(e)}")
            return {'matches': [], 'total_potential_matches': 0}
    
    def validate_vector_compatibility(self, source_file, comparison_file):
        """Ensure both documents have compatible vector fields"""
        source_debug = self.debug_document_structure(source_file)
        comparison_debug = self.debug_document_structure(comparison_file)
        
        if not (source_debug.get("has_current_vector_field") and 
                comparison_debug.get("has_current_vector_field")):
            raise ValueError(f"Vector field {self.vector_field} not available in both documents")
        
        return True
    
    def _knn_search_optimized(self, comparison_file, source_passage, min_similarity_score, max_results, semantic_config=None, mode=None):
        """
        Optimized KNN search based on Elasticsearch best practices
        """
        try:
            source_embedding = source_passage.get('embedding')
            source_text = source_passage.get('text', '')
            
            if not source_embedding or not source_text:
                return {'matches': [], 'total_potential_matches': 0}
            
            # Optimize k and num_candidates based on best practices
            # k should be what you actually want to return
            k_value = min(max_results, 5)  # Don't go too high
            
            # num_candidates should be higher than k but not excessive
            # Rule of thumb: 2-10x the k value depending on accuracy needs
            num_candidates = min(k_value * 2, 25)  # Cap at reasonable limit
            
            knn_query = {
                "knn": {
                    "field": self.vector_field,
                    "query_vector": source_embedding,
                    "k": k_value,
                    "num_candidates": num_candidates,
                    "filter": {
                        "term": {"filename": comparison_file}
                    },
                    # Add similarity threshold at query level if supported
                    "similarity": min_similarity_score
                },
                "size": k_value,  # Explicitly set size
                "_source": [
                    "passage_id", "text", "start_char", "end_char", 
                    "segment_type", self.vector_field
                ]
            }
            
            logger.info(f"KNN search with k={k_value}, num_candidates={num_candidates}, similarity>={min_similarity_score}")
            
            response = self.es_client.search(knn_query)
            
            matches = []
            if response.get('hits', {}).get('hits'):
                for hit in response['hits']['hits']:
                    comparison_text = hit['_source'].get('text', '')
                    comparison_embedding = hit['_source'].get(self.vector_field)
                    
                    if not comparison_text or not comparison_embedding:
                        continue
                    
                    # Use the _score from Elasticsearch directly, which is already similarity
                    es_similarity = hit.get('_score', 0)
                    
                    # Optional: recalculate for verification, but prefer ES score for consistency
                    calculated_similarity = self._cosine_similarity_simple(
                        np.array(source_embedding),
                        np.array(comparison_embedding)
                    )
                    
                    # Use ES score if it's reasonable, otherwise fall back to calculated
                    final_similarity = es_similarity if 0 <= es_similarity <= 1 else calculated_similarity
                    
                    if final_similarity >= min_similarity_score:
                        matches.append({
                            'source_passage_id': source_passage.get('id', ''),
                            'comparison_passage_id': hit['_id'],
                            'source_passage': source_text,
                            'comparison_passage': comparison_text,
                            'similarity_score': float(final_similarity),
                            'es_score': float(es_similarity),
                            'calculated_score': float(calculated_similarity)
                        })
            
            # Sort by similarity score
            matches.sort(key=lambda x: x['similarity_score'], reverse=True)
            
            return {
                'matches': matches,
                'total_potential_matches': len(matches),  # Simplified approach
                'knn_params': {
                    'k': k_value,
                    'num_candidates': num_candidates,
                    'threshold': min_similarity_score
                }
            }
            
        except Exception as e:
            logger.error(f"Error in optimized KNN search: {str(e)}")
            return {'matches': [], 'total_potential_matches': 0}

    def _cosine_similarity_simple(self, vec1, vec2):
        """Simple, reliable cosine similarity calculation"""
        # Add this at the very beginning
        # logger.info(f"Comparing vectors: shape1={vec1.shape}, shape2={vec2.shape}")
        # logger.info(f"Vector1 first 5 values: {vec1[:5]}")
        # logger.info(f"Vector2 first 5 values: {vec2[:5]}")
        try:
            if not isinstance(vec1, np.ndarray):
                vec1 = np.array(vec1)
            if not isinstance(vec2, np.ndarray):
                vec2 = np.array(vec2)
            
            # Check for identical vectors
            if np.array_equal(vec1, vec2):
                logger.info("IDENTICAL VECTORS - returning 1.0")
                return 1.0
            
            # Check for zero vectors
            norm1 = np.linalg.norm(vec1)
            norm2 = np.linalg.norm(vec2)
            
            if norm1 == 0 or norm2 == 0:
                logger.info(f"ZERO VECTOR detected - norm1: {norm1}, norm2: {norm2}")
                return 0.0
            
            # Calculate cosine similarity
            dot_product = np.dot(vec1, vec2)
            similarity = dot_product / (norm1 * norm2)
            
            # Ensure result is in [0, 1] range
            final_similarity = float(max(0.0, min(1.0, similarity)))
            
            # Log the similarity for debugging
            logger.info(f"Cosine similarity: {final_similarity:.4f} (raw: {similarity:.4f})")
            
            return final_similarity
            
        except Exception as e:
            logger.error(f"Error calculating similarity: {str(e)}")
            return 0.0

    def match_documents_improved(self, source_file, comparison_file, min_similarity_score=None, 
                            max_results=None, vector_field=None, page=1, page_size=20, mode=None):
        """
        Improved semantic matching with substantiveness scoring and pagination caching
        ## UPDATED VERSION WITH SUBSTANTIVENESS AND CACHING ##
        """
        start_time = time.time()
        active_mode = mode or self.mode
        
        # Get configuration
        semantic_config = get_config("semantic", active_mode)
        min_similarity_score = min_similarity_score if min_similarity_score is not None else semantic_config["min_similarity_score"]
        max_results = max_results if max_results is not None else semantic_config["max_results"]
        
        # Ensure .txt extension
        if not source_file.endswith('.txt'):
            source_file = f"{source_file}.txt"
        if not comparison_file.endswith('.txt'):
            comparison_file = f"{comparison_file}.txt"
        
        # Set vector field if provided
        if vector_field:
            self.set_vector_field(vector_field)
        
        logger.info(f"=== IMPROVED SEMANTIC MATCHING ===")
        logger.info(f"Source: {source_file}, Comparison: {comparison_file}")
        logger.info(f"Vector field: {self.vector_field}, Mode: {active_mode}")
        logger.info(f"Min similarity: {min_similarity_score}, Max results: {max_results}")
        
        try:
            # Get file info with better error handling
            source_info = self._get_file_info(source_file, mode=active_mode)
            comparison_info = self._get_file_info(comparison_file, mode=active_mode)
            
            # Get passages with improved method
            source_passages = self.get_file_passages_with_filtering(source_file, mode=active_mode)
            comparison_passages = self.get_file_passages_with_filtering(comparison_file, mode=active_mode)
            
            logger.info(f"Source passages retrieved: {len(source_passages)}")
            logger.info(f"Comparison passages retrieved: {len(comparison_passages)}")
                        
            if not source_passages:
                return {
                    'error': 'No source passages found or no valid embeddings',
                    'source_doc': source_info,
                    'comparison_doc': comparison_info,
                    'matches': [],
                    'total_matches': 0,
                    'source_passage_count': 0,
                    'comparison_passage_count': len(comparison_passages) if comparison_passages else 0,
                    'debugging_info': {
                        'source_passages_found': 0,
                        'vector_field_used': self.vector_field
                    }
                }
            
            if not comparison_passages:
                return {
                    'error': 'No comparison passages found or no valid embeddings',
                    'source_doc': source_info,
                    'comparison_doc': comparison_info,
                    'matches': [],
                    'total_matches': 0,
                    'source_passage_count': len(source_passages),
                    'comparison_passage_count': 0,
                    'debugging_info': {
                        'comparison_passages_found': 0,
                        'vector_field_used': self.vector_field
                    }
                }
            
            # FAST PATH: Special handling for self-matching
            if source_file == comparison_file:
                logger.info("Self-matching detected - using fast identical passage detection with OCR filtering")
                
                all_matches = []
                for i, source_passage in enumerate(source_passages):
                    if i < len(comparison_passages):
                        comparison_passage = comparison_passages[i]
                        source_text = source_passage.get('text', '')
                        comparison_text = comparison_passage.get('text', '')
                        
                        if source_text.strip() == comparison_text.strip():
                            # Apply OCR corruption penalty even to identical text
                            adjusted_similarity, corruption_score, penalty_factor = self._apply_ocr_corruption_penalty(
                                1.0, source_text, comparison_text  # Start with perfect similarity
                            )
                            
                            # Only include if it passes the adjusted threshold
                            if adjusted_similarity >= min_similarity_score:
                                # Calculate substantiveness for additional info
                                source_substantiveness = self._calculate_enhanced_substantiveness_score(source_text)
                                comparison_substantiveness = self._calculate_enhanced_substantiveness_score(comparison_text)
                                combined_substantiveness = (source_substantiveness + comparison_substantiveness) / 2
                                
                                all_matches.append({
                                    'source_passage_id': source_passage.get('id', ''),
                                    'comparison_passage_id': comparison_passage.get('id', ''),
                                    'source_passage': source_text,
                                    'comparison_passage': comparison_text,
                                    'similarity_score': float(adjusted_similarity),  # Adjusted, not 1.0
                                    'original_similarity': 1.0,  # Perfect match before OCR penalty
                                    'enhanced_score': float(adjusted_similarity),  # Same as similarity for self-match
                                    'corruption_score': float(corruption_score),
                                    'corruption_penalty_factor': float(penalty_factor),
                                    'substantiveness_score': float(combined_substantiveness),
                                    'is_corrupted': corruption_score > 0.4,
                                    'is_substantial': combined_substantiveness > 0.5
                                })
                            else:
                                logger.debug(f"OCR corruption caused identical passage to fail threshold: {adjusted_similarity:.3f} < {min_similarity_score}")
                
                processed_passages = len(source_passages)
                total_potential_matches = len(all_matches)
                
                logger.info(f"Self-matching with OCR filter: {len(all_matches)} out of {len(source_passages)} passages passed threshold")
                
            else:
                # SLOW PATH: KNN search for cross-document matching
                logger.info("Cross-document matching - using KNN search with OCR corruption filtering")
                
                all_matches = []
                processed_passages = 0
                total_potential_matches = 0
                
                sample_passages = source_passages[::2]  # Every 2nd passage
                logger.info(f"Sampling {len(sample_passages)} passages (every 2nd) for speed")
                
                for i, source_passage in enumerate(sample_passages):
                    if not source_passage.get('embedding') or not source_passage.get('text'):
                        continue
                    
                    source_text = source_passage.get('text', '')
                    
                    # Use optimized KNN search
                    knn_result = self._knn_search_optimized(
                        comparison_file,
                        source_passage,
                        min_similarity_score,
                        max_results,
                        semantic_config,
                        active_mode
                    )
                    
                    # CRITICAL: Apply OCR corruption penalty to each match BEFORE threshold filtering
                    filtered_matches = []
                    for match in knn_result['matches']:
                        comparison_text = match['comparison_passage']
                        original_similarity = match['similarity_score']
                        
                        # Apply OCR corruption penalty to the actual similarity score
                        adjusted_similarity, corruption_score, penalty_factor = self._apply_ocr_corruption_penalty(
                            original_similarity, source_text, comparison_text
                        )
                        
                        # Use adjusted similarity for threshold comparison (CRITICAL!)
                        if adjusted_similarity >= min_similarity_score:
                            # Calculate substantiveness for ranking (separate from corruption penalty)
                            source_substantiveness = self._calculate_enhanced_substantiveness_score(source_text)
                            comparison_substantiveness = self._calculate_enhanced_substantiveness_score(comparison_text)
                            combined_substantiveness = (source_substantiveness + comparison_substantiveness) / 2
                            
                            # Enhanced score for ranking (minor adjustment only)
                            if combined_substantiveness < 0.5:
                                ranking_bonus = combined_substantiveness * 0.1  # Small bonus for ranking
                            else:
                                ranking_bonus = 0.05  # Small bonus for substantial content
                            
                            enhanced_score = adjusted_similarity + ranking_bonus

                            filtered_matches.append({
                                'source_passage_id': source_passage.get('id', ''),
                                'comparison_passage_id': match['comparison_passage_id'],
                                'source_passage': source_text,
                                'comparison_passage': comparison_text,
                                'similarity_score': float(adjusted_similarity),  # Store the adjusted score
                                'original_similarity': float(original_similarity),  # Keep original for reference
                                'enhanced_score': float(enhanced_score),  # For ranking
                                'corruption_score': float(corruption_score),
                                'corruption_penalty_factor': float(penalty_factor),
                                'substantiveness_score': float(combined_substantiveness),
                                'is_corrupted': corruption_score > 0.4,
                                'is_substantial': combined_substantiveness > 0.5
                            })
                    
                    # Only add matches that passed the adjusted threshold
                    all_matches.extend(filtered_matches)
                    total_potential_matches += len(filtered_matches)  # Count only matches that passed threshold
                    processed_passages += 1
                    
                    # Log progress every 50 passages
                    if i % 50 == 0:
                        logger.info(f"Processed {i+1}/{len(sample_passages)} passages, {len(filtered_matches)} matches passed OCR filter")
                
                # Extrapolate for full document (with reasonable cap)
                total_potential_matches = min(total_potential_matches * 2, 1000000)
                
                logger.info(f"OCR filtering: {len(all_matches)} matches passed adjusted similarity threshold")

            # COMMON CODE: This runs for both self-matching and cross-document matching
            
            # Sort all matches by enhanced score (not just similarity)
            all_matches.sort(key=lambda x: x['enhanced_score'], reverse=True)
            
            # PAGINATION CACHING: Cache full results for pagination, don't limit until the end
            total_matches_found = len(all_matches)
            total_potential_matches = max(total_potential_matches, total_matches_found)
            
            # Calculate pagination BEFORE limiting results
            total_pages = math.ceil(total_matches_found / page_size) if total_matches_found > 0 else 0
            
            # Apply pagination FIRST (before max_results limit)
            from_index = (page - 1) * page_size
            to_index = from_index + page_size
            
            # Get the page of results from the full sorted list
            paginated_matches = all_matches[from_index:to_index]
            
            # Apply max_results limit ONLY to what we return for this specific request
            if max_results > 0 and len(paginated_matches) > max_results:
                paginated_matches = paginated_matches[:max_results]
            
            query_time = time.time() - start_time
            
            result = {
                'matches': paginated_matches,
                'source_doc': source_info,
                'comparison_doc': comparison_info,
                'query_time_ms': round(query_time * 1000, 2),
                'total_matches': total_matches_found,  # Full count for pagination
                'total_potential_matches': total_potential_matches,
                'page': page,
                'page_size': page_size,
                'total_pages': total_pages,  # Based on full results
                'vector_field_used': self.vector_field,
                'match_type': 'semantic_improved',
                'mode': active_mode,
                'source_passage_count': len(source_passages),
                'comparison_passage_count': len(comparison_passages),
                'processed_passages': processed_passages,
                'debugging_info': {
                    'source_passages_processed': processed_passages,
                    'source_passages_total': len(source_passages),
                    'comparison_passages_total': len(comparison_passages),
                    'min_similarity_used': min_similarity_score,
                    'max_results_limit': max_results,
                    'total_matches_before_pagination': total_matches_found,
                    'page_results_returned': len(paginated_matches),
                    'sorted_by': 'enhanced_score',  # Indicate we're using enhanced scoring
                    'substantial_matches': sum(1 for m in all_matches if m.get('is_substantial', False))
                }
            }
            
            logger.info(f"Matching completed: {total_matches_found} total matches, {len(paginated_matches)} returned for page {page} in {query_time:.2f}s")
            return result
            
        except Exception as e:
            logger.error(f"Error in improved matching: {str(e)}")
            return {
                'error': str(e),
                'matches': [],
                'source_doc': None,
                'comparison_doc': None,
                'query_time_ms': 0,
                'vector_field_used': self.vector_field,
                'match_type': 'semantic_improved',
                'mode': active_mode,
                'source_passage_count': 0,
                'comparison_passage_count': 0,
            }
            
    # def match_documents_fixed(self, source_file, comparison_file, min_similarity_score=None, 
    #                      max_results=None, vector_field=None, page=1, page_size=20, mode=None):
    #     """Fixed semantic matching with proper vector field handling and filtering"""
    #     ## NOT CURRENTLY USING THIS IMPLEMENTATION - USE match_documents_improved instead ##
        
    #     start_time = time.time()
    #     active_mode = mode or self.mode
        
    #     # Get configuration
    #     semantic_config = get_config("semantic", active_mode)
    #     min_similarity_score = min_similarity_score if min_similarity_score is not None else semantic_config["min_similarity_score"]
    #     max_results = max_results if max_results is not None else semantic_config["max_results"]
        
    #     # Ensure .txt extension
    #     if not source_file.endswith('.txt'):
    #         source_file = f"{source_file}.txt"
    #     if not comparison_file.endswith('.txt'):
    #         comparison_file = f"{comparison_file}.txt"
        
    #     logger.info(f"=== FIXED SEMANTIC MATCHING ===")
    #     logger.info(f"Source: {source_file}, Comparison: {comparison_file}")
    #     logger.info(f"Configured vector field: {self.vector_field}")
        
    #     try:
    #         # Get file info
    #         source_info = self._get_file_info(source_file, mode=active_mode)
    #         comparison_info = self._get_file_info(comparison_file, mode=active_mode)
            
    #         # Get passages with filtering and auto-detection
    #         source_passages = self.get_file_passages_with_filtering(source_file, mode=active_mode)
    #         comparison_passages = self.get_file_passages_with_filtering(comparison_file, mode=active_mode)
            
    #         logger.info(f"Quality source passages: {len(source_passages)}")
    #         logger.info(f"Quality comparison passages: {len(comparison_passages)}")
            
    #         if not source_passages:
    #             return {
    #                 'error': 'No quality source passages found',
    #                 'source_doc': source_info,
    #                 'comparison_doc': comparison_info,
    #                 'matches': [],
    #                 'debugging_info': {
    #                     'configured_vector_field': self.vector_field,
    #                     'source_passages_found': 0
    #                 }
    #             }
            
    #         if not comparison_passages:
    #             return {
    #                 'error': 'No quality comparison passages found',
    #                 'source_doc': source_info,
    #                 'comparison_doc': comparison_info,
    #                 'matches': [],
    #                 'debugging_info': {
    #                     'configured_vector_field': self.vector_field,
    #                     'comparison_passages_found': 0
    #                 }
    #             }
            
    #         # Ensure both documents are using the same vector field
    #         source_vector_field = source_passages[0].get('vector_field_used')
    #         comparison_vector_field = comparison_passages[0].get('vector_field_used')
            
    #         if source_vector_field != comparison_vector_field:
    #             return {
    #                 'error': f'Vector field mismatch: source uses {source_vector_field}, comparison uses {comparison_vector_field}',
    #                 'source_doc': source_info,
    #                 'comparison_doc': comparison_info,
    #                 'matches': []
    #             }
            
    #         logger.info(f"Both documents using vector field: {source_vector_field}")
            
    #         # Perform matching with the correct vector field
    #         all_matches = []
            
    #         for source_passage in source_passages:  # Process ALL source passages
    #             source_embedding = source_passage.get('embedding')
    #             source_text = source_passage.get('text', '')
                
    #             if not source_embedding:
    #                 continue
                
    #             for comparison_passage in comparison_passages:
    #                 comparison_embedding = comparison_passage.get('embedding')
    #                 comparison_text = comparison_passage.get('text', '')
                    
    #                 if not comparison_embedding:
    #                     continue
                    
    #                 # Calculate similarity
    #                 logger.info(f"Comparing passages:")
    #                 logger.info(f"Source text: '{source_text[:100]}...'")
    #                 logger.info(f"Comparison text: '{comparison_text[:100]}...'")
    #                 logger.info(f"Texts identical: {source_text == comparison_text}")
                    
    #                 if source_text.strip() == comparison_text.strip():
    #                     logger.info(f"FOUND IDENTICAL PASSAGE - including in results")
    #                 else:
    #                     logger.info(f"Different passages - calculating similarity")
                    
    #                 similarity = self._cosine_similarity_simple(
    #                     np.array(source_embedding),
    #                     np.array(comparison_embedding)
    #                 )
                    
    #                 if similarity >= min_similarity_score:
    #                     all_matches.append({
    #                         'source_passage_id': source_passage.get('id', ''),
    #                         'comparison_passage_id': comparison_passage.get('id', ''),
    #                         'source_passage': source_text,
    #                         'comparison_passage': comparison_text,
    #                         'similarity_score': float(similarity)
    #                     })

    #         # Sort by similarity
    #         all_matches.sort(key=lambda x: x['similarity_score'], reverse=True)

    #         # NOW apply max_results limit (this is where limiting should happen):
    #         total_matches_found = len(all_matches)  # Keep track of total for accurate coverage

    #         if max_results > 0:
    #             all_matches = all_matches[:max_results]  # Limit RETURNED results only

    #         # For pagination, use the LIMITED results
    #         total_matches = len(all_matches)  # This is the limited set
    #         total_pages = math.ceil(total_matches / page_size) if total_matches > 0 else 0

    #         from_index = (page - 1) * page_size
    #         paginated_matches = all_matches[from_index:from_index + page_size]

    #         query_time = time.time() - start_time

    #         return {
    #             'matches': paginated_matches,
    #             'source_doc': source_info,
    #             'comparison_doc': comparison_info,
    #             'query_time_ms': round(query_time * 1000, 2),
    #             'total_matches': total_matches,  # Limited results for pagination
    #             'total_potential_matches': total_matches_found,  # FULL count for accurate coverage
    #             'page': page,
    #             'page_size': page_size,
    #             'total_pages': total_pages,
    #             'source_passage_count': len(source_passages),      
    #             'comparison_passage_count': len(comparison_passages),
    #             'vector_field_used': source_vector_field,
    #             'match_type': 'semantic_fixed',
    #             'mode': active_mode,
    #             'debugging_info': {
    #                 'configured_vector_field': self.vector_field,
    #                 'actual_vector_field_used': source_vector_field,
    #                 'source_passages_processed': len(source_passages),  # All processed
    #                 'comparison_passages_processed': len(comparison_passages),
    #                 'min_similarity_used': min_similarity_score,
    #                 'matches_before_limit': total_matches_found,  # Before max_results limit
    #                 'matches_after_limit': len(all_matches),      # After max_results limit
    #                 'self_matches_removed': len([m for m in all_matches if m.get('source_passage') == m.get('comparison_passage')])
    #             }
    #         }
            
    #     except Exception as e:
    #         logger.error(f"Error in fixed matching: {str(e)}")
    #         return {
    #             'error': str(e),
    #             'matches': [],
    #             'debugging_info': {
    #                 'configured_vector_field': self.vector_field
    #             }
    #         }        
            
    def debug_document_structure(self, doc_id):
        """Debug what's actually in a document"""
        try:
            # Check if document exists
            doc_query = {
                "query": {"term": {"filename": doc_id}},
                "size": 1
            }
            doc_response = self.es_client.search(doc_query)
            
            if doc_response.get('hits', {}).get('total', {}).get('value', 0) == 0:
                return {"error": f"Document {doc_id} not found"}
            
            # Get document fields
            doc = doc_response['hits']['hits'][0]['_source']
            available_fields = list(doc.keys())
            vector_fields = [f for f in available_fields if f.startswith('vector_')]
            
            # Check for segments
            segments_query = {
                "query": {
                    "bool": {
                        "must": [
                            {"term": {"filename": doc_id}},
                            {"exists": {"field": "segment_type"}}
                        ]
                    }
                },
                "size": 0,
                "aggs": {
                    "segment_types": {"terms": {"field": "segment_type", "size": 10}},
                    "vector_fields": {"terms": {"field": "_index", "size": 1}}
                }
            }
            
            segments_response = self.es_client.search(segments_query)
            segment_count = segments_response.get('hits', {}).get('total', {}).get('value', 0)
            segment_types = [bucket['key'] for bucket in 
                            segments_response.get('aggregations', {}).get('segment_types', {}).get('buckets', [])]
            
            # Test current vector field
            vector_test_query = {
                "query": {
                    "bool": {
                        "must": [
                            {"term": {"filename": doc_id}},
                            {"exists": {"field": self.vector_field}}
                        ]
                    }
                },
                "size": 1
            }
            
            vector_test_response = self.es_client.search(vector_test_query)
            has_current_vector = vector_test_response.get('hits', {}).get('total', {}).get('value', 0) > 0
            
            return {
                "document_id": doc_id,
                "exists": True,
                "available_fields": available_fields,
                "vector_fields": vector_fields,
                "current_vector_field": self.vector_field,
                "has_current_vector_field": has_current_vector,
                "segment_count": segment_count,
                "segment_types": segment_types,
                "text_length": len(doc.get('text', '')),
                "sample_text": doc.get('text', '')[:200] + "..." if doc.get('text') else None
            }
            
        except Exception as e:
            return {"error": f"Debug failed: {str(e)}"}

    def debug_matching_process(self, source_doc, comparison_doc, match_type='semantic', max_debug_results=5):
        """Debug the entire matching process step by step"""
        debug_info = {
            "source_doc_debug": self.debug_document_structure(source_doc),
            "comparison_doc_debug": self.debug_document_structure(comparison_doc),
            "match_type": match_type,
            "current_vector_field": self.vector_field
        }
        
        # Check if both documents have the required vector field
        source_has_vectors = debug_info["source_doc_debug"].get("has_current_vector_field", False)
        comparison_has_vectors = debug_info["comparison_doc_debug"].get("has_current_vector_field", False)
        
        debug_info["vector_field_status"] = {
            "source_has_vectors": source_has_vectors,
            "comparison_has_vectors": comparison_has_vectors,
            "both_compatible": source_has_vectors and comparison_has_vectors
        }
        
        if not (source_has_vectors and comparison_has_vectors):
            debug_info["error"] = "Vector field mismatch - documents don't have compatible embeddings"
            return debug_info
        
        # Get passages for both documents
        try:
            source_passages = self.get_file_passages(source_doc)
            comparison_passages = self.get_file_passages(comparison_doc)
            
            debug_info["passage_info"] = {
                "source_passage_count": len(source_passages),
                "comparison_passage_count": len(comparison_passages),
                "source_sample": [{"id": p.get("id"), "text": p.get("text", "")[:100] + "..."}
                                for p in source_passages[:3]] if source_passages else [],
                "comparison_sample": [{"id": p.get("id"), "text": p.get("text", "")[:100] + "..."}
                                    for p in comparison_passages[:3]] if comparison_passages else []
            }
            
            if not source_passages:
                debug_info["error"] = "No source passages found"
                return debug_info
            
            if not comparison_passages:
                debug_info["error"] = "No comparison passages found"
                return debug_info
            
            # Test similarity calculation with first few passages
            if match_type == 'semantic':
                test_matches = []
                for i, source_passage in enumerate(source_passages[:max_debug_results]):
                    source_embedding = source_passage.get('embedding')
                    if not source_embedding:
                        continue
                        
                    for j, comparison_passage in enumerate(comparison_passages[:max_debug_results]):
                        comparison_embedding = comparison_passage.get('embedding')
                        if not comparison_embedding:
                            continue
                        
                        # Calculate similarity directly
                        similarity = self._vector_similarity(
                            np.array(source_embedding), 
                            np.array(comparison_embedding)
                        )
                        
                        test_matches.append({
                            "source_idx": i,
                            "comparison_idx": j,
                            "source_text": source_passage.get('text', '')[:100] + "...",
                            "comparison_text": comparison_passage.get('text', '')[:100] + "...",
                            "similarity_score": float(similarity),
                            "embeddings_shape": {
                                "source": np.array(source_embedding).shape,
                                "comparison": np.array(comparison_embedding).shape
                            }
                        })
                
                # Sort by similarity
                test_matches.sort(key=lambda x: x['similarity_score'], reverse=True)
                debug_info["test_matches"] = test_matches[:max_debug_results]
            
        except Exception as e:
            debug_info["passage_error"] = str(e)
        
        return debug_info

    def simplified_match_documents(self, source_file, comparison_file, min_similarity_score=0.7, max_results=10):
        """Simplified matching function for debugging"""
        try:
            # Ensure .txt extension
            if not source_file.endswith('.txt'):
                source_file = f"{source_file}.txt"
            if not comparison_file.endswith('.txt'):
                comparison_file = f"{comparison_file}.txt"
            
            logger.info(f"=== SIMPLIFIED MATCH DEBUG ===")
            logger.info(f"Source: {source_file}, Comparison: {comparison_file}")
            logger.info(f"Vector field: {self.vector_field}")
            
            # Get passages with detailed logging
            source_passages = self.get_file_passages(source_file)
            logger.info(f"Source passages found: {len(source_passages)}")
            
            comparison_passages = self.get_file_passages(comparison_file)
            logger.info(f"Comparison passages found: {len(comparison_passages)}")
            
            if not source_passages or not comparison_passages:
                return {
                    "error": "No passages found",
                    "source_count": len(source_passages) if source_passages else 0,
                    "comparison_count": len(comparison_passages) if comparison_passages else 0
                }
            
            # Simple brute force matching for debugging
            matches = []
            for i, source_passage in enumerate(source_passages[:max_results]):
                source_embedding = source_passage.get('embedding')
                source_text = source_passage.get('text', '')
                
                if not source_embedding or not source_text:
                    continue
                
                for j, comparison_passage in enumerate(comparison_passages):
                    comparison_embedding = comparison_passage.get('embedding')
                    comparison_text = comparison_passage.get('text', '')
                    
                    if not comparison_embedding or not comparison_text:
                        continue
                    
                    # Direct similarity calculation
                    similarity = self._vector_similarity(
                        np.array(source_embedding),
                        np.array(comparison_embedding)
                    )
                    
                    if similarity >= min_similarity_score:
                        matches.append({
                            'source_passage_id': source_passage.get('id', f'source_{i}'),
                            'comparison_passage_id': comparison_passage.get('id', f'comp_{j}'),
                            'source_passage': source_text,
                            'comparison_passage': comparison_text,
                            'similarity_score': float(similarity)
                        })
            
            # Sort by similarity
            matches.sort(key=lambda x: x['similarity_score'], reverse=True)
            
            logger.info(f"Found {len(matches)} matches above threshold {min_similarity_score}")
            
            return {
                "matches": matches[:max_results],
                "total_found": len(matches),
                "source_passages_processed": len(source_passages),
                "comparison_passages_processed": len(comparison_passages),
                "threshold_used": min_similarity_score
            }
            
        except Exception as e:
            logger.error(f"Simplified match error: {str(e)}")
            return {"error": str(e)}
            

    def debug_vectors_to_file(source_text, comparison_text, source_embedding, comparison_embedding, similarity_score):
        """Save vector debugging information to a file"""
        try:
            import numpy as np
            from scipy.spatial.distance import cosine
            import json
            import os
            
            # Get semantic config for current mode
            semantic_config = get_config("semantic", "standard")  # Using standard as default for debug
            
            # Convert embeddings to numpy arrays if they aren't already
            if not isinstance(source_embedding, np.ndarray):
                source_embedding = np.array(source_embedding)
            if not isinstance(comparison_embedding, np.ndarray):
                comparison_embedding = np.array(comparison_embedding)
                
            # Calculate individual similarity components
            source_norm = float(np.linalg.norm(source_embedding))
            comparison_norm = float(np.linalg.norm(comparison_embedding))
            dot_product = float(np.dot(source_embedding, comparison_embedding))
            raw_cosine = float(dot_product / (source_norm * comparison_norm))
            cosine_dist = float(cosine(source_embedding, comparison_embedding))
            cosine_sim = float(1.0 - cosine_dist)
            magnitude_ratio = float(min(source_norm, comparison_norm) / max(source_norm, comparison_norm))
            
            # Direction-only similarity (normalized vectors)
            source_normalized = source_embedding / source_norm
            comparison_normalized = comparison_embedding / comparison_norm
            normalized_cosine = float(1.0 - cosine(source_normalized, comparison_normalized))
            
            # Create debug info dictionary
            debug_info = {
                'source_text': source_text[:200],  # First 200 chars
                'comparison_text': comparison_text[:200],
                'final_similarity_score': float(similarity_score),
                'vector_components': {
                    'source_norm': source_norm,
                    'comparison_norm': comparison_norm,
                    'cosine_similarity': cosine_sim,
                    'raw_cosine_similarity': raw_cosine,
                    'magnitude_ratio': magnitude_ratio,
                    'normalized_cosine': normalized_cosine,
                    'dot_product': dot_product
                },
                'vector_config': {
                    'normalize_vectors': semantic_config.get("normalize_vectors", True),
                    'magnitude_factor': semantic_config.get("magnitude_factor", 0.0),
                    'min_similarity_score': semantic_config.get("min_similarity_score", 0.7)
                }
            }
            
            # Append to debug file
            with open('vector_similarity_debug.jsonl', 'a') as f:
                f.write(json.dumps(debug_info) + '\n')
                
        except Exception as e:
            # Don't let debugging errors affect the main functionality
            print(f"Error in debugging: {str(e)}")
            
    def _vector_similarity(self, vector1, vector2, semantic_config=None, mode=None):
        """
        Calculate cosine similarity between two vectors
        
        Args:
            vector1: First vector (numpy array)
            vector2: Second vector (numpy array)
            semantic_config: Semantic matching configuration (optional)
            
        Returns:
            float: Similarity score between 0.0 and 1.0
        """
        try:
            
            # Use provided mode or instance mode
            active_mode = mode or self.mode
        
            # Use provided config or get from current mode
            if semantic_config is None:
                semantic_config = get_config("semantic", active_mode)
                
            # Special case: if the vectors are identical, return 1.0
            if np.array_equal(vector1, vector2):
                logger.info("IDENTICAL VECTORS - returning 1.0")
                return 1.0
                
            # Ensure vectors have the same shape
            if vector1.shape != vector2.shape:
                logger.warning(f"Vector shape mismatch: {vector1.shape} vs {vector2.shape}")
                return 0.0
            
            # Calculate magnitudes
            norm1 = np.linalg.norm(vector1)
            norm2 = np.linalg.norm(vector2)
            
            if norm1 == 0 or norm2 == 0:
                return 0.0
            
            # Option 1: With normalization (original approach)
            if semantic_config.get("normalize_vectors", True):
                vector1_normalized = vector1 / norm1
                vector2_normalized = vector2 / norm2
                direction_similarity = 1.0 - cosine(vector1_normalized, vector2_normalized)
                return float(max(0.0, min(1.0, direction_similarity)))
            
            # Option 2: Without normalization (raw cosine similarity)
            elif semantic_config.get("magnitude_factor", 0) == 0:
                # Pure cosine without prior normalization
                dot_product = np.dot(vector1, vector2)
                cosine_sim = dot_product / (norm1 * norm2)
                return float(max(0.0, min(1.0, cosine_sim)))
                
            # Option 3: Combined approach considering both direction and magnitude
            else:
                    # Direction component (normalized cosine)
                    vector1_normalized = vector1 / norm1
                    vector2_normalized = vector2 / norm2
                    direction_similarity = 1.0 - cosine(vector1_normalized, vector2_normalized)
                    
                    # Magnitude component (how similar are the vector magnitudes)
                    magnitude_ratio = min(norm1, norm2) / max(norm1, norm2)
                    
                    # Combine with configurable weighting
                    magnitude_factor = semantic_config.get("magnitude_factor", 0.3)
                    combined_similarity = (direction_similarity * (1 - magnitude_factor)) + (magnitude_ratio * magnitude_factor)
                    
                    return float(max(0.0, min(1.0, combined_similarity)))
            
        except Exception as e:
            logger.error(f"Error calculating vector similarity: {str(e)}")
            return 0.0