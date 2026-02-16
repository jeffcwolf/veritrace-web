# backend/match/routes.py

from flask import Blueprint, request, jsonify
from flask_login import login_required
from veritrace_web.backend.match.engine import TextMatchEngine
from veritrace_web.backend.backend_config import logger
from deep_translator import GoogleTranslator
from flask_wtf.csrf import validate_csrf, generate_csrf

from veritrace_web.backend.match.match_config import (
    SEMANTIC_MATCHING, 
    LEXICAL_MATCHING, 
    HYBRID_MATCHING,
    CORPUS_MATCHING,
    VECTOR_FIELDS,
    QUERY_SETTINGS,
    METRICS_SETTINGS,
    get_config
)


def preprocess_latin_ocr(text):
    import re
    
    # Store original for reference
    original = text
    
    # Step 1: Fix hyphenation (words broken across lines and across patterns)
    text = re.sub(r'(\w+)-\s*(\w+)', r'\1\2', text)  # Standard hyphenation
    text = re.sub(r'(\w+)-\n(\w+)', r'\1\2', text)   # Line break hyphenation
    text = re.sub(r'(\w+)\n(\w+)', r'\1 \2', text)   # Words broken across lines without hyphen
    
    # More aggressive hyphenation handling for Latin words
    text = re.sub(r'ex-(\w+)', r'ex\1', text)        # ex-plicare → explicare
    text = re.sub(r'Re(?:præ|prae)-(\w+)', r'Reprae\1', text)  # Repræ-sentari → Repraesentari
    
    # Step 2: Fix spacing issues
    text = re.sub(r'\s+', ' ', text)  # Normalize whitespace
    text = re.sub(r'(\w)\.(\w)', r'\1. \2', text)  # Add space after period between words
    
    # Step 3: Fix merged words and irregular word breaks
    # Latin-specific patterns for broken or merged words
    text = re.sub(r'H\'(\w+)', r'Hi \1', text)  # H'pluvia → Hi pluvia (likely OCR error)
    text = re.sub(r'unul', r'unus', text)       # unul → unus (common OCR error)
    text = re.sub(r'IC\s+arcus', r'Hic arcus', text)  # IC arcus → Hic arcus (likely OCR error)
    text = re.sub(r'(\w+)(?:IC|lC)', r'\1ic', text)   # Common error for "ic" ending
    
    # Find and fix common Latin word splittings
    text = re.sub(r'(\w+)\s+([^aeiou]{1,2})\s+(\w+)', r'\1\2\3', text)  # Words unnaturally split
    
    # Step 4: Replace the long s character misrecognized as 'f'
    # Latin-specific patterns
    latin_f_to_s_patterns = [
        # Common Latin word parts where 'f' should be 's'
        (r'dif([crt])', r'dis\1'),    # e.g., "difrumpuntur" → "disrumpuntur"
        (r'ipf([aeiou])', r'ips\1'),  # e.g., "ipfarum" → "ipsarum"
        (r'caufa', r'causa'),         # "caufa" → "causa"
        (r'ifta', r'ista'),           # "ifta" → "ista"
        (r'ef([st])', r'es\1'),       # e.g., "eft" → "est"
        (r'ff([aeiou])', r'ss\1'),    # e.g., "paffivas" → "passivas"
        (r'([^f])f([^aeiourfl])', r'\1s\2'),  # 'f' followed by consonant is likely 's'
        (r'fimul', r'simul'),         # "fimul" → "simul"
        (r'fol', r'sol'),             # "fole" → "sole"
        (r'fupra', r'supra'),         # "fupra" → "supra"
        (r'fublim', r'sublim'),       # "fublime" → "sublime"
    ]
    
    for pattern, replacement in latin_f_to_s_patterns:
        text = re.sub(pattern, replacement, text)
    
    # Step 5: Handle Latin ligatures consistently
    text = re.sub(r'æ', 'ae', text)  # æ → ae
    text = re.sub(r'œ', 'oe', text)  # œ → oe
    text = re.sub(r'Æ', 'Ae', text)  # Æ → Ae
    text = re.sub(r'Œ', 'Oe', text)  # Œ → Oe
    
    # Step 6: Fix Latin accents and special characters
    text = re.sub(r'cæ(?:le|ie)(?:ft|st)is', r'caelestis', text)  # Fix "caelestis" variations
    text = re.sub(r'cœ(?:le|ie)(?:ft|st)is', r'caelestis', text)
    
    # Step 7: Fix specific Latin terms and phrases from the text
    text = re.sub(r'expofitis', r'expositis', text)  # expofitis → expositis
    text = re.sub(r'ja(?:c|e)iendo', r'jaciendo', text)  # Variations of "jaciendo"
    text = re.sub(r'difperf', r'dispers', text)  # difperfa → dispersa
    
    # Step 8: Fix spacing around punctuation
    text = re.sub(r'\s+([.,;:?!])', r'\1', text)  # No space before punctuation
    text = re.sub(r'([.,;:?!])([^\s\d])', r'\1 \2', text)  # Space after punctuation
    
    # Step 9: Fix common Latin abbreviations
    text = re.sub(r'&', r'et', text)  # & → et (Latin)
    
    # Step 10: Normalize final whitespace
    text = re.sub(r'\s+', ' ', text).strip()
    
    return text, text != original

# Create the blueprint
bp = Blueprint('match', __name__)

# Create the engine
match_engine = TextMatchEngine()

@bp.route('/text', methods=['POST'])
@login_required
def match_text():
    """
    Endpoint to match text between documents
    """
    try:
        # Get request data
        data = request.json
        mode = data.get('mode', 'standard')
        
        # Validate required fields
        if not data:
            return jsonify({"error": "No data provided"}), 400
            
        source_doc_id = data.get('source_doc_id')
        comparison_doc_id = data.get('comparison_doc_id')
        corpus_comparison = data.get('corpus_comparison', False) or comparison_doc_id == "__CORPUS__"
        
        if not source_doc_id:
            return jsonify({"error": "source_doc_id is required"}), 400
            
        # For corpus comparison, we don't need a specific comparison_doc_id
        if not corpus_comparison and not comparison_doc_id:
            return jsonify({"error": "comparison_doc_id is required unless doing corpus comparison"}), 400
            
        # Get optional parameters and their defaults from match_config
        match_type = data.get('match_type', 'semantic')
        
        # Log the request
        logger.info(f"Received match request with mode: {mode}, match_type: {match_type}")
        
        # Get metrics settings
        metrics_settings = METRICS_SETTINGS.get(mode, METRICS_SETTINGS["standard"])
        metrics_calculation_limit = metrics_settings["metrics_calculation_limit"]
        metrics_display_limit = metrics_settings["metrics_display_limit"]
        
        # Determine if this is a metrics-focused request
        metrics_request = data.get('metrics_request', False)
        visualization_request = data.get('visualization_request', False)

        # Set default similarity threshold based on match type
        if match_type == 'lexical':
            config = get_config('lexical', mode)
            min_similarity_score = data.get('min_similarity_score', config["min_similarity_score"])
            max_results = data.get('max_results', config["max_results"])
        elif match_type == 'hybrid':
            config = get_config('hybrid', mode)
            min_similarity_score = data.get('min_similarity_score', config["min_similarity_score"])
            max_results = data.get('max_results', config["max_results"])
            semantic_weight = data.get('semantic_weight', config["default_semantic_weight"])
        else:  # Default to semantic
            config = get_config('semantic', mode)
            min_similarity_score = data.get('min_similarity_score', config["min_similarity_score"])
            max_results = data.get('max_results', config["max_results"])
            semantic_weight = data.get('semantic_weight', config.get("default_semantic_weight", 0.6))
        
        if not corpus_comparison and source_doc_id == comparison_doc_id:
            logger.info(f"Self-comparison detected, adjusting similarity threshold from {min_similarity_score} to {min_similarity_score * 0.9}")
            min_similarity_score = min_similarity_score * 0.9  # 10% lower threshold for self-matching

        # Get other parameters with their defaults
        vector_field = data.get('vector_field')
        page = data.get('page', 1)
        page_size = data.get('page_size', 20)
        
        # Import our match_metrics module
        from veritrace_web.backend.match.match_metrics import (
            calculate_match_metrics, 
            calculate_corpus_metrics, 
            calculate_multi_document_metrics
        )
        
        # For metrics or visualization requests, use a higher limit
        if metrics_request or visualization_request:
            effective_max_results = metrics_calculation_limit
            effective_page_size = metrics_calculation_limit
        else:
            effective_max_results = max_results if max_results is not None else config["max_results"]
            effective_page_size = page_size  # Use normal page size (20)
        
        # For corpus comparison
        if corpus_comparison:
            logger.info(f"Performing corpus-wide {match_type} comparison for {source_doc_id} with mode {mode}")
            
            # Call the function to handle corpus comparison
            result = match_engine.corpus_match_documents(
                source_doc_id,
                min_similarity_score,
                effective_max_results,  # Use higher limit for metrics
                vector_field,
                page,
                effective_page_size,  # Use higher page size for metrics
                match_type,
                semantic_weight,
                mode=mode
            )
            
            # Calculate corpus-specific metrics
            if result and 'matches' in result:
                # Store all matches for metrics calculation
                all_matches = result['matches']
                
                # First calculate basic metrics using all matches we have
                basic_metrics = calculate_match_metrics(
                    matches=all_matches,
                    total_matches=result.get('total_matches', len(all_matches)),
                    total_potential_matches=result.get('total_potential_matches', result.get('total_matches', len(all_matches))),
                    source_passage_count=result.get('source_passage_count', 0),
                    comparison_passage_count=result.get('processed_passages', 0),
                    match_type=match_type,
                    truncated_results=(len(all_matches) < result.get('total_matches', len(all_matches))),
                    processed_source_passages=result.get('processed_passages', None)  # NEW: Add this line
                )
                
                # Then add corpus-specific metrics
                corpus_metrics = calculate_corpus_metrics(
                    matches=all_matches,
                    total_matches=result.get('total_potential_matches', result.get('total_matches', len(all_matches))),
                    processed_documents=result.get('processed_documents', 0),
                    total_documents=result.get('total_documents', 0),
                    match_type=match_type
                )
                
                # Combine the metrics
                result['metrics'] = {**basic_metrics, **corpus_metrics}
                
                # Add metrics metadata
                result['metrics']['metrics_calculation_count'] = len(all_matches)
                result['metrics']['metrics_display_count'] = min(len(all_matches), metrics_display_limit)
                result['metrics']['uses_full_dataset'] = len(all_matches) >= result.get('total_matches', 0)
                result['metrics']['score_distribution_complete'] = result['metrics']['uses_full_dataset']
                
                # If not a metrics-specific request, limit the displayed matches
                if not metrics_request and not visualization_request and len(all_matches) > metrics_display_limit:
                    # Keep all the metrics but limit displayed matches
                    result['matches'] = all_matches[:metrics_display_limit]
                    result['truncated_for_display'] = True
            
            # Add mode to the response
            result['mode'] = mode
            
            return jsonify(result)
        
        # For regular document-to-document comparison
        logger.info(f"Performing {match_type} matching between {source_doc_id} and {comparison_doc_id} with mode {mode}")
        
        # Choose appropriate matching function based on match type
        if match_type == 'lexical':
            result = match_engine.lexical_match_documents(
                source_doc_id,
                comparison_doc_id,
                min_similarity_score,
                effective_max_results,  # Use higher limit for metrics
                page,
                effective_page_size,    # Use higher page size for metrics
                mode=mode
            )
        elif match_type == 'hybrid':
            result = match_engine.hybrid_match_documents(
                source_doc_id,
                comparison_doc_id,
                min_similarity_score,
                effective_max_results,  # Use higher limit for metrics
                vector_field,
                page,
                effective_page_size,    # Use higher page size for metrics
                semantic_weight,
                mode=mode
            )
        else:  # Default to semantic matching
            result = match_engine.match_documents_improved(
                source_doc_id,
                comparison_doc_id,
                min_similarity_score,
                effective_max_results,  # Use higher limit for metrics
                vector_field,
                page,
                effective_page_size,    # Use higher page size for metrics
                mode=mode
            )
        
        # Add mode to the response
        result['mode'] = mode
        
        # Calculate and add metrics to the result
        if result and 'matches' in result:
            # Store all matches for metrics calculation
            all_matches = result['matches']
            
            # Calculate metrics using all fetched matches
            metrics = calculate_match_metrics(
                matches=all_matches,
                total_matches=result.get('total_matches', len(all_matches)),
                total_potential_matches=result.get('total_potential_matches', result.get('total_matches', len(all_matches))),
                source_passage_count=result.get('source_passage_count', 0),
                comparison_passage_count=result.get('comparison_passage_count', 0),
                match_type=match_type,
                truncated_results=(len(all_matches) < result.get('total_matches', len(all_matches))),
                processed_source_passages=result.get('processed_passages', None)  # NEW: Add this line
            )
            
            # Add metrics metadata
            metrics['metrics_calculation_count'] = len(all_matches)
            metrics['metrics_display_count'] = min(len(all_matches), metrics_display_limit)
            metrics['uses_full_dataset'] = len(all_matches) >= result.get('total_matches', 0)
            metrics['score_distribution_complete'] = metrics['uses_full_dataset']
            
            # Add metrics to the result
            result['metrics'] = metrics
            
            # If not a metrics-specific request, limit the displayed matches
            if not metrics_request and not visualization_request and len(all_matches) > metrics_display_limit:
                # Keep all the metrics but limit displayed matches
                result['matches'] = all_matches[:metrics_display_limit]
                result['truncated_for_display'] = True
                result['display_limit_applied'] = True
                result['display_limit'] = metrics_display_limit
        
        # Return the match results
        return jsonify(result)
        
    except Exception as e:
        logger.error(f"Error in match_text endpoint: {str(e)}")
        return jsonify({"error": str(e)}), 500

@bp.route('/full-metrics', methods=['POST'])
@login_required
def calculate_full_metrics():
    """
    Calculate full metrics for a match comparison without any limits.
    This may be a more intensive operation.
    """
    try:
        # Get request data
        data = request.json
        
        if not data:
            return jsonify({"error": "No data provided"}), 400
            
        # Extract necessary parameters
        source_doc_id = data.get('source_doc_id')
        comparison_doc_id = data.get('comparison_doc_id')
        match_type = data.get('match_type', 'semantic')
        min_similarity_score = data.get('min_similarity_score', 0.7)
        vector_field = data.get('vector_field')
        semantic_weight = data.get('semantic_weight', 0.6)
        mode = data.get('mode', 'standard')
        comparison_type = data.get('comparison_type', 'single')
        
        # Set an extremely high limit for "full" metrics calculation
        # This is essentially "no limit" but prevents unbounded queries
        full_metrics_limit = 1000000  # 1 million matches should be enough for any practical case
        
        logger.info(f"Calculating truly full metrics for {match_type} comparison between {source_doc_id} and {comparison_doc_id}")
        
        # Send a special request to get metrics with a very high limit
        return jsonify({
            "message": "Full metrics calculation initiated",
            "status": "processing"
        })
        
        # NOTE: For extremely large documents, this could be implemented as a background task
        # that stores results for later retrieval rather than synchronous calculation
        
    except Exception as e:
        logger.error(f"Error calculating full metrics: {str(e)}")
        return jsonify({"error": str(e)}), 500

@bp.route('/documents', methods=['GET'])
@login_required
def get_documents():
    """
    Get a list of available documents
    
    Returns:
        JSON response with document list
    """
    try:
        # Query to get all unique filenames
        query = {
            "size": 0,
            "aggs": {
                "filenames": {
                    "terms": {
                        "field": "filename",
                        "size": 1000
                    }
                }
            }
        }
        
        response = match_engine.es_client.search(query)
        
        # Extract filenames
        filenames = []
        if 'aggregations' in response and 'filenames' in response['aggregations']:
            for bucket in response['aggregations']['filenames']['buckets']:
                filename = bucket['key']
                
                # Get document title if available
                title_query = {
                    "query": {
                        "term": {
                            "filename": filename
                        }
                    },
                    "size": 1,
                    "_source": ["title", "filename"]
                }
                
                title_response = match_engine.es_client.search(title_query)
                title = filename
                
                if title_response.get('hits', {}).get('hits'):
                    doc = title_response['hits']['hits'][0]['_source']
                    if 'title' in doc:
                        title = doc['title']
                
                filenames.append({
                    "filename": filename,
                    "title": title
                })
        
        return jsonify({
            "documents": filenames
        })
        
    except Exception as e:
        logger.error(f"Error getting documents: {str(e)}")
        return jsonify({"error": str(e)}), 500

@bp.route('/documents/list', methods=['GET'])
@login_required
def list_documents():
    """
    Get a list of documents available for matching, grouped by file
    """
    try:
        # Directly use the Elasticsearch client's search method
        query = {
            "size": 0,
            "aggs": {
                "unique_files": {
                    "terms": {
                        "field": "filename",  # Use correct field name based on mappings
                        "size": 1000
                    }
                }
            }
        }
        
        logger.info(f"Executing query for document list: {query}")
        response = match_engine.es_client.search(query)
        
        # Extract unique filenames from aggregation
        files = []
        if 'aggregations' in response and 'unique_files' in response['aggregations']:
            for bucket in response['aggregations']['unique_files']['buckets']:
                files.append({
                    'id': bucket['key'],
                    'filename': bucket['key'],
                    'title': bucket['key'],
                    'doc_count': bucket['doc_count']
                })
        
        logger.info(f"Found {len(files)} unique files")
        
        # Return the file list
        return jsonify({
            'documents': files,
            'total': len(files)
        })
        
    except Exception as e:
        logger.error(f"Error in list_documents endpoint: {str(e)}")
        return jsonify({"error": str(e)}), 500

@bp.route('/documents/<path:doc_id>', methods=['GET'])
@login_required
def get_document(doc_id):
    try:
        # Add .txt extension if not present
        if not doc_id.endswith('.txt'):
            doc_id_with_ext = f"{doc_id}.txt"
        else:
            doc_id_with_ext = doc_id
            
        logger.info(f"Fetching document: {doc_id_with_ext}")
        
        # Get the document from the search engine - using the correct field types
        query = {
            "query": {
                "bool": {
                    "should": [
                        {"term": {"filename": doc_id_with_ext}},
                        {"term": {"filename": doc_id}},
                        {"term": {"doc_id": doc_id_with_ext}},
                        {"term": {"doc_id": doc_id}}
                    ]
                }
            },
            "size": 1
        }
        
        response = match_engine.es_client.search(query)
        
        if response.get('hits', {}).get('total', {}).get('value', 0) > 0:
            source = response['hits']['hits'][0]['_source']
            
            # Extract bibliographic title
            bib_title = None
            if 'bib_metadata' in source and 'titles' in source['bib_metadata'] and source['bib_metadata']['titles']:
                bib_title = source['bib_metadata']['titles'][0].get('text')
            
            # Extract metadata
            metadata = {}
            if 'bib_metadata' in source:
                metadata['bib_metadata'] = source['bib_metadata']
            
            # Extract other fields
            for field in ['language', 'date', 'author', 'title']:
                if field in source:
                    metadata[field] = source[field]
            
            # Build the document object with prioritized title
            document = {
                'id': source.get('doc_id', doc_id),
                'filename': source.get('filename', doc_id_with_ext),
                'title': bib_title or source.get('title', source.get('filename', doc_id_with_ext)),
                'content': source.get('text', ''),
                'metadata': metadata
            }
            
            return jsonify(document)
        else:
            logger.warning(f"Document not found: {doc_id_with_ext}")
            return jsonify({"error": f"Document not found: {doc_id_with_ext}"}), 404
            
    except Exception as e:
        logger.error(f"Error in get_document endpoint: {str(e)}")
        return jsonify({"error": str(e)}), 500

@bp.route('/document-check/<path:doc_id>', methods=['GET'])
@login_required
def check_document(doc_id):
    """Check if a document exists and what fields it has"""
    try:
        # Add .txt extension if not present
        if not doc_id.endswith('.txt'):
            doc_id_with_ext = f"{doc_id}.txt"
        else:
            doc_id_with_ext = doc_id
            
        # Query to check if the document exists
        query = {
            "query": {
                "bool": {
                    "should": [
                        {"term": {"filename": doc_id_with_ext}},
                        {"term": {"filename": doc_id}},
                        {"term": {"doc_id": doc_id_with_ext}},
                        {"term": {"doc_id": doc_id}}
                    ]
                }
            },
            "size": 1
        }
        
        response = match_engine.es_client.search(query)
        exists = response.get('hits', {}).get('total', {}).get('value', 0) > 0
        
        if not exists:
            return jsonify({
                "exists": False,
                "message": f"Document {doc_id} not found in index"
            })
        
        # Get the document
        doc = response['hits']['hits'][0]['_source']
        
        # Check for segments
        segments_query = {
            "query": {
                "bool": {
                    "must": [
                        {"term": {"filename": doc.get('filename', doc_id_with_ext)}},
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
        
        segments_response = match_engine.es_client.search(segments_query)
        total_segments = segments_response.get('hits', {}).get('total', {}).get('value', 0)
        
        # If no segments, count the document itself
        if total_segments == 0:
            total_segments = 1
        
        # Check for vector fields
        vector_fields = [field for field in doc.keys() if field.startswith('vector_')]
        
        return jsonify({
            "exists": True,
            "doc_id": doc.get('doc_id', doc_id),
            "filename": doc.get('filename', doc_id),
            "fields": list(doc.keys()),
            "has_text": "text" in doc,
            "text_length": len(doc.get('text', '')),
            "total_segments": total_segments,
            "vector_fields": vector_fields,
            "segment_types": segments_response.get('aggregations', {}).get('segment_types', {}).get('buckets', [])
        })
        
    except Exception as e:
        logger.error(f"Error checking document: {str(e)}")
        return jsonify({"error": str(e), "total_segments": 1}), 500

@bp.route('/documents/list-all', methods=['GET'])
@login_required
def list_all_documents():
    """List all documents in the index"""
    try:
        # Query to get all unique filenames
        query = {
            "size": 0,
            "aggs": {
                "filenames": {
                    "terms": {
                        "field": "filename",
                        "size": 1000
                    }
                }
            }
        }
        
        response = match_engine.es_client.search(query)
        
        # Extract filenames
        filenames = []
        if 'aggregations' in response and 'filenames' in response['aggregations']:
            for bucket in response['aggregations']['filenames']['buckets']:
                filenames.append(bucket['key'])
        
        return jsonify({
            "total": len(filenames),
            "documents": filenames
        })
        
    except Exception as e:
        logger.error(f"Error listing documents: {str(e)}")
        return jsonify({"error": str(e)}), 500

@bp.route('/vector-fields', methods=['GET'])
@login_required
def get_vector_fields():
    """Get available vector fields from the index"""
    try:
        # Get index mapping
        mapping = match_engine.es_client.es.indices.get_mapping(index=match_engine.es_client.index)
        properties = mapping.get(match_engine.es_client.index, {}).get('mappings', {}).get('properties', {})
        
        # Find vector fields
        vector_fields = []
        for field_name, field_config in properties.items():
            if field_config.get('type') == 'dense_vector':
                dimensions = field_config.get('dims', 0)
                vector_fields.append({
                    'name': field_name,
                    'dimensions': dimensions
                })
        
        logger.info(f"Found {len(vector_fields)} vector fields: {[f['name'] for f in vector_fields]}")
        
        return jsonify({
            'vector_fields': vector_fields,
            'default_field': match_engine.vector_field
        })
    except Exception as e:
        logger.error(f"Error getting vector fields: {str(e)}")
        return jsonify({'error': str(e)}), 500

@bp.route('/translate', methods=['POST'])
@login_required
def translate_text():
    data = request.json
    
    if not data or 'text' not in data:
        return jsonify({'error': 'No text provided'}), 400
    
    text = data['text']
    source_lang = data.get('source_lang', 'auto')
    target_lang = data.get('target_lang', 'en')
    
    # Detect if we need OCR preprocessing based on language
    preprocessing_applied = False
    original_text = text
    
    # Check if it looks like a Latin text with OCR issues
    if source_lang == 'la' or source_lang == 'auto':
        # Apply Latin-specific OCR preprocessing
        text, preprocessing_applied = preprocess_latin_ocr(text)
        if preprocessing_applied:
            logger.info(f"Applied Latin OCR preprocessing")
    
    # For other languages, you could add similar language-specific preprocessing
    
    try:
        # Force a valid source language for deep-translator
        if source_lang == '' or source_lang == 'auto':
            source_lang = 'auto'
        
        # Using deep-translator for translation
        translator = GoogleTranslator(source=source_lang, target=target_lang)
        
        # If text is very long, split it into smaller chunks
        if len(text) > 5000:
            chunks = []
            for i in range(0, len(text), 4000):
                chunk = text[i:i+4000]
                chunks.append(chunk)
            
            # Translate each chunk and join
            translated_chunks = []
            for chunk in chunks:
                translated_chunk = translator.translate(chunk)
                translated_chunks.append(translated_chunk)
            
            translated = ' '.join(translated_chunks)
        else:
            translated = translator.translate(text)
        
        return jsonify({
            'translated_text': translated,
            'source_lang': source_lang,
            'target_lang': target_lang,
            'preprocessing_applied': preprocessing_applied,
            'original_text': original_text if preprocessing_applied else None
        })
    except Exception as e:
        logger.error(f"Translation error: {str(e)}")
        return jsonify({
            'error': str(e),
            'preprocessing_applied': preprocessing_applied,
            'preprocessed_text': text if preprocessing_applied else None
        }), 500

# Language detection endpoint
@bp.route('/detect-language', methods=['POST'])
@login_required
def detect_language():
    data = request.json
    
    if not data or 'text' not in data:
        return jsonify({'error': 'No text provided'}), 400
    
    text = data['text']
    
    try:
        # Using deep-translator for detection
        from deep_translator import GoogleTranslator
        # Note: GoogleTranslator doesn't have direct detection, but we can infer from translation
        translator = GoogleTranslator(source='auto', target='en')
        translator.translate(text[:100])  # Translate a sample to detect language
        detected_lang = translator._source
        
        # Alternative using googletrans
        # translator = Translator()
        # detected = translator.detect(text)
        # detected_lang = detected.lang
        
        return jsonify({
            'detected_language': detected_lang,
            'confidence': 0.9  # Deep-translator doesn't provide confidence, so we use a placeholder
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@bp.route('/csrf-token', methods=['GET'])
def get_csrf_token():
    """Get a fresh CSRF token"""
    return jsonify({'csrf_token': generate_csrf()})

@bp.route('/config', methods=['GET'])
@login_required
def get_matching_config():
    """Get the current matching configuration"""
    from veritrace_web.backend.match.match_config import (
        SEMANTIC_MATCHING, 
        LEXICAL_MATCHING, 
        HYBRID_MATCHING,
        CORPUS_MATCHING,
        VECTOR_FIELDS,
        QUERY_SETTINGS,
        METRICS_SETTINGS,  
    )
    
    return jsonify({
        'semantic': SEMANTIC_MATCHING,
        'lexical': LEXICAL_MATCHING,
        'hybrid': HYBRID_MATCHING,
        'corpus': CORPUS_MATCHING,
        'vector_fields': VECTOR_FIELDS,
        'query': QUERY_SETTINGS,
        'metrics': METRICS_SETTINGS,  
        'modes': ['standard', 'comprehensive', 'selective'],
        'default_mode': 'standard'
    })

# a new endpoint for batch processing
@bp.route('/corpus-batch', methods=['POST'])
@login_required
def corpus_batch_compare():
    """
    Process a batch of documents for corpus comparison
    """
    try:
        data = request.json
        mode = data.get('mode', 'standard')
        logger.info(f"Match corpus batch request with mode: {mode}")
        
        # Validate required fields
        if not data:
            return jsonify({"error": "No data provided"}), 400
            
        source_doc_id = data.get('source_doc_id')
        batch_index = data.get('batch_index', 0)
        mode = data.get('mode', 'standard')
        corpus_config = get_config('corpus', mode)
        batch_size = data.get('batch_size', corpus_config["batch_size"])
        
        if not source_doc_id:
            return jsonify({"error": "source_doc_id is required"}), 400
        
        match_type = data.get('match_type', 'semantic')
        mode = data.get('mode', 'standard')  # Get the mode parameter

        # Set default similarity threshold based on match type
        if match_type == 'lexical':
            config = get_config('lexical', mode)
            min_similarity_score = data.get('min_similarity_score', config["min_similarity_score"])
            max_results = data.get('max_results', config["max_results"])
        elif match_type == 'hybrid':
            config = get_config('hybrid', mode)
            min_similarity_score = data.get('min_similarity_score', config["min_similarity_score"])
            max_results = data.get('max_results', config["max_results"])
            semantic_weight = data.get('semantic_weight', config["default_semantic_weight"])
        else:  # Default to semantic
            config = get_config('semantic', mode)
            min_similarity_score = data.get('min_similarity_score', config["min_similarity_score"])
            max_results = data.get('max_results', config["max_results"])
            semantic_weight = data.get('semantic_weight', config.get("default_semantic_weight", 0.6))

        # Get other parameters with their defaults
        vector_field = data.get('vector_field')
        corpus_config = get_config('corpus', mode)
        batch_size = data.get('batch_size', corpus_config["batch_size"])
        
        # Get document list first if requesting count
        if data.get('get_doc_count_only', False):
            all_documents = match_engine._list_all_documents()
            corpus_documents = [doc for doc in all_documents if doc != source_doc_id]
            source_info = match_engine._get_file_info(source_doc_id)
            
            return jsonify({
                'total_documents': len(corpus_documents),
                'source_doc': source_info
            })
        
        # Process a batch of documents
        result = match_engine.process_corpus_batch(
            source_doc_id,
            min_similarity_score,
            max_results,
            vector_field,
            match_type,
            semantic_weight,
            batch_index,
            batch_size,
            mode=mode
        )
        
        # Add mode to the response
        result['mode'] = mode
        
        return jsonify(result)
        
    except Exception as e:
        logger.error(f"Error in corpus batch processing: {str(e)}")
        return jsonify({"error": str(e)}), 500
    

@bp.route('/metrics', methods=['POST'])
@login_required
def calculate_match_metrics():
    """
    Calculate various metrics for match results
    """
    try:
        # Get request data
        data = request.json
        
        if not data:
            return jsonify({"error": "No data provided"}), 400
            
        # Extract necessary information from the request
        matches = data.get('matches', [])
        total_matches = data.get('total_matches', len(matches))
        total_potential_matches = data.get('total_potential_matches', total_matches)  # Use the new field if available
        source_passage_count = data.get('source_passage_count', 0)
        comparison_passage_count = data.get('comparison_passage_count', 0)
        match_type = data.get('match_type', 'semantic')
        comparison_type = data.get('comparison_type', 'single')
        
        # Import our match_metrics module
        from veritrace_web.backend.match.match_metrics import (
            calculate_match_metrics,
            calculate_corpus_metrics,
            calculate_multi_document_metrics
        )
        
        # Calculate metrics based on comparison type
        if comparison_type == 'single':
            metrics = calculate_match_metrics(
                matches=matches,
                total_matches=total_matches,
                total_potential_matches=total_potential_matches,  # Pass the total potential matches
                source_passage_count=source_passage_count,
                comparison_passage_count=comparison_passage_count,
                match_type=match_type,
                truncated_results=(len(matches) < total_matches),
                processed_source_passages=data.get('processed_passages', None)  # Use data.get instead of result.get
            )
        elif comparison_type == 'corpus':
            # For corpus comparison we need additional information
            processed_documents = data.get('processed_documents', 0)
            total_documents = data.get('total_documents', 0)
            
            # First calculate basic metrics
            basic_metrics = calculate_match_metrics(
                matches=matches,
                total_matches=total_matches,
                total_potential_matches=total_potential_matches,  # Pass the total potential matches
                source_passage_count=source_passage_count,
                comparison_passage_count=comparison_passage_count,
                match_type=match_type,
                truncated_results=(len(matches) < total_matches),
                processed_source_passages=data.get('processed_passages', None)  # Use data.get instead of result.get
            )
            
            # Then add corpus-specific metrics
            corpus_metrics = calculate_corpus_metrics(
                matches=matches,
                total_matches=total_potential_matches,  # Use total potential matches here too
                processed_documents=processed_documents,
                total_documents=total_documents,
                match_type=match_type
            )
            
            # Combine the metrics
            metrics = {**basic_metrics, **corpus_metrics}
        elif comparison_type == 'multi':
            # For multi-document comparison
            document_ids = data.get('document_ids', [])
            
            # Calculate basic metrics
            basic_metrics = calculate_match_metrics(
                matches=matches,
                total_matches=total_matches,
                total_potential_matches=total_potential_matches,  # Pass the total potential matches
                source_passage_count=source_passage_count,
                comparison_passage_count=comparison_passage_count,
                match_type=match_type,
                truncated_results=(len(matches) < total_matches),
                processed_source_passages=data.get('processed_passages', None)  # Use data.get instead of result.get
            )
            
            # Add multi-document specific metrics
            multi_metrics = calculate_multi_document_metrics(
                matches=matches,
                document_ids=document_ids,
                match_type=match_type
            )
            
            # Combine the metrics
            metrics = {**basic_metrics, **multi_metrics}
        else:
            return jsonify({"error": f"Unsupported comparison type: {comparison_type}"}), 400
        
        # Add input parameters to response for reference
        metrics['input_params'] = {
            'match_type': match_type,
            'comparison_type': comparison_type,
            'total_matches': total_matches,
            'total_potential_matches': total_potential_matches,
            'matches_analyzed': len(matches)
        }
        
        logger.info(f"Calculated metrics for {comparison_type} comparison with {len(matches)} matches")
        
        return jsonify(metrics)
        
    except Exception as e:
        logger.error(f"Error calculating match metrics: {str(e)}")
        return jsonify({"error": str(e)}), 500
    

@bp.route('/debug-document/<path:doc_id>', methods=['GET'])
@login_required
def debug_document_structure(doc_id):
    """Debug endpoint to check document structure"""
    try:
        debug_info = match_engine.debug_document_structure(doc_id)
        return jsonify(debug_info)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@bp.route('/debug-match', methods=['POST'])
@login_required
def debug_match_process():
    """Debug the matching process step by step"""
    try:
        data = request.json
        source_doc = data.get('source_doc_id')
        comparison_doc = data.get('comparison_doc_id')
        match_type = data.get('match_type', 'semantic')
        
        if not source_doc or not comparison_doc:
            return jsonify({"error": "Both source_doc_id and comparison_doc_id required"}), 400
        
        debug_info = match_engine.debug_matching_process(source_doc, comparison_doc, match_type)
        return jsonify(debug_info)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@bp.route('/simplified-match', methods=['POST'])
@login_required
def simplified_match():
    """Simplified matching for debugging"""
    try:
        data = request.json
        source_doc = data.get('source_doc_id')
        comparison_doc = data.get('comparison_doc_id')
        min_score = data.get('min_similarity_score', 0.7)
        max_results = data.get('max_results', 10)
        
        if not source_doc or not comparison_doc:
            return jsonify({"error": "Both source_doc_id and comparison_doc_id required"}), 400
        
        result = match_engine.simplified_match_documents(source_doc, comparison_doc, min_score, max_results)
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@bp.route('/test-vector-config', methods=['GET'])
@login_required
def test_vector_config():
    return jsonify({
        "configured_field": match_engine.vector_field,
        "should_be": "vector_intfloat_multilingual-e5-large"
    })
