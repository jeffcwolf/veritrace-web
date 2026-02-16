/**
 * VERITRACE Corpus Statistics Visualization
 * 
 * This script handles fetching and visualizing corpus statistics data
 * from both MongoDB (veritrace metadata) and Elasticsearch indices.
 */

// Main object for corpus statistics functionality
const CorpusStats = {
    // State
    data: {
        veritrace: null,
        elasticsearch: null
    },
    charts: {},
    activeTab: 'veritrace',
    
    // Storage keys
    storageKeys: {
        data: 'veritrace_corpus_stats_data',
        html: 'veritrace_corpus_stats_html',
        timestamp: 'veritrace_corpus_stats_timestamp'
    },
    
    // Initialize
    init: function() {
        console.log("Initializing CorpusStats module");
        
        // Get container elements
        const contentArea = document.getElementById('corpus-stats-section');
        const container = document.getElementById('corpus-stats-container');
        
        if (!contentArea || !container) {
            console.error("Could not find corpus stats container elements");
            return;
        }
        
        // Show loading state initially
        container.innerHTML = `
            <div class="text-center py-5" id="corpus-stats-loading">
                <div class="spinner-border text-primary" role="status">
                    <span class="sr-only">Loading...</span>
                </div>
                <p class="mt-2">Loading corpus statistics...</p>
            </div>
        `;
        
        // Try to fetch stats info first to show generated timestamp
        this.fetchStatsInfo();

        // Setup the UI structure
        this.setupUiStructure();
        
        // Now setup event listeners
        this.setupEventListeners();
        
        // Fetch the data (with a slight delay to ensure DOM is ready)
        setTimeout(() => {
            this.fetchData();
        }, 100);
    },
    
    // Reset the state
    resetState: function() {
    console.log("Resetting CorpusStats state...");
    
    // Destroy all charts first
    this.destroyAllCharts();
    
    // Reset data
    this.data = {
        veritrace: null,
        elasticsearch: null
    };
},
    
    // Set up the UI structure
    setupUiStructure: function() {
        const container = document.getElementById('corpus-stats-container');
        
        // Show loading state
        container.innerHTML = `
            <div class="row mb-4">
                <div class="col-12">
                    <!-- Loading state -->
                    <div id="corpus-stats-loading" class="text-center py-5">
                        <div class="spinner-border text-primary" role="status">
                            <span class="sr-only">Loading...</span>
                        </div>
                        <p class="mt-2">Loading corpus statistics...</p>
                    </div>
                    
                    <!-- Error state -->
                    <div id="corpus-stats-error" class="alert alert-danger" style="display: none;"></div>
                    
                    <!-- Stats content -->
                    <div id="corpus-stats-content" style="display: none;">
                        <!-- Header with refresh button -->
                        <div class="d-flex justify-content-between align-items-start mb-4">
                            <div class="alert alert-success mb-0">
                                <p class="mb-0">Total Documents: <strong><span id="totalDocs">0</span></strong></p>
                                <p class="mb-0 text-muted small">
                                    Last updated: <span id="corpus-stats-timestamp"></span>
                                </p>
                            </div>
                            <button id="refreshCorpusStats" class="btn btn-outline-primary">
                                <i class="bi bi-arrow-clockwise"></i> Refresh
                            </button>
                        </div>
                        
                        <!-- Content area (no tabs) -->
                        <div id="veritrace-stats">
                            <!-- Content will be populated here -->
                        </div>
                    </div>
                </div>
            </div>
        `;
    },
    
    // Set up event listeners
    setupEventListeners: function() {
         // Remove tab switching listeners since there are no more tabs
        
        // Refresh button
        const refreshBtn = document.getElementById('refreshCorpusStats');
        if (refreshBtn) {
            refreshBtn.addEventListener('click', () => {
                this.refreshStats();
            });
        }
    },
    
    // Switch between tabs
    switchTab: function(tab) {
        this.activeTab = "veritrace"; // Always use veritrace tab now
        
        // If this function is called from elsewhere, just return
        console.log("Tab switching disabled - using Veritrace tab only");
    },
    
    // Fetch stats info
    fetchStatsInfo: function() {
        fetch('/api/explore/corpus-stats/info')
            .then(response => response.json())
            .then(info => {
                const timestampEl = document.getElementById('corpus-stats-timestamp');
                if (timestampEl && info.veritrace.exists && info.veritrace.generated_at) {
                    const date = new Date(info.veritrace.generated_at);
                    timestampEl.textContent = `${date.toLocaleDateString()} ${date.toLocaleTimeString()} (pre-generated)`;
                }
            })
            .catch(error => {
                console.warn("Could not fetch stats info:", error);
            });
    },

    // Add this helper function to safely destroy and recreate charts
    destroyChartIfExists: function(chartKey, canvasId) {
        // Destroy existing chart if it exists
        if (this.charts[chartKey]) {
            try {
                this.charts[chartKey].destroy();
                console.log(`Destroyed existing ${chartKey} chart`);
            } catch (error) {
                console.warn(`Error destroying ${chartKey} chart:`, error);
            }
            delete this.charts[chartKey];
        }
        
        // Also check Chart.js global registry and destroy any chart on this canvas
        const canvas = document.getElementById(canvasId);
        if (canvas) {
            const existingChart = Chart.getChart(canvas);
            if (existingChart) {
                try {
                    existingChart.destroy();
                    console.log(`Destroyed existing chart on canvas ${canvasId}`);
                } catch (error) {
                    console.warn(`Error destroying chart on canvas ${canvasId}:`, error);
                }
            }
        }
    },

    // Add helper function to destroy all charts
    destroyAllCharts: function() {
        console.log("Destroying all existing charts...");
        
        // Destroy charts in our registry
        Object.keys(this.charts).forEach(chartKey => {
            if (this.charts[chartKey]) {
                try {
                    this.charts[chartKey].destroy();
                    console.log(`Destroyed chart: ${chartKey}`);
                } catch (error) {
                    console.warn(`Error destroying chart ${chartKey}:`, error);
                }
            }
        });
        
        // Clear the charts registry
        this.charts = {};
        
        // Also destroy any charts that might exist on canvas elements
        const canvasIds = [
            'languageChart', 'dataSourceChart', 'decadeChart', 
            'pubPlaceChart', 'subjectChart', 'completenessChart', 'topAuthorsChart'
        ];
        
        canvasIds.forEach(canvasId => {
            const canvas = document.getElementById(canvasId);
            if (canvas) {
                const existingChart = Chart.getChart(canvas);
                if (existingChart) {
                    try {
                        existingChart.destroy();
                        console.log(`Destroyed chart on canvas: ${canvasId}`);
                    } catch (error) {
                        console.warn(`Error destroying chart on canvas ${canvasId}:`, error);
                    }
                }
            }
        });
    },
    
    // Fetch data from both sources
    fetchData: function() {
        try {
            this.showLoading(true);
            console.log("Fetching corpus stats data");
            
            fetch('/api/explore/corpus-stats/veritrace')
                .then(response => {
                    console.log("Stats API response status:", response.status);
                    if (!response.ok) {
                        throw new Error('Failed to fetch VertiTrace stats: ' + response.status);
                    }
                    return response.json();
                })
                .then(vertraceData => {
                    console.log("Received corpus stats data", vertraceData);
                    
                    // Check if we got valid data with total_documents
                    if (!vertraceData || typeof vertraceData.total_documents === 'undefined') {
                        console.warn("Missing total_documents in response", vertraceData);
                        throw new Error('No valid statistics found. Using sample data.');
                    }
                    
                    this.data.veritrace = vertraceData;
                    
                    // Update timestamp display
                    const timestampEl = document.getElementById('corpus-stats-timestamp');
                    if (timestampEl) {
                        const date = new Date();
                        timestampEl.textContent = date.toLocaleString();
                    }
                    
                    // Save data to localStorage for future use
                    try {
                        localStorage.setItem(this.storageKeys.data, JSON.stringify(this.data));
                        localStorage.setItem(this.storageKeys.timestamp, Date.now().toString());
                    } catch (e) {
                        console.warn("Failed to save corpus stats to localStorage:", e);
                    }
                    
                    this.showLoading(false);
                    
                    // Ensure Chart.js is available before rendering
                    if (typeof Chart === 'undefined') {
                        console.error("Chart.js library not found!");
                        const container = document.getElementById('veritrace-stats');
                        if (container) {
                            container.innerHTML = `
                                <div class="alert alert-danger">
                                    <strong>Error:</strong> Cannot display charts because Chart.js library is not loaded.
                                </div>
                            `;
                        }
                        return;
                    }
                    
                    // Render the stats with a slight delay to ensure DOM is fully updated
                    setTimeout(() => {
                        this.renderStats();
                    }, 100);
                })
                .catch(error => {
                    console.error('Error fetching corpus stats:', error);
                    this.showError(error.message);
                    
                    // Try to use sample data if real data failed
                    this.tryFallbackToSampleData();
                });
        } catch (error) {
            console.error('Error in fetchData:', error);
            this.showError('An unexpected error occurred');
            
            // Try to use sample data if real data failed
            this.tryFallbackToSampleData();
        }
    },

    // Add this new method to provide sample data as fallback
    tryFallbackToSampleData: function() {
        console.log("Trying to use sample data as fallback");
        
        // Create sample stats data for demonstration
        const sampleData = {
            total_documents: 1250,
            language_distribution: {
                "Latin": 450,
                "English": 320,
                "French": 210, 
                "German": 150,
                "Italian": 80,
                "Dutch": 40
            },
            date_distribution_by_decade: {
                "1600s": 120, "1610s": 150, "1620s": 180, "1630s": 220,
                "1640s": 195, "1650s": 165, "1660s": 110, "1670s": 110
            },
            subject_distribution: {
                "Religion": 300, "Politics": 250, "Literature": 200,
                "Science": 150, "Law": 125, "Philosophy": 100,
                "History": 75, "Medicine": 50
            },
            top_authors: {
                "Unknown": 400, "John Smith": 45, "William Johnson": 35,
                "Thomas Brown": 30, "Robert Williams": 25
            },
            top_publication_places: {
                "London": 350, "Paris": 200, "Amsterdam": 150,
                "Rome": 100, "Frankfurt": 75
            },
            format_distribution: {
                "Quarto": 500, "Folio": 300, "Octavo": 250,
                "Duodecimo": 100, "Other": 100
            },
            data_source_distribution: {
                "BSB": 500, "Gallica": 450, "EEBO": 300
            },
            metadata_completeness: {
                "date": 95.0, "titles": 98.0, "authors": 70.0,
                "languages": 92.0, "subjects": 75.0, "format": 90.0
            }
        };
        
        console.log("Using sample stats data for demonstration");
        this.data.veritrace = sampleData;
        
        // Update timestamp with sample data note
        const timestampEl = document.getElementById('corpus-stats-timestamp');
        if (timestampEl) {
            timestampEl.textContent = new Date().toLocaleString() + " (SAMPLE DATA)";
        }
        
        // Hide error, show content
        const errorEl = document.getElementById('corpus-stats-error');
        if (errorEl) {
            errorEl.style.display = 'none';
        }
        
        this.showLoading(false);
        
        // Render with sample data
        setTimeout(() => {
            this.renderStats();
        }, 100);
        
        // Add a notification about sample data
        const contentEl = document.getElementById('corpus-stats-content');
        if (contentEl) {
            if (!document.getElementById('sample-data-warning')) {
                const notification = document.createElement('div');
                notification.id = 'sample-data-warning';
                notification.className = 'alert alert-warning';
                notification.innerHTML = `
                    <strong>Note:</strong> Using sample data for demonstration. 
                    The actual statistics file could not be loaded.
                `;
                contentEl.insertBefore(notification, contentEl.firstChild);
            }
        }
    },

    // New function to fetch from server
    fetchFromServer: function(showLoading) {
        fetch('/api/explore/corpus-stats/veritrace')
            .then(response => {
                if (!response.ok) {
                    throw new Error('Failed to fetch VertiTrace stats: ' + response.status);
                }
                return response.json();
            })
            .then(vertraceData => {
                console.log("Received corpus stats data:", vertraceData);
                
                // Check if we got valid data
                if (!vertraceData || !vertraceData.total_documents) {
                    console.warn("Missing total_documents in response", vertraceData);
                    throw new Error('No valid pre-generated statistics found. Check server logs and stats directory.');
                }
                
                this.data.veritrace = vertraceData;
                
                // Update timestamp
                const timestampEl = document.getElementById('corpus-stats-timestamp');
                if (timestampEl) {
                    const date = new Date();
                    timestampEl.textContent = date.toLocaleString();
                }
                
                // Save data to localStorage
                try {
                    localStorage.setItem(this.storageKeys.data, JSON.stringify(this.data));
                    localStorage.setItem(this.storageKeys.timestamp, Date.now().toString());
                } catch (e) {
                    console.warn("Failed to save corpus stats to localStorage:", e);
                }
                
                if (showLoading) {
                    this.showLoading(false);
                    this.renderStats();
                } else {
                    // If we already rendered from cache, just update with new data
                    this.updateCharts();
                }
            })
            .catch(error => {
                console.error('Error fetching corpus stats:', error);
                
                // If we're showing loading, show error
                if (showLoading) {
                    this.showError(error.message || 'Failed to load statistics');
                }
                
                // Try to use demo data if server fetch fails
                this.tryFallbackToSampleData();
            });
    },

    // New function to use sample data
    tryFallbackToSampleData: function() {
        // If we already have valid data, don't use sample data
        if (this.data.veritrace && this.data.veritrace.total_documents) {
            return;
        }
        
        // Create sample stats data for demonstration purposes
        const sampleData = {
            total_documents: 1250,
            language_distribution: {
                "Latin": 450,
                "English": 320,
                "French": 210, 
                "German": 150,
                "Italian": 80,
                "Dutch": 40
            },
            date_distribution_by_decade: {
                "1600s": 120, "1610s": 150, "1620s": 180, "1630s": 220,
                "1640s": 195, "1650s": 165, "1660s": 110, "1670s": 110
            },
            subject_distribution: {
                "Religion": 300, "Politics": 250, "Literature": 200,
                "Science": 150, "Law": 125, "Philosophy": 100,
                "History": 75, "Medicine": 50
            },
            top_authors: {
                "Unknown": 400, "John Smith": 45, "William Johnson": 35,
                "Thomas Brown": 30, "Robert Williams": 25
            },
            top_publication_places: {
                "London": 350, "Paris": 200, "Amsterdam": 150,
                "Rome": 100, "Frankfurt": 75
            },
            format_distribution: {
                "Quarto": 500, "Folio": 300, "Octavo": 250,
                "Duodecimo": 100, "Other": 100
            },
            data_source_distribution: {
                "BSB": 500, "Gallica": 450, "EEBO": 300
            },
            metadata_completeness: {
                "date": 95.0, "titles": 98.0, "authors": 70.0,
                "languages": 92.0, "subjects": 75.0, "format": 90.0
            }
        };
        
        console.log("Using sample stats data for demonstration");
        this.data.veritrace = sampleData;
        
        // Update UI
        const errorEl = document.getElementById('corpus-stats-error');
        if (errorEl) {
            errorEl.style.display = 'none';
        }
        
        // Update timestamp - make it clear this is sample data
        const timestampEl = document.getElementById('corpus-stats-timestamp');
        if (timestampEl) {
            timestampEl.textContent = new Date().toLocaleString() + " (SAMPLE DATA)";
        }
        
        // Render the charts with sample data
        this.showLoading(false);
        this.renderStats();
        
        // Add a notification
        const contentEl = document.getElementById('corpus-stats-content');
        if (contentEl) {
            const notification = document.createElement('div');
            notification.className = 'alert alert-warning';
            notification.innerHTML = `
                <strong>Note:</strong> Using sample data for demonstration. 
                To see actual corpus statistics, please check that the stats directory contains valid pre-generated stats files.
            `;
            contentEl.insertBefore(notification, contentEl.firstChild);
        }
        
        // Save to localStorage
        try {
            localStorage.setItem(this.storageKeys.data, JSON.stringify(this.data));
            localStorage.setItem(this.storageKeys.timestamp, Date.now().toString());
        } catch (e) {
            console.warn("Failed to save sample stats to localStorage:", e);
        }
    },

    // Update charts with new data
    updateCharts: function() {
        // Only update if charts already exist
        if (!this.charts || Object.keys(this.charts).length === 0) {
            return;
        }
        
        try {
            if (this.charts.language) {
                this.updateLanguageChart();
            }
            
            if (this.charts.dataSource) {
                this.updateDataSourceChart();
            }
            
            if (this.charts.decade) {
                this.updateDecadeChart();
            }
            
            // Update other charts...
            
            // Update document count display
            const totalDocsEl = document.getElementById('totalDocs');
            if (totalDocsEl && this.data.veritrace && this.data.veritrace.total_documents) {
                totalDocsEl.textContent = this.data.veritrace.total_documents.toLocaleString();
            }
        } catch (error) {
            console.error("Error updating charts with new data:", error);
        }
    },
    
    // Show/hide loading state
    showLoading: function(isLoading) {
        const loadingEl = document.getElementById('corpus-stats-loading');
        const contentEl = document.getElementById('corpus-stats-content');
        const errorEl = document.getElementById('corpus-stats-error');
        
        if (!loadingEl || !contentEl || !errorEl) {
            return;
        }
        
        loadingEl.style.display = isLoading ? 'block' : 'none';
        contentEl.style.display = isLoading ? 'none' : 'block';
        errorEl.style.display = 'none';
    },
    
    // Show error message
    showError: function(message) {
        const errorEl = document.getElementById('corpus-stats-error');
        const loadingEl = document.getElementById('corpus-stats-loading');
        
        if (!errorEl || !loadingEl) {
            return;
        }
        
        errorEl.textContent = `Error: ${message}`;
        errorEl.style.display = 'block';
        loadingEl.style.display = 'none';
    },
    
    // Render statistics visualizations
    renderStats: function() {
        try {
            console.log("Rendering stats with data:", this.data);
            
            const veritaceStatsEl = document.getElementById('veritrace-stats');
            if (!veritaceStatsEl) {
                console.error("veritrace-stats element not found");
                return;
            }
            
            if (!this.data.veritrace || typeof this.data.veritrace.total_documents === 'undefined') {
                console.error("Invalid data structure:", this.data);
                veritaceStatsEl.innerHTML = `<div class="alert alert-warning">No valid data available</div>`;
                return;
            }
            
            // Destroy all existing charts first
            this.destroyAllCharts();
            
            // Get the total document count
            const totalDocuments = this.data.veritrace.total_documents || 0;
            
            // Update the document count
            document.getElementById('totalDocs').textContent = totalDocuments.toLocaleString();
            
            // Create the charts container
            veritaceStatsEl.innerHTML = `
                <div class="row mb-4">
                    <div class="col-md-6">
                        <div class="card h-100">
                            <div class="card-header">Language Distribution</div>
                            <div class="card-body">
                                <canvas id="languageChart" width="400" height="300"></canvas>
                            </div>
                        </div>
                    </div>
                    <div class="col-md-6">
                        <div class="card h-100">
                            <div class="card-header">Data Sources</div>
                            <div class="card-body">
                                <canvas id="dataSourceChart" width="400" height="300"></canvas>
                            </div>
                        </div>
                    </div>
                </div>
                
                <div class="row mb-4">
                    <div class="col-md-6">
                        <div class="card h-100">
                            <div class="card-header">Documents by Decade</div>
                            <div class="card-body">
                                <canvas id="decadeChart" width="400" height="300"></canvas>
                            </div>
                        </div>
                    </div>
                    <div class="col-md-6">
                        <div class="card h-100">
                            <div class="card-header">Publication Places</div>
                            <div class="card-body">
                                <canvas id="pubPlaceChart" width="400" height="300"></canvas>
                            </div>
                        </div>
                    </div>
                </div>
                
                <div class="row mb-4">
                    <div class="col-md-6">
                        <div class="card h-100">
                            <div class="card-header">Subject Distribution</div>
                            <div class="card-body">
                                <canvas id="subjectChart" width="400" height="300"></canvas>
                            </div>
                        </div>
                    </div>
                    <div class="col-md-6">
                        <div class="card h-100">
                            <div class="card-header">Metadata Completeness</div>
                            <div class="card-body">
                                <canvas id="completenessChart" width="400" height="300"></canvas>
                            </div>
                        </div>
                    </div>
                </div>
                
                <div class="row mb-4">
                    <div class="col-md-12">
                        <div class="card">
                            <div class="card-header">Top Authors</div>
                            <div class="card-body">
                                <canvas id="topAuthorsChart" width="800" height="400"></canvas>
                            </div>
                        </div>
                    </div>
                </div>
            `;
            
            // Now create the charts (with a slight delay to ensure canvas elements are ready)
            setTimeout(() => {
                try {
                    if (typeof Chart !== 'undefined') {
                        console.log("Creating charts...");
                        this.createLanguageChart();
                        this.createDataSourceChart();
                        this.createDecadeChart();
                        this.createPubPlaceChart();
                        this.createSubjectChart();
                        this.createCompletenessChart();
                        this.createTopAuthorsChart();
                        console.log("All charts created successfully");
                    } else {
                        console.error("Chart.js not available - charts can't be created");
                        veritaceStatsEl.innerHTML = `
                            <div class="alert alert-danger">
                                <strong>Error:</strong> Chart.js library not available. 
                                Charts cannot be displayed.
                            </div>
                        `;
                    }
                } catch (chartError) {
                    console.error("Error creating charts:", chartError);
                    veritaceStatsEl.innerHTML += `
                        <div class="alert alert-danger">
                            <strong>Error creating charts:</strong> ${chartError.message}
                        </div>
                    `;
                }
            }, 200);
        } catch (error) {
            console.error("Error rendering stats:", error);
            const veritaceStatsEl = document.getElementById('veritrace-stats');
            if (veritaceStatsEl) {
                veritaceStatsEl.innerHTML = `
                    <div class="alert alert-danger">
                        <strong>Error rendering statistics:</strong> ${error.message}
                    </div>
                `;
            }
        }
    },
    
    // Refresh stats (called by refresh button)
    refreshStats: function() {
        console.log("Refreshing corpus statistics");
        
        // Clear saved data
        localStorage.removeItem(this.storageKeys.data);
        localStorage.removeItem(this.storageKeys.html);
        localStorage.removeItem(this.storageKeys.timestamp);
        
        // Reset state
        this.resetState();
        
        // Reset UI
        this.setupUiStructure();
        
        // Fetch fresh data
        this.fetchData();
    },

    // Add a format chart
    createFormatChart: function() {
        try {

            // Ensure any existing chart is destroyed
            this.destroyChartIfExists('format', 'formatChart');
            
            // Check if we have format_distribution in the expected format
            if (!this.data.veritrace || !this.data.veritrace.format_distribution) {
                console.log("No format distribution data available");
                
                // Display a message in the chart area
                const container = document.getElementById('formatChart').parentElement;
                container.innerHTML = '<div class="alert alert-info">No format distribution data available</div>';
                return;
            }
            
            const data = this.data.veritrace.format_distribution;
            const ctx = document.getElementById('formatChart').getContext('2d');
            
            const labels = Object.keys(data);
            const values = Object.values(data);
            
            // Generate colors
            const colors = labels.map((_, i) => `hsl(${120 + i * 25}, 70%, 50%)`);
            
            const chart = new Chart(ctx, {
                type: 'bar',
                data: {
                    labels: labels,
                    datasets: [{
                        label: 'Documents',
                        data: values,
                        backgroundColor: colors,
                        borderWidth: 1
                    }]
                },
                options: {
                    responsive: true,
                    scales: {
                        y: {
                            beginAtZero: true
                        }
                    },
                    plugins: {
                        title: {
                            display: true,
                            text: 'Document Formats'
                        },
                        legend: {
                            display: false
                        }
                    }
                }
            });
            
            // Store the chart for later reference
            this.charts.format = chart;
            
        } catch (error) {
            console.error("Error creating format chart:", error);
        }
    },
    
    // Create language distribution chart - showing only top 5 languages
    createLanguageChart: function() {
        try {

            // Ensure any existing chart is destroyed
            this.destroyChartIfExists('language', 'languageChart');

            // Check if we have language_distribution in the expected format
            if (!this.data.veritrace || !this.data.veritrace.language_distribution) {
                console.log("No language distribution data available");
                
                // Display a message in the chart area
                const container = document.getElementById('languageChart').parentElement;
                container.innerHTML = '<div class="alert alert-info">No language distribution data available</div>';
                return;
            }
            
            const data = this.data.veritrace.language_distribution;
            const ctx = document.getElementById('languageChart').getContext('2d');
            
            // Sort languages by count and take top 5
            const sortedLanguages = Object.entries(data)
                .sort((a, b) => b[1] - a[1]);
            
            // Take top 5 languages
            const topLanguages = sortedLanguages.slice(0, 5);
            
            // Sum up the rest as "Other"
            let otherCount = 0;
            if (sortedLanguages.length > 5) {
                otherCount = sortedLanguages.slice(5).reduce((sum, lang) => sum + lang[1], 0);
            }
            
            // Prepare chart data
            const labels = topLanguages.map(item => item[0]);
            const values = topLanguages.map(item => item[1]);
            
            // Add "Other" category if there are more than 5 languages
            if (otherCount > 0) {
                labels.push("Other");
                values.push(otherCount);
            }
            
            // Generate colors - specific colors for known languages
            const colorMap = {
                "Latin": "hsl(210, 70%, 60%)",
                "English": "hsl(240, 70%, 60%)",
                "French": "hsl(0, 70%, 60%)",
                "German": "hsl(120, 70%, 60%)",
                "Italian": "hsl(30, 70%, 60%)",
                "Dutch": "hsl(180, 70%, 60%)",
                "Spanish": "hsl(270, 70%, 60%)",
                "Other": "hsl(150, 70%, 60%)"
            };
            
            const colors = labels.map(lang => colorMap[lang] || `hsl(${Math.random() * 360}, 70%, 60%)`);
            
            const chart = new Chart(ctx, {
                type: 'pie',
                data: {
                    labels: labels,
                    datasets: [{
                        data: values,
                        backgroundColor: colors,
                        borderWidth: 1
                    }]
                },
                options: {
                    responsive: true,
                    plugins: {
                        legend: {
                            position: 'right',
                        },
                        title: {
                            display: true,
                            text: 'Top 5 Document Languages'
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
            });
            
            // Store the chart for later reference
            this.charts.language = chart;
            
        } catch (error) {
            console.error("Error creating language chart:", error);
        }
    },

    // Create decade distribution chart
    createDecadeChart: function() {
        try {


            // Ensure any existing chart is destroyed
            this.destroyChartIfExists('decade', 'decadeChart');
            
            // Check if we have date_distribution_by_decade in the expected format
            if (!this.data.veritrace || !this.data.veritrace.date_distribution_by_decade) {
                console.log("No decade distribution data available");
                
                // Display a message in the chart area
                const container = document.getElementById('decadeChart').parentElement;
                container.innerHTML = '<div class="alert alert-info">No decade distribution data available</div>';
                return;
            }
            
            const data = this.data.veritrace.date_distribution_by_decade;
            const ctx = document.getElementById('decadeChart').getContext('2d');
            const labels = Object.keys(data).sort();
            const values = labels.map(decade => data[decade]);
            
            const chart = new Chart(ctx, {
                type: 'bar',
                data: {
                    labels: labels,
                    datasets: [{
                        label: 'Documents',
                        data: values,
                        backgroundColor: 'rgba(54, 162, 235, 0.5)',
                        borderColor: 'rgba(54, 162, 235, 1)',
                        borderWidth: 1
                    }]
                },
                options: {
                    responsive: true,
                    scales: {
                        y: {
                            beginAtZero: true
                        }
                    },
                    plugins: {
                        title: {
                            display: true,
                            text: 'Documents by Decade'
                        }
                    }
                }
            });
            
            // Store the chart for later reference
            this.charts.decade = chart;
            
        } catch (error) {
            console.error("Error creating decade chart:", error);
        }
    },

    // Create data source distribution chart
    createDataSourceChart: function() {
        try {


            // Ensure any existing chart is destroyed
            this.destroyChartIfExists('dataSource', 'dataSourceChart');
            
            // Check if we have data_source_distribution in the expected format
            if (!this.data.veritrace || !this.data.veritrace.data_source_distribution) {
                console.log("No data source distribution data available");
                
                // Display a message in the chart area
                const container = document.getElementById('dataSourceChart').parentElement;
                container.innerHTML = '<div class="alert alert-info">No data source distribution data available</div>';
                return;
            }
            
            const data = this.data.veritrace.data_source_distribution;
            const ctx = document.getElementById('dataSourceChart').getContext('2d');
            
            const labels = Object.keys(data);
            const values = Object.values(data);
            
            // Generate colors for each data source
            const colors = [
                'rgba(54, 162, 235, 0.7)', // blue for bsb
                'rgba(255, 99, 132, 0.7)', // red for gallica
                'rgba(75, 192, 192, 0.7)'  // green for veebo
            ];
            
            const chart = new Chart(ctx, {
                type: 'pie',
                data: {
                    labels: labels,
                    datasets: [{
                        data: values,
                        backgroundColor: colors,
                        borderWidth: 1
                    }]
                },
                options: {
                    responsive: true,
                    plugins: {
                        legend: {
                            position: 'right',
                        },
                        title: {
                            display: true,
                            text: 'Documents by Data Source'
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
            });
            
            // Store the chart for later reference
            this.charts.dataSource = chart;
            
        } catch (error) {
            console.error("Error creating data source chart:", error);
        }
    },

    // Create top authors chart
    createTopAuthorsChart: function() {
        try {


            // Ensure any existing chart is destroyed
            this.destroyChartIfExists('topAuthors', 'topAuthorsChart');
            
            // Check if we have top_authors in the expected format
            if (!this.data.veritrace || !this.data.veritrace.top_authors) {
                console.log("No top authors data available");
                
                // Display a message in the chart area
                const container = document.getElementById('topAuthorsChart').parentElement;
                container.innerHTML = '<div class="alert alert-info">No top authors data available</div>';
                return;
            }
            
            const data = this.data.veritrace.top_authors;
            const ctx = document.getElementById('topAuthorsChart').getContext('2d');
            
            // Sort authors by count and take top 15, excluding "Unknown"
            const sortedAuthors = Object.entries(data)
                .filter(([author]) => author !== "Unknown")
                .sort((a, b) => b[1] - a[1])
                .slice(0, 15);
            
            const labels = sortedAuthors.map(item => {
                // Shorten very long author names
                const author = item[0];
                return author.length > 30 ? author.substring(0, 27) + '...' : author;
            });
            const values = sortedAuthors.map(item => item[1]);
            
            // Generate colors
            const colors = labels.map((_, i) => `hsl(${210 + i * 8}, 70%, 60%)`);
            
            // Check Chart.js version - adjust chart type accordingly
            const isChartV3Plus = Chart.version && parseInt(Chart.version.split('.')[0]) >= 3;
            
            const chart = new Chart(ctx, {
                // In Chart.js v3+, use 'bar' with indexAxis: 'y' instead of 'horizontalBar'
                type: isChartV3Plus ? 'bar' : 'horizontalBar',
                data: {
                    labels: labels,
                    datasets: [{
                        label: 'Documents',
                        data: values,
                        backgroundColor: colors,
                        borderWidth: 1
                    }]
                },
                options: {
                    // For Chart.js v3+
                    indexAxis: isChartV3Plus ? 'y' : undefined,
                    responsive: true,
                    scales: {
                        x: {
                            beginAtZero: true
                        }
                    },
                    plugins: {
                        title: {
                            display: true,
                            text: 'Top Authors (excluding Unknown)'
                        },
                        legend: {
                            display: false
                        },
                        tooltip: {
                            callbacks: {
                                label: function(context) {
                                    return `${context.raw.toLocaleString()} documents`;
                                }
                            }
                        }
                    }
                }
            });
            
            // Also display the "Unknown" count separately if it exists
            if (data["Unknown"]) {
                const unknownCount = data["Unknown"];
                const unknownContainer = document.createElement('div');
                unknownContainer.className = 'alert alert-info mt-3';
                unknownContainer.innerHTML = `<strong>Unknown Authors:</strong> ${unknownCount.toLocaleString()} documents`;
                document.getElementById('topAuthorsChart').parentElement.appendChild(unknownContainer);
            }
            
            // Store the chart for later reference
            this.charts.topAuthors = chart;
            
        } catch (error) {
            console.error("Error creating top authors chart:", error);
        }
    },

    // Create subject distribution chart
    createSubjectChart: function() {
        try {


            // Ensure any existing chart is destroyed
            this.destroyChartIfExists('subject', 'subjectChart');
            
            // Check if we have subject_distribution in the expected format
            if (!this.data.veritrace || !this.data.veritrace.subject_distribution) {
                console.log("No subject distribution data available");
                
                // Display a message in the chart area
                const container = document.getElementById('subjectChart').parentElement;
                container.innerHTML = '<div class="alert alert-info">No subject distribution data available</div>';
                return;
            }
            
            const data = this.data.veritrace.subject_distribution;
            const ctx = document.getElementById('subjectChart').getContext('2d');
            
            // Sort subjects by count and take top 10
            const sortedSubjects = Object.entries(data)
                .sort((a, b) => b[1] - a[1])
                .slice(0, 10);
            
            const labels = sortedSubjects.map(item => item[0]);
            const values = sortedSubjects.map(item => item[1]);
            
            // Generate colors
            const colors = labels.map((_, i) => `hsl(${150 + i * 20}, 70%, 50%)`);
            
            // Check Chart.js version - adjust chart type accordingly
            const isChartV3Plus = Chart.version && parseInt(Chart.version.split('.')[0]) >= 3;
            
            const chart = new Chart(ctx, {
                // In Chart.js v3+, use 'bar' with indexAxis: 'y' instead of 'horizontalBar'
                type: isChartV3Plus ? 'bar' : 'horizontalBar',
                data: {
                    labels: labels,
                    datasets: [{
                        label: 'Documents',
                        data: values,
                        backgroundColor: colors,
                        borderWidth: 1
                    }]
                },
                options: {
                    // For Chart.js v3+
                    indexAxis: isChartV3Plus ? 'y' : undefined,
                    responsive: true,
                    scales: {
                        x: {
                            beginAtZero: true
                        }
                    },
                    plugins: {
                        title: {
                            display: true,
                            text: 'Top Subjects'
                        },
                        legend: {
                            display: false
                        }
                    }
                }
            });
            
            // Store the chart for later reference
            this.charts.subject = chart;
            
        } catch (error) {
            console.error("Error creating subject chart:", error);
        }
    },

    // Create metadata completeness chart
    createCompletenessChart: function() {
        try {


            // Ensure any existing chart is destroyed
            this.destroyChartIfExists('completeness', 'completenessChart');
            
            // Check if we have metadata_completeness in the expected format
            if (!this.data.veritrace || !this.data.veritrace.metadata_completeness) {
                console.log("No metadata completeness data available");
                
                // Display a message in the chart area
                const container = document.getElementById('completenessChart').parentElement;
                container.innerHTML = '<div class="alert alert-info">No metadata completeness data available</div>';
                return;
            }
            
            const data = this.data.veritrace.metadata_completeness;
            const ctx = document.getElementById('completenessChart').getContext('2d');
            const labels = Object.keys(data);
            const values = Object.values(data);
            
            const chart = new Chart(ctx, {
                type: 'radar',
                data: {
                    labels: labels.map(label => label.replace('_', ' ')),
                    datasets: [{
                        label: 'Completeness (%)',
                        data: values,
                        backgroundColor: 'rgba(255, 99, 132, 0.2)',
                        borderColor: 'rgba(255, 99, 132, 1)',
                        borderWidth: 1
                    }]
                },
                options: {
                    responsive: true,
                    scales: {
                        r: {
                            angleLines: {
                                display: true
                            },
                            suggestedMin: 0,
                            suggestedMax: 100
                        }
                    },
                    plugins: {
                        title: {
                            display: true,
                            text: 'Metadata Completeness'
                        }
                    }
                }
            });
            
            // Store the chart for later reference
            this.charts.completeness = chart;
            
        } catch (error) {
            console.error("Error creating completeness chart:", error);
        }
    },
    // Create publication place chart
    createPubPlaceChart: function() {
        try {


            // Ensure any existing chart is destroyed
            this.destroyChartIfExists('pubPlace', 'pubPlaceChart');
            
            // Check if we have pub_place_distribution in the expected format
            if (!this.data.veritrace || !this.data.veritrace.top_publication_places) {
                console.log("No publication place data available");
                return;
            }
            
            const data = this.data.veritrace.top_publication_places;
            const ctx = document.getElementById('pubPlaceChart').getContext('2d');
            
            const labels = Object.keys(data);
            const values = Object.values(data);
            
            // Take top 10 places
            const sortedPlaces = Object.entries(data)
                .sort((a, b) => b[1] - a[1])
                .slice(0, 10);
            
            const placeLabels = sortedPlaces.map(item => item[0]);
            const placeValues = sortedPlaces.map(item => item[1]);
            
            // Generate colors
            const colors = placeLabels.map((_, i) => `hsl(${180 + i * 15}, 70%, 50%)`);
            
            const chart = new Chart(ctx, {
                type: 'doughnut',
                data: {
                    labels: placeLabels,
                    datasets: [{
                        data: placeValues,
                        backgroundColor: colors,
                        borderWidth: 1
                    }]
                },
                options: {
                    responsive: true,
                    plugins: {
                        legend: {
                            position: 'right',
                        },
                        title: {
                            display: true,
                            text: 'Top Publication Places'
                        }
                    }
                }
            });
            
            // Store the chart for later reference
            this.charts.pubPlace = chart;
            
        } catch (error) {
            console.error("Error creating publication place chart:", error);
        }
    },
    
    // Switch between tabs
    switchTab: function(tab) {
        this.activeTab = tab;
        
        // Update tab UI
        document.querySelectorAll('.corpus-stats-tab').forEach(el => {
            el.classList.remove('active');
        });
        document.querySelector(`.corpus-stats-tab[data-tab="${tab}"]`).classList.add('active');
        
        // Show appropriate content
        document.querySelectorAll('.tab-content').forEach(el => {
            el.style.display = 'none';
        });
        document.getElementById(`${tab}-stats`).style.display = 'block';
    }
};

// Make it globally available
window.CorpusStats = CorpusStats;

// Export for ES modules if needed
export { CorpusStats };