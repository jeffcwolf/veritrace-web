#%%
import pymongo
from pymongo import MongoClient
import pandas as pd
import datetime
from collections import Counter, defaultdict
import logging
from typing import Dict, List, Any, Optional, Tuple, Union

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class VertraceStatsAnalyzer:
    """Class to analyze and generate statistics from the veritrace_records collection."""
    
    def __init__(self, mongodb_uri: str = "mongodb://localhost:27017/", 
                 db_name: str = "veritrace",
                 collection_name: str = "veritrace_records"):
        """Initialize the analyzer with MongoDB connection details."""
        self.mongodb_uri = mongodb_uri
        self.db_name = db_name
        self.collection_name = collection_name
        self.client = None
        self.db = None
        self.collection = None
        
    def connect(self) -> None:
        """Establish connection to MongoDB."""
        try:
            self.client = MongoClient(self.mongodb_uri)
            self.db = self.client[self.db_name]
            self.collection = self.db[self.collection_name]
            logger.info(f"Connected to MongoDB collection {self.collection_name}")
        except Exception as e:
            logger.error(f"Failed to connect to MongoDB: {str(e)}")
            raise
            
    def close(self) -> None:
        """Close MongoDB connection."""
        if self.client:
            self.client.close()
            logger.info("MongoDB connection closed")
            
    def get_document_count(self) -> int:
        """Get total number of documents in the collection."""
        return self.collection.count_documents({})
    
    def get_date_distribution(self) -> Dict[str, int]:
        """Get distribution of documents by date."""
        pipeline = [
            {"$group": {"_id": "$date", "count": {"$sum": 1}}},
            {"$sort": {"_id": 1}}
        ]
        result = self.collection.aggregate(pipeline)
        return {doc["_id"] or "Unknown": doc["count"] for doc in result}
    
    def get_language_distribution(self) -> Dict[str, int]:
        """Get distribution of documents by primary language only."""
        pipeline = [
            {"$project": {
                "primary_language": {"$arrayElemAt": ["$languages.text", 0]}
            }},
            {"$group": {"_id": "$primary_language", "count": {"$sum": 1}}},
            {"$sort": {"count": -1}}
        ]
        result = self.collection.aggregate(pipeline)
        distribution = {}
        for doc in result:
            lang = doc["_id"] or "Unknown"
            distribution[lang] = doc["count"]
        return distribution
    
    def get_subject_distribution(self) -> Dict[str, int]:
        """Get distribution of documents by subject."""
        pipeline = [
            {"$unwind": {"path": "$subjects", "preserveNullAndEmptyArrays": True}},
            {"$group": {"_id": "$subjects.text", "count": {"$sum": 1}}},
            {"$sort": {"count": -1}}
        ]
        result = self.collection.aggregate(pipeline)
        distribution = {}
        for doc in result:
            subject = doc["_id"] or "Unknown"
            distribution[subject] = doc["count"]
        return distribution
    
    def get_author_distribution(self, top_n: int = 20) -> Dict[str, int]:
        """Get distribution of documents by author (top N)."""
        pipeline = [
            {"$unwind": {"path": "$authors", "preserveNullAndEmptyArrays": True}},
            {"$group": {"_id": "$authors.name", "count": {"$sum": 1}}},
            {"$sort": {"count": -1}},
            {"$limit": top_n}
        ]
        result = self.collection.aggregate(pipeline)
        distribution = {}
        for doc in result:
            author = doc["_id"] or "Unknown"
            distribution[author] = doc["count"]
        return distribution
    
    def get_publication_place_distribution(self, top_n: int = 20) -> Dict[str, int]:
        """Get distribution of documents by publication place (top N)."""
        pipeline = [
            {"$group": {"_id": "$pub_place", "count": {"$sum": 1}}},
            {"$sort": {"count": -1}},
            {"$limit": top_n}
        ]
        result = self.collection.aggregate(pipeline)
        distribution = {}
        for doc in result:
            place = doc["_id"] or "Unknown"
            distribution[place] = doc["count"]
        return distribution
    
    def get_printer_distribution(self, top_n: int = 20) -> Dict[str, int]:
        """Get distribution of documents by printer (top N)."""
        pipeline = [
            {"$unwind": {"path": "$printers", "preserveNullAndEmptyArrays": True}},
            {"$group": {"_id": "$printers.name", "count": {"$sum": 1}}},
            {"$sort": {"count": -1}},
            {"$limit": top_n}
        ]
        result = self.collection.aggregate(pipeline)
        distribution = {}
        for doc in result:
            printer = doc["_id"] or "Unknown"
            distribution[printer] = doc["count"]
        return distribution
    
    def get_format_distribution(self) -> Dict[str, int]:
        """Get distribution of documents by format."""
        pipeline = [
            {"$group": {"_id": "$format", "count": {"$sum": 1}}},
            {"$sort": {"count": -1}}
        ]
        result = self.collection.aggregate(pipeline)
        distribution = {}
        for doc in result:
            format_type = doc["_id"] or "Unknown"
            distribution[format_type] = doc["count"]
        return distribution
    
    def get_data_source_distribution(self) -> Dict[str, int]:
        """Get distribution of documents by original data source."""
        pipeline = [
            {"$group": {"_id": "$original_data_source", "count": {"$sum": 1}}},
            {"$sort": {"count": -1}}
        ]
        result = self.collection.aggregate(pipeline)
        return {doc["_id"] or "Unknown": doc["count"] for doc in result}
    
    def get_external_identifiers_stats(self) -> Dict[str, int]:
        """Get statistics on external identifiers."""
        pipeline = [
            {"$unwind": {"path": "$external_identifiers", "preserveNullAndEmptyArrays": True}},
            {"$group": {"_id": "$external_identifiers.identifier_name", "count": {"$sum": 1}}},
            {"$sort": {"count": -1}}
        ]
        result = self.collection.aggregate(pipeline)
        return {doc["_id"] or "Unknown": doc["count"] for doc in result}
    
    def get_temporal_distribution_by_decade(self) -> Dict[str, int]:
        """Get temporal distribution of documents by decade."""
        pipeline = [
            {"$match": {"date": {"$regex": "^\\d{4}$"}}},  # Match only 4-digit years
            {"$project": {"decade": {"$concat": [{"$substr": ["$date", 0, 3]}, "0s"]}}},
            {"$group": {"_id": "$decade", "count": {"$sum": 1}}},
            {"$sort": {"_id": 1}}
        ]
        result = self.collection.aggregate(pipeline)
        return {doc["_id"]: doc["count"] for doc in result}
    
    def get_metadata_updates_over_time(self) -> Dict[str, int]:
        """Get distribution of metadata updates over time."""
        pipeline = [
            {"$match": {"last_updated": {"$exists": True}}},
            {"$project": {
                "update_date": {"$dateToString": {"format": "%Y-%m", "date": "$last_updated"}}
            }},
            {"$group": {"_id": "$update_date", "count": {"$sum": 1}}},
            {"$sort": {"_id": 1}}
        ]
        result = self.collection.aggregate(pipeline)
        return {doc["_id"]: doc["count"] for doc in result}
    
    def get_metadata_completeness(self) -> Dict[str, float]:
        """Calculate metadata completeness percentages."""
        total_docs = self.get_document_count()
        if total_docs == 0:
            return {}
            
        fields = [
            "date", "document_orig_source", "pub_place", "printers", 
            "authors", "titles", "languages", "subjects", "format", 
            "external_identifiers"
        ]
        
        completeness = {}
        for field in fields:
            count = self.collection.count_documents({field: {"$exists": True, "$ne": None}})
            if field in ["printers", "authors", "titles", "languages", "subjects", "external_identifiers"]:
                # For array fields, check if they're not empty
                count = self.collection.count_documents({field: {"$exists": True, "$ne": [], "$not": {"$size": 0}}})
            completeness[field] = (count / total_docs) * 100
            
        return completeness
    
    def get_all_stats(self) -> Dict[str, Any]:
        """Get all statistics in a single dictionary."""
        try:
            self.connect()
            
            stats = {
                "total_documents": self.get_document_count(),
                "language_distribution": self.get_language_distribution(),
                "date_distribution_by_decade": self.get_temporal_distribution_by_decade(),
                "subject_distribution": self.get_subject_distribution(),
                "top_authors": self.get_author_distribution(),
                "top_publication_places": self.get_publication_place_distribution(),
                "top_printers": self.get_printer_distribution(),
                "format_distribution": self.get_format_distribution(),
                "data_source_distribution": self.get_data_source_distribution(),
                "external_identifiers": self.get_external_identifiers_stats(),
                "metadata_updates": self.get_metadata_updates_over_time(),
                "metadata_completeness": self.get_metadata_completeness()
            }
            
            return stats
        except Exception as e:
            logger.error(f"Error getting statistics: {str(e)}")
            raise
        finally:
            self.close()


class ElasticsearchStatsAnalyzer:
    """Class to analyze and generate statistics from Elasticsearch index.
    
    This is a placeholder class that will be implemented once Elasticsearch connection
    details and requirements are provided.
    """
    
    def __init__(self):
        """Initialize the Elasticsearch analyzer."""
        # Elasticsearch connection details will be added later
        pass
    
    def get_all_stats(self) -> Dict[str, Any]:
        """Get all Elasticsearch statistics."""
        # This method will be implemented later
        return {"message": "Elasticsearch statistics to be implemented"}


# API endpoints for the web application

def get_veritrace_stats():
    """API endpoint to get all veritrace statistics."""
    try:
        analyzer = VertraceStatsAnalyzer()
        stats = analyzer.get_all_stats()
        return stats
    except Exception as e:
        logger.error(f"Error in get_veritrace_stats: {str(e)}")
        return {"error": str(e)}

def get_elasticsearch_stats():
    """API endpoint to get all Elasticsearch statistics."""
    try:
        analyzer = ElasticsearchStatsAnalyzer()
        stats = analyzer.get_all_stats()
        return stats
    except Exception as e:
        logger.error(f"Error in get_elasticsearch_stats: {str(e)}")
        return {"error": str(e)}

# Main execution for testing
if __name__ == "__main__":
    # Test the veritrace stats analyzer
    try:
        analyzer = VertraceStatsAnalyzer()
        stats = analyzer.get_all_stats()
        print(f"Total documents: {stats['total_documents']}")
        print(f"Top 5 languages: {dict(list(stats['language_distribution'].items())[:5])}")
        print(f"Metadata completeness: {stats['metadata_completeness']}")
    except Exception as e:
        print(f"Error during testing: {str(e)}")
# %%
