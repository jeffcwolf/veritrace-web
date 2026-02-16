"""
match_metrics.py - Metrics calculation for text matching results

This module provides functions to calculate various metrics for text matching results,
including coverage scores, quality scores, and similarity distributions.
"""

import numpy as np
import math
from typing import Dict, List, Any, Tuple, Optional


def calculate_match_metrics(
    matches: List[Dict[str, Any]],
    total_matches: int,
    total_potential_matches: int = None,
    source_passage_count: int = 0,
    comparison_passage_count: int = 0,
    match_type: str = "semantic",
    truncated_results: bool = False,
    processed_source_passages: int = None  # NEW: Add this parameter
) -> Dict[str, Any]:
    """
    Calculate comprehensive metrics for match results.
    
    Args:
        matches: List of match dictionaries with similarity scores
        total_matches: Total number of matches found (might be more than len(matches) if results are truncated)
        total_potential_matches: Total number of potential matches above threshold (may be estimated)
        source_passage_count: Number of passages in the source document
        comparison_passage_count: Number of passages in the comparison document
        match_type: Type of matching used (semantic, lexical, hybrid)
        truncated_results: Whether the matches list is a subset of total matches
        
    Returns:
        Dictionary containing various metrics about the match results
    """
    if not matches or total_matches <= 0:
        return {
            "coverage_score": 0,
            "quality_score": 0, 
            "normalized_score": 0,
            "score_distribution": [],
            "total_comparisons": source_passage_count * comparison_passage_count,
            "metrics_calculated": False
        }
    
    # Use total_potential_matches if provided, otherwise fall back to total_matches
    effective_total_matches = total_potential_matches if total_potential_matches is not None else total_matches
    
    # Calculate basic metrics
    similarity_scores = [match.get("similarity_score", 0) for match in matches]
    
    # Calculate coverage score (percentage of document passages that match)

    # Use matchable passages for coverage calculation
    # Assume comparison doc has similar filtering as source doc
    if processed_source_passages is not None:
        # Estimate matchable comparison passages based on processed source passages
        matchable_comparison_passages = int(comparison_passage_count * (processed_source_passages / source_passage_count)) if source_passage_count > 0 else comparison_passage_count
    else:
        matchable_comparison_passages = comparison_passage_count

    coverage_score = min(1.0, effective_total_matches / matchable_comparison_passages) if matchable_comparison_passages > 0 else 0
    
    # Calculate quality score (average similarity of matches)
    quality_score = np.mean(similarity_scores) if similarity_scores else 0
    
    # Calculate normalized score (geometric mean of coverage and quality)
    normalized_score = math.sqrt(coverage_score * quality_score) # Geometric mean of coverage and quality, emphasizing that both breadth and depth of matches matter.
    
    # Calculate similarity score distribution
    distribution = calculate_score_distribution(similarity_scores)
    
    # Calculate total comparisons made
    total_comparisons = source_passage_count * comparison_passage_count
    
    # Additional metrics based on match type
    type_specific_metrics = {}
    if match_type == "hybrid" and matches:
        # For hybrid matches, track average semantic and lexical components
        semantic_scores = [match.get("semantic_score", 0) for match in matches if "semantic_score" in match]
        lexical_scores = [match.get("lexical_score", 0) for match in matches if "lexical_score" in match]
        
        if semantic_scores:
            type_specific_metrics["avg_semantic_score"] = np.mean(semantic_scores)
        if lexical_scores:
            type_specific_metrics["avg_lexical_score"] = np.mean(lexical_scores)
    
    # Calculate variance and standard deviation of scores
    score_variance = np.var(similarity_scores) if len(similarity_scores) > 1 else 0
    score_std_dev = np.std(similarity_scores) if len(similarity_scores) > 1 else 0
    
    # Create the metrics dictionary
    metrics = {
        "coverage_score": coverage_score,
        "quality_score": quality_score,
        "normalized_score": normalized_score,
        "score_distribution": distribution,
        "score_variance": score_variance,
        "score_std_dev": score_std_dev,
        "total_comparisons": total_comparisons,
        "metrics_calculated": True,
        "truncated_results": truncated_results
    }
    
    # Add type-specific metrics
    metrics.update(type_specific_metrics)
    
    # Add more detailed information
    metrics["displayed_matches"] = len(matches)
    metrics["total_matches"] = total_matches
    metrics["total_potential_matches"] = effective_total_matches
    metrics["total_possible_matches"] = min(source_passage_count, comparison_passage_count)
    metrics["source_passage_count"] = source_passage_count
    metrics["comparison_passage_count"] = comparison_passage_count
    metrics["is_result_limited"] = effective_total_matches < comparison_passage_count
    metrics["is_display_truncated"] = len(matches) < total_matches
    metrics["uses_full_dataset"] = not truncated_results and len(matches) == total_matches
    metrics["score_distribution_complete"] = metrics["uses_full_dataset"]
    
    return metrics


def calculate_score_distribution(
    scores: List[float],
    bins: List[Tuple[float, float, str]] = None
) -> List[Dict[str, Any]]:
    """
    Calculate the distribution of similarity scores across predefined bins.
    
    Args:
        scores: List of similarity scores (0-1 range)
        bins: List of (min, max, label) tuples defining the bins. If None, uses default bins.
        
    Returns:
        List of dictionaries with bin information and counts
    """
    # Define default bins if not provided
    if bins is None:
        bins = [
            (0.9, 1.01, "90-100%"),  # Note: upper bound is 1.01 to include exactly 1.0
            (0.8, 0.9, "80-90%"),
            (0.7, 0.8, "70-80%"),
            (0.6, 0.7, "60-70%"),
            (0.5, 0.6, "50-60%"),
            (0.0, 0.5, "0-50%")
        ]
    
    # Count scores in each bin
    distribution = []
    for min_val, max_val, label in bins:
        count = sum(1 for score in scores if min_val <= score < max_val)
        
        # Calculate midpoint for color coding
        midpoint = (min_val + max_val) / 2
        
        bin_data = {
            "min": min_val,
            "max": max_val,
            "label": label,
            "count": count,
            "midpoint": midpoint
        }
        distribution.append(bin_data)
    
    return distribution


def calculate_corpus_metrics(
    matches: List[Dict[str, Any]],
    total_matches: int,
    processed_documents: int,
    total_documents: int,
    match_type: str = "semantic"
) -> Dict[str, Any]:
    """
    Calculate metrics specific to corpus-wide comparisons.
    
    Args:
        matches: List of match dictionaries
        total_matches: Total matches found across corpus
        processed_documents: Number of documents processed
        total_documents: Total number of documents in corpus
        match_type: Type of matching used
        
    Returns:
        Dictionary with corpus-specific metrics
    """
    if not matches:
        return {
            "document_coverage": 0,
            "avg_matches_per_document": 0,
            "document_distribution": [],
            "metrics_calculated": False
        }
    
    # Get all unique documents with matches
    documents_with_matches = set()
    document_match_counts = {}
    
    for match in matches:
        doc_id = None
        if match.get("doc_info") and match["doc_info"].get("id"):
            doc_id = match["doc_info"]["id"]
        elif match.get("doc_info") and match["doc_info"].get("filename"):
            doc_id = match["doc_info"]["filename"]
        elif match.get("comparison_doc_id"):
            doc_id = match["comparison_doc_id"]
        
        if doc_id:
            documents_with_matches.add(doc_id)
            document_match_counts[doc_id] = document_match_counts.get(doc_id, 0) + 1
    
    # Calculate document coverage
    document_coverage = len(documents_with_matches) / total_documents if total_documents > 0 else 0
    
    # Calculate average matches per document
    avg_matches_per_document = total_matches / len(documents_with_matches) if documents_with_matches else 0
    
    # Get top documents by match count
    top_documents = sorted(
        [{"doc_id": k, "match_count": v} for k, v in document_match_counts.items()],
        key=lambda x: x["match_count"],
        reverse=True
    )[:10]  # Limit to top 10
    
    # Calculate similarity score metrics
    similarity_scores = [match.get("similarity_score", 0) for match in matches]
    quality_score = np.mean(similarity_scores) if similarity_scores else 0
    
    # Create combined corpus metrics
    corpus_metrics = {
        "document_coverage": document_coverage,
        "documents_with_matches": len(documents_with_matches),
        "avg_matches_per_document": avg_matches_per_document,
        "quality_score": quality_score,
        "top_matching_documents": top_documents,
        "score_distribution": calculate_score_distribution(similarity_scores),
        "processed_document_percentage": processed_documents / total_documents if total_documents > 0 else 0,
        "metrics_calculated": True
    }
    
    return corpus_metrics


def calculate_multi_document_metrics(
    matches: List[Dict[str, Any]],
    document_ids: List[str],
    match_type: str = "semantic"
) -> Dict[str, Any]:
    """
    Calculate metrics specific to multi-document comparisons.
    
    Args:
        matches: List of match dictionaries
        document_ids: List of all document IDs in the comparison set
        match_type: Type of matching used
        
    Returns:
        Dictionary with multi-document comparison metrics
    """
    if not matches:
        return {
            "document_coverage": 0,
            "metrics_calculated": False
        }
    
    # Get all unique documents with matches
    documents_with_matches = set()
    document_match_counts = {}
    document_avg_scores = {}
    
    for match in matches:
        doc_id = None
        if match.get("doc_info") and match["doc_info"].get("id"):
            doc_id = match["doc_info"]["id"]
        elif match.get("doc_info") and match["doc_info"].get("filename"):
            doc_id = match["doc_info"]["filename"]
        elif match.get("comparison_doc_id"):
            doc_id = match["comparison_doc_id"]
        
        if doc_id:
            documents_with_matches.add(doc_id)
            document_match_counts[doc_id] = document_match_counts.get(doc_id, 0) + 1
            
            # Track scores by document
            if doc_id not in document_avg_scores:
                document_avg_scores[doc_id] = []
            document_avg_scores[doc_id].append(match.get("similarity_score", 0))
    
    # Calculate document coverage
    document_coverage = len(documents_with_matches) / len(document_ids) if document_ids else 0
    
    # Calculate per-document average scores
    for doc_id, scores in document_avg_scores.items():
        document_avg_scores[doc_id] = np.mean(scores)
    
    # Get top documents by match count and average score
    top_documents_by_count = sorted(
        [{"doc_id": k, "match_count": v} for k, v in document_match_counts.items()],
        key=lambda x: x["match_count"],
        reverse=True
    )[:10]  # Limit to top 10
    
    top_documents_by_score = sorted(
        [{"doc_id": k, "avg_score": v} for k, v in document_avg_scores.items()],
        key=lambda x: x["avg_score"],
        reverse=True
    )[:10]  # Limit to top 10
    
    # Calculate overall similarity score metrics
    similarity_scores = [match.get("similarity_score", 0) for match in matches]
    quality_score = np.mean(similarity_scores) if similarity_scores else 0
    
    # Create combined multi-document metrics
    multi_metrics = {
        "document_coverage": document_coverage,
        "documents_with_matches": len(documents_with_matches),
        "quality_score": quality_score,
        "top_documents_by_count": top_documents_by_count,
        "top_documents_by_score": top_documents_by_score,
        "score_distribution": calculate_score_distribution(similarity_scores),
        "metrics_calculated": True
    }
    
    return multi_metrics