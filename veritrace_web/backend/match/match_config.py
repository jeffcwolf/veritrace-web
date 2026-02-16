# backend/match/match_config.py

"""
Configuration settings for the matching algorithms
"""

# backend/match/match_config.py

"""
Configuration settings for the matching algorithms with support for normal, deep, and fast modes
"""

# Import vector fields configuration from backend_config
from veritrace_web.backend.backend_config import VECTOR_FIELDS, normalize_model_name_for_field, get_vector_field_name

# Lexical matching settings
LEXICAL_MATCHING = {
    "standard": {
        "min_similarity_score": 0.65,  # Default minimum similarity threshold
        "max_results": 100,            # Default max results to return
        "min_terms_overlap": 3,        # Minimum number of matching terms required
        "jaccard_weight": 0.6,         # Weight for Jaccard similarity in combined score
        "bm25_weight": 0.4,            # Weight for BM25 score in combined score
        "minimum_should_match_percent": 5,  # At least match this % of terms
        "min_word_length": 2,          # Minimum length of words to consider
        "min_term_length": 2,          # Minimum length of terms to include
        "overlap_min_word_length": 3,  # Ignore words with length ≤ this value when calculating term overlap
        "min_score": 0.3               # Minimum Elasticsearch score to consider
    },
    "comprehensive": {
        "min_similarity_score": 0.45,  # Lower threshold for more matches
        "max_results": 300,            # Return more results
        "min_terms_overlap": 2,        # Less strict term overlap requirement
        "jaccard_weight": 0.5,         # Slightly reduce Jaccard influence
        "bm25_weight": 0.5,            # Increase BM25 influence
        "minimum_should_match_percent": 3,  # More lenient term matching
        "min_word_length": 1,          # Keep same minimum word length
        "min_term_length": 1,          # Keep same minimum term length
        "overlap_min_word_length": 1,  # Include more words in overlap calculation
        "min_score": 0.2               # Lower minimum score to consider
    },
    "selective": {
        "min_similarity_score": 0.75,  # Higher threshold for fewer matches
        "max_results": 50,             # Limit number of results
        "min_terms_overlap": 4,        # Require more term overlap
        "jaccard_weight": 0.6,         # Increase Jaccard influence (faster)
        "bm25_weight": 0.4,            # Decrease BM25 influence
        "minimum_should_match_percent": 10,  # Stricter term matching
        "min_word_length": 3,          # Ignore short words
        "min_term_length": 3,          # Ignore short terms
        "overlap_min_word_length": 4,  # Ignore more words in overlap calculation
        "min_score": 0.4               # Higher minimum score to consider
    }
}

# Semantic (vector) matching settings
SEMANTIC_MATCHING = {
    "standard": {
        "min_similarity_score": 0.75,  # Default minimum similarity threshold
        "max_results": 100,            # Default max results to return
        "short_passage_threshold": 15,  # Passages shorter than this word count get higher threshold
        "short_passage_min_score": 0.75,  # Higher threshold for short passages
        "length_ratio_factor": 0.20,   # Adjustment factor for length differences
        "length_ratio_threshold": 0.5,  # Threshold for passage length comparison
        "normalize_vectors": True,      # Parameter to control normalization
        "magnitude_factor": 0.0,        # Weight given to magnitude similarity (0-1)
        "min_score": 0.4                # Minimum Elasticsearch score to consider
    },
    "comprehensive": {
        "min_similarity_score": 0.65,   # Lower threshold for more matches
        "max_results": 300,             # Return more results
        "short_passage_threshold": 10,  # Lower word count threshold
        "short_passage_min_score": 0.65,  # Less strict threshold for short passages
        "length_ratio_factor": 0.15,    # Reduce length difference penalty
        "length_ratio_threshold": 0.4,   # More lenient length comparison
        "normalize_vectors": True,       # Keep normalization
        "magnitude_factor": 0.1,         # Slight consideration for magnitude
        "min_score": 0.3                 # Lower minimum score to consider
    },
    "selective": {
        "min_similarity_score": 0.85,    # Higher threshold for fewer matches
        "max_results": 50,               # Limit number of results
        "short_passage_threshold": 20,   # Higher word count threshold
        "short_passage_min_score": 0.85, # Stricter threshold for short passages
        "length_ratio_factor": 0.25,     # Increase length difference penalty
        "length_ratio_threshold": 0.6,   # Stricter length comparison
        "normalize_vectors": True,       # Keep normalization
        "magnitude_factor": 0.0,         # Ignore magnitude for speed
        "min_score": 0.5                 # Higher minimum score to consider
    }
}

# Hybrid matching settings
HYBRID_MATCHING = {
    "standard": {
        "min_similarity_score": 0.45,     # Default minimum similarity threshold
        "max_results": 100,               # Default max results to return
        "default_semantic_weight": 0.6,   # Default weight for semantic component
        "semantic_threshold": 0.3,        # Lower threshold for semantic matching in hybrid
        "lexical_threshold": 0.25,        # Lower threshold for lexical matching in hybrid
        "prioritize_exact_matches": True, # Always give 100% score to exact matches
        "full_score_if_single_method": True,  # Use full score if only one method finds matches
        "boost_high_semantic_matches": True,  # Boost high semantic scores even if lexical is low
        "high_semantic_threshold": 0.8,   # Threshold for considering a semantic match "high"
        "min_score": 0.35                 # Minimum Elasticsearch score to consider
    },
    "comprehensive": {
        "min_similarity_score": 0.35,     # Lower threshold for more matches
        "max_results": 300,               # Return more results
        "default_semantic_weight": 0.65,  # Slightly favor semantic matches
        "semantic_threshold": 0.25,       # Lower semantic threshold
        "lexical_threshold": 0.2,         # Lower lexical threshold
        "prioritize_exact_matches": True, # Keep prioritizing exact matches
        "full_score_if_single_method": True,  # Keep using full score if single method
        "boost_high_semantic_matches": True,  # Keep boosting high semantic matches
        "high_semantic_threshold": 0.75,  # Lower threshold for "high" semantic match
        "min_score": 0.25                 # Lower minimum score to consider
    },
    "selective": {
        "min_similarity_score": 0.55,     # Higher threshold for fewer matches
        "max_results": 50,                # Limit number of results
        "default_semantic_weight": 0.5,   # Equal weighting (may be faster)
        "semantic_threshold": 0.4,        # Higher semantic threshold
        "lexical_threshold": 0.35,        # Higher lexical threshold
        "prioritize_exact_matches": True, # Keep prioritizing exact matches
        "full_score_if_single_method": True,  # Keep using full score if single method
        "boost_high_semantic_matches": False, # Disable boosting for speed
        "high_semantic_threshold": 0.9,   # Higher threshold for "high" semantic match
        "min_score": 0.45                 # Higher minimum score to consider
    }
}

# Corpus matching settings
CORPUS_MATCHING = {
    "standard": {
        "batch_size": 10,               # Default batch size
        "progress_update_interval": 2000,  # Update progress every 2 seconds
    },
    "comprehensive": {
        "batch_size": 5,                # Smaller batch size for more thorough processing
        "progress_update_interval": 3000,  # Less frequent updates
    },
    "selective": {
        "batch_size": 20,               # Larger batch size for faster processing
        "progress_update_interval": 1000,  # More frequent updates
    }
}

# Query settings
QUERY_SETTINGS = {
    "standard": {
        "default_size": 500,           # Default query size 
        "passage_query_size": 5000,    # Size for passage queries
    },
    "comprehensive": {
        "default_size": 1000,           # Larger query size
        "passage_query_size": 10000,   # Larger passage query size
    },
    "selective": {
        "default_size": 250,            # Smaller query size
        "passage_query_size": 2500,    # Smaller passage query size
    }
}

# METRICS_SETTINGS section
METRICS_SETTINGS = {
    "standard": {
        "metrics_calculation_limit": 10000,  # Calculate metrics on up to 10k matches by default
        "metrics_display_limit": 100,        # Display only 100 matches by default
        "enable_full_metrics": True          # Allow calculation of full metrics
    },
    "comprehensive": {
        "metrics_calculation_limit": 20000,  # Higher limit for comprehensive mode
        "metrics_display_limit": 200,        # Display more matches
        "enable_full_metrics": True          # Allow calculation of full metrics
    },
    "selective": {
        "metrics_calculation_limit": 5000,   # Lower limit for selective mode
        "metrics_display_limit": 50,         # Display fewer matches
        "enable_full_metrics": True          # Allow calculation of full metrics
    }
}

KNN_SEARCH_SETTINGS = {
    "standard": {
        "k_multiplier": 2,  # k = min(max_results, 50)
        "num_candidates_multiplier": 5,  # num_candidates = k * 5
        "max_k": 50,
        "max_num_candidates": 1000
    },
    "comprehensive": {
        "k_multiplier": 3,
        "num_candidates_multiplier": 8,
        "max_k": 100,
        "max_num_candidates": 2000
    },
    "selective": {
        "k_multiplier": 1,
        "num_candidates_multiplier": 3,
        "max_k": 25,
        "max_num_candidates": 500
    }
}

# Vector field configuration - kept the same across modes since these are system constants
# VECTOR_FIELDS = {
#     "default": "vector_setu4993/labse",
#     "available": [
#         "vector_default",
#         "vector_intfloat_multilingual-e5-large",
#         "vector_labse", 
#         "vector_setu4993/labse",
#         "vector_xlm-roberta-large"
#     ],
#     "dimensions": {
#         "vector_default": 768,
#         "vector_intfloat_multilingual-e5-large": 1024,
#         "vector_labse": 768,
#         "vector_setu4993/labse": 768,
#         "vector_xlm-roberta-large": 1024
#     }
# }

# Match Limit Settings
# MATCH_LIMITS = {
#     "max_matches_per_passage_per_document": 1,  # Default: 1 match per passage per document
#     "max_total_matches_per_passage": 5,        # Default: 5 total matches per passage across all documents
# }

# Default mode to use if none specified
DEFAULT_MODE = "standard"

# Helper function to get configuration for a specific mode
def get_config(config_type, mode=DEFAULT_MODE):
    """
    Get configuration settings for a specific matching type and mode.
    
    Args:
        config_type (str): One of 'lexical', 'semantic', 'hybrid', 'corpus', or 'query'
        mode (str): One of 'standard', 'comprehensive', or 'selective'
        
    Returns:
        dict: Configuration settings for the specified type and mode
    """
    config_map = {
        'lexical': LEXICAL_MATCHING,
        'semantic': SEMANTIC_MATCHING,
        'hybrid': HYBRID_MATCHING,
        'corpus': CORPUS_MATCHING,
        'query': QUERY_SETTINGS
    }
    
    if config_type not in config_map:
        raise ValueError(f"Unknown config_type: {config_type}")
    
    if mode not in ('standard', 'comprehensive', 'selective'):
        raise ValueError(f"Unknown mode: {mode}")
    
    return config_map[config_type][mode]

# Vector embedding model configuration
EMBEDDING_MODELS = {
    "default": "intfloat/multilingual-e5-large",  # Set your preferred default model
    "labse": 768,
    "intfloat/multilingual-e5-large": 1024,
    "xlm-roberta-large": 1024
}

# Helper function to normalize model names for field names
def normalize_model_name_for_field(model_name):
    """Normalize model name for consistent field naming"""
    return model_name.replace('/', '_').lower()

# Helper function to get vector field name
def get_vector_field_name(model_name):
    """Get the standardized vector field name for a model"""
    normalized_name = normalize_model_name_for_field(model_name)
    return f"vector_{normalized_name}"

# Vector fields configuration
VECTOR_FIELDS = {
    "default": get_vector_field_name(EMBEDDING_MODELS["default"]),
    "available": [
        get_vector_field_name("default"),
        get_vector_field_name("intfloat/multilingual-e5-large"),
        get_vector_field_name("labse"),
        get_vector_field_name("xlm-roberta-large")
    ],
    "dimensions": {
        get_vector_field_name("default"): 768,
        get_vector_field_name("intfloat/multilingual-e5-large"): 1024,
        get_vector_field_name("labse"): 768, 
        get_vector_field_name("xlm-roberta-large"): 1024
    }
}

VECTOR_FIELDS["default"] = "vector_intfloat_multilingual-e5-large"
