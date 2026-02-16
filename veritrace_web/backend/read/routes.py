"""
routes.py - API endpoints for the Read mode
"""
from flask import Blueprint, jsonify, request
from veritrace_web.backend.read.engine import search_documents, get_document_by_id, get_filter_options, get_author_name_suggestions
from veritrace_web.backend.backend_config import logger

# Create a Blueprint for read API routes
bp = Blueprint('read', __name__)

@bp.route('/search', methods=['GET'])
def search_read_documents():
    """Search for documents to read in the Mirador viewer"""
    query = request.args.get('q', '')
    
    try:
        # Use the engine function to search documents
        result = search_documents(query)
        return jsonify(result)
    
    except Exception as e:
        logger.error(f"Read search error: {str(e)}")
        return jsonify({"error": str(e)}), 500

@bp.route('/document/<document_id>', methods=['GET'])
def get_read_document(document_id):
    """Get a single document by ID for reading"""
    try:
        document = get_document_by_id(document_id)
        
        if document:
            return jsonify(document)
        else:
            logger.warning(f"Document not found: {document_id}")
            return jsonify({"error": "Document not found"}), 404
    
    except Exception as e:
        logger.error(f"Error retrieving document {document_id}: {str(e)}")
        return jsonify({"error": str(e)}), 404

@bp.route('/filter-options', methods=['GET'])
def get_read_filter_options():
    """Get available filter options for read documents"""
    try:
        options = get_filter_options()
        return jsonify(options)
    
    except Exception as e:
        logger.error(f"Error retrieving filter options: {str(e)}")
        return jsonify({"error": str(e)}), 500

@bp.route('/author-suggestions', methods=['GET'])
def get_author_suggestions():
    """Get author name suggestions for autocomplete"""
    prefix = request.args.get('q', '')
    if not prefix or len(prefix) < 2:
        return jsonify({"suggestions": []})
    
    try:
        suggestions = get_author_name_suggestions(prefix)
        return jsonify({"suggestions": suggestions})
    
    except Exception as e:
        logger.error(f"Error getting author suggestions: {str(e)}")
        return jsonify({"error": str(e)}), 500