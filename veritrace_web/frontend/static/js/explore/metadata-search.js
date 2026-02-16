/**
 * VERITRACE Metadata Search & Browse - Tabulator Edition
 * 
 * This module provides a modern table interface for searching and browsing metadata
 * using the Tabulator library for enhanced performance and user experience.
 */

// Metadata Search functionality using Tabulator
const MetadataSearch = {
    // State
    initialized: false,
    data: {
        selectedIndex: 'veritrace_basic_search', // Default index
        metadataTable: null,
        isTableInitialized: false
    },
    
    // Initialize
    init: function() {
        console.log('Initializing MetadataSearch with Tabulator');
        
        if (this.initialized) {
            console.log('MetadataSearch already initialized');
            return;
        }
        
        // Set up the UI structure
        this.setupUIStructure();
        
        // Set up event listeners
        this.setupEventListeners();
        
        // Initialize Tabulator table
        this.initializeTable();
        
        this.initialized = true;
    },
    
    // Set up the UI structure
    setupUIStructure: function() {
        const container = document.getElementById('metadata-search-section');
        
        if (!container) {
            console.error("Could not find metadata-search-section container");
            return;
        }
        
        // Create the simplified interface focused on Tabulator
        container.innerHTML = this.getTabulatorPageHTML();
        console.log("Tabulator metadata interface created successfully");
    },
    
    // Get the HTML for the Tabulator-based page
    getTabulatorPageHTML: function() {
        return `
            <div class="metadata-search-container">
                <!-- Header -->
                <div class="container-fluid">
                    <div class="row mb-3">
                        <div class="col-12">
                            <h3>🔍 Search Metadata Records</h3>
                            <p class="text-muted">Search and filter through 427K+ metadata records with advanced table features</p>
                        </div>
                    </div>
                    
                    <!-- Search and Filter Controls -->
                    <div class="row mb-3">
                        <div class="col-md-4">
                            <div class="input-group">
                                <span class="input-group-text"><i class="fas fa-search"></i></span>
                                <input type="text" id="metadata-global-search" class="form-control" placeholder="Search all fields...">
                            </div>
                        </div>
                        <div class="col-md-8 text-end">
                            <div class="btn-group" role="group">
                                <button type="button" class="btn btn-outline-secondary btn-sm" onclick="MetadataSearch.exportData('csv')">
                                    <i class="fas fa-file-csv"></i> Export CSV
                                </button>
                                <button type="button" class="btn btn-outline-secondary btn-sm" onclick="MetadataSearch.exportData('xlsx')">
                                    <i class="fas fa-file-excel"></i> Export Excel
                                </button>
                                <button type="button" class="btn btn-outline-secondary btn-sm" onclick="MetadataSearch.exportData('json')">
                                    <i class="fas fa-file-code"></i> Export JSON
                                </button>
                                <button type="button" class="btn btn-outline-info btn-sm" onclick="MetadataSearch.resetTable()">
                                    <i class="fas fa-refresh"></i> Reset
                                </button>
                            </div>
                        </div>
                    </div>

                    <!-- Quick Stats Row -->
                    <div class="row mb-3">
                        <div class="col-12">
                            <div class="alert alert-info" id="metadata-stats" style="display: none;">
                                <small id="metadata-stats-text">Loading...</small>
                            </div>
                        </div>
                    </div>
                    
                    <!-- Loading indicator -->
                    <div id="metadata-loading" class="text-center py-5" style="display: none;">
                        <div class="spinner-border text-primary" role="status">
                            <span class="visually-hidden">Loading...</span>
                        </div>
                        <p class="mt-2 text-muted">Loading metadata records...</p>
                    </div>

                    <!-- Error display -->
                    <div id="metadata-error" class="alert alert-danger" style="display: none;"></div>
                    
                    <!-- Tabulator Table Container -->
                    <div class="row">
                        <div class="col-12">
                            <div id="metadata-table-container" style="background: white; border-radius: 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.1);">
                                <!-- Tabulator will initialize here -->
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        `;
    },
    
    // Initialize Tabulator table - FIXED VERSION
    initializeTable: function() {
        if (this.data.isTableInitialized) {
            console.log('Table already initialized');
            return;
        }
        
        if (!window.Tabulator) {
            console.error('Tabulator library not loaded');
            this.showError('Tabulator library not available. Please check if the library is loaded.');
            return;
        }
        
        console.log('Initializing Tabulator metadata table...');
        
        // Show loading
        const loadingElement = document.getElementById('metadata-loading');
        if (loadingElement) loadingElement.style.display = 'block';
        
        // Load data from API
        fetch(`/api/explore/metadata-tabulator?index=${this.data.selectedIndex}&size=1000`)
        .then(response => {
            if (!response.ok) {
                throw new Error(`HTTP error! status: ${response.status}`);
            }
            return response.json();
        })
        .then(data => {
            console.log('Received metadata:', data);
            
            // Hide loading
            if (loadingElement) loadingElement.style.display = 'none';
            
            // Extract the data array
            const tableData = data.data || data.hits || [];
            console.log(`Processing ${tableData.length} records`);
            
            // Initialize Tabulator with the data
            this.data.metadataTable = new Tabulator("#metadata-table-container", {
                height: "600px",
                layout: "fitColumns",
                placeholder: "No data available",
                data: tableData,
                
                columns: [
                    {
                        title: "📄 Filename", 
                        field: "filename", 
                        sorter: "string",
                        headerFilter: true,
                        width: 220,
                        formatter: (cell) => {
                            const filename = cell.getValue() || '';
                            return `<a href="#" onclick="MetadataSearch.openDocument('${filename}')" class="text-primary text-decoration-none">
                                <i class="fas fa-file-alt me-1"></i>${filename}
                            </a>`;
                        }
                    },
                    {
                        title: "📖 Title", 
                        field: "title", 
                        sorter: "string",
                        headerFilter: true,
                        minWidth: 250,
                        formatter: (cell) => {
                            const title = cell.getValue() || '';
                            return title.length > 60 ? 
                                `<span title="${title}">${title.substring(0, 60)}...</span>` : 
                                title;
                        }
                    },
                    {
                        title: "👤 Author", 
                        field: "author", 
                        sorter: "string",
                        headerFilter: true,
                        width: 180
                    },
                    {
                        title: "📅 Date", 
                        field: "date", 
                        sorter: "string",
                        headerFilter: true,
                        width: 120,
                        hozAlign: "center"
                    },
                    {
                        title: "🌐 Language", 
                        field: "language", 
                        sorter: "string",
                        headerFilter: true,
                        width: 120,
                        hozAlign: "center"
                    },
                    {
                        title: "📊 Words", 
                        field: "word_count", 
                        sorter: "number",
                        width: 100,
                        hozAlign: "right",
                        formatter: (cell) => {
                            const count = cell.getValue();
                            return count ? count.toLocaleString() : '0';
                        }
                    }
                ],
                
                initialSort: [
                    {column: "filename", dir: "asc"}
                ]
            });
            
            this.data.isTableInitialized = true;
            
            // Setup global search after table is initialized
            this.setupGlobalSearch();
            
            // Update stats
            this.updateStats({total: data.total || tableData.length, data: tableData});
            
            console.log('Tabulator table initialized successfully with', tableData.length, 'records');
            
        })
        .catch(error => {
            console.error('Error loading data:', error);
            if (loadingElement) loadingElement.style.display = 'none';
            this.showError('Failed to load metadata: ' + error.message);
        });
    },
    
    // Setup global search functionality
    setupGlobalSearch: function() {
        const searchInput = document.getElementById('metadata-global-search');
        if (!searchInput || !this.data.metadataTable) return;
        
        let searchTimeout;
        
        searchInput.addEventListener('input', (e) => {
            clearTimeout(searchTimeout);
            searchTimeout = setTimeout(() => {
                const searchTerm = e.target.value;
                
                if (searchTerm.trim()) {
                    // Apply global search filter
                    this.data.metadataTable.setFilter([
                        {field: "filename", type: "like", value: searchTerm},
                        {field: "title", type: "like", value: searchTerm},
                        {field: "author", type: "like", value: searchTerm}
                    ], "or");
                } else {
                    this.data.metadataTable.clearFilter();
                }
            }, 300); // Debounce search
        });
    },
    
    // Set up event listeners
    setupEventListeners: function() {
        // Listen for index changes if needed
        document.addEventListener('change', (e) => {
            if (e.target.id === 'es-index-selector' && this.data.metadataTable) {
                this.data.selectedIndex = e.target.value;
                this.refreshTable();
            }
        });
    },
    
    // Refresh table with new index
    refreshTable: function() {
        if (!this.data.metadataTable) return;
        
        console.log('Refreshing table with index:', this.data.selectedIndex);
        
        // Show loading
        const loadingElement = document.getElementById('metadata-loading');
        if (loadingElement) loadingElement.style.display = 'block';
        
        // Load new data
        fetch(`/api/explore/metadata-tabulator?index=${this.data.selectedIndex}&size=1000`)
        .then(response => response.json())
        .then(data => {
            if (loadingElement) loadingElement.style.display = 'none';
            
            const tableData = data.data || data.hits || [];
            this.data.metadataTable.setData(tableData);
            this.updateStats({total: data.total || tableData.length, data: tableData});
            
            console.log('Table refreshed with', tableData.length, 'records');
        })
        .catch(error => {
            console.error('Error refreshing data:', error);
            if (loadingElement) loadingElement.style.display = 'none';
            this.showError('Failed to refresh data: ' + error.message);
        });
    },
    
    // Update stats display
    updateStats: function(response) {
        const statsDiv = document.getElementById('metadata-stats');
        const statsText = document.getElementById('metadata-stats-text');
        
        if (response && response.total !== undefined) {
            const total = response.total.toLocaleString();
            const showing = response.data ? response.data.length : 0;
            
            statsText.innerHTML = `
                <i class="fas fa-info-circle me-1"></i>
                Showing ${showing} of ${total} records
            `;
            statsDiv.style.display = 'block';
        }
    },
    
    // Export functions
    exportData: function(format) {
        if (!this.data.metadataTable) {
            this.showError('Table not initialized');
            return;
        }
        
        const timestamp = new Date().toISOString().split('T')[0];
        const filename = `metadata_export_${timestamp}`;
        
        switch(format) {
            case 'csv':
                this.data.metadataTable.download("csv", `${filename}.csv`);
                break;
            case 'xlsx':
                this.data.metadataTable.download("xlsx", `${filename}.xlsx`, {sheetName: "Metadata"});
                break;
            case 'json':
                this.data.metadataTable.download("json", `${filename}.json`);
                break;
            default:
                console.error('Unknown export format:', format);
        }
    },
    
    // Reset table to initial state
    resetTable: function() {
        if (!this.data.metadataTable) return;
        
        // Clear global search
        const searchInput = document.getElementById('metadata-global-search');
        if (searchInput) {
            searchInput.value = '';
        }
        
        // Clear all filters
        this.data.metadataTable.clearFilter();
        this.data.metadataTable.clearSort();
        
        // Reset to initial sort
        this.data.metadataTable.setSort("filename", "asc");
        
        console.log('Table reset to initial state');
    },
    
    // Function to open document (integrate with your existing viewer)
    openDocument: function(filename) {
        console.log('Opening document:', filename);
        // TODO: Integrate with your existing document opening logic
        // For now, show an alert
        alert(`Document opening feature - integrate with your viewer: ${filename}`);
    },
    
    // Show error message
    showError: function(message) {
        const errorElement = document.getElementById('metadata-error');
        if (errorElement) {
            errorElement.innerHTML = `
                <i class="fas fa-exclamation-triangle me-2"></i>
                ${message}
            `;
            errorElement.style.display = 'block';
        }
    },
    
    // Update selected index (called from parent when index changes)
    updateIndex: function(newIndex) {
        this.data.selectedIndex = newIndex;
        this.refreshTable();
    }
};

// Make globally available
window.MetadataSearch = MetadataSearch;

// Export for ES6 modules
export { MetadataSearch };