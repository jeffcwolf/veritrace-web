/**
 * VERITRACE ES Index Statistics
 * 
 * This module handles the display of Elasticsearch index statistics
 * and metadata explorer functionality
 */

const ESIndexStats = {
    // State
    data: {
        indexStats: null,
        fieldStats: null,
        mapping: null,
        sampleRecords: [],
        selectedRecord: null,
        currentIndex: 'index_explore' // Track the selected index
    },
    
    // Initialize
    init: function() {
        console.log("Initializing ESIndexStats module");
        
        // Get container elements
        const container = document.getElementById('metadata-explorer-section');
        
        if (!container) {
            console.error("Could not find metadata explorer container");
            return;
        }
        
        // Setup UI structure
        this.setupUIStructure();
        
        // Setup event listeners
        this.setupEventListeners();
        
        // Fetch initial data
        this.fetchData();
    },
    
    // Set up the UI structure
    setupUIStructure: function() {
        const container = document.getElementById('metadata-explorer-section');
        
        container.innerHTML = `
            <h3>Elasticsearch Metadata Explorer</h3>
            
            <div class="row mb-4">
                <div class="col-12">
                    <!-- Loading state -->
                    <div id="es-stats-loading" class="text-center py-5">
                        <div class="spinner-border text-primary" role="status">
                            <span class="sr-only">Loading...</span>
                        </div>
                        <p class="mt-2">Loading Elasticsearch index statistics...</p>
                    </div>
                    
                    <!-- Error state -->
                    <div id="es-stats-error" class="alert alert-danger" style="display: none;"></div>
                </div>
            </div>
            
            <div id="es-stats-content" style="display: none;">
                <!-- Tabs -->
                <ul class="nav nav-tabs mb-4">
                    <li class="nav-item">
                        <a class="nav-link active es-stats-tab" data-tab="overview" href="#">Index Overview</a>
                    </li>
                    <li class="nav-item">
                        <a class="nav-link es-stats-tab" data-tab="field-stats" href="#">Field Statistics</a>
                    </li>
                    <li class="nav-item">
                        <a class="nav-link es-stats-tab" data-tab="record-browser" href="#">Record Browser</a>
                    </li>
                </ul>
                
                <!-- Tab content -->
                <div id="es-overview-tab" class="es-tab-content">
                    <div class="row">
                        <div class="col-md-6 mb-4">
                            <div class="card h-100">
                                <div class="card-header">Index Information</div>
                                <div class="card-body" id="index-info-card">
                                    <p>Loading index information...</p>
                                </div>
                            </div>
                        </div>
                        <div class="col-md-6 mb-4">
                            <div class="card h-100">
                                <div class="card-header">Search & Indexing Statistics</div>
                                <div class="card-body" id="search-stats-card">
                                    <p>Loading search statistics...</p>
                                </div>
                            </div>
                        </div>
                    </div>
                </div>
                
                <div id="es-field-stats-tab" class="es-tab-content" style="display: none;">
                    <div class="row mb-4">
                        <div class="col-md-12">
                            <div class="card">
                                <div class="card-header">Field Value Distribution</div>
                                <div class="card-body">
                                    <div class="row" id="field-stats-container">
                                        <p>Loading field statistics...</p>
                                    </div>
                                </div>
                            </div>
                        </div>
                    </div>
                </div>
                
                <div id="es-record-browser-tab" class="es-tab-content" style="display: none;">
                    <div class="row mb-4">
                        <div class="col-md-4">
                            <div class="card h-100">
                                <div class="card-header">
                                    <div class="d-flex justify-content-between align-items-center">
                                        <span>Sample Records</span>
                                        <button id="loadMoreRecords" class="btn btn-sm btn-outline-primary">Load More</button>
                                    </div>
                                </div>
                                <div class="card-body" style="height: 75vh; overflow-y: auto;">
                                    <div class="list-group" id="record-list">
                                        <p>Loading sample records...</p>
                                    </div>
                                </div>
                            </div>
                        </div>
                        <div class="col-md-8">
                            <div class="card h-100">
                                <div class="card-header">Record Details</div>
                                <div class="card-body" style="height: 75vh; overflow-y: auto;">
                                    <div id="record-details">
                                        <p class="text-muted">Select a record to view details</p>
                                    </div>
                                </div>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        `;
    },
    
    // Set up event listeners
    setupEventListeners: function() {
        // Tab switching
        document.querySelectorAll('.es-stats-tab').forEach(tab => {
            tab.addEventListener('click', (e) => {
                e.preventDefault();
                const tabName = e.target.dataset.tab;
                this.switchTab(tabName);
            });
        });
        
        // Load more records button
        document.getElementById('loadMoreRecords')?.addEventListener('click', () => {
            this.loadMoreRecords();
        });
    },
    
    // Switch between tabs
    switchTab: function(tab) {
        // Update tab UI
        document.querySelectorAll('.es-stats-tab').forEach(el => {
            el.classList.remove('active');
        });
        document.querySelector(`.es-stats-tab[data-tab="${tab}"]`)?.classList.add('active');
        
        // Show appropriate content
        document.querySelectorAll('.es-tab-content').forEach(el => {
            el.style.display = 'none';
        });
        document.getElementById(`es-${tab}-tab`).style.display = 'block';
    },
    
    // Fetch all needed data
    fetchData: function() {
        this.showLoading(true);
        
        // Get the selected index
        const selectedIndex = this.data.currentIndex;
        
        // Fetch all data in parallel
        Promise.all([
            fetch(`/api/explore/es-index-stats?index=${selectedIndex}`).then(response => {
                if (!response.ok) throw new Error('Failed to fetch index stats');
                return response.json();
            }),
            fetch(`/api/explore/es-fields-stats?index=${selectedIndex}`).then(response => {
                if (!response.ok) throw new Error('Failed to fetch field stats');
                return response.json();
            }),
            fetch(`/api/explore/es-index-mapping?index=${selectedIndex}`).then(response => {
                if (!response.ok) throw new Error('Failed to fetch index mapping');
                return response.json();
            }),
            fetch(`/api/explore/es-sample-records?index=${selectedIndex}`).then(response => {
                if (!response.ok) throw new Error('Failed to fetch sample records');
                return response.json();
            })
        ])
        .then(([indexStats, fieldStats, mapping, sampleRecords]) => {
            // Store the fetched data
            this.data.indexStats = indexStats;
            this.data.fieldStats = fieldStats;
            this.data.mapping = mapping;
            this.data.sampleRecords = sampleRecords;
            
            // Render the content
            this.renderContent();
            
            // Hide loading
            this.showLoading(false);
        })
        .catch(error => {
            console.error('Error fetching ES stats data:', error);
            this.showError(error.message);
        });
    },
    
    // Show/hide loading state
    showLoading: function(isLoading) {
        const loadingEl = document.getElementById('es-stats-loading');
        const contentEl = document.getElementById('es-stats-content');
        const errorEl = document.getElementById('es-stats-error');
        
        if (!loadingEl || !contentEl || !errorEl) {
            return;
        }
        
        loadingEl.style.display = isLoading ? 'block' : 'none';
        contentEl.style.display = isLoading ? 'none' : 'block';
        errorEl.style.display = 'none';
    },
    
    // Show error message
    showError: function(message) {
        const errorEl = document.getElementById('es-stats-error');
        const loadingEl = document.getElementById('es-stats-loading');
        
        if (!errorEl || !loadingEl) {
            return;
        }
        
        errorEl.textContent = `Error: ${message}`;
        errorEl.style.display = 'block';
        loadingEl.style.display = 'none';
    },
    
    // Render all content
    renderContent: function() {
        this.renderIndexInfo();
        this.renderFieldStats();
        this.renderRecordList();
    },
    
    // Render index information
    renderIndexInfo: function() {
        const stats = this.data.indexStats;
        if (!stats) return;
        
        const indexInfoEl = document.getElementById('index-info-card');
        const searchStatsEl = document.getElementById('search-stats-card');
        
        if (!indexInfoEl || !searchStatsEl) return;
        
        // Get language names if available for display
        let languageNames = '';
        if (this.data.fieldStats && this.data.fieldStats['Primary Language']) {
            const languages = this.data.fieldStats['Primary Language'].map(lang => lang.value).join(', ');
            if (languages) {
                languageNames = ` (${languages})`;
            }
        }
        
        // Convert storage size to GB if it's large enough
        let storageSize = stats.store_size_human || 'Unknown';
        if (stats.store_size_mb && stats.store_size_mb > 1000) {
            const sizeGB = (stats.store_size_mb / 1024).toFixed(2);
            storageSize = `${sizeGB} GB`;
        }
        
        // Format index info with the new structure
        indexInfoEl.innerHTML = `
            <h5 class="card-title">${stats.index_name || 'Elasticsearch Index'}</h5>
            <ul class="list-group list-group-flush">
                <li class="list-group-item d-flex justify-content-between align-items-center">
                    Total Unique Files
                    <span class="badge bg-primary rounded-pill">${(stats.unique_files || 0).toLocaleString()}</span>
                </li>
                <li class="list-group-item d-flex justify-content-between align-items-center">
                    Total Document Segments
                    <span class="badge bg-info rounded-pill">${(stats.doc_count || 0).toLocaleString()}</span>
                </li>
                <li class="list-group-item d-flex justify-content-between align-items-center">
                    Storage Size
                    <span>${storageSize}</span>
                </li>
                <li class="list-group-item d-flex justify-content-between align-items-center">
                    Unique Languages
                    <span>${stats.unique_languages || 0}${languageNames}</span>
                </li>
                <li class="list-group-item d-flex justify-content-between align-items-center">
                    Elasticsearch Version
                    <span>${stats.version || 'Unknown'}</span>
                </li>
            </ul>
        `;
        
        // Format search stats with the new structure
        searchStatsEl.innerHTML = `
            <ul class="list-group list-group-flush">
                <li class="list-group-item d-flex justify-content-between align-items-center">
                    Total Search Queries
                    <span class="badge bg-info rounded-pill">${(stats.search_stats?.query_total || 0).toLocaleString()}</span>
                </li>
                <li class="list-group-item d-flex justify-content-between align-items-center">
                    Average Query Time
                    <span>${stats.search_stats?.query_total > 0 ? 
                        ((stats.search_stats.query_time_ms / stats.search_stats.query_total) || 0).toFixed(2) : 0} ms</span>
                </li>
                <li class="list-group-item d-flex justify-content-between align-items-center">
                    Total Indexing Operations
                    <span>${(stats.indexing_operations || 0).toLocaleString()}</span>
                </li>
                <li class="list-group-item d-flex justify-content-between align-items-center">
                    Total Indexed Documents
                    <span>${(stats.indexing_stats?.index_total || 0).toLocaleString()}</span>
                </li>
                <li class="list-group-item d-flex justify-content-between align-items-center">
                    Total Deleted Documents
                    <span>${(stats.docs?.deleted || 0).toLocaleString()}</span>
                </li>
                <li class="list-group-item d-flex justify-content-between align-items-center">
                    Cluster Name
                    <span>${stats.cluster_name || 'Unknown'}</span>
                </li>
            </ul>
        `;
    },
    
    // Render field statistics
    renderFieldStats: function() {
        const fieldStats = this.data.fieldStats;
        if (!fieldStats) return;
        
        const container = document.getElementById('field-stats-container');
        if (!container) return;
        
        let html = '';
        
        // Create a card for each field with stats
        Object.entries(fieldStats).forEach(([field, values], index) => {
            if (values.length === 0) return;
            
            // Determine chart type based on field and data
            const chartType = this.getChartTypeForField(field, values);
            
            html += `
                <div class="col-md-6 mb-4">
                    <div class="card h-100">
                        <div class="card-header d-flex justify-content-between align-items-center">
                            <span>${field.replace('_', ' ')}</span>
                            <div class="btn-group btn-group-sm" role="group">
                                <button type="button" class="btn btn-outline-secondary chart-type-btn" 
                                        data-field="${field}" data-type="bar" ${chartType === 'bar' ? 'disabled' : ''}>Bar</button>
                                <button type="button" class="btn btn-outline-secondary chart-type-btn" 
                                        data-field="${field}" data-type="pie" ${chartType === 'pie' ? 'disabled' : ''}>Pie</button>
                                <button type="button" class="btn btn-outline-secondary chart-type-btn" 
                                        data-field="${field}" data-type="polar" ${chartType === 'polar' ? 'disabled' : ''}>Polar</button>
                            </div>
                        </div>
                        <div class="card-body">
                            <canvas id="chart-${field}" width="400" height="300"></canvas>
                        </div>
                    </div>
                </div>
            `;
        });
        
        container.innerHTML = html;
        
        // Now create the charts
        Object.entries(fieldStats).forEach(([field, values]) => {
            if (values.length === 0) return;
            
            const canvas = document.getElementById(`chart-${field}`);
            if (!canvas) return;
            
            // Sort values by count in descending order
            values.sort((a, b) => b.count - a.count);
            
            // Take top values for visualization (more for pie, fewer for bar)
            const chartType = this.getChartTypeForField(field, values);
            const maxItems = chartType === 'pie' ? 7 : 10;
            let topValues = values.slice(0, maxItems);
            
            // If there are more values, add an "Other" category for pie charts
            let otherCount = 0;
            if (chartType === 'pie' && values.length > maxItems) {
                for (let i = maxItems; i < values.length; i++) {
                    otherCount += values[i].count;
                }
                if (otherCount > 0) {
                    topValues.push({ value: 'Other', count: otherCount });
                }
            }
            
            // Prepare data for Chart.js
            const labels = topValues.map(item => item.value || 'Unknown');
            const counts = topValues.map(item => item.count);
            
            // Generate colors - use a consistent palette for fields
            const colors = this.generateColorsForField(field, labels.length);
            
            // Create appropriate chart type
            this.createChart(canvas, chartType, labels, counts, colors, field);
            
            // Add event listeners to chart type buttons
            document.querySelectorAll(`.chart-type-btn[data-field="${field}"]`).forEach(btn => {
                btn.addEventListener('click', () => {
                    const newType = btn.getAttribute('data-type');
                    // Disable current button, enable others
                    document.querySelectorAll(`.chart-type-btn[data-field="${field}"]`).forEach(b => {
                        b.disabled = b === btn;
                    });
                    // Recreate chart with new type
                    this.createChart(canvas, newType, labels, counts, colors, field);
                });
            });
        });
    },
    
    // Helper function to determine the best chart type for a field
    getChartTypeForField: function(field, values) {
        // Use different chart types based on the field and data characteristics
        if (field.includes('Language') || field.includes('Format')) {
            return 'pie';
        } else if (field.includes('Publication Place') || field.includes('OCR Quality')) {
            return 'polar';
        } else {
            return 'bar';
        }
    },
    
    updateIndexNameDisplay: function(indexName) {
        // Find elements that should show the index name
        const titleElement = document.querySelector('#metadata-explorer-section h3');
        if (titleElement) {
            const displayName = indexName === 'index_explore' ? 'Primary Search Index' : 'Basic Full Search Index';
            titleElement.innerHTML = `Elasticsearch Metadata Explorer <small class="text-muted">(${displayName})</small>`;
        }
    },
        
    // Helper function to generate colors for a field
    generateColorsForField: function(field, count) {
        // Generate colors with different hues based on the field type
        let hueStart = 0;
        
        if (field.includes('Language')) {
            hueStart = 200; // Blue range
        } else if (field.includes('Format')) {
            hueStart = 120; // Green range
        } else if (field.includes('Publication')) {
            hueStart = 300; // Purple range
        } else if (field.includes('OCR')) {
            hueStart = 0; // Red range
        } else if (field.includes('Author')) {
            hueStart = 45; // Orange/Yellow range
        } else {
            hueStart = 180; // Teal range
        }
        
        return Array.from({ length: count }, (_, i) => {
            const hue = (hueStart + i * (360 / count)) % 360;
            return `hsl(${hue}, 70%, 60%)`;
        });
    },
    
    // Create a chart with the specified type
    createChart: function(canvas, type, labels, data, colors, title) {
        // Destroy existing chart if it exists
        if (canvas.chart) {
            canvas.chart.destroy();
        }
        
        // Create configuration based on chart type
        let config = {
            type: type === 'polar' ? 'polarArea' : type,
            data: {
                labels: labels,
                datasets: [{
                    label: title,
                    data: data,
                    backgroundColor: colors,
                    borderWidth: 1
                }]
            },
            options: {
                responsive: true,
                plugins: {
                    legend: {
                        display: type !== 'bar',
                        position: 'right'
                    },
                    title: {
                        display: false
                    },
                    tooltip: {
                        callbacks: {
                            label: function(context) {
                                const label = context.label || '';
                                const value = context.raw || 0;
                                const total = context.dataset.data.reduce((a, b) => a + b, 0);
                                const percentage = Math.round((value / total) * 100);
                                return `${label}: ${value.toLocaleString()} (${percentage}%)`;
                            }
                        }
                    }
                }
            }
        };
        
        // Add specific configurations based on chart type
        if (type === 'bar') {
            config.options.indexAxis = labels.length > 7 ? 'y' : 'x'; // Horizontal bar for many items
            config.options.scales = {
                y: {
                    beginAtZero: true
                }
            };
        } else if (type === 'polar') {
            config.options.scales = {
                r: {
                    ticks: {
                        backdropColor: 'rgba(255, 255, 255, 0.75)'
                    }
                }
            };
        }
        
        // Create the chart
        canvas.chart = new Chart(canvas, config);
    },
    
    // Render list of sample records
    renderRecordList: function() {
        const records = this.data.sampleRecords;
        if (!records) return;
        
        const listContainer = document.getElementById('record-list');
        if (!listContainer) return;
        
        let html = '';
        
        records.forEach((record, index) => {
            // Get author from appropriate location
            const author = record.bib_metadata?.authors?.[0]?.name || 
                        record.author || 
                        'Unknown author';
            
            // Get title from appropriate location, limit to 50 chars
            const fullTitle = record.bib_metadata?.titles?.[0]?.text || 
                            record.title || 
                            record.filename || 
                            `Document ${index + 1}`;
            const title = fullTitle.length > 50 ? fullTitle.substring(0, 50) + '...' : fullTitle;
            
            // Get date from appropriate location
            const date = record.bib_metadata?.date || 
                        record.publication_year || 
                        'Unknown date';
            
            // Get filename
            const filename = record.filename || record.file_path || '';
            
            html += `
                <a href="#" class="list-group-item list-group-item-action" data-index="${index}">
                    <div class="d-flex w-100 justify-content-between">
                        <h6 class="mb-1">${author}</h6>
                        <small>${record.source || ''}</small>
                    </div>
                    <p class="mb-1 fw-bold text-truncate">${title}</p>
                    <div class="d-flex justify-content-between">
                        <small class="text-muted">${date}</small>
                        <small class="text-muted">${filename}</small>
                    </div>
                </a>
            `;
        });
        
        listContainer.innerHTML = html;
        
        // Add click event listeners to record items
        document.querySelectorAll('#record-list .list-group-item').forEach(item => {
            item.addEventListener('click', (e) => {
                e.preventDefault();
                
                // Remove active class from all items
                document.querySelectorAll('#record-list .list-group-item').forEach(el => {
                    el.classList.remove('active');
                });
                
                // Add active class to clicked item
                item.classList.add('active');
                
                // Display the record details
                const index = parseInt(item.dataset.index);
                this.displayRecordDetails(records[index]);
            });
        });
    },
    
    changeIndex: function(indexName) {
        if (this.data.currentIndex !== indexName) {
            this.data.currentIndex = indexName;
            this.fetchData();
        }
    },
    
    // Display details for a selected record
    displayRecordDetails: function(record) {
        this.data.selectedRecord = record;
        
        const detailsContainer = document.getElementById('record-details');
        if (!detailsContainer) return;
        
        try {
            // Create a formatted display of the record
            let html = `
                <div class="record-details-container">
                    <h5>${record.title || record.bib_metadata?.titles?.[0]?.text || record.filename || 'Untitled Document'}</h5>
                    
                    <!-- Basic Information -->
                    <div class="metadata-section mb-4">
                        <h6 class="border-bottom pb-2">Basic Information</h6>
                        <div class="row">
                            <div class="col-md-4 fw-bold">Document ID</div>
                            <div class="col-md-8">${record.doc_id || 'N/A'}</div>
                        </div>
                        <div class="row">
                            <div class="col-md-4 fw-bold">Filename</div>
                            <div class="col-md-8">${record.filename || 'N/A'}</div>
                        </div>
                        <div class="row">
                            <div class="col-md-4 fw-bold">File Path</div>
                            <div class="col-md-8">${record.file_path || record.path || 'N/A'}</div>
                        </div>
                    </div>
            `;

            // Bibliographic Metadata Section
            const bibMetadata = record.bib_metadata || {};
            html += `
                <div class="metadata-section mb-4">
                    <h6 class="border-bottom pb-2">Bibliographic Metadata</h6>
                    
                    <!-- Titles -->
                    ${this.formatNestedList(bibMetadata.titles, 'Title', 'text')}
                    
                    <!-- Authors -->
                    ${this.formatNestedList(bibMetadata.authors, 'Author', 'name')}
                    
                    <!-- Printers -->
                    ${this.formatNestedList(bibMetadata.printers, 'Printer', 'name')}
                    
                    <!-- Publication Info -->
                    <div class="row">
                        <div class="col-md-4 fw-bold">Publication Place</div>
                        <div class="col-md-8">${bibMetadata.pub_place || 'N/A'}</div>
                    </div>
                    <div class="row">
                        <div class="col-md-4 fw-bold">Date</div>
                        <div class="col-md-8">${bibMetadata.date || 'N/A'}</div>
                    </div>
                    <div class="row">
                        <div class="col-md-4 fw-bold">Format</div>
                        <div class="col-md-8">${bibMetadata.format || 'N/A'}</div>
                    </div>
                    
                    <!-- Languages -->
                    ${this.formatNestedList(bibMetadata.languages, 'Language', 'text')}
                    
                    <!-- Subjects -->
                    ${this.formatNestedList(bibMetadata.subjects, 'Subject', 'text')}
                </div>
            `;

            // Enhanced Language Metadata Section
            const langMetadata = record.language_metadata || {};
            if (Object.keys(langMetadata).length > 0) {
                html += `
                    <div class="metadata-section mb-4">
                        <h6 class="border-bottom pb-2">Language Information</h6>
                        
                        <!-- Basic language info -->
                        <div class="row">
                            <div class="col-md-4 fw-bold">Primary Language</div>
                            <div class="col-md-8">
                                ${langMetadata.primary_language || 'N/A'}
                                ${langMetadata.primary_language_iso639_1 ? 
                                    `<small class="text-muted">(${langMetadata.primary_language_iso639_1}, ${langMetadata.primary_language_iso639_2})</small>` : ''}
                                ${langMetadata.primary_language_percentage ? 
                                    `<small class="text-muted">${langMetadata.primary_language_percentage}</small>` : ''}
                            </div>
                        </div>
                        <div class="row">
                            <div class="col-md-4 fw-bold">Language Confidence</div>
                            <div class="col-md-8">${langMetadata.language_confidence ? 
                                (langMetadata.language_confidence * 100).toFixed(1) + '%' : 'N/A'}</div>
                        </div>
                        <div class="row">
                            <div class="col-md-4 fw-bold">Multilingual Content</div>
                            <div class="col-md-8">
                                ${langMetadata.multilingual_content ? 'Yes' : 'No'}
                                ${langMetadata.multilingual_classification ? 
                                    `<small class="text-muted">(${langMetadata.multilingual_classification.replace(/_/g, ' ')})</small>` : ''}
                            </div>
                        </div>
                        
                        <!-- Secondary language if available -->
                        ${langMetadata.secondary_language ? `
                            <div class="row">
                                <div class="col-md-4 fw-bold">Secondary Language</div>
                                <div class="col-md-8">
                                    ${langMetadata.secondary_language}
                                    ${langMetadata.secondary_language_iso639_1 ? 
                                        `<small class="text-muted">(${langMetadata.secondary_language_iso639_1}, ${langMetadata.secondary_language_iso639_2})</small>` : ''}
                                    ${langMetadata.secondary_language_percentage ? 
                                        `<small class="text-muted">${langMetadata.secondary_language_percentage}</small>` : ''}
                                </div>
                            </div>
                            <div class="row">
                                <div class="col-md-4 fw-bold">Secondary Language Confidence</div>
                                <div class="col-md-8">${langMetadata.secondary_language_confidence ? 
                                    (langMetadata.secondary_language_confidence * 100).toFixed(1) + '%' : 'N/A'}</div>
                            </div>
                        ` : ''}
                        
                        <!-- Additional languages if available -->
                        ${langMetadata.additional_languages && langMetadata.additional_languages.length > 0 ? `
                            <div class="row mt-2">
                                <div class="col-12">
                                    <h7 class="fw-bold">Additional Languages</h7>
                                    <table class="table table-sm table-bordered mt-2">
                                        <thead class="table-light">
                                            <tr>
                                                <th>Language</th>
                                                <th>Code</th>
                                                <th>Percentage</th>
                                                <th>Confidence</th>
                                                <th>Segments</th>
                                            </tr>
                                        </thead>
                                        <tbody>
                                            ${langMetadata.additional_languages.map(lang => `
                                                <tr>
                                                    <td>${lang.language}</td>
                                                    <td>${lang.iso639_1}</td>
                                                    <td>${lang.percentage || 'N/A'}</td>
                                                    <td>${lang.confidence ? (lang.confidence * 100).toFixed(1) + '%' : 'N/A'}</td>
                                                    <td>${lang.segments || 'N/A'}</td>
                                                </tr>
                                            `).join('')}
                                        </tbody>
                                    </table>
                                </div>
                            </div>
                        ` : ''}
                        
                        <!-- Language distribution if available -->
                        ${langMetadata.language_distribution ? `
                            <div class="row mt-3">
                                <div class="col-12">
                                    <h7 class="fw-bold">Detailed Language Distribution</h7>
                                    <table class="table table-sm table-bordered mt-2">
                                        <thead class="table-light">
                                            <tr>
                                                <th>Language</th>
                                                <th>Code</th>
                                                <th>Percentage</th>
                                                <th>Confidence</th>
                                                <th>Quality</th>
                                                <th>Segments</th>
                                            </tr>
                                        </thead>
                                        <tbody>
                                            ${Object.entries(langMetadata.language_distribution).map(([lang, data]) => `
                                                <tr>
                                                    <td>${lang}</td>
                                                    <td>${data.iso639_1}</td>
                                                    <td>${data.percentage || 'N/A'}</td>
                                                    <td>${data.avg_confidence ? (data.avg_confidence * 100).toFixed(1) + '%' : 'N/A'}</td>
                                                    <td>${data.avg_quality ? (data.avg_quality * 100).toFixed(1) + '%' : 'N/A'}</td>
                                                    <td>${data.segment_count || 'N/A'}</td>
                                                </tr>
                                            `).join('')}
                                        </tbody>
                                    </table>
                                </div>
                            </div>
                        ` : ''}
                    </div>
                `;
            }

            // Enhanced OCR Metadata Section
            const ocrMetadata = record.ocr_metadata || {};
            if (Object.keys(ocrMetadata).length > 0) {
                html += `
                    <div class="metadata-section mb-4">
                        <h6 class="border-bottom pb-2">OCR Information</h6>
                        <div class="row">
                            <div class="col-md-4 fw-bold">Quality Category</div>
                            <div class="col-md-8">
                                ${ocrMetadata.quality_category ? 
                                    `<span class="badge bg-${this.getQualityColor(ocrMetadata.quality_category)}">${ocrMetadata.quality_category}</span>` 
                                    : 'N/A'}
                            </div>
                        </div>
                        <div class="row">
                            <div class="col-md-4 fw-bold">Average Score</div>
                            <div class="col-md-8">${ocrMetadata.avg_score ? ocrMetadata.avg_score : 'N/A'}</div>
                        </div>
                        <div class="row">
                            <div class="col-md-4 fw-bold">Weighted Score</div>
                            <div class="col-md-8">${ocrMetadata.weighted_score ? ocrMetadata.weighted_score : 'N/A'}</div>
                        </div>
                        <div class="row">
                            <div class="col-md-4 fw-bold">Dominant Language</div>
                            <div class="col-md-8">${ocrMetadata.dominant_language_name || ocrMetadata.dominant_language || 'N/A'}</div>
                        </div>
                        <div class="row">
                            <div class="col-md-4 fw-bold">Page Count</div>
                            <div class="col-md-8">${ocrMetadata.page_count ? ocrMetadata.page_count.toLocaleString() : 'N/A'}</div>
                        </div>
                        <div class="row">
                            <div class="col-md-4 fw-bold">Language Analysis Used</div>
                            <div class="col-md-8">${ocrMetadata.language_analysis_used ? 'Yes' : 'No'}</div>
                        </div>
                        
                        <!-- Quality counts if available -->
                        ${ocrMetadata.quality_counts ? `
                            <div class="row mt-3">
                                <div class="col-12">
                                    <h7 class="fw-bold">Quality Distribution</h7>
                                    <div class="mt-2">
                                        <div class="progress" style="height: 25px;">
                                            ${this.createQualityBar(ocrMetadata.quality_counts, ocrMetadata.page_count)}
                                        </div>
                                        <div class="d-flex justify-content-between mt-1 small">
                                            ${Object.entries(ocrMetadata.quality_counts).map(([quality, count]) => `
                                                <div>
                                                    <span class="badge bg-${this.getQualityColor(quality)}">${quality}</span>
                                                    <span>${count} pages</span>
                                                </div>
                                            `).join('')}
                                        </div>
                                    </div>
                                </div>
                            </div>
                        ` : ''}
                    </div>
                `;
            }

            // Document Statistics
            html += `
                <div class="metadata-section mb-4">
                    <h6 class="border-bottom pb-2">Document Statistics</h6>
                    <div class="row">
                        <div class="col-md-4 fw-bold">Character Length</div>
                        <div class="col-md-8">${record.char_length ? record.char_length.toLocaleString() : 'N/A'}</div>
                    </div>
                    <div class="row">
                        <div class="col-md-4 fw-bold">Page Count</div>
                        <div class="col-md-8">${record.page_count || 'N/A'}</div>
                    </div>
                    <div class="row">
                        <div class="col-md-4 fw-bold">Segment Type</div>
                        <div class="col-md-8">${record.segment_type || 'N/A'}</div>
                    </div>
                </div>
            `;

            // Add a section for text preview if available
            if (record.text) {
                const textPreview = record.text.length > 500 ? record.text.substring(0, 500) + '...' : record.text;
                html += `
                    <div class="metadata-section mb-4">
                        <h6 class="border-bottom pb-2">Text Preview</h6>
                        <div class="card">
                            <div class="card-body">
                                <p>${textPreview}</p>
                            </div>
                        </div>
                    </div>
                `;
            }

            // Add a button to view raw metadata
            html += `
                <div class="mt-4">
                    <button class="btn btn-sm btn-outline-secondary" type="button" 
                            data-bs-toggle="collapse" data-bs-target="#rawMetadata" 
                            aria-expanded="false" aria-controls="rawMetadata">
                        View Raw Metadata
                    </button>
                    <div class="collapse mt-2" id="rawMetadata">
                        <div class="card card-body">
                            <pre class="mb-0"><code>${JSON.stringify(record, null, 2)}</code></pre>
                        </div>
                    </div>
                </div>
            `;
            
            detailsContainer.innerHTML = html;
        } catch (error) {
            console.error("Error displaying record details:", error);
            detailsContainer.innerHTML = `
                <div class="alert alert-danger">
                    <p>Error displaying record details: ${error.message}</p>
                    <p>Please try selecting another record.</p>
                </div>
                <div class="mt-4">
                    <button class="btn btn-sm btn-outline-secondary" type="button" 
                            data-bs-toggle="collapse" data-bs-target="#rawMetadata" 
                            aria-expanded="false" aria-controls="rawMetadata">
                        View Raw Metadata
                    </button>
                    <div class="collapse mt-2" id="rawMetadata">
                        <div class="card card-body">
                            <pre class="mb-0"><code>${JSON.stringify(record, null, 2)}</code></pre>
                        </div>
                    </div>
                </div>
            `;
        }
    },

    // Helper function to format nested arrays of objects
    formatNestedList: function(items, label, textField) {
        if (!items || items.length === 0) {
            return `
                <div class="row">
                    <div class="col-md-4 fw-bold">${label}</div>
                    <div class="col-md-8">N/A</div>
                </div>
            `;
        }
        
        // Handle both array and single object cases
        const itemArray = Array.isArray(items) ? items : [items];
        
        return `
            <div class="row">
                <div class="col-md-4 fw-bold">${label}</div>
                <div class="col-md-8">
                    <ul class="list-unstyled mb-0">
                        ${itemArray.map(item => {
                            // Handle different property structures
                            const text = typeof item === 'object' ? 
                                (item[textField] || 'Unnamed') : item;
                            // Handle additional properties if present
                            const source = typeof item === 'object' && item.source ? 
                                ` <small class="text-muted">(${item.source})</small>` : '';
                            const role = typeof item === 'object' && item.role ? 
                                ` <small class="text-muted">${item.role}</small>` : '';
                            return `<li>${text}${source}${role}</li>`;
                        }).join('')}
                    </ul>
                </div>
            </div>
        `;
    },

    // Helper function to get color for OCR quality
    getQualityColor: function(quality) {
        switch(quality?.toLowerCase()) {
            case 'excellent': return 'success';
            case 'good': return 'info';
            case 'medium': return 'warning';
            case 'poor': return 'danger';
            case 'not_assessable':
            case 'not assessable': return 'secondary';
            default: return 'secondary';
        }
    },

    // Helper function to create a quality distribution bar
    createQualityBar: function(qualityCounts, totalPages) {
        if (!qualityCounts || !totalPages || totalPages === 0) {
            return '';
        }
        
        const qualities = {
            'excellent': { color: 'success', count: qualityCounts.excellent || 0 },
            'good': { color: 'info', count: qualityCounts.good || 0 },
            'medium': { color: 'warning', count: qualityCounts.medium || 0 },
            'poor': { color: 'danger', count: qualityCounts.poor || 0 },
            'not_assessable': { color: 'secondary', count: qualityCounts.not_assessable || 0 }
        };
        
        let html = '';
        
        Object.entries(qualities).forEach(([quality, data]) => {
            if (data.count > 0) {
                const percentage = (data.count / totalPages * 100).toFixed(1);
                html += `
                    <div class="progress-bar bg-${data.color}" role="progressbar" 
                        style="width: ${percentage}%" 
                        aria-valuenow="${percentage}" aria-valuemin="0" aria-valuemax="100"
                        title="${quality}: ${data.count} pages (${percentage}%)">
                        ${percentage > 5 ? `${percentage}%` : ''}
                    </div>
                `;
            }
        });
        
        return html;
    },
    
    // Helper function to format nested arrays of objects
    formatNestedList: function(items, label, textField) {
        if (!items || items.length === 0) {
            return `
                <div class="row">
                    <div class="col-md-4 fw-bold">${label}</div>
                    <div class="col-md-8">N/A</div>
                </div>
            `;
        }
        
        // Handle both array and single object cases
        const itemArray = Array.isArray(items) ? items : [items];
        
        return `
            <div class="row">
                <div class="col-md-4 fw-bold">${label}</div>
                <div class="col-md-8">
                    <ul class="list-unstyled mb-0">
                        ${itemArray.map(item => {
                            // Handle different property structures
                            const text = typeof item === 'object' ? 
                                (item[textField] || 'Unnamed') : item;
                            // Handle additional properties if present
                            const source = typeof item === 'object' && item.source ? 
                                ` <small class="text-muted">(${item.source})</small>` : '';
                            const role = typeof item === 'object' && item.role ? 
                                ` <small class="text-muted">${item.role}</small>` : '';
                            return `<li>${text}${source}${role}</li>`;
                        }).join('')}
                    </ul>
                </div>
            </div>
        `;
    }
};

// Make it globally available
window.ESIndexStats = ESIndexStats;

// Export for ES modules if needed
export { ESIndexStats };