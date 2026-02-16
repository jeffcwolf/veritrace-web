from flask import Blueprint, jsonify
from veritrace_web.backend.database.es_client import ElasticsearchClient
from veritrace_web.backend.backend_config import logger

bp = Blueprint('system', __name__)

@bp.route('/health', methods=['GET'])
def health():
    try:
        is_healthy = ElasticsearchClient.ping()
        return jsonify({
            "status": "healthy" if is_healthy else "unhealthy",
            "elasticsearch": is_healthy
        })
    except Exception as e:
        logger.error(f"Health check error: {str(e)}")
        return jsonify({
            "status": "unhealthy",
            "error": str(e)
        }), 500

@bp.route('/info', methods=['GET'])
def system_info():
    try:
        info = ElasticsearchClient.get_system_info()
        return jsonify(info)
    except Exception as e:
        logger.error(f"System info error: {str(e)}")
        return jsonify({"error": str(e)}), 500

@bp.route('/debug', methods=['GET'])
def debug():
    try:
        es_info = ElasticsearchClient.get_system_info()
        index_stats = ElasticsearchClient.get_stats()
        
        return jsonify({
            "system_info": es_info,
            "index_stats": index_stats
        })
    except Exception as e:
        logger.error(f"Debug error: {str(e)}")
        return jsonify({"error": str(e)}), 500