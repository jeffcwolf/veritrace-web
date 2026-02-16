from flask import Blueprint, request, jsonify, Flask
from veritrace_web.backend.analyse.service import AnalyticsService
from veritrace_web.backend.backend_config import logger
from veritrace_web.backend.explore.corpus_stats import get_veritrace_stats, get_elasticsearch_stats
from veritrace_web.backend.search.results import analyze_search_results
import json


bp = Blueprint('analytics', __name__)
analytics_service = AnalyticsService()

@bp.route('/document-stats', methods=['GET'])
def document_stats():
    content = request.args.get('content')
    if not content:
        return jsonify({"error": "No content provided"}), 400
        
    try:
        stats = analytics_service.analyze_document(content)
        return jsonify({
            "status": "success",
            "stats": stats
        })
    except Exception as e:
        logger.error(f"Document stats error: {str(e)}")
        return jsonify({"error": str(e)}), 500

@bp.route('/stats', methods=['GET'])
def get_stats():
    try:
        stats = analytics_service.get_index_stats()
        return jsonify(stats)
    except Exception as e:
        logger.error(f"Stats error: {str(e)}")
        return jsonify({"error": str(e)}), 500

@bp.route('/corpus-stats/veritrace', methods=['GET'])
def veritrace_corpus_stats():
    logger.info("veritrace_corpus_stats endpoint called")
    try:
        stats = get_veritrace_stats()
        logger.info(f"veritrace_corpus_stats returning {len(stats)} items")
        return jsonify(stats)
    except Exception as e:
        logger.error(f"Veritrace corpus stats error: {str(e)}")
        return jsonify({"error": str(e)}), 500

@bp.route('/corpus-stats/elasticsearch', methods=['GET'])
def elasticsearch_corpus_stats():
    logger.info("elasticsearch_corpus_stats endpoint called")
    try:
        stats = get_elasticsearch_stats()
        logger.info(f"elasticsearch_corpus_stats returning data")
        return jsonify(stats)
    except Exception as e:
        logger.error(f"Elasticsearch corpus stats error: {str(e)}")
        return jsonify({"error": str(e)}), 500

@bp.route('/corpus-stats/info', methods=['GET'])
def empty_corpus_stats_info():
    """Temporary placeholder for the corpus stats info endpoint"""
    return jsonify({
        "veritrace": {
            "exists": False,
            "generated_at": None,
            "message": "Stats generation not implemented yet"
        },
        "elasticsearch": {
            "exists": False
        }
    })