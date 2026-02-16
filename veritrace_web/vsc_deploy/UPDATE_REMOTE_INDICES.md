## How to update the remote elasticsearch indices in the remote mounted data folder (/mnt/elastic/es_data).
## And you'll need to know the backup repository location as well: /mnt/elastic/backup_repository


# Transfer already existing repositories (1 per index) to the remote server:

# Transfer veritrace_search_10000 snapshot repository
rsync -avz --compress-level=9 --progress --partial --partial-dir=.rsync-partial \
  "/Volumes/Primary Storage/VERITRACE_core/Veritrace_elastic/elasticsearch-docker/es_snapshots/search_10000/" \
  ubuntu@193.190.80.59:/mnt/elastic/backup_repository/search_10000/ \
  -e "ssh -p 57841"

# Transfer veritrace_match_index_test_100 snapshot repository
rsync -avz --compress-level=9 --progress --partial --partial-dir=.rsync-partial \
  "/Volumes/Primary Storage/VERITRACE_core/Veritrace_elastic/elasticsearch-docker/es_snapshots/match_index/" \
  ubuntu@193.190.80.59:/mnt/elastic/backup_repository/match_index/ \
  -e "ssh -p 57841"

# Transfer veritrace_basic_search snapshot repository
rsync -avz --compress-level=9 --progress --partial --partial-dir=.rsync-partial \
  "/Volumes/Primary Storage/VERITRACE_core/Veritrace_elastic/elasticsearch-docker/es_snapshots/basic_search/" \
  ubuntu@193.190.80.59:/mnt/elastic/backup_repository/basic_search/ \
  -e "ssh -p 57841"





# Create a clean, single-snapshot repository

1. Create a clean, new snapshot on your local machine (creating clean, single-snapshot repositories is easiest to transfer) - with just the index you want to transfer (unless you want to transfer all of them - that is a different procedure). It should be a sub-folder in the already mounted directory:

mkdir -p "/Volumes/Primary Storage/VERITRACE_core/Veritrace_elastic/elasticsearch-docker/es_snapshots/migration_20_05_2025"

2. Register that new repository using an existing mount:

curl -X PUT "localhost:9200/_snapshot/migration_repository" \
  -H "Content-Type: application/json" \
  -u elastic:your_password \
  -d '{
    "type": "fs",
    "settings": {
      "location": "/usr/share/elasticsearch/snapshots/migration"
    }
  }'



3. Create a snapshot of your indices on your local development environment. From the command line:

curl -X PUT "localhost:9200/_snapshot/backup_repository/veritrace_migration_20250520?wait_for_completion=false" -H "Content-Type: application/json" -d'
{
  "indices": "veritrace_search_10000",
  "ignore_unavailable": true,
  "include_global_state": false
}'

You can name more than one, e.g. "indices": "veritrace_match_index_test_100,veritrace_search_10000"

3. You can check the status of the snapshot: 

curl -X GET "localhost:9200/_snapshot/backup_repository/veritrace_migration_20250520/_status?pretty"

Once it is done:

4. Find your snapshot files location. If you're not sure where they are:

curl -X GET "localhost:9200/_snapshot/backup_repository?pretty"

Look for the location field in the response.

5. Now, on the remote vm (veritrac-db, once logged in)., verify the repository registration:

curl -X GET "localhost:9200/_snapshot/_all" -u elastic:your_actual_password

and get the details: 

curl -X GET "localhost:9200/_snapshot/backup_repository" -u elastic:your_actual_password

and verify functionality (ONLY NEED TO DO THIS ONE...):

curl -X POST "localhost:9200/_snapshot/backup_repository/_verify" -u elastic:your_actual_password

6. Transfer Snapshot Files to the Remote server (use rsync command with compression added)



