/**
 * VERITRACE Metadata Search & Browse
 * 
 * This module handles both searchable/filterable metadata and browsing
 * through all records with pagination
 */

// Metadata Search functionality
const MetadataSearch = {
    // State
    initialized: false,
    data: {
        availableFilters: null,
        selectedIndex: 'veritrace_search_10000', // Default index
        currentFilters: {},
        searchResults: [],
        currentQuery: '',
        isLoading: false,
        currentMode: 'search', // 'search' or 'browse'
        currentPage: 1,
        totalPages: 0,
        sortField: 'filename',
        sortOrder: 'asc'
    },
    
    // Initialize
    init: function() {
        console.log('Initializing MetadataSearch');
        
        if (this.initialized) {
            console.log('MetadataSearch already initialized');
            return;
        }
        
        // Set up the UI structure
        this.setupUIStructure();
        
        // Set up event listeners
        this.setupEventListeners();
        
        // Load filters when initialized
        this.loadAvailableFilters();
        
        this.initialized = true;
    },
    
    // Set up the UI structure
    setupUIStructure: function() {
        const container = document.getElementById('metadata-search-section');
        
        if (!container) {
            console.error("Could not find metadata-search-section container");
            return;
        }
        
        // Create the interface with both search and browse modes
        container.innerHTML = this.getSearchPageHTML();
        console.log("Metadata search interface created successfully");
    },
    
    // Get the HTML for the search/browse page
    getSearchPageHTML: function() {
        return `
            <div class="metadata-search-container">
                <!-- Header -->
                <header class="text-center mb-4 mt-4">
                    <h1 class="display-5">Metadata Explorer</h1>
                    <p class="lead">Search and browse through all metadata records</p>
                </header>
                
                <!-- Mode Selector -->
                <div class="row mb-4">
                    <div class="col-md-12">
                        <div class="btn-group w-100" role="group" aria-label="Search Mode">
                            <button type="button" class="btn btn-outline-primary active" id="search-mode-btn" data-mode="search">
                                <i class="fa fa-search"></i> Search Mode
                            </button>
                            <button type="button" class="btn btn-outline-primary" id="browse-mode-btn" data-mode="browse">
                                <i class="fa fa-list"></i> Browse All Records
                            </button>
                        </div>
                    </div>
                </div>
                
                <!-- Search Section (shown in search mode) -->
                <div id="search-section">
                    <div class="row mb-4">
                        <div class="col-md-8">
                            <div class="input-group">
                                <input type="text" id="metadata-search-input" class="form-control" placeholder="Search across all metadata fields...">
                                <button class="btn btn-primary" type="button" id="metadata-search-btn">
                                    <i class="fa fa-search"></i> Search
                                </button>
                            </div>
                        </div>
                        <div class="col-md-4">
                            <button class="btn btn-outline-secondary" type="button" id="metadata-clear-btn">
                                <i class="fa fa-times"></i> Clear All
                            </button>
                        </div>
                    </div>
                    
                    <!-- Filters Row -->
                    <div class="row mb-4">
                        <div class="col-md-12">
                            <div class="card">
                                <div class="card-header">
                                    <h5 class="mb-0">Filters</h5>
                                </div>
                                <div class="card-body" id="metadata-filters-container">
                                    <div class="text-center py-3">
                                        <div class="spinner-border spinner-border-sm text-secondary" role="status">
                                            <span class="sr-only">Loading...</span>
                                        </div>
                                        <span class="ml-2">Loading available filters...</span>
                                    </div>
                                </div>
                            </div>
                        </div>
                    </div>
                </div>
                
                <!-- Browse Section (shown in browse mode) -->
                <div id="browse-section" style="display: none;">
                    <div class="row mb-4">
                        <div class="col-md-6">
                            <div class="form-group">
                                <label for="sort-field-select">Sort by:</label>
                                <select id="sort-field-select" class="form-control">
                                    <option value="filename">Filename</option>
                                    <option value="title">Title</option>
                                    <option value="author">Author</option>
                                    <option value="date">Date</option>
                                </select>
                            </div>
                        </div>
                        <div class="col-md-6">
                            <div class="form-group">
                                <label for="sort-order-select">Order:</label>
                                <select id="sort-order-select" class="form-control">
                                    <option value="asc">Ascending</option>
                                    <option value="desc">Descending</option>
                                </select>
                            </div>
                        </div>
                    </div>
                </div>
                
                <!-- Results Section -->
                <div class="row">
                    <div class="col-md-12">
                        <div class="card">
                            <div class="card-header d-flex justify-content-between align-items-center">
                                <h5 class="mb-0" id="results-title">Search Results</h5>
                                <span id="metadata-results-count" class="badge badge-primary">0 results</span>
                            </div>
                            <div class="card-body">
                                <div id="metadata-results-container">
                                    <div class="text-center py-5 text-muted">
                                        <i class="fa fa-search fa-3x mb-3"></i>
                                        <p>Enter search terms or switch to browse mode to see all records</p>
                                    </div>
                                </div>
                                
                                <!-- Pagination -->
                                <nav id="metadata-pagination" style="display: none;">
                                    <ul class="pagination justify-content-center">
                                        <!-- Pagination will be populated by JavaScript -->
                                    </ul>
                                </nav>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        `;
    },
    
    // Set up event listeners
    setupEventListeners: function() {
        // Mode switching
        document.addEventListener('click', (e) => {
            if (e.target.matches('#search-mode-btn, #browse-mode-btn')) {
                const mode = e.target.dataset.mode;
                this.switchMode(mode);
            }
        });
        
        // Search button
        document.addEventListener('click', (e) => {
            if (e.target.id === 'metadata-search-btn') {
                this.performSearch();
            }
        });
        
        // Enter key on search input
        document.addEventListener('keypress', (e) => {
            if (e.target.id === 'metadata-search-input' && e.key === 'Enter') {
                this.performSearch();
            }
        });
        
        // Clear button
        document.addEventListener('click', (e) => {
            if (e.target.id === 'metadata-clear-btn') {
                this.clearSearch();
            }
        });
        
        // Sort controls for browse mode
        document.addEventListener('change', (e) => {
            if (e.target.id === 'sort-field-select' || e.target.id === 'sort-order-select') {
                if (this.data.currentMode === 'browse') {
                    this.data.sortField = document.getElementById('sort-field-select').value;
                    this.data.sortOrder = document.getElementById('sort-order-select').value;
                    this.performBrowse(1); // Reset to page 1 when sorting changes
                }
            }
        });
        
        // Listen for section switches to initialize when our section becomes active
        document.addEventListener('click', (e) => {
            if (e.target.matches('.explore-section-btn[data-section="metadata-search"]')) {
                if (!this.data.availableFilters) {
                    this.loadAvailableFilters();
                }
            }
        });
    },
    
    // Switch between search and browse modes
    switchMode: function(mode) {
        this.data.currentMode = mode;
        
        // Update button states
        document.getElementById('search-mode-btn').classList.toggle('active', mode === 'search');
        document.getElementById('browse-mode-btn').classList.toggle('active', mode === 'browse');
        
        // Show/hide appropriate sections
        document.getElementById('search-section').style.display = mode === 'search' ? 'block' : 'none';
        document.getElementById('browse-section').style.display = mode === 'browse' ? 'block' : 'none';
        
        // Update results title
        document.getElementById('results-title').textContent = mode === 'search' ? 'Search Results' : 'All Records';
        
        // Clear current results and reset state
        this.clearResults();
        
        // If switching to browse mode, start browsing
        if (mode === 'browse') {
            this.performBrowse(1);
        }
    },
    
    // Perform browse operation
    performBrowse: function(page = 1) {
        this.data.currentPage = page;
        this.data.isLoading = true;
        
        // Show loading state
        this.showLoadingResults();
        
        // Build browse request
        const browseParams = new URLSearchParams({
            index: this.data.selectedIndex,
            page: page,
            size: 20,
            sort: this.data.sortField,
            order: this.data.sortOrder
        });
        
        console.log('Performing browse:', browseParams.toString());
        
        fetch(`/api/explore/metadata-browse?${browseParams.toString()}`)
        .then(response => response.json())
        .then(data => {
            this.data.isLoading = false;
            
            if (data.error) {
                throw new Error(data.error);
            }
            
            this.data.searchResults = data.hits || [];
            this.data.totalPages = data.total_pages || 0;
            this.renderResults(data);
        })
        .catch(error => {
            this.data.isLoading = false;
            console.error('Browse error:', error);
            this.showErrorResults(error.message);
        });
    },
    
    // Load available filter options
    loadAvailableFilters: function() {
        console.log('Loading available filters for metadata search');
        
        const container = document.getElementById('metadata-filters-container');
        if (!container) return;
        
        // Show loading state
        container.innerHTML = `
            <div class="text-center py-3">
                <div class="spinner-border spinner-border-sm text-secondary" role="status">
                    <span class="sr-only">Loading...</span>
                </div>
                <span class="ml-2">Loading available filters...</span>
            </div>
        `;
        
        const endpoint = '/api/explore/metadata-filters';
        
        fetch(endpoint + `?index=${this.data.selectedIndex}`)
            .then(response => response.json())
            .then(data => {
                if (data.error) {
                    throw new Error(data.error);
                }
                
                this.data.availableFilters = data;
                this.renderFilters();
            })
            .catch(error => {
                console.error('Error loading filters:', error);
                container.innerHTML = `
                    <div class="alert alert-warning">
                        <i class="fa fa-exclamation-triangle"></i>
                        Unable to load filters: ${error.message}
                    </div>
                `;
            });
    },
    
    // Render filter controls
    renderFilters: function() {
        const container = document.getElementById('metadata-filters-container');
        if (!container || !this.data.availableFilters) return;
        
        let filtersHTML = '<div class="row">';
        
        const filterConfig = {
            'languages': { label: 'Language', type: 'select' },
            'authors': { label: 'Author', type: 'text' }, // Too many for dropdown
            'year_range': { label: 'Year', type: 'date_range' }
        };
        
        // Add formats if available
        if (this.data.availableFilters.formats && this.data.availableFilters.formats.length > 0) {
            filterConfig['formats'] = { label: 'Format', type: 'select' };
        }
        
        let index = 0;
        Object.entries(filterConfig).forEach(([field, config]) => {
            if (index > 0 && index % 3 === 0) {
                filtersHTML += '</div><div class="row">';
            }
            
            const fieldData = this.data.availableFilters[field];
            if (fieldData) {
                filtersHTML += `
                    <div class="col-md-4 mb-3">
                        <label class="form-label"><strong>${config.label}</strong></label>
                        ${this.renderFilterControl(field, fieldData, config.type)}
                    </div>
                `;
                index++;
            }
        });
        
        filtersHTML += '</div>';
        container.innerHTML = filtersHTML;
    },
    
    // Render individual filter control
    renderFilterControl: function(field, fieldData, type) {
        if (type === 'date_range') {
            const min = fieldData.min || 1400;
            const max = fieldData.max || 2025;
            return `
                <div class="row">
                    <div class="col-6">
                        <input type="number" class="form-control form-control-sm metadata-filter" 
                               data-field="${field}" data-type="date_from" 
                               placeholder="From" min="${min}" max="${max}">
                    </div>
                    <div class="col-6">
                        <input type="number" class="form-control form-control-sm metadata-filter" 
                               data-field="${field}" data-type="date_to" 
                               placeholder="To" min="${min}" max="${max}">
                    </div>
                </div>
            `;
        } else if (type === 'select' && Array.isArray(fieldData) && fieldData.length <= 50) {
            let options = '<option value="">All</option>';
            fieldData.slice(0, 50).forEach(value => {
                options += `<option value="${this.escapeHtml(value)}">${this.escapeHtml(value)}</option>`;
            });
            
            return `
                <select class="form-control form-control-sm metadata-filter" data-field="${field}" data-type="terms">
                    ${options}
                </select>
            `;
        } else {
            return `
                <input type="text" class="form-control form-control-sm metadata-filter" 
                       data-field="${field}" data-type="text" placeholder="Search ${field}...">
            `;
        }
    },
    
    // Perform search
    performSearch: function() {
        const searchInput = document.getElementById('metadata-search-input');
        if (!searchInput) return;
        
        this.data.currentQuery = searchInput.value.trim();
        this.data.isLoading = true;
        
        // Collect current filters
        this.collectCurrentFilters();
        
        // Show loading state
        this.showLoadingResults();
        
        // Build search request
        const searchParams = new URLSearchParams({
            q: this.data.currentQuery,
            index: this.data.selectedIndex,
            page: 1,
            size: 20,
            sort: 'filename',
            order: 'asc'
        });
        
        // Add filters
        Object.entries(this.data.currentFilters).forEach(([field, filterObj]) => {
            if (typeof filterObj === 'object' && filterObj.date_from && filterObj.date_to) {
                const dateRange = `${filterObj.date_from}-${filterObj.date_to}`;
                searchParams.append('filter_date_range', dateRange);
            } else if (typeof filterObj === 'object' && (filterObj.date_from || filterObj.date_to)) {
                if (filterObj.date_from) {
                    searchParams.append('filter_date_range', filterObj.date_from);
                } else if (filterObj.date_to) {
                    searchParams.append('filter_date_range', filterObj.date_to);
                }
            } else {
                searchParams.append(`filter_${field}`, filterObj);
            }
        });
        
        console.log('Performing metadata search:', searchParams.toString());
        
        fetch(`/api/explore/metadata-search?${searchParams.toString()}`)
        .then(response => response.json())
        .then(data => {
            this.data.isLoading = false;
            
            if (data.error) {
                throw new Error(data.error);
            }
            
            this.data.searchResults = data.hits || [];
            this.data.totalPages = data.total_pages || 0;
            this.renderResults(data);
        })
        .catch(error => {
            this.data.isLoading = false;
            console.error('Search error:', error);
            this.showErrorResults(error.message);
        });
    },
    
    // Collect current filter values
    collectCurrentFilters: function() {
        this.data.currentFilters = {};
        
        document.querySelectorAll('.metadata-filter').forEach(input => {
            const field = input.dataset.field;
            const type = input.dataset.type;
            const value = input.value.trim();
            
            if (value) {
                if (!this.data.currentFilters[field]) {
                    this.data.currentFilters[field] = {};
                }
                
                if (type === 'date_from' || type === 'date_to') {
                    this.data.currentFilters[field][type] = value;
                } else if (type === 'terms' || type === 'text') {
                    this.data.currentFilters[field] = value;
                }
            }
        });
        
        console.log('Collected filters:', this.data.currentFilters);
    },
    
    // Show loading results
    showLoadingResults: function() {
        const container = document.getElementById('metadata-results-container');
        if (!container) return;
        
        container.innerHTML = `
            <div class="text-center py-5">
                <div class="spinner-border text-primary" role="status">
                    <span class="sr-only">Loading...</span>
                </div>
                <p class="mt-2">${this.data.currentMode === 'search' ? 'Searching' : 'Loading'} metadata...</p>
            </div>
        `;
    },
    
    // Show error results
    showErrorResults: function(message) {
        const container = document.getElementById('metadata-results-container');
        if (!container) return;
        
        container.innerHTML = `
            <div class="alert alert-danger">
                <i class="fa fa-exclamation-triangle"></i>
                ${this.data.currentMode === 'search' ? 'Search' : 'Browse'} failed: ${this.escapeHtml(message)}
            </div>
        `;
    },
    
    // Render search/browse results
    renderResults: function(data) {
        const container = document.getElementById('metadata-results-container');
        const countBadge = document.getElementById('metadata-results-count');
        
        if (!container) return;
        
        // Update count
        if (countBadge) {
            const countText = this.data.currentMode === 'search' ? 
                `${data.total || 0} results` : 
                `${data.total || 0} records (page ${data.page || 1} of ${data.total_pages || 1})`;
            countBadge.textContent = countText;
        }
        
        if (!data.hits || data.hits.length === 0) {
            const emptyMessage = this.data.currentMode === 'search' ? 
                'No results found for your search criteria' : 
                'No records found';
            container.innerHTML = `
                <div class="text-center py-5 text-muted">
                    <i class="fa fa-search fa-3x mb-3"></i>
                    <p>${emptyMessage}</p>
                </div>
            `;
            return;
        }
        
        // Build results table
        let resultsHTML = `
            <div class="table-responsive">
                <table class="table table-hover">
                    <thead class="table-light">
                        <tr>
                            <th>Filename</th>
                            <th>Title</th>
                            <th>Author</th>
                            <th>Date</th>
                            <th>Language</th>
                            ${this.data.currentMode === 'search' ? '<th>Relevance</th>' : ''}
                            <th>Actions</th>
                        </tr>
                    </thead>
                    <tbody>
        `;
        
        data.hits.forEach(record => {
            const filename = this.escapeHtml(record.filename || 'Unknown');
            const title = this.escapeHtml(record.title || 'Untitled');
            const author = this.escapeHtml(record.author || 'Unknown');
            const date = this.escapeHtml(record.date || 'Unknown');
            const language = this.escapeHtml(record.language || 'Unknown');
            const relevanceCell = this.data.currentMode === 'search' ? 
                `<td><span class="badge badge-info">${record.relative_score || 0}%</span></td>` : '';
            
            resultsHTML += `
                <tr>
                    <td><small><code>${filename}</code></small></td>
                    <td>${title}</td>
                    <td>${author}</td>
                    <td>${date}</td>
                    <td>${language}</td>
                    ${relevanceCell}
                    <td>
                        <button class="btn btn-sm btn-outline-primary view-record-btn" 
                                data-record='${JSON.stringify(record).replace(/'/g, "&apos;")}'>
                            <i class="fa fa-eye"></i> View
                        </button>
                    </td>
                </tr>
            `;
        });
        
        resultsHTML += `
                    </tbody>
                </table>
            </div>
        `;
        
        container.innerHTML = resultsHTML;
        
        // Add pagination if there are multiple pages
        if (this.data.totalPages > 1) {
            this.renderPagination(data);
        }
        
        // Add click handlers for view buttons
        document.querySelectorAll('.view-record-btn').forEach(btn => {
            btn.addEventListener('click', (e) => {
                const record = JSON.parse(e.target.closest('.view-record-btn').dataset.record);
                this.viewRecord(record);
            });
        });
    },
    
    // Render pagination
    renderPagination: function(data) {
        const paginationContainer = document.getElementById('metadata-pagination');
        if (!paginationContainer) return;
        
        const currentPage = data.page || this.data.currentPage || 1;
        const totalPages = data.total_pages || this.data.totalPages || 1;
        
        if (totalPages <= 1) {
            paginationContainer.style.display = 'none';
            return;
        }
        
        let paginationHTML = '';
        
        // Previous button
        if (currentPage > 1) {
            paginationHTML += `<li class="page-item"><a class="page-link" href="#" data-page="${currentPage - 1}">Previous</a></li>`;
        }
        
        // Page numbers (show max 5 pages around current)
        const startPage = Math.max(1, currentPage - 2);
        const endPage = Math.min(totalPages, currentPage + 2);
        
        for (let i = startPage; i <= endPage; i++) {
            const active = i === currentPage ? 'active' : '';
            paginationHTML += `<li class="page-item ${active}"><a class="page-link" href="#" data-page="${i}">${i}</a></li>`;
        }
        
        // Next button
        if (currentPage < totalPages) {
            paginationHTML += `<li class="page-item"><a class="page-link" href="#" data-page="${currentPage + 1}">Next</a></li>`;
        }
        
        paginationContainer.querySelector('.pagination').innerHTML = paginationHTML;
        paginationContainer.style.display = 'block';
        
        // Add pagination click handlers
        paginationContainer.querySelectorAll('.page-link').forEach(link => {
            link.addEventListener('click', (e) => {
                e.preventDefault();
                const page = parseInt(e.target.dataset.page);
                if (page && page !== currentPage) {
                    if (this.data.currentMode === 'search') {
                        this.searchWithPage(page);
                    } else {
                        this.performBrowse(page);
                    }
                }
            });
        });
    },
    
    // Search with specific page
    searchWithPage: function(page) {
        this.data.isLoading = true;
        this.showLoadingResults();
        
        const searchParams = new URLSearchParams({
            q: this.data.currentQuery,
            index: this.data.selectedIndex,
            page: page,
            size: 20,
            sort: 'filename',
            order: 'asc'
        });
        
        // Add current filters
        Object.entries(this.data.currentFilters).forEach(([field, filterObj]) => {
            if (typeof filterObj === 'object' && filterObj.date_from && filterObj.date_to) {
                const dateRange = `${filterObj.date_from}-${filterObj.date_to}`;
                searchParams.append('filter_date_range', dateRange);
            } else if (typeof filterObj === 'object' && (filterObj.date_from || filterObj.date_to)) {
                if (filterObj.date_from) {
                    searchParams.append('filter_date_range', filterObj.date_from);
                } else if (filterObj.date_to) {
                    searchParams.append('filter_date_range', filterObj.date_to);
                }
            } else {
                searchParams.append(`filter_${field}`, filterObj);
            }
        });
        
        fetch(`/api/explore/metadata-search?${searchParams.toString()}`)
        .then(response => response.json())
        .then(data => {
            this.data.isLoading = false;
            if (data.error) {
                throw new Error(data.error);
            }
            this.data.searchResults = data.hits || [];
            this.data.totalPages = data.total_pages || 0;
            this.renderResults(data);
        })
        .catch(error => {
            this.data.isLoading = false;
            console.error('Search error:', error);
            this.showErrorResults(error.message);
        });
    },
    
    // View detailed record (show in modal)
    viewRecord: function(record) {
        this.showRecordModal(record);
    },
    
    // Show record details in modal
    showRecordModal: function(record) {
        const modalHTML = `
            <div class="modal fade" id="recordModal" tabindex="-1">
                <div class="modal-dialog modal-lg">
                    <div class="modal-content">
                        <div class="modal-header">
                            <h5 class="modal-title">Record Details</h5>
                            <button type="button" class="btn-close" data-bs-dismiss="modal"></button>
                        </div>
                        <div class="modal-body">
                            <pre class="bg-light p-3" style="max-height: 400px; overflow-y: auto;">${JSON.stringify(record, null, 2)}</pre>
                        </div>
                        <div class="modal-footer">
                            <button type="button" class="btn btn-secondary" data-bs-dismiss="modal">Close</button>
                        </div>
                    </div>
                </div>
            </div>
        `;
        
        // Remove existing modal
        const existingModal = document.getElementById('recordModal');
        if (existingModal) {
            existingModal.remove();
        }
        
        // Add modal to page
        document.body.insertAdjacentHTML('beforeend', modalHTML);
        
        // Show modal
        const modal = new bootstrap.Modal(document.getElementById('recordModal'));
        modal.show();
    },
    
    // Clear search and results
    clearSearch: function() {
        // Clear search input
        const searchInput = document.getElementById('metadata-search-input');
        if (searchInput) {
            searchInput.value = '';
        }
        
        // Clear all filters
        document.querySelectorAll('.metadata-filter').forEach(input => {
            input.value = '';
        });
        
        this.clearResults();
    },
    
    // Clear just the results
    clearResults: function() {
        this.data.currentQuery = '';
        this.data.currentFilters = {};
        this.data.searchResults = [];
        this.data.currentPage = 1;
        this.data.totalPages = 0;
        
        const container = document.getElementById('metadata-results-container');
        const countBadge = document.getElementById('metadata-results-count');
        const paginationContainer = document.getElementById('metadata-pagination');
        
        if (container) {
            const modeText = this.data.currentMode === 'search' ? 
                'Enter search terms or apply filters to see results' : 
                'Use browse mode to see all records';
            container.innerHTML = `
                <div class="text-center py-5 text-muted">
                    <i class="fa fa-search fa-3x mb-3"></i>
                    <p>${modeText}</p>
                </div>
            `;
        }
        
        if (countBadge) {
            countBadge.textContent = '0 results';
        }
        
        if (paginationContainer) {
            paginationContainer.style.display = 'none';
        }
    },
    
    // Utility functions
    formatFieldName: function(field) {
        return field.replace(/[._]/g, ' ')
                   .replace(/\b\w/g, l => l.toUpperCase());
    },
    
    escapeHtml: function(text) {
        if (typeof text !== 'string') return text;
        const div = document.createElement('div');
        div.textContent = text;
        return div.innerHTML;
    }
};

// Make globally available
window.MetadataSearch = MetadataSearch;

// Export for ES6 modules
export { MetadataSearch };