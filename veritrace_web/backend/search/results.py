# results.py
# Backend analytics for search results

import json
import statistics
from collections import defaultdict, Counter
from datetime import datetime
from typing import Dict, List, Any, Optional, Tuple
import re
from dataclasses import dataclass
import numpy as np

@dataclass
class AnalyticsResult:
    """Container for analytics results"""
    overview: Dict[str, Any]
    score_distribution: Dict[str, Any]
    language_analysis: Dict[str, Any]
    temporal_analysis: Dict[str, Any]
    author_analysis: Dict[str, Any]
    content_analysis: Dict[str, Any]
    quality_metrics: Dict[str, Any]
    correlations: Dict[str, Any]

class ResultsAnalyzer:
    """Comprehensive analytics for search results"""
    
    def __init__(self):
        self.results = []
        self.search_query = ""
        self.total_corpus_docs = 0
        
    def analyze_results(self, results: List[Dict], search_query: str = "", 
                       total_corpus_docs: int = 0) -> AnalyticsResult:
        """
        Perform comprehensive analytics on search results
        
        Args:
            results: List of search result documents
            search_query: The original search query
            total_corpus_docs: Total documents in the corpus
            
        Returns:
            AnalyticsResult object with all analytics
        """
        self.results = results
        self.search_query = search_query
        self.total_corpus_docs = total_corpus_docs
        
        if not results:
            return self._empty_analytics()
        
        # Run all analytics
        overview = self._calculate_overview()
        score_dist = self._analyze_score_distribution()
        language_analysis = self._analyze_languages()
        temporal_analysis = self._analyze_temporal_patterns()
        author_analysis = self._analyze_authors()
        content_analysis = self._analyze_content()
        quality_metrics = self._calculate_quality_metrics()
        correlations = self._calculate_correlations()
        
        return AnalyticsResult(
            overview=overview,
            score_distribution=score_dist,
            language_analysis=language_analysis,
            temporal_analysis=temporal_analysis,
            author_analysis=author_analysis,
            content_analysis=content_analysis,
            quality_metrics=quality_metrics,
            correlations=correlations
        )
    
    def _empty_analytics(self) -> AnalyticsResult:
        """Return empty analytics structure"""
        empty = {
            "message": "No results to analyze",
            "total_documents": 0
        }
        return AnalyticsResult(
            overview=empty, score_distribution=empty, language_analysis=empty,
            temporal_analysis=empty, author_analysis=empty, content_analysis=empty,
            quality_metrics=empty, correlations=empty
        )
    
    def _calculate_overview(self) -> Dict[str, Any]:
        """Calculate overview statistics"""
        total_docs = len(self.results)
        total_matches = sum(doc.get('hit_count', 0) for doc in self.results)
        total_snippets = sum(len(doc.get('snippets', [])) for doc in self.results)
        
        scores = [doc.get('score', 0) for doc in self.results if doc.get('score') is not None]
        relative_scores = [doc.get('relative_score', 0) for doc in self.results if doc.get('relative_score') is not None]
        
        overview = {
            "search_query": self.search_query,
            "total_documents": total_docs,
            "total_corpus_documents": self.total_corpus_docs,
            "corpus_coverage_percent": round((total_docs / max(self.total_corpus_docs, 1)) * 100, 2),
            "total_matches": total_matches,
            "total_snippets": total_snippets,
            "avg_matches_per_doc": round(total_matches / total_docs, 2) if total_docs > 0 else 0,
            "avg_snippets_per_doc": round(total_snippets / total_docs, 2) if total_docs > 0 else 0,
            "score_stats": {
                "highest": max(scores) if scores else 0,
                "lowest": min(scores) if scores else 0,
                "mean": round(statistics.mean(scores), 3) if scores else 0,
                "median": round(statistics.median(scores), 3) if scores else 0,
                "std_dev": round(statistics.stdev(scores), 3) if len(scores) > 1 else 0
            },
            "relative_score_stats": {
                "highest": max(relative_scores) if relative_scores else 0,
                "lowest": min(relative_scores) if relative_scores else 0,
                "mean": round(statistics.mean(relative_scores), 2) if relative_scores else 0,
                "median": round(statistics.median(relative_scores), 2) if relative_scores else 0
            }
        }
        
        return overview
    
    def _analyze_score_distribution(self) -> Dict[str, Any]:
        """Analyze score distribution and relevance patterns"""
        relative_scores = [doc.get('relative_score', 0) for doc in self.results]
        hit_counts = [doc.get('hit_count', 0) for doc in self.results]
        
        # Score range distribution
        score_ranges = {
            "Excellent (90-100%)": len([s for s in relative_scores if s >= 90]),
            "Very Good (80-89%)": len([s for s in relative_scores if 80 <= s < 90]),
            "Good (70-79%)": len([s for s in relative_scores if 70 <= s < 80]),
            "Fair (60-69%)": len([s for s in relative_scores if 60 <= s < 70]),
            "Poor (50-59%)": len([s for s in relative_scores if 50 <= s < 60]),
            "Very Poor (<50%)": len([s for s in relative_scores if s < 50])
        }
        
        # Hit count distribution
        hit_ranges = {
            "Very High (20+ matches)": len([h for h in hit_counts if h >= 20]),
            "High (10-19 matches)": len([h for h in hit_counts if 10 <= h < 20]),
            "Medium (5-9 matches)": len([h for h in hit_counts if 5 <= h < 10]),
            "Low (2-4 matches)": len([h for h in hit_counts if 2 <= h < 5]),
            "Very Low (1 match)": len([h for h in hit_counts if h == 1]),
            "No matches": len([h for h in hit_counts if h == 0])
        }
        
        # Calculate percentiles
        percentiles = {}
        if relative_scores:
            for p in [10, 25, 50, 75, 90, 95, 99]:
                percentiles[f"p{p}"] = round(np.percentile(relative_scores, p), 2)
        
        return {
            "score_ranges": score_ranges,
            "hit_count_ranges": hit_ranges,
            "percentiles": percentiles,
            "distribution_shape": self._analyze_distribution_shape(relative_scores),
            "top_documents": self._get_top_documents(5)
        }
    
    def _analyze_distribution_shape(self, scores: List[float]) -> Dict[str, Any]:
        """Analyze the shape of the score distribution"""
        if len(scores) < 3:
            return {"analysis": "Insufficient data for distribution analysis"}
        
        mean_score = statistics.mean(scores)
        median_score = statistics.median(scores)
        
        # Determine skewness
        if abs(mean_score - median_score) < 1:
            skew = "Normal distribution"
        elif mean_score > median_score:
            skew = "Right-skewed (most results have lower scores)"
        else:
            skew = "Left-skewed (most results have higher scores)"
        
        # Concentration analysis
        high_quality = len([s for s in scores if s >= 80])
        total = len(scores)
        
        if high_quality / total >= 0.5:
            concentration = "High concentration of relevant results"
        elif high_quality / total >= 0.25:
            concentration = "Moderate concentration of relevant results"
        else:
            concentration = "Low concentration of relevant results"
        
        return {
            "skewness": skew,
            "concentration": concentration,
            "high_quality_ratio": round(high_quality / total, 3)
        }
    
    def _get_top_documents(self, limit: int) -> List[Dict[str, Any]]:
        """Get top documents by combined score and match count"""
        # Sort by relative score first, then by hit count
        sorted_docs = sorted(
            self.results, 
            key=lambda x: (x.get('relative_score', 0), x.get('hit_count', 0)), 
            reverse=True
        )
        
        return [
            {
                "filename": doc.get('filename', 'Unknown'),
                "title": doc.get('title', 'Untitled'),
                "author": doc.get('author', 'Unknown'),
                "relative_score": doc.get('relative_score', 0),
                "hit_count": doc.get('hit_count', 0),
                "language": doc.get('language', 'Unknown')
            }
            for doc in sorted_docs[:limit]
        ]
    
    def _analyze_languages(self) -> Dict[str, Any]:
        """Comprehensive language analysis"""
        languages = [doc.get('language', 'Unknown') for doc in self.results]
        lang_counter = Counter(languages)
        
        # Basic distribution
        total_docs = len(self.results)
        distribution = {}
        for lang, count in lang_counter.items():
            distribution[lang] = {
                "count": count,
                "percentage": round((count / total_docs) * 100, 2)
            }
        
        # Language quality analysis
        lang_quality = defaultdict(list)
        for doc in self.results:
            lang = doc.get('language', 'Unknown')
            score = doc.get('relative_score', 0)
            lang_quality[lang].append(score)
        
        quality_by_language = {}
        for lang, scores in lang_quality.items():
            if scores:
                quality_by_language[lang] = {
                    "avg_score": round(statistics.mean(scores), 2),
                    "highest_score": max(scores),
                    "document_count": len(scores)
                }
        
        # Multilingual documents
        multilingual_docs = [doc for doc in self.results if doc.get('multilingual', False)]
        
        return {
            "distribution": distribution,
            "total_languages": len(lang_counter),
            "most_common": lang_counter.most_common(5),
            "quality_by_language": quality_by_language,
            "multilingual_documents": {
                "count": len(multilingual_docs),
                "percentage": round((len(multilingual_docs) / total_docs) * 100, 2)
            },
            "language_diversity": self._calculate_language_diversity(lang_counter)
        }
    
    def _calculate_language_diversity(self, lang_counter: Counter) -> Dict[str, Any]:
        """Calculate language diversity metrics"""
        total_docs = sum(lang_counter.values())
        if total_docs == 0:
            return {"diversity_index": 0, "analysis": "No documents to analyze"}
        
        # Simpson's Diversity Index
        simpson_index = sum((count / total_docs) ** 2 for count in lang_counter.values())
        diversity_index = 1 - simpson_index
        
        # Analysis
        if diversity_index >= 0.8:
            analysis = "Very high language diversity"
        elif diversity_index >= 0.6:
            analysis = "High language diversity"
        elif diversity_index >= 0.4:
            analysis = "Moderate language diversity"
        elif diversity_index >= 0.2:
            analysis = "Low language diversity"
        else:
            analysis = "Very low language diversity"
        
        return {
            "diversity_index": round(diversity_index, 3),
            "analysis": analysis
        }
    
    def _analyze_temporal_patterns(self) -> Dict[str, Any]:
        """Analyze temporal patterns in the results"""
        dates = []
        for doc in self.results:
            date_str = doc.get('date', '')
            if date_str and date_str != 'Unknown':
                parsed_date = self._parse_date(date_str)
                if parsed_date:
                    dates.append(parsed_date)
        
        if not dates:
            return {
                "analysis": "No valid dates found for temporal analysis",
                "documents_with_dates": 0,
                "documents_without_dates": len(self.results)
            }
        
        # Sort dates
        dates.sort()
        
        # Temporal span
        earliest = dates[0]
        latest = dates[-1]
        span_years = latest.year - earliest.year
        
        # Decade analysis
        decades = defaultdict(int)
        centuries = defaultdict(int)
        
        for date in dates:
            decade = (date.year // 10) * 10
            century = (date.year // 100) + 1
            decades[f"{decade}s"] += 1
            centuries[f"{century}th century"] += 1
        
        # Recent vs historical
        current_year = datetime.now().year
        recent_docs = len([d for d in dates if current_year - d.year <= 50])
        historical_docs = len(dates) - recent_docs
        
        return {
            "documents_with_dates": len(dates),
            "documents_without_dates": len(self.results) - len(dates),
            "temporal_span": {
                "earliest": earliest.strftime("%Y"),
                "latest": latest.strftime("%Y"),
                "span_years": span_years
            },
            "distribution": {
                "by_decade": dict(Counter(decades).most_common(10)),
                "by_century": dict(Counter(centuries).most_common(5))
            },
            "chronological_analysis": {
                "recent_documents": recent_docs,
                "historical_documents": historical_docs,
                "recent_percentage": round((recent_docs / len(dates)) * 100, 2)
            }
        }
    
    def _parse_date(self, date_str: str) -> Optional[datetime]:
        """Parse various date formats"""
        # Common date patterns
        patterns = [
            r'(\d{4})',  # Year only
            r'(\d{1,2})/(\d{1,2})/(\d{4})',  # MM/DD/YYYY
            r'(\d{4})-(\d{1,2})-(\d{1,2})',  # YYYY-MM-DD
            r'(\d{1,2})-(\d{1,2})-(\d{4})',  # DD-MM-YYYY
        ]
        
        for pattern in patterns:
            match = re.search(pattern, date_str)
            if match:
                try:
                    if len(match.groups()) == 1:  # Year only
                        return datetime(int(match.group(1)), 1, 1)
                    elif len(match.groups()) == 3:
                        if pattern.startswith(r'(\d{4})'):  # YYYY-MM-DD
                            return datetime(int(match.group(1)), int(match.group(2)), int(match.group(3)))
                        else:  # MM/DD/YYYY or DD-MM-YYYY
                            return datetime(int(match.group(3)), int(match.group(1)), int(match.group(2)))
                except (ValueError, TypeError):
                    continue
        
        return None
    
    def _analyze_authors(self) -> Dict[str, Any]:
        """Analyze author patterns and productivity"""
        authors = [doc.get('author', 'Unknown') for doc in self.results]
        author_counter = Counter(authors)
        
        # Remove 'Unknown' for meaningful analysis
        known_authors = {k: v for k, v in author_counter.items() if k != 'Unknown'}
        
        # Author productivity
        author_stats = {}
        for author in known_authors:
            author_docs = [doc for doc in self.results if doc.get('author') == author]
            if author_docs:
                scores = [doc.get('relative_score', 0) for doc in author_docs]
                matches = [doc.get('hit_count', 0) for doc in author_docs]
                
                author_stats[author] = {
                    "document_count": len(author_docs),
                    "avg_relevance": round(statistics.mean(scores), 2) if scores else 0,
                    "total_matches": sum(matches),
                    "avg_matches_per_doc": round(statistics.mean(matches), 2) if matches else 0
                }
        
        # Collaboration analysis
        total_docs = len(self.results)
        unknown_count = author_counter.get('Unknown', 0)
        
        return {
            "total_unique_authors": len(known_authors),
            "documents_with_known_authors": total_docs - unknown_count,
            "documents_with_unknown_authors": unknown_count,
            "most_productive_authors": dict(Counter(known_authors).most_common(10)),
            "author_statistics": dict(sorted(
                author_stats.items(), 
                key=lambda x: x[1]['document_count'], 
                reverse=True
            )[:10]),
            "authorship_analysis": {
                "single_author_works": len([a for a in known_authors.values() if a == 1]),
                "multi_work_authors": len([a for a in known_authors.values() if a > 1]),
                "most_prolific_author": max(known_authors.items(), key=lambda x: x[1])[0] if known_authors else "None"
            }
        }
    
    def _analyze_content(self) -> Dict[str, Any]:
        """Analyze content patterns and snippet characteristics"""
        all_snippets = []
        snippet_counts = []
        
        for doc in self.results:
            snippets = doc.get('snippets', [])
            snippet_counts.append(len(snippets))
            all_snippets.extend(snippets)
        
        # Snippet analysis
        if all_snippets:
            snippet_lengths = [len(self._clean_html(snippet)) for snippet in all_snippets]
            avg_snippet_length = round(statistics.mean(snippet_lengths), 2)
            
            # Extract terms from snippets for frequency analysis
            terms = self._extract_terms_from_snippets(all_snippets)
            
        else:
            avg_snippet_length = 0
            terms = Counter()
        
        # Document title analysis
        titles = [doc.get('title', '') for doc in self.results if doc.get('title') and doc.get('title') != 'Untitled']
        title_lengths = [len(title) for title in titles]
        
        return {
            "snippet_analysis": {
                "total_snippets": len(all_snippets),
                "avg_snippets_per_doc": round(statistics.mean(snippet_counts), 2) if snippet_counts else 0,
                "avg_snippet_length": avg_snippet_length,
                "snippet_length_distribution": {
                    "short (<100 chars)": len([l for l in snippet_lengths if l < 100]) if all_snippets else 0,
                    "medium (100-300 chars)": len([l for l in snippet_lengths if 100 <= l < 300]) if all_snippets else 0,
                    "long (300+ chars)": len([l for l in snippet_lengths if l >= 300]) if all_snippets else 0
                }
            },
            "term_frequency": dict(terms.most_common(20)),
            "title_analysis": {
                "documents_with_titles": len(titles),
                "avg_title_length": round(statistics.mean(title_lengths), 2) if title_lengths else 0,
                "longest_title": max(titles, key=len) if titles else "None",
                "shortest_title": min(titles, key=len) if titles else "None"
            }
        }
    
    def _clean_html(self, text: str) -> str:
        """Remove HTML tags from text"""
        import re
        clean = re.compile('<.*?>')
        return re.sub(clean, '', str(text))
    
    def _extract_terms_from_snippets(self, snippets: List[str]) -> Counter:
        """Extract and count terms from snippets"""
        import re
        
        all_text = ' '.join([self._clean_html(snippet) for snippet in snippets])
        # Extract words (3+ characters, excluding common stop words)
        words = re.findall(r'\b[a-zA-Z]{3,}\b', all_text.lower())
        
        # Simple stop words list
        stop_words = {
            'the', 'and', 'for', 'are', 'but', 'not', 'you', 'all', 'can', 'had', 
            'her', 'was', 'one', 'our', 'out', 'day', 'get', 'has', 'him', 'his', 
            'how', 'its', 'may', 'new', 'now', 'old', 'see', 'two', 'who', 'boy', 
            'did', 'does', 'let', 'put', 'say', 'she', 'too', 'use', 'that', 'with',
            'this', 'have', 'from', 'they', 'been', 'said', 'each', 'which', 'their',
            'time', 'will', 'about', 'would', 'there', 'could', 'other', 'after',
            'first', 'well', 'water', 'been', 'call', 'who', 'oil', 'sit', 'now',
            'find', 'long', 'down', 'day', 'did', 'get', 'come', 'made', 'may', 'part'
        }
        
        filtered_words = [word for word in words if word not in stop_words]
        return Counter(filtered_words)
    
    def _calculate_quality_metrics(self) -> Dict[str, Any]:
        """Calculate overall result quality metrics"""
        total_docs = len(self.results)
        if total_docs == 0:
            return {"message": "No documents to analyze"}
        
        # Completeness metrics
        complete_metadata = 0
        for doc in self.results:
            required_fields = ['title', 'author', 'date', 'language']
            complete_fields = sum(1 for field in required_fields 
                                if doc.get(field) and doc.get(field) not in ['Unknown', 'Untitled', ''])
            if complete_fields >= 3:  # At least 3 out of 4 fields
                complete_metadata += 1
        
        # Content richness
        docs_with_snippets = len([doc for doc in self.results if doc.get('snippets')])
        avg_snippet_count = statistics.mean([len(doc.get('snippets', [])) for doc in self.results])
        
        # Relevance quality
        high_relevance = len([doc for doc in self.results if doc.get('relative_score', 0) >= 70])
        medium_relevance = len([doc for doc in self.results if 40 <= doc.get('relative_score', 0) < 70])
        
        return {
            "metadata_completeness": {
                "complete_documents": complete_metadata,
                "completeness_rate": round((complete_metadata / total_docs) * 100, 2)
            },
            "content_richness": {
                "documents_with_snippets": docs_with_snippets,
                "snippet_coverage": round((docs_with_snippets / total_docs) * 100, 2),
                "avg_snippets_per_doc": round(avg_snippet_count, 2)
            },
            "relevance_quality": {
                "high_relevance_docs": high_relevance,
                "medium_relevance_docs": medium_relevance,
                "high_relevance_rate": round((high_relevance / total_docs) * 100, 2)
            },
            "overall_quality_score": self._calculate_overall_quality_score(
                complete_metadata, docs_with_snippets, high_relevance, total_docs
            )
        }
    
    def _calculate_overall_quality_score(self, complete_meta: int, with_snippets: int, 
                                       high_relevance: int, total: int) -> Dict[str, Any]:
        """Calculate an overall quality score"""
        # Weighted average of different quality aspects
        metadata_weight = 0.3
        content_weight = 0.3
        relevance_weight = 0.4
        
        metadata_score = (complete_meta / total) * 100
        content_score = (with_snippets / total) * 100
        relevance_score = (high_relevance / total) * 100
        
        overall_score = (
            metadata_score * metadata_weight +
            content_score * content_weight +
            relevance_score * relevance_weight
        )
        
        # Categorize the score
        if overall_score >= 80:
            category = "Excellent"
        elif overall_score >= 60:
            category = "Good"
        elif overall_score >= 40:
            category = "Fair"
        else:
            category = "Poor"
        
        return {
            "score": round(overall_score, 2),
            "category": category,
            "components": {
                "metadata": round(metadata_score, 2),
                "content": round(content_score, 2),
                "relevance": round(relevance_score, 2)
            }
        }
    
    def _calculate_correlations(self) -> Dict[str, Any]:
        """Calculate correlations between different metrics"""
        correlations = {}
        
        try:
            # Extract numeric data
            scores = [doc.get('relative_score', 0) for doc in self.results]
            hit_counts = [doc.get('hit_count', 0) for doc in self.results]
            snippet_counts = [len(doc.get('snippets', [])) for doc in self.results]
            
            # Calculate correlations if we have enough data
            if len(scores) > 2:
                # Score vs Hit Count correlation
                score_hit_corr = np.corrcoef(scores, hit_counts)[0, 1] if len(set(hit_counts)) > 1 else 0
                
                # Score vs Snippet Count correlation
                score_snippet_corr = np.corrcoef(scores, snippet_counts)[0, 1] if len(set(snippet_counts)) > 1 else 0
                
                # Hit Count vs Snippet Count correlation
                hit_snippet_corr = np.corrcoef(hit_counts, snippet_counts)[0, 1] if len(set(snippet_counts)) > 1 and len(set(hit_counts)) > 1 else 0
                
                correlations = {
                    "score_vs_matches": {
                        "correlation": round(score_hit_corr, 3),
                        "interpretation": self._interpret_correlation(score_hit_corr),
                        "description": "How relevance score relates to number of matches"
                    },
                    "score_vs_snippets": {
                        "correlation": round(score_snippet_corr, 3),
                        "interpretation": self._interpret_correlation(score_snippet_corr),
                        "description": "How relevance score relates to snippet count"
                    },
                    "matches_vs_snippets": {
                        "correlation": round(hit_snippet_corr, 3),
                        "interpretation": self._interpret_correlation(hit_snippet_corr),
                        "description": "How match count relates to snippet count"
                    }
                }
            
        except Exception as e:
            correlations = {"error": f"Could not calculate correlations: {str(e)}"}
        
        return correlations
    
    def _interpret_correlation(self, corr: float) -> str:
        """Interpret correlation coefficient"""
        abs_corr = abs(corr)
        
        if abs_corr >= 0.8:
            strength = "Very strong"
        elif abs_corr >= 0.6:
            strength = "Strong"
        elif abs_corr >= 0.4:
            strength = "Moderate"
        elif abs_corr >= 0.2:
            strength = "Weak"
        else:
            strength = "Very weak"
        
        direction = "positive" if corr >= 0 else "negative"
        
        return f"{strength} {direction} correlation"


def analyze_search_results(results_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Main function to analyze search results
    
    Args:
        results_data: Dictionary containing search results and metadata
        
    Returns:
        Dictionary with comprehensive analytics
    """
    analyzer = ResultsAnalyzer()
    
    # Extract data from results
    results = results_data.get('hits', [])
    search_query = results_data.get('query', '')
    total_corpus_docs = results_data.get('total_index_docs', 0)
    
    # Perform analysis
    analytics = analyzer.analyze_results(results, search_query, total_corpus_docs)
    
    # Convert to dictionary for JSON serialization
    return {
        'overview': analytics.overview,
        'score_distribution': analytics.score_distribution,
        'language_analysis': analytics.language_analysis,
        'temporal_analysis': analytics.temporal_analysis,
        'author_analysis': analytics.author_analysis,
        'content_analysis': analytics.content_analysis,
        'quality_metrics': analytics.quality_metrics,
        'correlations': analytics.correlations,
        'generated_at': datetime.now().isoformat(),
        'version': '1.0'
    }


# Example usage and testing
if __name__ == "__main__":
    # Example test data
    sample_results = {
        'hits': [
            {
                'filename': 'kepler_astronomy.pdf',
                'title': 'De Astronomia Nova',
                'author': 'Johannes Kepler',
                'date': '1609',
                'language': 'Latin',
                'score': 0.95,
                'relative_score': 95,
                'hit_count': 12,
                'snippets': ['snippet 1', 'snippet 2', 'snippet 3']
            },
            {
                'filename': 'galileo_dialogue.pdf',
                'title': 'Dialogo',
                'author': 'Galileo Galilei',
                'date': '1632',
                'language': 'Italian',
                'score': 0.87,
                'relative_score': 87,
                'hit_count': 8,
                'snippets': ['snippet 1', 'snippet 2']
            }
        ],
        'query': 'planetary motion',
        'total_index_docs': 1000
    }
    
    # Run analysis
    results = analyze_search_results(sample_results)
    print(json.dumps(results, indent=2))