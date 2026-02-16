# analyse/service.py

from veritrace_web.backend.database.es_client import ElasticsearchClient

class AnalyticsService:
    def __init__(self):
        self.client = ElasticsearchClient()
    
    def get_index_stats(self):
        try:
            # First get basic index stats
            index_stats = self.client.es.indices.stats(index=self.client.index)
            
            # Then get term statistics using a better aggregation
            agg_query = {
                "aggs": {
                    "total_words": {
                        "stats": {
                            "field": "content.keyword"
                        }
                    },
                    "unique_terms": {
                        "cardinality": {
                            "field": "content.keyword"
                        }
                    }
                }
            }
            
            agg_results = self.client.es.search(
                index=self.client.index,
                body=agg_query,
                size=0
            )
            
            total_docs = index_stats['_all']['total']['docs']['count']
            
            return {
                'total_files': total_docs,
                'unique_terms': int(agg_results['aggregations']['unique_terms']['value']),
                'term_occurrences': int(agg_results['aggregations']['total_words']['count']),
                'avg_doc_length': round(agg_results['aggregations']['total_words']['count'] / total_docs if total_docs > 0 else 0)
            }
            
        except Exception as e:
            raise Exception(f"Error getting stats: {str(e)}")