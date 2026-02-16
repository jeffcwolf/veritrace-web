// search.js
import { CONFIG } from '../config.js';
import { showError, clearError, updateDebugPanel } from '../utils.js';
import { 
    processSearchResults, 
    displayResults, 
    updateSearchStatus, 
    updatePagination,
    initializeResultsHandling,
    renderResultsAnalytics
} from './results.js';

// Search state
let currentPage = 1;
let totalPages = 0;
let debugInfo = {
    searchTime: null,
    rawResponse: null,
    error: null
};

// Add state tracking for debug panel
let debugPanelState = {
    isOpen: false,
    userToggled: false
};

// Make the state accessible to other modules
export function getDebugPanelState() {
    return debugPanelState;
}

export function setDebugPanelState(state) {
    debugPanelState = { ...debugPanelState, ...state };
}

window.currentSearchPage = currentPage; // Make it globally accessible

// Add a state variable to track the current index
export let currentIndex = 'basic_index';  // Default to basic search index

// Store search statistics across pagination
let currentSearchStats = {
    query: '',
    totalDocs: 0,
    totalMatches: 0
};

function addSearchButtonTooltip() {
    // Find the search button
    const searchButton = document.getElementById('searchButton');
    if (!searchButton) {
        console.warn("Search button not found, cannot add tooltip");
        return;
    }
    
    // Create a manual tooltip div
    const tooltipDiv = document.createElement('div');
    tooltipDiv.className = 'custom-search-tooltip';
    tooltipDiv.innerHTML = getSearchHelpContent();
    tooltipDiv.style.display = 'none';
    document.body.appendChild(tooltipDiv);
    
    // Add event listeners to show/hide tooltip
    searchButton.addEventListener('mouseenter', () => {
        const buttonRect = searchButton.getBoundingClientRect();
        tooltipDiv.style.display = 'block';
        tooltipDiv.style.position = 'absolute';
        tooltipDiv.style.top = (buttonRect.bottom + window.scrollY + 5) + 'px';
        tooltipDiv.style.left = (buttonRect.left + window.scrollX) + 'px';
    });
    
    searchButton.addEventListener('mouseleave', () => {
        tooltipDiv.style.display = 'none';
    });
    
    // Add CSS for tooltip styling
    const style = document.createElement('style');
    style.textContent = `
        .custom-search-tooltip {
            background: white;
            border: 1px solid #ccc;
            padding: 10px;
            border-radius: 4px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.15);
            z-index: 9999;
            max-width: 400px;
            font-size: 14px;
        }
        
        .search-syntax-title {
            font-weight: bold;
            margin-bottom: 8px;
            border-bottom: 1px solid #eee;
            padding-bottom: 5px;
        }
        
        .search-syntax-table {
            border-collapse: separate;
            border-spacing: 3px;
        }
        
        .search-syntax-table td {
            padding: 3px 6px;
            vertical-align: top;
        }
        
        .search-syntax-table td:first-child {
            font-weight: bold;
            width: 120px;
        }
        
        .search-syntax-table td:last-child {
            font-family: monospace;
            background-color: #f8f9fa;
            border-radius: 3px;
        }
    `;
    document.head.appendChild(style);
}

// Keep only one version of this function:
function getSearchHelpContent() {
    return `
        <div class="search-syntax-title">Search Syntax Guide</div>
        <table class="search-syntax-table">
            <tr><td>Basic Keyword</td><td>hermes [multiple terms are treated with 'OR']</td></tr>
            <tr><td>Exact Phrase</td><td>"principium omnium"</td></tr>
            <tr><td>Approximate Phrase</td><td>~"mens divinae potentiae" [finds approximate lexical matches; may be slower]</td></tr>
            <tr><td>Proximity</td><td>"hermes plato"~10 [~N being the proximity in words;  max: 50]</td></tr>
            <tr><td>Fuzzy</td><td>trismegist~2 [~1 or ~2 for maximum edit distance]</td></tr>
            <tr><td>Wildcard</td><td>herm*</td></tr>
            <tr><td>Boolean</td><td>aristoteles AND hermes ['AND', 'OR', 'NOT']</td></tr>
            <tr><td>Grouping</td><td>(aristoteles OR hermes) NOT plato</td></tr>
            <tr><td>Field Search</td><td>author:kepler language:latin</td></tr>
        </table>
    `;
}

// Core search function
export async function performSearch(page = 1) {
    console.log('=== performSearch CALLED ===');
    console.log('performSearch called with page:', page);
    console.log('currentPage before update:', currentPage);

    const query = document.getElementById('searchInput').value;
    if (!query.trim()) {
        showError('Please enter a search term');
        return;
    }

    clearError();
    currentPage = page;
    window.currentSearchPage = currentPage; // Update global reference

    console.log('currentPage after update:', currentPage);
    console.log('==============================');

    // Show loading state
    document.getElementById('resultsBody').innerHTML = 
        '<tr><td colspan="9" class="text-center">Searching...</td></tr>';

    try {
        // Add cache-buster to avoid cached results
        const timestamp = new Date().getTime();
        
        // Select the appropriate API URL based on the selected index
        let apiUrl;
        if (currentIndex === 'index') {
            // Use the primary/match index endpoint
            apiUrl = `${CONFIG.API_URL}/search?q=${encodeURIComponent(query)}&page=${page}&per_page=${CONFIG.RESULTS_PER_PAGE}&t=${timestamp}`;
        } else {
            // Use the basic index endpoint
            apiUrl = `${CONFIG.API_URL}/basic_search?q=${encodeURIComponent(query)}&page=${page}&per_page=${CONFIG.RESULTS_PER_PAGE}&t=${timestamp}`;
        }

        const response = await fetch(apiUrl);

        if (!response.ok) {
            throw new Error(`Server responded with status: ${response.status}`);
        }

        const data = await response.json();
        console.log(`${currentIndex} search API response:`, data);
        
        if (!data.hits) {
            console.error("Missing 'hits' array in response:", data);
            throw new Error("Invalid response format: missing 'hits' array");
        }
        
        // Update search status
        updateSearchStatus(data);
        
        // Calculate total pages from the pagination info
        totalPages = data.pagination?.total_pages || 
                     Math.ceil(data.total_docs / CONFIG.RESULTS_PER_PAGE);

        // Update debug info
        debugInfo = {
            searchTime: data.took,
            rawResponse: data,
            error: null
        };

        // Display the results
        displayResults(data);
        updateDebugPanel(debugInfo);
        updatePagination(data.total_docs, currentPage, totalPages);

    } catch (error) {
        console.error('Search error:', error);
        showError(`Search error: ${error.message}`);
        totalPages = 0;
        
        // Update debug info
        debugInfo = {
            searchTime: null,
            rawResponse: null,
            error: error.message
        };
        updateDebugPanel(debugInfo);
    }
}

// Reset functionality
export function resetSearch() {
    // Clear search input
    document.getElementById('searchInput').value = '';
    
    // Remove any existing quote or info banner
    document.querySelectorAll('.alert').forEach(el => {
        if (!el.id) el.remove();
    });
    
    // Hide query time display
    const queryTimeDisplay = document.getElementById('queryTimeDisplay');
    if (queryTimeDisplay) {
        queryTimeDisplay.style.display = 'none';
    }
    
    // Clear current results
    displayResults({ hits: [] });
    
    // Reset search status
    const searchStatus = document.getElementById('searchStatus');
    if (searchStatus) {
        searchStatus.style.display = 'none';
    }
    
    // Reset checkboxes
    document.querySelectorAll('input[type="checkbox"]').forEach(checkbox => {
        checkbox.checked = false;
    });

    // Reset pagination
    updatePagination(0, 1, 0);
    
    // Clear debug info
    debugInfo = {
        searchTime: null,
        rawResponse: null,
        error: null
    };
    
    // Reset search stats
    currentSearchStats = {
        query: '',
        totalDocs: 0,
        totalMatches: 0,
        isFirstPageLoaded: false
    };
}

// Modify the initializeSearch function to load all documents on startup
export function initializeSearch() {
    // Initialize the results handling components
    initializeResultsHandling();

    // Initialize search options panel
    initializeSearchOptions();

    // Add tooltip to the search button
    addSearchButtonTooltip();
    
    // IMPROVED: Index selector initialization with proper sequencing
    const indexSelector = document.getElementById('indexSelector');
    if (indexSelector) {
        // Set the dropdown to match the default currentIndex FIRST
        indexSelector.value = currentIndex;
        console.log(`Initialized index selector to: ${currentIndex}`);
        
        // IMPORTANT: Update UI elements BEFORE loading stats
        updateUIForCurrentIndex();
        
        // Add a small delay to ensure DOM is fully updated
        setTimeout(() => {
            // Load stats panel for the correct index
            loadStatsPanel();
        }, 100);
        
        // Add change event listener
        indexSelector.addEventListener('change', function() {
            const oldIndex = currentIndex;
            currentIndex = this.value;
            console.log(`Switched from ${oldIndex} to ${currentIndex} index`);
            
            // Update UI elements immediately
            updateUIForCurrentIndex();
            
            // Load stats for the new index
            loadStatsPanel();
            
            // Reset the current search to start fresh with the new index
            resetSearch();
            
            // Load all documents for the new index
            loadAllDocuments();
        });
    } else {
        console.warn("Index selector not found, using default index");
        // Still update UI and load stats even if selector isn't found
        updateUIForCurrentIndex();
        // Delay stats loading to ensure proper initialization
        setTimeout(() => {
            loadStatsPanel();
        }, 100);
    }
    
    // Search handlers
    document.getElementById('searchButton')?.addEventListener('click', () => performSearch(1));
    document.getElementById('searchInput')?.addEventListener('keypress', (e) => {
        if (e.key === 'Enter') performSearch(1);
    });

    // Reset handler
    document.getElementById('resetSearch')?.addEventListener('click', () => {
        resetSearch();
        loadAllDocuments(); // Load all documents when search is reset
    });

    // Pagination handlers
    setupPaginationButtons();

    // Debug panel toggle - CORRECTED VERSION
    document.getElementById('debugToggle')?.addEventListener('click', function(e) {
        e.preventDefault();
        console.log("Debug toggle clicked by user");
        
        const panel = document.getElementById('debugPanel');
        if (!panel) {
            console.error("Debug panel element not found!");
            return;
        }
        
        // Toggle the state
        debugPanelState.isOpen = !debugPanelState.isOpen;
        debugPanelState.userToggled = true; // Mark as user-initiated
        
        // Apply the state
        if (debugPanelState.isOpen) {
            panel.style.display = 'block';
            console.log("Debug panel opened by user");
            
            // Update the panel content if we have debug info
            if (debugInfo) {
                updateDebugPanel(debugInfo);
            }
        } else {
            panel.style.display = 'none';
            console.log("Debug panel closed by user");
        }
    });
    
    // Analytics tab handling
    document.querySelectorAll('button[data-bs-toggle="tab"]').forEach(tab => {
        tab.addEventListener('shown.bs.tab', event => {
            const targetId = event.target.getAttribute('data-bs-target');
            if (targetId === '#results-analytics') {
                renderResultsAnalytics();
            }
        });
    });
    
    // Load all documents on page load
    setTimeout(() => {
        console.log('Delayed loadAllDocuments call, currentIndex:', currentIndex);
        loadAllDocuments();
    }, 200);

    // Initialize debug panel state (ensure it starts closed)
    const debugPanel = document.getElementById('debugPanel');
    if (debugPanel) {
        debugPanel.style.display = 'none';
        debugPanelState.isOpen = false;
        debugPanelState.userToggled = false;
    }

}

function setupPaginationButtons() {
    // Remove any existing handlers completely
    const prevBtn = document.getElementById('prevPage');
    const nextBtn = document.getElementById('nextPage');
    
    if (prevBtn) {
        // Clone to remove all event listeners
        const newPrevBtn = prevBtn.cloneNode(true);
        prevBtn.parentNode.replaceChild(newPrevBtn, prevBtn);
        
        // Add single clean handler
        newPrevBtn.addEventListener('click', function(e) {
            e.preventDefault();
            e.stopPropagation();
            console.log('Clean prev click, page:', currentPage);
            if (currentPage > 1) performSearch(currentPage - 1);
        });
    }
    
    if (nextBtn) {
        // Clone to remove all event listeners  
        const newNextBtn = nextBtn.cloneNode(true);
        nextBtn.parentNode.replaceChild(newNextBtn, nextBtn);
        
        // Add single clean handler
        newNextBtn.addEventListener('click', function(e) {
            e.preventDefault();
            e.stopPropagation();
            console.log('Clean next click, page:', currentPage);
            if (currentPage < totalPages) performSearch(currentPage + 1);
        });
    }
}

// Function to update UI based on selected index
function updateUIForCurrentIndex() {

    // Show a clear loading indicator when switching indices
    document.getElementById('statsPanel').innerHTML = '<div class="loading-spinner">Loading...</div>';
    document.getElementById('resultsBody').innerHTML = 
        '<tr><td colspan="9" class="text-center">Loading documents from ' + 
        (currentIndex === 'index' ? 'Primary' : 'Basic') + ' index...</td></tr>';
        
    // Update any UI elements that should change based on index
    const searchInput = document.getElementById('searchInput');
    const indexSelector = document.getElementById('indexSelector');
    const indexSelectorContainer = document.querySelector('.index-selector');
    
    // Update the data-index-name attribute to show the current index name in the indicator
    if (indexSelectorContainer) {
        const selectedOption = indexSelector.options[indexSelector.selectedIndex];
        indexSelectorContainer.setAttribute('data-index-name', selectedOption.text);
    }
    
    // Update the data-index attribute on the selector to apply the appropriate styling
    indexSelector.setAttribute('data-index', currentIndex);
    
    if (currentIndex === 'index') {
        // Primary index UI settings
        searchInput.placeholder = "Enter search terms...";
        document.title = "VERITRACE Search - Primary Match Index";
        
    } else {
        // Basic index UI settings
        searchInput.placeholder = "Search full historical corpus...";
        document.title = "VERITRACE Search - Historical Corpus";
         
    }
}

// Query validation
export function validateProximitySearch(query) {
    const proximityRegex = /(.+?)\s+NEAR\/(\d+)\s+(.+)/;
    if (proximityRegex.test(query)) {
        const [_, term1, distance, term2] = query.match(proximityRegex);
        if (parseInt(distance) > 50) {
            showError("Maximum proximity distance is 50 words");
            return false;
        }
    }
    return true;
}

function diagnosePaginationIssue() {
    console.log('=== PAGINATION DIAGNOSIS ===');
    
    // Check for duplicate elements
    const prevButtons = document.querySelectorAll('#prevPage');
    const nextButtons = document.querySelectorAll('#nextPage');
    
    console.log('Number of prevPage elements:', prevButtons.length);
    console.log('Number of nextPage elements:', nextButtons.length);
    
    if (prevButtons.length > 1) {
        console.error('ERROR: Multiple prevPage elements found!');
        console.log('prevPage elements:', prevButtons);
    }
    
    if (nextButtons.length > 1) {
        console.error('ERROR: Multiple nextPage elements found!');
        console.log('nextPage elements:', nextButtons);
    }
    
    // Check current state
    console.log('Current page state:');
    console.log('- currentPage:', currentPage);
    console.log('- window.currentSearchPage:', window.currentSearchPage);
    console.log('- totalPages:', totalPages);
    
    // Check if buttons are disabled correctly
    if (prevButtons.length > 0) {
        console.log('- prevPage disabled:', prevButtons[0].disabled);
    }
    if (nextButtons.length > 0) {
        console.log('- nextPage disabled:', nextButtons[0].disabled);
    }
    
    console.log('===========================');
}

// Function to load all documents sorted by author
export function loadAllDocuments() {
    // Show loading state
    document.getElementById('resultsBody').innerHTML = 
        '<tr><td colspan="8" class="text-center">Loading all documents...</td></tr>';
    
    try {
        // Select the appropriate endpoint based on the current index
        let allDocsUrl;
        if (currentIndex === 'index') {
            // Primary match index endpoint
            allDocsUrl = `${CONFIG.API_URL}/search/all?sort=author&order=asc`;
        } else {
            // Basic index endpoint
            allDocsUrl = `${CONFIG.API_URL}/basic_search/all?sort=author&order=asc`;
        }
        
        // Make a request to get all documents with sorting by author
        fetch(allDocsUrl)
            .then(response => {
                if (!response.ok) {
                    throw new Error(`Server responded with status: ${response.status}`);
                }
                return response.json();
            })
            .then(data => {
                console.log(`${currentIndex} all documents response:`, data);
                
                // Process and display the results
                const processedData = processSearchResults(data);
                updateSearchStatus(processedData);
                displayResults(processedData);
                
                // Update pagination if needed
                if (processedData.pagination) {
                    totalPages = processedData.pagination.total_pages;
                    currentPage = processedData.pagination.page;
                    updatePagination(processedData.total_docs, currentPage, totalPages);
                }
                
                // Update debug info
                debugInfo = {
                    searchTime: processedData.took,
                    rawResponse: processedData,
                    error: null
                };
                updateDebugPanel(debugInfo);
            })
            .catch(error => {
                console.error(`Error loading documents from ${currentIndex} index:`, error);
                showError(`Error loading documents: ${error.message}`);
            });
    } catch (error) {
        console.error('Error initiating document load:', error);
        showError(`Error: ${error.message}`);
    }
}

// Helper function to ensure consistent state
function ensureConsistentState() {
    const indexSelector = document.getElementById('indexSelector');
    
    // Make sure dropdown matches currentIndex
    if (indexSelector && indexSelector.value !== currentIndex) {
        console.warn(`State inconsistency detected: dropdown=${indexSelector.value}, currentIndex=${currentIndex}`);
        // Decide which one is the source of truth (here we use currentIndex)
        indexSelector.value = currentIndex;
    }
    
    // Update UI to reflect current index
    updateUIForCurrentIndex();
}

// Function to load and display index statistics
export async function loadStatsPanel() {
    
    // Ensure state consistency first
    ensureConsistentState();

    const statsPanel = document.getElementById('statsPanel');
    if (!statsPanel) return;

    // Add safety check to ensure dropdown matches currentIndex
    const indexSelector = document.getElementById('indexSelector');
    if (indexSelector && indexSelector.value !== currentIndex) {
        console.warn(`Index mismatch detected: dropdown=${indexSelector.value}, currentIndex=${currentIndex}`);
        // Synchronize them - decide which one is the source of truth
        // Here we're making currentIndex the source of truth
        indexSelector.value = currentIndex;
        // Update UI to match
        updateUIForCurrentIndex();
    }
    
    try {
        // Use your existing styles with a simple loading message
        statsPanel.innerHTML = '<div class="spinner-border spinner-border-sm text-primary me-2" role="status"></div> Loading index statistics...';
        
        // Select the appropriate stats endpoint based on current index
        let statsUrl;
        if (currentIndex === 'index') {
            statsUrl = `${CONFIG.API_URL}/search/stats`;
        } else {
            statsUrl = `${CONFIG.API_URL}/basic_search/stats`;
        }
        
        const response = await fetch(statsUrl);
        if (!response.ok) {
            throw new Error(`Failed to load stats: ${response.statusText}`);
        }
        
        const data = await response.json();
        
        // Format numbers for display
        const formatNumber = (num) => {
            if (num === undefined || num === null) return "N/A";
            return typeof num === 'number' ? num.toLocaleString() : num;
        };
        
        // Create content with your existing styling, centered and clean design
        // Also add a clear indication of which index is being used
        statsPanel.innerHTML = `
            <div class="text-center mb-3">
                <h5>
                    ${currentIndex === 'index' ? 'Primary' : 'Basic'} Index Statistics
                    <span class="badge ${currentIndex === 'index' ? 'bg-primary' : 'bg-success'} ms-2">
                        ${currentIndex === 'index' ? 'Primary Search' : 'Full Historical Corpus'}
                    </span>
                </h5>
            </div>
            
            <div class="row text-center">
                <div class="col-md-4 mb-3">
                    <div class="card h-100" style="background-color: #f0f7ff;">
                        <div class="card-body">
                            <h6 class="card-subtitle mb-2 text-muted">Unique Files</h6>
                            <h3 class="card-title">${formatNumber(data.unique_files)}</h3>
                        </div>
                    </div>
                </div>
                <div class="col-md-4 mb-3">
                    <div class="card h-100" style="background-color: #f0f7ff;">
                        <div class="card-body">
                            <h6 class="card-subtitle mb-2 text-muted">Documents</h6>
                            <h3 class="card-title">${formatNumber(data.total_segments)}</h3>
                        </div>
                    </div>
                </div>
                <div class="col-md-4 mb-3">
                    <div class="card h-100" style="background-color: #f0f7ff;">
                        <div class="card-body">
                            <h6 class="card-subtitle mb-2 text-muted">Index Size</h6>
                            <h3 class="card-title">${data.store_size_human || "N/A"}</h3>
                        </div>
                    </div>
                </div>
            </div>
            
            <div class="row mt-2">
                <div class="col-12 text-center text-muted small">
                    <strong>Index:</strong> ${data.index_name || "Unknown"} 
                </div>
            </div>
        `;
        
    } catch (error) {
        console.error('Error loading stats:', error);
        statsPanel.innerHTML = `<div class="alert alert-warning">Failed to load index statistics: ${error.message}</div>`;
    }
}

function fixDebugPanel() {
    console.log("Attempting to fix debug panel...");
    
    // Check if elements exist
    const debugToggle = document.getElementById('debugToggle');
    const debugPanel = document.getElementById('debugPanel');
    
    console.log("Debug toggle button exists:", !!debugToggle);
    console.log("Debug panel exists:", !!debugPanel);
    
    if (debugToggle && debugPanel) {
        console.log("Initial debug panel display style:", debugPanel.style.display);
        
        // Remove existing event listeners
        const newToggle = debugToggle.cloneNode(true);
        debugToggle.parentNode.replaceChild(newToggle, debugToggle);
        
        // Add new event listener with robust toggle logic
        newToggle.addEventListener('click', function(e) {
            e.preventDefault(); // Prevent any default behavior
            console.log("Toggle button clicked");
            console.log("Debug panel current style:", debugPanel.style.display);
            
            // Force style update with !important to override any CSS
            if (debugPanel.style.display === 'none') {
                debugPanel.setAttribute('style', 'display: block !important');
                console.log("Set to block");
            } else {
                debugPanel.setAttribute('style', 'display: none !important');
                console.log("Set to none");
            }
            
            // Log the result
            console.log("Debug panel new style:", debugPanel.style.display);
            
            // Add a class toggle as well for additional certainty
            debugPanel.classList.toggle('debug-panel-visible');
        });
        
        // Add a specific CSS class we can target
        const style = document.createElement('style');
        style.textContent = `
            .debug-panel-visible {
                display: block !important;
            }
        `;
        document.head.appendChild(style);
        
        console.log("Debug panel fix applied");
    } else {
        console.error("Could not find debug toggle or debug panel elements");
    }
}

// Add this to your initialization
window.addEventListener('DOMContentLoaded', function() {
    console.log("DOM loaded, initializing debug panel fix");
    setTimeout(fixDebugPanel, 500); // Give a little time for other scripts to initialize
});

// Also create a global function that can be called from the console
window.fixDebugPanel = fixDebugPanel;

// Add these functions to your search/index.js file

// Search Options functionality
function initializeSearchOptions() {
    // Toggle panel icon update
    const toggleButton = document.getElementById('searchOptionsToggle');
    const toggleIcon = document.getElementById('searchOptionsIcon');
    const panel = document.getElementById('searchOptionsPanel');
    
    if (panel && toggleButton && toggleIcon) {
        panel.addEventListener('show.bs.collapse', () => {
            toggleIcon.classList.remove('bi-chevron-down');
            toggleIcon.classList.add('bi-chevron-up');
        });
        
        panel.addEventListener('hide.bs.collapse', () => {
            toggleIcon.classList.remove('bi-chevron-up');
            toggleIcon.classList.add('bi-chevron-down');
        });
    }
    
    // Initialize slider value displays
    initializeSliderValueDisplays();
    
    // Initialize reset functionality
    initializeSearchOptionsReset();
}

function initializeSliderValueDisplays() {
    // Relevance threshold slider
    const relevanceSlider = document.getElementById('relevanceThreshold');
    const relevanceValue = document.getElementById('relevanceValue');
    
    if (relevanceSlider && relevanceValue) {
        relevanceSlider.addEventListener('input', (e) => {
            relevanceValue.textContent = e.target.value;
        });
    }
    
    // Title weight slider
    const titleSlider = document.getElementById('titleWeight');
    const titleValue = document.getElementById('titleWeightValue');
    
    if (titleSlider && titleValue) {
        titleSlider.addEventListener('input', (e) => {
            titleValue.textContent = e.target.value + 'x';
        });
    }
    
    // Author weight slider
    const authorSlider = document.getElementById('authorWeight');
    const authorValue = document.getElementById('authorWeightValue');
    
    if (authorSlider && authorValue) {
        authorSlider.addEventListener('input', (e) => {
            authorValue.textContent = e.target.value + 'x';
        });
    }
    
    // Content weight slider
    const contentSlider = document.getElementById('contentWeight');
    const contentValue = document.getElementById('contentWeightValue');
    
    if (contentSlider && contentValue) {
        contentSlider.addEventListener('input', (e) => {
            contentValue.textContent = e.target.value + 'x';
        });
    }
}

function initializeSearchOptionsReset() {
    const resetButton = document.getElementById('resetSearchOptions');
    
    if (resetButton) {
        resetButton.addEventListener('click', () => {
            resetSearchOptionsToDefaults();
        });
    }
}

function resetSearchOptionsToDefaults() {
    // Reset sliders
    const relevanceSlider = document.getElementById('relevanceThreshold');
    const titleSlider = document.getElementById('titleWeight');
    const authorSlider = document.getElementById('authorWeight');
    const contentSlider = document.getElementById('contentWeight');
    
    if (relevanceSlider) {
        relevanceSlider.value = '0.5';
        document.getElementById('relevanceValue').textContent = '0.5';
    }
    
    if (titleSlider) {
        titleSlider.value = '2.0';
        document.getElementById('titleWeightValue').textContent = '2.0x';
    }
    
    if (authorSlider) {
        authorSlider.value = '1.5';
        document.getElementById('authorWeightValue').textContent = '1.5x';
    }
    
    if (contentSlider) {
        contentSlider.value = '1.0';
        document.getElementById('contentWeightValue').textContent = '1.0x';
    }
    
    // Reset dropdowns
    const maxResults = document.getElementById('maxResults');
    const sortBy = document.getElementById('sortBy');
    
    if (maxResults) maxResults.value = '25';
    if (sortBy) sortBy.value = 'relevance';
    
    // Reset radio buttons
    const fuzzyMatch = document.getElementById('fuzzyMatch');
    if (fuzzyMatch) fuzzyMatch.checked = true;
    
    // Reset checkboxes
    const sortOrder = document.getElementById('sortOrder');
    if (sortOrder) sortOrder.checked = false;
    
    // Reset filter inputs
    const dateStart = document.getElementById('dateRangeStart');
    const dateTo = document.getElementById('dateRangeTo');
    const languageFilter = document.getElementById('languageFilter');
    
    if (dateStart) dateStart.value = '';
    if (dateTo) dateTo.value = '';
    if (languageFilter) languageFilter.value = '';
    
    console.log('Search options reset to defaults');
}

// Function to get current search options (for future implementation)
export function getCurrentSearchOptions() {
    const relevanceThreshold = document.getElementById('relevanceThreshold')?.value || '0.5';
    const maxResults = document.getElementById('maxResults')?.value || '25';
    const matchType = document.querySelector('input[name="matchType"]:checked')?.value || 'fuzzy';
    const titleWeight = document.getElementById('titleWeight')?.value || '2.0';
    const authorWeight = document.getElementById('authorWeight')?.value || '1.5';
    const contentWeight = document.getElementById('contentWeight')?.value || '1.0';
    const sortBy = document.getElementById('sortBy')?.value || 'relevance';
    const sortOrder = document.getElementById('sortOrder')?.checked || false;
    const dateRangeStart = document.getElementById('dateRangeStart')?.value || '';
    const dateRangeTo = document.getElementById('dateRangeTo')?.value || '';
    const languageFilter = document.getElementById('languageFilter')?.value || '';
    
    return {
        relevanceThreshold: parseFloat(relevanceThreshold),
        maxResults: parseInt(maxResults),
        matchType,
        fieldWeights: {
            title: parseFloat(titleWeight),
            author: parseFloat(authorWeight),
            content: parseFloat(contentWeight)
        },
        sorting: {
            field: sortBy,
            reverse: sortOrder
        },
        filters: {
            dateRange: {
                start: dateRangeStart ? parseInt(dateRangeStart) : null,
                end: dateRangeTo ? parseInt(dateRangeTo) : null
            },
            language: languageFilter
        }
    };
}