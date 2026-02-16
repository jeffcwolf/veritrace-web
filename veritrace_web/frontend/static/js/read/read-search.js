// read-search.js
export { checkUrlForReadDocument };
import { showError } from '/static/js/utils.js';
import { replaceManifest } from '/static/js/read/index.js';

// State for read search functionality
let readSearchState = {
    results: [],
    filters: {
        language: '',
        date: '',
        author: ''
    },
    isLoading: false
};

// Available filter options
let filterOptions = {
    languages: [],
    dates: [],
    authors: []
};

/**
 * Initialize the document search functionality for Read mode
 */
export function initializeReadSearch() {
    console.log('🔍 DIAGNOSIS: initializeReadSearch called');
    console.log('🔍 Looking for elements:');
    console.log('- read-search-input:', document.getElementById('read-search-input'));
    console.log('- read-search-button:', document.getElementById('read-search-button'));
    
    // Set up event listeners
    const searchInput = document.getElementById('read-search-input');
    const searchButton = document.getElementById('read-search-button');
    const languageFilter = document.getElementById('read-filter-language');
    const dateFilter = document.getElementById('read-filter-date');
    const authorFilter = document.getElementById('read-filter-author');
    const clearFiltersButton = document.getElementById('read-clear-filters');
    
    if (!searchInput || !searchButton) {
        console.error('❌ ERROR: Read search input or button not found');
        return;
    }

    function setupAutocomplete() {
        const searchInput = document.getElementById('read-search-input');
        
        if (!searchInput) {
            console.error('❌ ERROR: Search input not found for autocomplete');
            return;
        }
        
        // Create autocomplete container
        const autocompleteContainer = document.createElement('div');
        autocompleteContainer.id = 'read-autocomplete-container';
        autocompleteContainer.className = 'autocomplete-container';
        autocompleteContainer.style.display = 'none';
        searchInput.parentNode.appendChild(autocompleteContainer);
        
        // Position it under the input
        const updatePosition = () => {
            const rect = searchInput.getBoundingClientRect();
            autocompleteContainer.style.top = `${rect.bottom}px`;
            autocompleteContainer.style.left = `${rect.left}px`;
            autocompleteContainer.style.width = `${rect.width}px`;
        };
        
        window.addEventListener('resize', updatePosition);
        
        // Setup delayed input handling
        let debounceTimer;
        
        searchInput.addEventListener('input', () => {
            const query = searchInput.value.trim();
            
            // Clear previous timer
            clearTimeout(debounceTimer);
            
            // Hide container if query is too short
            if (query.length < 2) {
                autocompleteContainer.style.display = 'none';
                return;
            }
            
            // Set new timer for 300ms delay
            debounceTimer = setTimeout(() => {
                // Call API for suggestions
                fetch(`/api/read/author-suggestions?q=${encodeURIComponent(query)}`)
                    .then(response => {
                        if (!response.ok) {
                            throw new Error('Failed to get suggestions');
                        }
                        return response.json();
                    })
                    .then(data => {
                        const suggestions = data.suggestions || [];
                        
                        if (suggestions.length === 0) {
                            autocompleteContainer.style.display = 'none';
                            return;
                        }
                        
                        // Update position and display container
                        updatePosition();
                        autocompleteContainer.style.display = 'block';
                        
                        // Generate HTML for suggestions
                        autocompleteContainer.innerHTML = suggestions.map(suggestion => 
                            `<div class="autocomplete-item">${suggestion}</div>`
                        ).join('');
                        
                        // Add click handlers to suggestions
                        document.querySelectorAll('.autocomplete-item').forEach(item => {
                            item.addEventListener('click', () => {
                                searchInput.value = item.textContent;
                                autocompleteContainer.style.display = 'none';
                                performReadSearch(item.textContent);
                            });
                        });
                    })
                    .catch(error => {
                        console.error('❌ ERROR: Autocomplete error:', error);
                        autocompleteContainer.style.display = 'none';
                    });
            }, 300);
        });
        
        // Hide autocomplete when clicking outside
        document.addEventListener('click', (event) => {
            if (!searchInput.contains(event.target) && !autocompleteContainer.contains(event.target)) {
                autocompleteContainer.style.display = 'none';
            }
        });
    }
    
    // Load initial filter options
    loadFilterOptions();
    
    // Set up search button click
    searchButton.addEventListener('click', () => {
        performReadSearch(searchInput.value);
    });
    
    // Set up enter key in search input
    searchInput.addEventListener('keypress', (e) => {
        if (e.key === 'Enter') {
            performReadSearch(searchInput.value);
        }
    });
    
    // Set up filter change events
    if (languageFilter) {
        languageFilter.addEventListener('change', () => {
            readSearchState.filters.language = languageFilter.value;
            applyFilters();
        });
    }
    
    if (dateFilter) {
        dateFilter.addEventListener('change', () => {
            readSearchState.filters.date = dateFilter.value;
            applyFilters();
        });
    }
    
    if (authorFilter) {
        authorFilter.addEventListener('change', () => {
            readSearchState.filters.author = authorFilter.value;
            applyFilters();
        });
    }
    
    // Set up clear filters button
    if (clearFiltersButton) {
        clearFiltersButton.addEventListener('click', () => {
            // Reset all filters
            readSearchState.filters = {
                language: '',
                date: '',
                author: ''
            };
            
            // Reset select elements
            if (languageFilter) languageFilter.value = '';
            if (dateFilter) dateFilter.value = '';
            if (authorFilter) authorFilter.value = '';
            
            // Apply the cleared filters
            applyFilters();
        });
    }

    setupAutocomplete();
    
    console.log('✅ DIAGNOSIS: Read document search initialized');
}

/**
 * Load available filter options from the server
 */
function loadFilterOptions() {
    console.log('🔍 DIAGNOSIS: Loading filter options for Read mode');
    
    fetch('/api/read/filter-options')
        .then(response => {
            if (!response.ok) {
                throw new Error('Failed to fetch filter options');
            }
            return response.json();
        })
        .then(data => {
            console.log('✅ DIAGNOSIS: Filter options loaded:', data);
            
            // Store filter options
            filterOptions = data;
            
            // Populate filter dropdowns
            populateFilterDropdowns();
        })
        .catch(error => {
            console.error('❌ ERROR: Failed to load filter options:', error);
            
            // Provide some sample filters for testing
            filterOptions = {
                languages: ['English', 'German', 'Latin', 'Greek'],
                dates: ['1400-1500', '1501-1600', '1601-1700', '1701-1800', '1801-1900'],
                authors: ['Unknown', 'Erasmus', 'Luther', 'Melanchthon']
            };
            
            // Populate with sample data
            populateFilterDropdowns();
        });
}

/**
 * Populate the filter dropdown menus with available options
 */
function populateFilterDropdowns() {
    const languageFilter = document.getElementById('read-filter-language');
    const dateFilter = document.getElementById('read-filter-date');
    const authorFilter = document.getElementById('read-filter-author');
    
    // Populate language filter
    if (languageFilter && filterOptions.languages) {
        filterOptions.languages.forEach(language => {
            const option = document.createElement('option');
            option.value = language;
            option.textContent = language;
            languageFilter.appendChild(option);
        });
    }
    
    // Populate date filter
    if (dateFilter && filterOptions.dates) {
        filterOptions.dates.forEach(date => {
            const option = document.createElement('option');
            option.value = date;
            option.textContent = date;
            dateFilter.appendChild(option);
        });
    }
    
    // Populate author filter
    if (authorFilter && filterOptions.authors) {
        filterOptions.authors.forEach(author => {
            const option = document.createElement('option');
            option.value = author;
            option.textContent = author;
            authorFilter.appendChild(option);
        });
    }
    
    console.log('✅ DIAGNOSIS: Read filter dropdowns populated');
}

/**
 * Perform a search with the given query
 * @param {string} query - The search query
 */
function performReadSearch(query) {
    console.log('🔍 DIAGNOSIS: Performing author search with query:', query);
    
    // Show loading state
    const searchResultsContainer = document.getElementById('read-search-results-container');
    const searchResults = document.getElementById('read-search-results');
    const searchResultsCount = document.getElementById('read-search-results-count');
    
    if (!searchResultsContainer || !searchResults || !searchResultsCount) {
        console.error('❌ ERROR: Read search results container not found');
        return;
    }
    
    // Update UI for loading state
    readSearchState.isLoading = true;
    searchResults.innerHTML = '<div class="text-center py-3"><div class="spinner-border" role="status"><span class="sr-only">Loading...</span></div><p class="mt-2">Searching for author...</p></div>';
    searchResultsContainer.style.display = 'block';
    
    // Make API request - simplified to only search for author
    fetch(`/api/read/search?q=${encodeURIComponent(query)}`)
        .then(response => {
            if (!response.ok) {
                throw new Error('Search request failed');
            }
            return response.json();
        })
        .then(data => {
            console.log('✅ DIAGNOSIS: Author search results received:', data);
            
            // Store results
            readSearchState.results = data.documents || [];
            readSearchState.isLoading = false;
            
            // Display results
            displaySearchResults();
        })
        .catch(error => {
            console.error('❌ ERROR: Author search failed:', error);
            
            readSearchState.isLoading = false;
            searchResults.innerHTML = `<div class="alert alert-danger">Search failed: ${error.message}</div>`;
        });
}

/**
 * Display search results in the results container
 */
function displaySearchResults() {
    console.log('🔍 DIAGNOSIS: Displaying read search results');
    
    const searchResultsContainer = document.getElementById('read-search-results-container');
    const searchResults = document.getElementById('read-search-results');
    const searchResultsCount = document.getElementById('read-search-results-count');
    
    if (!searchResultsContainer || !searchResults || !searchResultsCount) {
        console.error('❌ ERROR: Read search results container not found');
        return;
    }
    
    // Apply filters to results
    const filteredResults = applyFiltersToResults();
    
    // Update count
    searchResultsCount.textContent = filteredResults.length;
    
    // Clear previous results
    searchResults.innerHTML = '';
    
    if (filteredResults.length === 0) {
        searchResults.innerHTML = '<div class="alert alert-info">No documents found matching your search criteria.</div>';
        return;
    }
    
    // Create result items
    filteredResults.forEach(doc => {
        const resultItem = document.createElement('a');
        resultItem.href = '#';
        resultItem.className = 'list-group-item list-group-item-action';
        resultItem.dataset.manifest = doc.manifestUrl;
        resultItem.dataset.id = doc.id;
        
        // Create result item content
        resultItem.innerHTML = `
            <div class="d-flex w-100 justify-content-between">
                <h5 class="mb-1">${doc.title || 'Untitled Document'}</h5>
                <small>${doc.date || 'Unknown date'}</small>
            </div>
            <p class="mb-1">Author: ${doc.author || 'Unknown'}</p>
            <small>Language: ${doc.language || 'Unknown'}</small>
        `;
        
        // Add click event to load the document
        resultItem.addEventListener('click', (e) => {
            e.preventDefault();
            console.log('🔍 DIAGNOSIS: Search result clicked:', doc);
            loadDocument(doc);
        });
        
        searchResults.appendChild(resultItem);
    });
    
    console.log('✅ DIAGNOSIS: Read search results displayed');
}

/**
 * Apply current filters to the search results
 * @returns {Array} Filtered results
 */
function applyFiltersToResults() {
    const { language, date, author } = readSearchState.filters;
    
    // Filter the results based on the current filter values
    return readSearchState.results.filter(doc => {
        // Apply language filter
        if (language && doc.language !== language) {
            return false;
        }
        
        // Apply date filter
        if (date && doc.date !== date) {
            return false;
        }
        
        // Apply author filter
        if (author && doc.author !== author) {
            return false;
        }
        
        return true;
    });
}

/**
 * Apply current filters and update the displayed results
 */
function applyFilters() {
    console.log('🔍 DIAGNOSIS: Applying filters to read search:', readSearchState.filters);
    
    // Only update if we have results
    if (readSearchState.results.length > 0) {
        displaySearchResults();
    }
}

/**
 * Simple success message function (since showSuccess doesn't exist in utils.js)
 * @param {string} message - Success message to display
 */
function showSuccess(message) {
    console.log('✅ SUCCESS:', message);
    
    // Create a simple toast-like success message
    const successDiv = document.createElement('div');
    successDiv.className = 'alert alert-success alert-dismissible fade show position-fixed';
    successDiv.style.cssText = 'top: 20px; right: 20px; z-index: 9999; max-width: 400px;';
    successDiv.innerHTML = `
        ${message}
        <button type="button" class="btn-close" data-bs-dismiss="alert" aria-label="Close"></button>
    `;
    
    document.body.appendChild(successDiv);
    
    // Auto-remove after 3 seconds
    setTimeout(() => {
        if (successDiv.parentNode) {
            successDiv.parentNode.removeChild(successDiv);
        }
    }, 3000);
}

/**
 * Open document in Mirador viewer (adapted from document.js)
 * @param {string} bsbId - The BSB document ID
 */
async function openDocumentInMiradorFromSearch(bsbId) {
    // Construct the IIIF manifest URL for BSB
    const manifestUrl = `https://api.digitale-sammlungen.de/iiif/presentation/v2/${bsbId}/manifest`;
    
    console.log(`Attempting to load BSB manifest for ${bsbId} in Mirador viewer`);
    
    // First, switch to the Read mode tab
    const readModeBtn = document.querySelector('.mode-btn[data-mode="read"]');
    if (readModeBtn) {
        // This will trigger the mode change
        readModeBtn.click();
        console.log("Clicked the Read mode button");
        
        // Give the tab a moment to activate before loading the manifest
        return new Promise((resolve, reject) => {
            setTimeout(() => {
                // Import the read module
                import('../read/index.js').then(readModule => {
                    // Use the replaceManifest function
                    if (typeof readModule.replaceManifest === 'function') {
                        console.log("Calling replaceManifest with manifest:", manifestUrl);
                        readModule.replaceManifest(manifestUrl, 0);
                        resolve();
                    } else {
                        console.error("replaceManifest function not found in read module");
                        reject(new Error("Could not replace the current document. Try refreshing the page."));
                    }
                }).catch(error => {
                    console.error('Error importing read module:', error);
                    reject(new Error('Could not load the document viewer. Please try again.'));
                });
            }, 1000); // Timeout to ensure mode switching completes
        });
    } else {
        console.error('Read mode button not found');
        throw new Error('Could not find the document viewer tab. Please navigate to the Read tab manually.');
    }
}

/**
 * Extract BSB ID from document information
 * @param {Object} doc - The document object
 * @returns {string|null} - The BSB ID if found, null otherwise
 */
function extractBsbId(doc) {
    // Try to extract BSB ID from various sources
    let bsbId = null;
    
    // Method 1: From document ID
    if (doc.id && doc.id.startsWith('bsb')) {
        bsbId = doc.id.includes('.') ? doc.id.split('.')[0] : doc.id;
    }
    
    // Method 2: From filename if available
    if (!bsbId && doc.filename && doc.filename.startsWith('bsb')) {
        bsbId = doc.filename.includes('.') ? doc.filename.split('.')[0] : doc.filename;
    }
    
    // Method 3: From manifestUrl if it contains BSB pattern
    if (!bsbId && doc.manifestUrl) {
        const bsbMatch = doc.manifestUrl.match(/bsb\d+/);
        if (bsbMatch) {
            bsbId = bsbMatch[0];
        }
    }
    
    console.log('🔍 DIAGNOSIS: Extracted BSB ID:', bsbId, 'from document:', doc);
    return bsbId;
}

/**
 * Load a document in the Mirador viewer using existing document.js functionality
 * @param {Object} doc - The document to load (renamed from 'document' to avoid conflicts)
 */
async function loadDocument(doc) {
    console.log('🔍 DIAGNOSIS: Loading document in read mode:', doc);
    
    try {
        // Show loading indicator
        const loadingMessage = document.createElement('div');
        loadingMessage.id = 'manifest-loading';
        loadingMessage.className = 'alert alert-info';
        loadingMessage.innerHTML = '<div class="spinner-border spinner-border-sm mr-2" role="status"></div>Loading document...';
        
        // Find a place to show the loading message
        const searchResults = document.getElementById('read-search-results');
        if (searchResults) {
            searchResults.prepend(loadingMessage);
        }
        
        // Extract BSB ID from the document
        const bsbId = extractBsbId(doc);
        
        if (!bsbId) {
            throw new Error('Could not extract BSB ID from document. This document may not be from BSB or cannot be viewed in IIIF format.');
        }
        
        console.log('✅ DIAGNOSIS: Found BSB ID:', bsbId, 'loading document...');
        
        // Use the existing openDocumentInMirador function from document.js
        // This function handles switching to Read mode and loading the document
        await openDocumentInMiradorFromSearch(bsbId);
        
        // Remove loading message
        const loadingElement = document.getElementById('manifest-loading');
        if (loadingElement) {
            loadingElement.remove();
        }
        
        // Show success message
        showSuccess(`Loaded: ${doc.title || 'Document'}`);
        
        // Update URL with document ID for bookmarking
        if (doc.id) {
            const url = new URL(window.location.href);
            url.searchParams.set('doc', doc.id);
            window.history.pushState({}, '', url.toString());
        }
        
        // Hide search results after successful load (optional)
        setTimeout(() => {
            const searchResultsContainer = document.getElementById('read-search-results-container');
            if (searchResultsContainer) {
                searchResultsContainer.style.display = 'none';
            }
        }, 2000);
        
    } catch (error) {
        console.error('❌ ERROR: Failed to load document:', error);
        
        // Remove loading message if it exists
        const loadingElement = document.getElementById('manifest-loading');
        if (loadingElement) {
            loadingElement.remove();
        }
        
        // Try to provide helpful error message
        let errorMessage = `Failed to load document: ${error.message}`;
        
        if (error.message.includes('BSB ID')) {
            errorMessage += '\n\nThis document may not be from the Bavarian State Library (BSB) digital collection, or the filename format is not recognized.';
        }
        
        showError(errorMessage);
        
        // For debugging: log the full document object
        console.log('🔍 DEBUG: Full document object:', JSON.stringify(doc, null, 2));
        console.log('🔍 DEBUG: Available document properties:', Object.keys(doc));
    }
}

/**
 * Check URL for document ID and load if present
 */
function checkUrlForReadDocument() {
    const urlParams = new URLSearchParams(window.location.search);
    const docId = urlParams.get('doc');
    
    if (docId) {
        console.log('🔍 DIAGNOSIS: Found document ID in URL for read mode:', docId);
        
        // Fetch document details by ID
        fetch(`/api/read/document/${docId}`)
            .then(response => {
                if (!response.ok) {
                    throw new Error('Failed to fetch document');
                }
                return response.json();
            })
            .then(doc => {
                if (doc && doc.manifestUrl) {
                    loadDocument(doc);
                }
            })
            .catch(error => {
                console.error('❌ ERROR: Failed to load document from URL:', error);
            });
    }
}