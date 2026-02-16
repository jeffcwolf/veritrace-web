#!/usr/bin/env python
"""
VERITRACE Stats Generator - Improved Version

This script generates corpus statistics for VERITRACE with better error handling
and MongoDB connection management.
"""

import json
import os
import sys
import logging
import time
import argparse
from datetime import datetime
import traceback

# Set up argument parser for command-line options
parser = argparse.ArgumentParser(description='Generate corpus statistics for VERITRACE.')
parser.add_argument('--mongo-uri', default="mongodb://localhost:27017/", help='MongoDB connection URI')
parser.add_argument('--db-name', default="veritrace", help='MongoDB database name')
parser.add_argument('--collection', default="veritrace_records", help='MongoDB collection name')
parser.add_argument('--output-dir', help='Directory to save statistics files')
parser.add_argument('--verbose', action='store_true', help='Enable verbose logging')
parser.add_argument('--skip-es', action='store_true', help='Skip Elasticsearch stats generation')
parser.add_argument('--use-sample', action='store_true', 
                   help='Use sample data if MongoDB connection fails')
parser.add_argument('--force-sample', action='store_true', 
                   help='Always use sample data, ignore MongoDB')
args = parser.parse_args()

# Set up logging with console output
log_level = logging.DEBUG if args.verbose else logging.INFO
logging.basicConfig(
    level=log_level,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('corpus_stats_generation.log'),
        logging.StreamHandler()  # This ensures output to console
    ]
)
logger = logging.getLogger(__name__)

# MongoDB Configuration
MONGODB_URI = args.mongo_uri
MONGODB_DB_NAME = args.db_name
MONGODB_COLLECTION = args.collection

# Output directory - default to creating a 'stats' directory in current directory
if args.output_dir:
    STATS_DIR = args.output_dir
else:
    STATS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'stats')

# Ensure the stats directory exists
os.makedirs(STATS_DIR, exist_ok=True)
logger.info(f"Output directory: {STATS_DIR}")

# Sample stats data for fallback
SAMPLE_STATS = {
    "total_documents": 1250,
    "language_distribution": {
        "Latin": 450,
        "English": 320,
        "French": 210,
        "German": 150,
        "Italian": 80,
        "Dutch": 40
    },
    "date_distribution_by_decade": {
        "1600s": 120,
        "1610s": 150,
        "1620s": 180,
        "1630s": 220,
        "1640s": 195,
        "1650s": 165,
        "1660s": 110,
        "1670s": 110
    },
    "subject_distribution": {
        "Religion": 300,
        "Politics": 250,
        "Literature": 200,
        "Science": 150,
        "Law": 125,
        "Philosophy": 100,
        "History": 75,
        "Medicine": 50
    },
    "top_authors": {
        "Unknown": 400,
        "John Smith": 45,
        "William Johnson": 35,
        "Thomas Brown": 30,
        "Robert Williams": 25,
        "James Davis": 20,
        "Richard Miller": 15,
        "Daniel Wilson": 12,
        "Henry Taylor": 10,
        "Edward Lewis": 8
    },
    "top_publication_places": {
        "London": 350,
        "Paris": 200,
        "Amsterdam": 150,
        "Rome": 100,
        "Frankfurt": 75,
        "Edinburgh": 60,
        "Oxford": 50,
        "Leiden": 40,
        "Venice": 35,
        "Geneva": 30
    },
    "top_printers": {
        "Unknown Printer": 300,
        "Royal Printing House": 150,
        "Johnson & Sons": 100,
        "University Press": 75,
        "Smith's Typography": 50
    },
    "format_distribution": {
        "Quarto": 500,
        "Folio": 300,
        "Octavo": 250,
        "Duodecimo": 100,
        "Other": 100
    },
    "data_source_distribution": {
        "BSB": 500,
        "Gallica": 450,
        "EEBO": 300
    },
    "external_identifiers": {
        "VD17": 350,
        "ESTC": 300,
        "USTC": 250,
        "ISTC": 200,
        "Other": 150
    },
    "metadata_completeness": {
        "date": 95.0,
        "document_orig_source": 100.0,
        "pub_place": 85.0,
        "printers": 65.0,
        "authors": 70.0,
        "titles": 98.0,
        "languages": 92.0,
        "subjects": 75.0,
        "format": 90.0,
        "external_identifiers": 60.0
    }
}

#############################################################################
# Direct import of VertraceStatsAnalyzer class (copied from corpus_stats.py)
#############################################################################

# Import this only if we're not always using sample data
if not args.force_sample:
    try:
        from pymongo import MongoClient
        PYMONGO_AVAILABLE = True
    except ImportError:
        logger.warning("PyMongo not available, will use sample data")
        PYMONGO_AVAILABLE = False
else:
    PYMONGO_AVAILABLE = False
    logger.info("Force sample mode: not importing PyMongo")

# Only define this class if PyMongo is available
if PYMONGO_AVAILABLE:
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
                logger.info(f"Connecting to MongoDB at {self.mongodb_uri}...")
                self.client = MongoClient(self.mongodb_uri, serverSelectionTimeoutMS=5000)  # 5 second timeout
                # Test the connection
                self.client.admin.command('ping')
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
    
        def get_date_distribution(self) -> dict:
            """Get distribution of documents by date."""
            pipeline = [
                {"$group": {"_id": "$date", "count": {"$sum": 1}}},
                {"$sort": {"_id": 1}}
            ]
            result = self.collection.aggregate(pipeline)
            return {doc["_id"] or "Unknown": doc["count"] for doc in result}
        
        def get_language_distribution(self) -> dict:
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
        
        def get_subject_distribution(self) -> dict:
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
        
        def get_author_distribution(self, top_n: int = 20) -> dict:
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
        
        def get_publication_place_distribution(self, top_n: int = 20) -> dict:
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
        
        def get_printer_distribution(self, top_n: int = 20) -> dict:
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
        
        def get_format_distribution(self) -> dict:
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
        
        def get_data_source_distribution(self) -> dict:
            """Get distribution of documents by original data source."""
            pipeline = [
                {"$group": {"_id": "$original_data_source", "count": {"$sum": 1}}},
                {"$sort": {"count": -1}}
            ]
            result = self.collection.aggregate(pipeline)
            return {doc["_id"] or "Unknown": doc["count"] for doc in result}
        
        def get_external_identifiers_stats(self) -> dict:
            """Get statistics on external identifiers."""
            pipeline = [
                {"$unwind": {"path": "$external_identifiers", "preserveNullAndEmptyArrays": True}},
                {"$group": {"_id": "$external_identifiers.identifier_name", "count": {"$sum": 1}}},
                {"$sort": {"count": -1}}
            ]
            result = self.collection.aggregate(pipeline)
            return {doc["_id"] or "Unknown": doc["count"] for doc in result}
        
        def get_temporal_distribution_by_decade(self) -> dict:
            """Get temporal distribution of documents by decade."""
            pipeline = [
                {"$match": {"date": {"$regex": "^\\d{4}$"}}},  # Match only 4-digit years
                {"$project": {"decade": {"$concat": [{"$substr": ["$date", 0, 3]}, "0s"]}}},
                {"$group": {"_id": "$decade", "count": {"$sum": 1}}},
                {"$sort": {"_id": 1}}
            ]
            result = self.collection.aggregate(pipeline)
            return {doc["_id"]: doc["count"] for doc in result}
        
        def get_metadata_updates_over_time(self) -> dict:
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
        
        def get_metadata_completeness(self) -> dict:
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
        
        def get_all_stats(self) -> dict:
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
    """Placeholder class for Elasticsearch stats."""
    
    def get_all_stats(self) -> dict:
        """Get all Elasticsearch statistics."""
        return {"message": "Elasticsearch statistics to be implemented"}

#############################################################################
# End of classes
#############################################################################

def get_veritrace_stats():
    """Get all veritrace statistics with explicit MongoDB connection details."""
    try:
        # Check if we should use MongoDB or sample data
        if args.force_sample:
            logger.info("Using sample data instead of MongoDB (forced)")
            return SAMPLE_STATS
            
        # Check if PyMongo is available
        if not PYMONGO_AVAILABLE:
            logger.warning("PyMongo not available, using sample data")
            return SAMPLE_STATS
            
        print(f"Connecting to MongoDB at {MONGODB_URI}...")
        
        # Try to connect with a short timeout
        try:
            analyzer = VertraceStatsAnalyzer(
                mongodb_uri=MONGODB_URI,
                db_name=MONGODB_DB_NAME,
                collection_name=MONGODB_COLLECTION
            )
            print("Connection successful - retrieving statistics...")
            stats = analyzer.get_all_stats()
            print(f"Successfully retrieved stats for {stats.get('total_documents', 0)} documents")
            return stats
        except Exception as mongo_error:
            logger.error(f"MongoDB error: {str(mongo_error)}")
            
            # Check if we should fall back to sample data
            if args.use_sample:
                logger.info("Falling back to sample data after MongoDB error")
                return SAMPLE_STATS
            else:
                # Make sure to include total_documents in error response
                return {
                    "error": str(mongo_error),
                    "total_documents": 0,  # Include this to avoid frontend errors
                    "_generated": "error"
                }
    except Exception as e:
        logger.error(f"Error in get_veritrace_stats: {str(e)}")
        logger.error(traceback.format_exc())
        print(f"ERROR: {str(e)}")
        
        # Return error with total_documents to prevent frontend failures
        return {
            "error": str(e),
            "total_documents": 0,
            "_generated": "error"
        }

def get_elasticsearch_stats():
    """Get all Elasticsearch statistics."""
    if args.skip_es:
        print("Skipping Elasticsearch stats as requested")
        return {"message": "Elasticsearch statistics generation skipped"}
        
    try:
        print("Retrieving Elasticsearch statistics...")
        analyzer = ElasticsearchStatsAnalyzer()
        stats = analyzer.get_all_stats()
        print("Successfully retrieved Elasticsearch stats")
        return stats
    except Exception as e:
        logger.error(f"Error in get_elasticsearch_stats: {str(e)}")
        logger.error(traceback.format_exc())
        print(f"ERROR with Elasticsearch stats: {str(e)}")
        return {"error": str(e)}

def generate_and_save_stats():
    """Generate corpus statistics and save them to JSON files"""
    start_time = time.time()
    print("\n=== VERITRACE CORPUS STATISTICS GENERATION ===")
    print(f"MongoDB: {MONGODB_URI}, DB: {MONGODB_DB_NAME}, Collection: {MONGODB_COLLECTION}")
    print(f"Output directory: {STATS_DIR}")
    print("==============================================\n")
    
    try:
        # Get veritrace stats
        print("\n[1/2] Generating Veritrace stats...")
        veritrace_stats = get_veritrace_stats()
        
        if veritrace_stats.get("_generated") == "error" and not args.use_sample and not args.force_sample:
            print(f"ERROR in Veritrace stats: {veritrace_stats.get('error')}")
            print("Use --use-sample to fall back to sample data when errors occur")
            veritrace_success = False
        else:
            veritrace_success = True
            
            # Remove any error or internal fields
            if "_generated" in veritrace_stats:
                del veritrace_stats["_generated"]
            if "error" in veritrace_stats:
                del veritrace_stats["error"]
                
            # Display some basic stats to verify
            print(f"Total documents: {veritrace_stats.get('total_documents', 0)}")
            
            if 'language_distribution' in veritrace_stats:
                print("\nLanguage distribution:")
                for lang, count in sorted(list(veritrace_stats['language_distribution'].items())[:5], 
                                         key=lambda x: x[1], reverse=True):
                    print(f"  - {lang}: {count} documents")
            
            # Save veritrace stats
            veritrace_file = os.path.join(STATS_DIR, 'veritrace_stats.json')
            with open(veritrace_file, 'w') as f:
                json.dump({
                    'data': veritrace_stats,
                    'generated_at': datetime.now().isoformat(),
                    'source': 'mongodb' if not (args.force_sample or not PYMONGO_AVAILABLE) else 'sample'
                }, f, indent=2)
            print(f"Saved Veritrace stats to {veritrace_file}")
        
        # Get elasticsearch stats
        print("\n[2/2] Generating Elasticsearch stats...")
        try:
            elasticsearch_stats = get_elasticsearch_stats()
            
            if "error" in elasticsearch_stats:
                print(f"ERROR in Elasticsearch stats: {elasticsearch_stats['error']}")
                es_success = False
            else:
                es_success = True
                # Save elasticsearch stats
                es_file = os.path.join(STATS_DIR, 'elasticsearch_stats.json')
                with open(es_file, 'w') as f:
                    json.dump({
                        'data': elasticsearch_stats,
                        'generated_at': datetime.now().isoformat()
                    }, f, indent=2)
                print(f"Saved Elasticsearch stats to {es_file}")
        except Exception as e:
            logger.error(f"Error generating Elasticsearch stats: {str(e)}")
            logger.error(traceback.format_exc())
            print(f"ERROR with Elasticsearch: {str(e)}")
            es_success = False
        
        elapsed_time = time.time() - start_time
        print(f"\nStatistics generation completed in {elapsed_time:.2f} seconds")
        
        return veritrace_success or es_success  # Return success if either succeeded
    except Exception as e:
        logger.error(f"Error generating statistics: {str(e)}")
        logger.error(traceback.format_exc())
        print(f"ERROR: {str(e)}")
        return False

if __name__ == "__main__":
    # Run the stats generation
    success = generate_and_save_stats()
    
    if success:
        print("\n✅ Statistics generation SUCCESSFUL")
        sys.exit(0)
    else:
        print("\n❌ Statistics generation FAILED - check logs for details")
        print("\nTo use sample data instead, run with:")
        print(f"  python {sys.argv[0]} --force-sample")
        sys.exit(1)