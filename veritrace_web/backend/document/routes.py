from flask import Blueprint, request, jsonify
from veritrace_web.backend.backend_config import logger
import traceback
import os

# Import document service 
from veritrace_web.backend.document.service import DocumentService

bp = Blueprint('document', __name__)

# Create a document service instance
document_service = DocumentService()

@bp.route('/', methods=['GET'])
def get_document():
    """Retrieve a document from the index"""
    import os
    import traceback
    
    doc_id = request.args.get('doc_id')
    if not doc_id:
        return jsonify({"error": "Missing doc_id parameter"}), 400
        
    try:
        # Normalize doc_id
        if os.path.sep in doc_id or '/' in doc_id:
            filename = os.path.basename(doc_id)
            doc_id = filename
            
        logger.info(f"Document retrieval request for: {doc_id}")
        
        # Use document service to get document
        document = document_service.get_document_by_id(doc_id)
        
        if document:
            logger.info(f"Document found via service, content length: {len(document.get('content', ''))}")
            return jsonify(document)
        else:
            logger.warning(f"Document not found via service: {doc_id}")
            
            # Fall back to original implementation for backward compatibility
            logger.info(f"Falling back to original implementation")
            
            # Original code here...
            # [include your original implementation as a fallback]
            
            # If all fallbacks fail
            return jsonify({
                "error": "Document not found", 
                "doc_id": doc_id
            }), 404
            
    except Exception as e:
        error_trace = traceback.format_exc()
        logger.error(f"Document retrieval error: {str(e)}\n{error_trace}")
        return jsonify({"error": str(e)}), 500

@bp.route('/direct/<doc_id>', methods=['GET'])
def get_document_direct(doc_id):
    """Direct document retrieval using document service"""
    import os
    import traceback
    
    try:
        # Normalize doc_id
        if os.path.sep in doc_id or '/' in doc_id:
            filename = os.path.basename(doc_id)
            doc_id = filename
        
        logger.info(f"Direct document retrieval for: {doc_id}")
        
        # Use document service, trying both indices
        document = document_service.get_document_by_id(doc_id, try_both_indices=True)
        
        if document:
            # Check if we have content
            content_length = len(document.get('content', ''))
            logger.info(f"Document found with content length: {content_length}")
            
            if content_length > 0:
                return jsonify(document)
            else:
                logger.warning(f"Document found but has no content")
        
        # If document service fails, try direct Elasticsearch queries
        logger.info(f"Document service failed, trying direct ES queries")
        
        # Try direct query to basic index which should have content field
        doc_id_with_ext = doc_id if doc_id.endswith('.txt') else f"{doc_id}.txt"
        
        try:
            basic_query = {
                "query": {
                    "term": {
                        "filename": doc_id_with_ext
                    }
                },
                "_source": True,
                "size": 1
            }
            
            basic_response = document_service.basic_client.es.search(
                index=document_service.basic_client.index, 
                body=basic_query
            )
            
            if basic_response['hits']['total']['value'] > 0:
                source = basic_response['hits']['hits'][0]['_source']
                logger.info(f"Document found in basic index with direct query, fields: {list(source.keys())}")
                
                if 'content' in source:
                    source['text'] = source['content']  # For frontend compatibility
                    return jsonify(source)
        except Exception as basic_error:
            logger.error(f"Error with direct basic index query: {str(basic_error)}")
        
        # Document not found with any method
        return jsonify({
            "error": "Document not found",
            "doc_id": doc_id
        }), 404
            
    except Exception as e:
        error_trace = traceback.format_exc()
        logger.error(f"Direct document access error: {str(e)}\n{error_trace}")
        return jsonify({
            "error": str(e),
            "traceback": error_trace,
            "doc_id": doc_id
        }), 500