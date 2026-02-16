from veritrace_web.backend.database.es_client import ElasticsearchClient
from veritrace_web.backend.backend_config import logger

class DocumentService:
    def __init__(self):
        # Initialize clients for both indices
        self.primary_client = ElasticsearchClient()  # Default index
        self.basic_client = ElasticsearchClient(index_type='basic_index')
        
    def get_document(self, path):
        """Original method to get document by path - keeping for backward compatibility"""
        try:
            query = {
                "query": {
                    "bool": {
                        "should": [
                            {"term": {"path.keyword": path}},
                            {"term": {"path": path}},
                            {"match_phrase": {"path": path}}
                        ]
                    }
                }
            }
            
            response = self.primary_client.es.search(index=self.primary_client.index, body=query)
            if response['hits']['total']['value'] == 0:
                return None
                
            source = response['hits']['hits'][0]['_source']
            return {
                "content": source.get('content', ''),
                "metadata": {
                    "filename": source.get('filename'),
                    "title": source.get('title', 'Untitled'),
                    "author": source.get('author', 'Unknown'),
                    "date": source.get('date', 'Unknown'),
                    "language": source.get('language', 'Unknown')
                }
            }
        except Exception as e:
            logger.error(f"Document retrieval error: {str(e)}")
            raise
            
    def get_document_by_filename(self, filename, try_both_indices=True):
        """Retrieve a document by its filename from either index with full content"""
        # Try basic index first as it seems to be the one with content
        if try_both_indices:
            result = self._get_from_basic_index(filename)
            if result:
                return result
                
            # If not found in basic index, try primary
            return self._get_from_primary_index(filename)
        else:
            # Just try the basic index (which has content field)
            return self._get_from_basic_index(filename)
        
    def _get_from_basic_index(self, filename):
        """Helper method to get document from basic index"""
        try:
            # Create a query that explicitly requests all source fields
            query = {
                "query": {
                    "term": {
                        "filename": filename
                    }
                },
                "_source": True,  # Ensure all fields are included
                "size": 1
            }
            
            # Use raw ES client to bypass any filtering
            logger.info(f"Searching basic index '{self.basic_client.index}' for filename: {filename}")
            response = self.basic_client.es.search(index=self.basic_client.index, body=query)
            
            if response['hits']['total']['value'] == 0:
                logger.info(f"Document not found in basic index: {filename}")
                return None
                
            source = response['hits']['hits'][0]['_source']
            logger.info(f"Document found in basic index with fields: {list(source.keys())}")
            
            # Handle field mapping for consistent response format
            # Basic index uses 'content' field
            if 'content' in source:
                # Also add 'text' field for frontend compatibility
                source['text'] = source['content']
            
            return source
            
        except Exception as e:
            logger.error(f"Error retrieving from basic index: {str(e)}")
            return None
            
    def _get_from_primary_index(self, filename):
        """Helper method to get document from primary index"""
        try:
            # Primary index might use doc_id or filename
            query = {
                "query": {
                    "bool": {
                        "should": [
                            {"term": {"filename": filename}},
                            {"term": {"doc_id": filename.replace('.txt', '')}}
                        ]
                    }
                },
                "_source": True,  # Ensure all fields are included
                "size": 1
            }
            
            # Use raw ES client to bypass any filtering
            logger.info(f"Searching primary index '{self.primary_client.index}' for filename: {filename}")
            response = self.primary_client.es.search(index=self.primary_client.index, body=query)
            
            if response['hits']['total']['value'] == 0:
                logger.info(f"Document not found in primary index: {filename}")
                return None
                
            source = response['hits']['hits'][0]['_source']
            logger.info(f"Document found in primary index with fields: {list(source.keys())}")
            
            # Handle field mapping for consistent response format
            # Primary index might use 'text' field
            if 'text' in source:
                # Also add 'content' field for frontend compatibility
                source['content'] = source['text']
                
            return source
            
        except Exception as e:
            logger.error(f"Error retrieving from primary index: {str(e)}")
            return None
            
    def get_document_by_id(self, doc_id, try_both_indices=True):
        """Retrieve a document by its ID, trying both filename and doc_id fields"""
        # First try it as a filename
        doc_id_with_ext = doc_id if doc_id.endswith('.txt') else f"{doc_id}.txt"
        result = self.get_document_by_filename(doc_id_with_ext, try_both_indices)
        if result:
            return result
            
        # If that fails, try without extension as doc_id in primary index
        if try_both_indices:
            doc_id_no_ext = doc_id.replace('.txt', '')
            try:
                query = {
                    "query": {
                        "term": {
                            "doc_id.keyword": doc_id_no_ext
                        }
                    },
                    "_source": True,
                    "size": 1
                }
                
                logger.info(f"Searching for doc_id: {doc_id_no_ext}")
                response = self.primary_client.es.search(index=self.primary_client.index, body=query)
                
                if response['hits']['total']['value'] > 0:
                    source = response['hits']['hits'][0]['_source']
                    logger.info(f"Document found by doc_id with fields: {list(source.keys())}")
                    
                    # Handle field mapping
                    if 'text' in source and not 'content' in source:
                        source['content'] = source['text']
                    
                    return source
            except Exception as e:
                logger.error(f"Error retrieving by doc_id: {str(e)}")
        
        # If all attempts fail
        return None