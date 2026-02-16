from elasticsearch import Elasticsearch
from veritrace_web.backend.backend_config import ES_CONFIG, logger
import time
import functools
import threading
import datetime

# Simple in-memory cache implementation
class SimpleCache:
    def __init__(self, maxsize=100, ttl=300):
        self.cache = {}
        self.maxsize = maxsize
        self.ttl = ttl
        self.lock = threading.RLock()
    
    def __len__(self):
        return len(self.cache)
    
    def get(self, key, default=None):
        with self.lock:
            item = self.cache.get(key)
            if item is None:
                return default
            expiry, value = item
            if expiry < datetime.datetime.now():
                del self.cache[key]
                return default
            return value
    
    def set(self, key, value):
        with self.lock:
            # If cache is full, remove oldest item
            if len(self.cache) >= self.maxsize:
                oldest_key = min(self.cache.keys(), key=lambda k: self.cache[k][0])
                del self.cache[oldest_key]
            
            expiry = datetime.datetime.now() + datetime.timedelta(seconds=self.ttl)
            self.cache[key] = (expiry, value)
    
    def clear(self):
        with self.lock:
            self.cache.clear()

# Simple decorator to replace cached
def cached(cache):
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            # Create a simple cache key from arguments
            key = str(func.__name__) + str(args) + str(sorted(kwargs.items()))
            
            # Check cache
            result = cache.get(key)
            if result is not None:
                return result
            
            # Execute function and cache result
            result = func(*args, **kwargs)
            cache.set(key, result)
            return result
        return wrapper
    return decorator

# Cache configuration adjusted for large index (500GB)
CACHE_SIZE = 50       # Reduced from 100 for large index
CACHE_TTL = 180       # 3 minutes instead of 5
STATS_CACHE_TTL = 1800  # 30 minutes instead of 1 hour

# Create caches for different query types
search_cache = SimpleCache(maxsize=CACHE_SIZE, ttl=CACHE_TTL)
document_cache = SimpleCache(maxsize=30, ttl=CACHE_TTL)  # Smaller document cache
stats_cache = SimpleCache(maxsize=5, ttl=STATS_CACHE_TTL)  # Very small stats cache

class ElasticsearchClient:
    def __init__(self, index_type=None):
        """
        Initialize Elasticsearch client with configurable index and timeout settings
        
        Args:
            index_type: Optional index type. If set to 'basic_index', uses the basic index.
                    If None or any other value, uses the default primary index.
        """
        # Get timeout parameters from ES_CONFIG
        request_timeout = ES_CONFIG.get('request_timeout', 30)
        max_retries_config = ES_CONFIG.get('max_retries', 3)
        retry_on_timeout = ES_CONFIG.get('retry_on_timeout', True)
        
        # Build connection URL
        host_url = f"{ES_CONFIG['scheme']}://{ES_CONFIG['host']}:{ES_CONFIG['port']}"
        
        # Create client options with shared parameters
        client_options = {
            "request_timeout": request_timeout,
            "max_retries": max_retries_config,
            "retry_on_timeout": retry_on_timeout,
            "verify_certs": ES_CONFIG.get('verify_certs', False)
        }
        
        # Check if authentication credentials are present in ES_CONFIG
        if 'username' in ES_CONFIG and 'password' in ES_CONFIG and ES_CONFIG.get('username') and ES_CONFIG.get('password'):
            # Connect with authentication for production environment
            logger.info(f"Connecting to Elasticsearch with authentication as user: {ES_CONFIG['username']}")
            
            # Add authentication parameters
            client_options.update({
                "basic_auth": (ES_CONFIG['username'], ES_CONFIG['password'])
            })
        else:
            # Connect without authentication for development environment
            logger.info("Connecting to Elasticsearch without authentication")
        
        # For Elasticsearch 8.x client with improved timeout handling and conditional authentication
        # Add retry logic for connection attempts
        connection_max_retries = 20
        connection_retry_count = 0
        
        while connection_retry_count < connection_max_retries:
            try:
                logger.info(f"Creating Elasticsearch client for {host_url} (attempt {connection_retry_count+1}/{connection_max_retries})")
                self.es = Elasticsearch(host_url, **client_options)
                
                # Test connection immediately
                if self.es.ping():
                    logger.info("✅ Successfully connected to Elasticsearch!")
                    # Get cluster info for verification
                    info = self.es.info()
                    logger.info(f"Connected to Elasticsearch version: {info['version']['number']}")
                    logger.info(f"Cluster name: {info['cluster_name']}")
                    # Connection successful, break the retry loop
                    break
                else:
                    logger.warning("⚠️ Failed to ping Elasticsearch server - retrying...")
                    connection_retry_count += 1
                    if connection_retry_count >= connection_max_retries:
                        logger.error("⚠️ Maximum retries reached - some operations may fail")
                    else:
                        time.sleep(2)  # Wait 2 seconds before retrying
            except Exception as e:
                connection_retry_count += 1
                logger.warning(f"Elasticsearch connection failed (attempt {connection_retry_count}/{connection_max_retries}): {str(e)}")
                if connection_retry_count >= connection_max_retries:
                    logger.error(f"❌ Error during Elasticsearch connection after {connection_max_retries} attempts: {str(e)}")
                    logger.error("Continuing with limited functionality, some operations may fail")
                else:
                    time.sleep(2)  # Wait 2 seconds before retrying
        
        # Determine which index to use
        if index_type == 'basic_index':
            # Use the basic index from config
            self.index = ES_CONFIG.get('basic_index')
            self.index_type = 'basic_index'
        else:
            # Default: use the primary index
            self.index = ES_CONFIG['index']
            self.index_type = 'index'
        
        logger.info(f"Using index: {self.index}")
        
        # Track performance metrics
        self.query_times = []
        self.max_query_time = 0
        self.total_queries = 0
    
    def _convert_response(self, response):
        """Helper method to convert various Elasticsearch response types to dictionaries"""
        if hasattr(response, 'body'):
            # For response objects with a body attribute (like HeadApiResponse)
            return response.body if isinstance(response.body, dict) else dict(response.body)
        elif hasattr(response, 'meta'):
            # For response objects with meta info
            return dict(response)
        else:
            # For boolean responses or other types
            return response
        
    def ping(self):
        """Check if Elasticsearch is reachable with timeout handling"""
        try:
            return self.es.ping(request_timeout=5)  # Short timeout for ping
        except Exception as e:
            logger.error(f"Ping error: {str(e)}")
            return False
    
    @cached(document_cache)
    def get_document_by_filename(self, filename):
        """Get a document by its filename with caching"""
        query = {
            "term": {
                "filename": filename
            }
        }
        
        try:
            start_time = time.time()
            # Use the ES 8.x API style with keyword arguments
            result = self.es.search(
                index=self.index, 
                query=query,
                size=1,
                request_timeout=ES_CONFIG.get('request_timeout', 60)
            )
            query_time = time.time() - start_time
            self._update_metrics(query_time)
            
            converted_result = self._convert_response(result)
            
            if 'hits' in converted_result and 'hits' in converted_result['hits'] and len(converted_result['hits']['hits']) > 0:
                return converted_result['hits']['hits'][0]['_source']
            else:
                raise ValueError(f"Document not found: {filename}")
        except Exception as e:
            logger.error(f"Error fetching document by filename: {str(e)}")
            raise
        
    @cached(stats_cache)
    def get_system_info(self):
        """Get system information with caching to reduce load"""
        try:
            cluster_info = self.es.info()
            # Use keyword arguments for ES 8.x API
            index_info = self.es.indices.get_settings(index=self.index)
            mapping = self.es.indices.get_mapping(index=self.index)
            
            # Get connection info but don't include credentials
            connection_info = {
                "host": ES_CONFIG['host'],
                "port": ES_CONFIG['port'],
                "scheme": ES_CONFIG['scheme']
            }
            
            # Add authentication status but not credentials
            if 'username' in ES_CONFIG and ES_CONFIG.get('username'):
                connection_info["using_authentication"] = True
            else:
                connection_info["using_authentication"] = False
            
            return {
                "elasticsearch": {
                    "version": cluster_info['version']['number'],
                    "cluster_name": cluster_info['cluster_name']
                },
                "index": {
                    "name": self.index,
                    "settings": index_info[self.index]['settings'],
                    "mapping": mapping[self.index]['mappings']
                },
                "configuration": connection_info
            }
        except Exception as e:
            logger.error(f"System info error: {str(e)}")
            raise
    
    # Cache search results based on query hash and pagination params
    def get_cache_key(self, query, page=1, size=10):
        """Generate a cache key based on query and pagination params"""
        # For dict queries, convert to a stable string representation
        if isinstance(query, dict):
            # Sort keys for consistent string representation
            query_str = str(sorted([(k, str(v)) for k, v in query.items()]))
        else:
            query_str = str(query)
        
        return f"{query_str}_{page}_{size}_{self.index}"
    
    @cached(search_cache)
    def search_with_cache(self, cache_key, query, page=1, size=10):
        """Cached search method"""
        return self._execute_search(query, page, size)
    
    def search(self, query, page=1, size=10):
        """
        Execute search with improved error handling and optional caching
        """
        try:
            # Generate cache key and check cache
            cache_key = self.get_cache_key(query, page, size)
            return self.search_with_cache(cache_key, query, page, size)
        except Exception as e:
            # Enhanced error handling for large indices
            if "request_timeout" in str(e) or "socket_timeout" in str(e):
                logger.error(f"Timeout error in search: {str(e)}")
                # Try with reduced result size on timeout
                if isinstance(query, dict) and size > 20:
                    logger.info(f"Retrying search with reduced size (20)")
                    reduced_query = query.copy()
                    if 'size' in reduced_query:
                        reduced_query['size'] = 20
                    try:
                        return self._execute_search(reduced_query, page, 20)
                    except Exception as retry_error:
                        logger.error(f"Retry failed: {str(retry_error)}")
            
            logger.error(f"Search error: {str(e)}")
            raise
    
    def _execute_search(self, query, page=1, size=10):
        """Execute the actual search with performance tracking"""
        # Calculate from value
        from_value = (page-1)*size
        
        start_time = time.time()
        
        # If query is a dict, prepare it for ES 8.x API
        if isinstance(query, dict):
            # Use the query directly as parameters for ES 8.x API
            es_params = query.copy()  # Start with a copy of the original query
            
            # Add default pagination if not specified
            if 'size' not in es_params:
                es_params['size'] = size
            if 'from' not in es_params:
                es_params['from_'] = from_value
                
            # Add timeout protection if not specified
            if 'timeout' not in es_params:
                es_params['timeout'] = f"{ES_CONFIG.get('request_timeout', 60)}s"
                
            # Set track_total_hits to true for accurate counts if not specified
            if 'track_total_hits' not in es_params:
                es_params['track_total_hits'] = True
            
            # Add default _source filtering for large result sets if not specified
            if '_source' not in es_params and size > 10:
                if self.index_type == 'basic_index':
                    # Fields for basic index
                    es_params['_source'] = {
                        "includes": ["filename", "path", "titles", "authors", "date", "languages", "stats"],
                        "excludes": ["content"]  # Exclude full content for large documents
                    }
                else:
                    # Fields for primary/match index
                    es_params['_source'] = {
                        "includes": ["filename", "path", "bib_metadata", "language_metadata", "stats"],
                        "excludes": ["content"]  # Exclude full content for large documents
                    }
            
            # Handle 'from_' parameter properly (ES uses from_ not from)
            if 'from' in es_params:
                es_params['from_'] = es_params.pop('from')
            
            # Use the modern ES 8.x API style with the parameters directly
            # This allows both query-based and aggregation-based requests to work
            response = self.es.search(
                index=self.index,
                **es_params,
                request_timeout=ES_CONFIG.get('request_timeout', 60)
            )
        else:
            # For string queries, use the q parameter
            response = self.es.search(
                index=self.index,
                q=query,  # Use q for string queries
                from_=from_value,
                size=size,
                request_timeout=ES_CONFIG.get('request_timeout', 60)
            )
        
        query_time = time.time() - start_time
        self._update_metrics(query_time)
        
        # Log slow queries (more than 5 seconds)
        if query_time > 5:
            logger.warning(f"Slow query detected: {query_time:.2f}s, query: {str(query)[:200]}...")
        
        # Convert Elasticsearch response to dictionary
        return self._convert_response(response)
    
    def _update_metrics(self, query_time):
        """Update performance metrics"""
        self.query_times.append(query_time)
        self.total_queries += 1
        if query_time > self.max_query_time:
            self.max_query_time = query_time
        
        # Keep only the last 100 query times for average calculation
        if len(self.query_times) > 100:
            self.query_times.pop(0)
    
    def get_performance_metrics(self):
        """Return performance metrics"""
        if not self.query_times:
            return {
                "avg_query_time": 0,
                "max_query_time": 0,
                "total_queries": 0
            }
        
        return {
            "avg_query_time": sum(self.query_times) / len(self.query_times),
            "max_query_time": self.max_query_time,
            "total_queries": self.total_queries,
            "cache_stats": {
                "search_cache_size": len(search_cache),
                "document_cache_size": len(document_cache),
                "stats_cache_size": len(stats_cache)
            }
        }
    
    @cached(stats_cache)
    def get_stats(self):
        """Get index stats with caching"""
        try:
            # Use keyword arguments for ES 8.x API
            response = self.es.indices.stats(index=self.index)
            # Convert Elasticsearch response to dictionary
            return self._convert_response(response)
        except Exception as e:
            logger.error(f"Stats error: {str(e)}")
            raise
    
    def clear_caches(self):
        """Clear all caches"""
        search_cache.clear()
        document_cache.clear()
        stats_cache.clear()
        return {"status": "success", "message": "All caches cleared"}