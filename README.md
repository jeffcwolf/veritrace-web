# Veritrace Online Research Platform

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.18661847.svg)](https://doi.org/10.5281/zenodo.18661847)

  A web application for exploring, searching, and analysing the VERITRACE corpus — approximately 428,000 early modern printed books (1540–1728) in multiple
  languages from EEBO, Gallica, and the Bavarian State Library.

  Built for historians of science, knowledge, and the early modern period.

  ## Features

  - **Explore** — Corpus statistics, metadata visualisations, and interactive exploration of the collection
  - **Search** — Full-text search across the corpus with multiple search types (keyword, proximity, fuzzy, boolean, wildcard, phrase, and field searches)
  - **Match** — Text-to-text comparison using lexical, semantic, and hybrid matching with cross-language support via vector embeddings
  - **Analyse** — Corpus-scale analysis tools including topic modeling and Latent Semantic Analysis
  - **Read** — IIIF document viewer with side-by-side comparison and single-document computational analysis

  ## Tech Stack

  - **Backend**: Python / Flask
  - **Frontend**: JavaScript, HTML, CSS
  - **Search**: Elasticsearch
  - **Database**: MongoDB (metadata), Elasticsearch (full-text indices, embeddings)
  - **Viewer**: Mirador (IIIF)
  - **Deployment**: Docker Compose, Gunicorn

  ## Requirements

  - Python 3.10+
  - Elasticsearch 8.x
  - MongoDB
  - Docker (for containerised deployment)

  ## Local Development

  ```bash
  pip install -r requirements.txt
  ./run_dev.sh

  The app runs at http://localhost:5001 by default.

  Deployment

  Docker Compose configurations are provided for multiple environments:

  - docker-compose.home.yml — local development
  - docker-compose.travel.yml — portable development
  - docker-compose.prod.yml — production

  License

  Apache-2.0