// results.js
// Handles processing and display of search results

import { CONFIG } from '../config.js';
import { escapeHtml, downloadFile, showError } from '../utils.js';
import { loadDocument } from '../document/document.js';

// Results state
let allResults = [];
let currentSort = { column: 'score', ascending: false };

// Global variable to store analytics data
let currentAnalytics = null;

// Analytics configuration // Default to 60%, but user can change this
const ANALYTICS_CONFIG = {
    relevanceThreshold: 60
};

// Initialize results handling
export function initializeResultsHandling() {
    // Add CSS for snippets and highlights
    addSnippetStyles();
    
    // Export handlers
    document.getElementById('saveAsCsv')?.addEventListener('click', exportToCsv);
    document.getElementById('saveAsMarkdown')?.addEventListener('click', exportToMarkdown);
    document.addEventListener('DOMContentLoaded', addCustomLanguageColors);
    
    // Sort handlers
    document.querySelectorAll('th[data-sort]').forEach(th => {
        th.addEventListener('click', () => {
            const column = th.dataset.sort;
            if (currentSort.column === column) {
                currentSort.ascending = !currentSort.ascending;
            } else {
                currentSort.column = column;
                currentSort.ascending = true;
            }
            updateSortIndicators();
            
            // Re-sort the results without a new search
            allResults.sort((a, b) => {
                let valA = a[column] || '';
                let valB = b[column] || '';
                
                if (typeof valA === 'number' && typeof valB === 'number') {
                    return currentSort.ascending ? valA - valB : valB - valA;
                } else {
                    valA = String(valA).toLowerCase();
                    valB = String(valB).toLowerCase();
                    return currentSort.ascending ? 
                        valA.localeCompare(valB) : valB.localeCompare(valA);
                }
            });
            
            displayResults({ 
                hits: allResults, 
                total_docs: allResults.length,
                total_hits: calculateTotalHits(allResults)
            });
        });
    });

    // Make sure threshold controls are set up when analytics tab is clicked
    document.getElementById('results-analytics-tab')?.addEventListener('shown.bs.tab', function() {
        // Ensure the threshold controls are properly initialized
        addThresholdControlListeners();
    });
}

// Calculate total hits from all results
function calculateTotalHits(results) {
    return results.reduce((total, hit) => total + (hit.hit_count || 0), 0);
}

// Keep processSearchResults but simplify it to handle already-grouped results
export function processSearchResults(data) {
    if (!data || !data.hits || !Array.isArray(data.hits)) {
        return data;
    }
    
    // The backend now sends already grouped documents, so we just need 
    // to ensure each document has all the expected properties
    const processedHits = data.hits.map(doc => {
        return {
            ...doc,
            // Ensure these properties exist with default values if missing
            hit_count: doc.hit_count || (doc.snippets ? doc.snippets.length : 0),
            relative_score: doc.relative_score || 
                (doc.score && data.max_score ? Math.round((doc.score / data.max_score * 100)) : 0)
        };
    });
    
    // Store in module state if needed
    if (typeof allResults !== 'undefined') {
        allResults = processedHits;
    }
    
    // Return processed data
    return {
        ...data,
        hits: processedHits
    };
}


// Display the Results
export function displayResults(data) {
    if (!data.hits || !data.hits.length) {
        showNoResults();
        return;
    }

    // Add our custom language colors
    addCustomLanguageColors();

    const resultsBody = document.getElementById('resultsBody');
    if (!resultsBody) return;

    // FIX: Use the same currentPage source as updatePagination
    const currentPageNum = window.currentSearchPage || 1;
    const resultsPerPage = CONFIG.RESULTS_PER_PAGE;
    const startingRowNum = ((currentPageNum - 1) * resultsPerPage) + 1;

    // Debug to verify row numbering
    console.log('ROW DEBUG: Page', currentPageNum, 'Starting row:', startingRowNum);

    resultsBody.innerHTML = data.hits.map((doc, index) => `
        <tr>
            <td>${startingRowNum + index}</td>
            <td><a href="#" class="document-link" data-path="${escapeHtml(doc.doc_id || doc.filename)}" 
                data-doc-id="${escapeHtml(doc.doc_id || doc.filename)}">${escapeHtml(doc.filename || 'Unnamed Document')}</a></td>
            <td>${escapeHtml(doc.title || 'Untitled')}</td>
            <td>${escapeHtml(doc.author || 'Unknown')}</td>
            <td>${escapeHtml(doc.date || 'Unknown')}</td>
            <td>
                ${getLanguageBadge(doc.language, doc.multilingual)}
            </td>
            <td>${data.is_all_documents ? '-' : (doc.relative_score ? `${doc.relative_score}%` : (doc.score ? doc.score.toFixed(2) : 'N/A'))}</td>
            <td>${data.is_all_documents ? '-' : (doc.hit_count || 0)}</td>
            <td class="snippets-column">
                ${data.is_all_documents ? 
                    '<div class="text-muted small">Search to see matching content</div>' : 
                    createSnippetsHtml(doc.snippets, doc.hit_count)}
            </td>
            <td class="actions-column">
                <div class="action-icons">
                    <button class="action-btn" data-action="document-view" data-doc-id="${escapeHtml(doc.doc_id || doc.filename)}" title="Document View">📄</button>
                    <button class="action-btn" data-action="analytics" title="Results Analytics">📊</button>
                    <button class="action-btn" data-action="iiif" data-doc-id="${escapeHtml(doc.doc_id || doc.filename)}" title="IIIF Viewer">🖼️</button>
                </div>
            </td>
        </tr>
    `).join('');

    attachDocumentLinkListeners();
    initializeSnippetToggles();
    
    // Update results summary
    updateResultsSummary(data.total_docs || 0, data.total_hits || 0, data);
}

// Helper function to get current page number
function getCurrentPageNumber() {
    // Try to get from pagination display first
    const pageInfo = document.getElementById('pageInfo');
    if (pageInfo) {
        const match = pageInfo.textContent.match(/Page (\d+) of/);
        if (match) {
            return parseInt(match[1]);
        }
    }
    
    // Fallback to imported currentPage from search.js
    // We'll need to export currentPage from index.js
    return window.currentSearchPage || 1;
}


// Create HTML for snippets with collapsible sections
function createSnippetsHtml(snippets, totalMatches) {
    if (!snippets || snippets.length === 0) {
        return '<div class="text-muted">No preview available</div>';
    }

    // Display settings
    const initialVisible = 3;     // Always show top 3 snippets
    const maxCollapsible = 7;     // Show up to 7 more in collapsible section
    const maxTotal = initialVisible + maxCollapsible;  // Maximum of 10 snippets total
    
    // Get the initial snippets to display
    const initialSnippets = snippets.slice(0, initialVisible);
    
    // Generate HTML for the initial visible snippets
    let html = initialSnippets.map(snippet => 
        `<div class="snippet mb-2">${snippet}</div>`
    ).join('');

    // Determine how many additional snippets to show in the collapsible section
    const remainingSnippets = snippets.slice(initialVisible, maxTotal);
    const notShownCount = Math.max(0, totalMatches - snippets.length);
    
    // Add collapsible section if we have more snippets to show
    if (remainingSnippets.length > 0) {
        const remainingSnippetsHtml = remainingSnippets.map(snippet => 
            `<div class="snippet mb-2">${snippet}</div>`
        ).join('');

        html += `
            <div class="mt-2">
                <button class="btn btn-sm btn-outline-secondary toggle-snippets" 
                        data-expanded="false">
                    <span class="arrow">▶</span> Show ${remainingSnippets.length} more snippet${remainingSnippets.length !== 1 ? 's' : ''}
                </button>
                <div class="additional-snippets" style="display: none;">
                    ${remainingSnippetsHtml}
                    ${notShownCount > 0 ? 
                        `<div class="text-muted small mt-2 pt-2 border-top">
                            ${notShownCount} additional match${notShownCount !== 1 ? 'es' : ''} not shown. 
                            <a href="#" class="view-document-link">View full document</a> to see all matches.
                        </div>` : 
                        ''}
                </div>
            </div>
        `;
    } 
    // If no collapsible section but we have additional matches not shown
    else if (notShownCount > 0) {
        html += `
            <div class="mt-2 text-muted small">
                ${notShownCount} additional match${notShownCount !== 1 ? 'es' : ''} not shown.
                <a href="#" class="view-document-link">View full document</a> to see all matches.
            </div>
        `;
    }

    return html;
}

// Attach event handlers for the view-document-link elements
function attachDocumentLinkListeners() {
    // Handle regular document links
    document.querySelectorAll('.document-link').forEach(link => {
        link.addEventListener('click', (e) => {
            e.preventDefault();
            loadDocument(link.dataset.path || link.dataset.docId);
        });
    });
    
    // Handle "View full document" links in snippet sections
    document.querySelectorAll('.view-document-link').forEach(link => {
        link.addEventListener('click', (e) => {
            e.preventDefault();
            // Find the closest document link in the same table row
            const row = link.closest('tr');
            if (row) {
                const docLink = row.querySelector('.document-link');
                if (docLink) {
                    loadDocument(docLink.dataset.path || docLink.dataset.docId);
                }
            }
        });
    });

    attachActionButtonListeners();
}

// Initialize snippet toggle functionality
export function initializeSnippetToggles() {
    document.querySelectorAll('.toggle-snippets').forEach(button => {
        button.addEventListener('click', function() {
            const expanded = this.getAttribute('data-expanded') === 'true';
            const additionalSnippets = this.nextElementSibling;
            const arrow = this.querySelector('.arrow');
            
            if (expanded) {
                // Collapse
                additionalSnippets.style.display = 'none';
                this.setAttribute('data-expanded', 'false');
                arrow.textContent = '▶';
                
                // Get the number of snippets to update button text
                const snippetCount = additionalSnippets.querySelectorAll('.snippet').length;
                this.innerHTML = `<span class="arrow">▶</span> Show ${snippetCount} more snippet${snippetCount !== 1 ? 's' : ''}`;
            } else {
                // Expand
                additionalSnippets.style.display = 'block';
                this.setAttribute('data-expanded', 'true');
                arrow.textContent = '▼';
                this.innerHTML = `<span class="arrow">▼</span> Hide additional snippets`;
            }
        });
    });
}

// Show message when no results found
function showNoResults() {
    const resultsBody = document.getElementById('resultsBody');
    if (resultsBody) {
        resultsBody.innerHTML = `
            <tr>
                <td colspan="9" class="text-center text-muted">
                    No results found
                </td>
            </tr>
        `;
    }

    // Clear pagination info
    const pageInfo = document.getElementById('pageInfo');
    if (pageInfo) {
        pageInfo.textContent = '';
    }

    // Update results summary
    updateResultsSummary(0, 0);
}

// Update results summary display
function updateResultsSummary(totalDocs, totalMatches, data) {
    // Calculate total snippets from the data if available
    const totalSnippets = data?.total_snippets || 
                         data?.hits?.reduce((sum, doc) => sum + (doc.snippet_count || 0), 0) || 
                         '?';
    
    // Update summary tab content
    const summaryTab = document.getElementById('summary');
    if (summaryTab) {
        // Check if this is "show all" mode
        if (data && data.is_all_documents) {
            summaryTab.innerHTML = `
                <div class="d-flex flex-column">
                    <div class="results-count mb-3">
                        Showing all <span class="fw-bold">${totalDocs.toLocaleString()}</span> documents
                    </div>
                    <div class="text-muted small">
                        <p>Use the search box above to find specific content</p>
                        <p>Click on document titles to view their content</p>
                    </div>
                </div>
            `;
        } else {
            // Normal search results summary with updated terminology
            summaryTab.innerHTML = `
                <div class="d-flex flex-column">
                    <div class="results-count mb-3">
                        Found <span class="fw-bold">${totalDocs.toLocaleString()}</span> documents
                        containing <span class="fw-bold">${totalMatches.toLocaleString()}</span> matches
                        in <span class="fw-bold">${totalSnippets.toLocaleString()}</span> snippets
                    </div>
                    <div class="text-muted small">
                        Click other tabs for detailed analysis
                    </div>
                </div>
            `;
        }
    }

    // Update document title
    if (data && data.is_all_documents) {
        document.title = `VERITRACE - ${totalDocs} Documents`;
    } else {
        document.title = totalDocs > 0 
            ? `VERITRACE Search (${totalDocs} results)`
            : 'VERITRACE Search';
    }
}

// Update search status display
export function updateSearchStatus(data) {
    const searchStatus = document.getElementById('searchStatus');
    if (searchStatus) {
        // Only show status if we have results
        if (data && data.hits && data.hits.length > 0) {
            searchStatus.style.display = 'block';
            
            // Check if this is "show all" mode
            if (data.is_all_documents) {
                // Show a different message for all documents view
                searchStatus.innerHTML = `
                    <div class="d-flex justify-content-between align-items-center">
                        <div>
                            <strong>Showing all documents:</strong> 
                            <span class="badge bg-primary">${data.total_docs || 0}</span> documents in corpus
                        </div>
                        <div class="query-time small text-muted">
                            Sorted by author
                        </div>
                    </div>
                    <div class="text-muted small mt-1">
                        Enter search terms above to find specific content
                    </div>
                `;
            } else {
                // Regular search results message
                searchStatus.innerHTML = `
                    <div class="d-flex justify-content-between align-items-center">
                        <div>
                            <strong>Corpus Results:</strong> 
                            <span class="badge bg-primary">${data.total_docs || 0}</span> documents containing 
                            <span class="badge bg-secondary">${data.total_hits || 0}</span> total matches
                        </div>
                        <div class="query-time small text-muted">
                            (${data.took || 0}ms)
                        </div>
                    </div>
                `;
            }
        } else {
            searchStatus.style.display = 'none';
        }
    }
}

// Update pagination display
export function updatePagination(totalResults, currentPage, totalPages) {
    // Debug: See where multiple calls come from
    console.log('updatePagination called from:');
    console.trace();

    const pageInfo = document.getElementById('pageInfo');
    const prevButton = document.getElementById('prevPage');
    const nextButton = document.getElementById('nextPage');
    
    if (pageInfo) {
        if (totalResults > 0) {
            // Calculate the document range we're showing
            const docsPerPage = CONFIG.RESULTS_PER_PAGE;
            const start = ((currentPage - 1) * docsPerPage) + 1;
            const end = Math.min(currentPage * docsPerPage, totalResults);
            
            // DEBUG: Log the calculation
            console.log('=== PAGINATION DEBUG ===');
            console.log('CONFIG.RESULTS_PER_PAGE:', CONFIG.RESULTS_PER_PAGE);
            console.log('currentPage:', currentPage);
            console.log('Calculation: ((', currentPage, '- 1) *', docsPerPage, ') + 1 =', start);
            console.log('Expected for page 2: 11, Actual:', start);
            console.log('========================');
            
            pageInfo.textContent = `Showing documents ${start}-${end} of ${totalResults.toLocaleString()} (Page ${currentPage} of ${totalPages})`;
        } else {
            pageInfo.textContent = '';
        }
    }

    if (prevButton) prevButton.disabled = currentPage <= 1;
    if (nextButton) nextButton.disabled = currentPage >= totalPages || totalPages <= 1;
}


// Export results to CSV - updated function
function exportToCsv() {
    // Get the search query
    const query = document.getElementById('searchInput')?.value || 'all-documents';
    
    // Create a consistent formatted date/time string for both filename and CSV content
    const now = new Date();
    // Create a formatted date string like "2025-05-20-1012PM"
    const formattedDate = now.toLocaleString('en-US', {
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
        hour12: false
    }).replace(/[/:,\s]/g, '-');
    
    // Create a sanitized version of the query for the filename
    const sanitizedQuery = query.replace(/[\W_]+/g, '-').substring(0, 30);
    
    // Create the filename
    const filename = `veritrace-search_query-${sanitizedQuery}-${formattedDate}.csv`;
    
    // Headers from the results table - removed Path column
    const headers = ['Filename', 'Title', 'Author', 'Date', 'Language', 'Relevance(%)', 'Matches', 'Search Query'];
    
    // Show processing indicator
    const exportButton = document.getElementById('saveAsCsv');
    const originalText = exportButton.textContent;
    exportButton.innerHTML = '<span class="spinner-border spinner-border-sm me-1"></span> Preparing CSV...';
    exportButton.disabled = true;
    
    // Create status display in the UI
    const statusDiv = document.createElement('div');
    statusDiv.className = 'alert alert-info export-status';
    statusDiv.style.position = 'fixed';
    statusDiv.style.bottom = '20px';
    statusDiv.style.right = '20px';
    statusDiv.style.zIndex = '1050';
    statusDiv.style.maxWidth = '300px';
    statusDiv.style.boxShadow = '0 4px 8px rgba(0,0,0,0.1)';
    statusDiv.innerHTML = '<strong>Fetching all search results...</strong><div class="progress mt-2"><div class="progress-bar progress-bar-striped progress-bar-animated" role="progressbar" style="width: 25%"></div></div>';
    document.body.appendChild(statusDiv);
    
    // DEBUG: Check what the total number of current results is
    console.log(`[Export Debug] Current allResults.length = ${allResults.length}`);
    if (allResults.length > 0) {
        console.log(`[Export Debug] First result in allResults:`, allResults[0]);
    }
    
    // Get all search results from the server
    fetchAllSearchResults().then(results => {
        try {
            let fullResults = results.hits;
            const indexName = results.indexName;
            const totalIndexDocs = results.totalIndexDocs;
            
            // DEBUG: Add comparison with current results
            console.log(`[Export Debug] Current allResults.length = ${allResults.length}`);
            console.log(`[Export Debug] Export fullResults.length = ${fullResults.length}`);
            
            // Check if fullResults has any valid items
            if (fullResults.length === 0 && allResults.length > 0) {
                console.error(`[Export Debug] No results returned from fetchAllSearchResults! Using current results as fallback.`);
                fullResults = allResults;
            }
            
            // Get the total matches from the UI if available
            let totalMatches = calculateTotalHits(fullResults);
            const totalMatchesEl = document.querySelector('.results-count .fw-bold:nth-of-type(2)');
            if (totalMatchesEl) {
                // Extract the number from something like "2,476" to get a consistent count
                const uiMatches = parseInt(totalMatchesEl.textContent.replace(/,/g, ''), 10);
                if (!isNaN(uiMatches)) {
                    totalMatches = uiMatches;
                    console.log(`[Export] Using total matches from UI: ${totalMatches}`);
                }
            }
            
            // Update progress
            const progressBar = statusDiv.querySelector('.progress-bar');
            progressBar.style.width = '60%';
            statusDiv.querySelector('strong').textContent = 'Building CSV file...';
            
            // Give the UI time to update
            setTimeout(() => {
                try {
                    // Helper function to ensure values are strings and properly escaped
                    const safeString = (value) => {
                        if (value === null || value === undefined) return '';
                        return String(value).replace(/"/g, '""');
                    };
                    
                    // Create CSV content with type safety
                    const csvContent = [
                        // Add the search query as a header row
                        `"Search Query","${safeString(query)}"`,
                        `"Index","${safeString(indexName)} (${(totalIndexDocs || 0).toLocaleString()} documents)"`,
                        `"Date Generated","${now.toLocaleString()}"`,
                        `"Total Documents","${fullResults.length} (results capped at 500 maximum)"`,
                        `"Total Matches","${totalMatches.toLocaleString()}"`,
                        '',  // Empty row as separator
                        // Add the main headers
                        headers.join(','),
                        // Add all results - removed Path field
                        ...fullResults.map(result => {
                            // Ensure data types are correct and handle missing values
                            return [
                                `"${safeString(result.filename)}"`,
                                `"${safeString(result.title)}"`,
                                `"${safeString(result.author)}"`,
                                `"${safeString(result.date)}"`,
                                `"${safeString(result.language)}"`,
                                result.relative_score || (result.score ? Math.round(result.score * 100) : ''),
                                result.hit_count || '',
                                `"${safeString(query)}"`  // Include the search query in each row
                            ].join(',');
                        })
                    ].join('\n');
                    
                    // Update progress
                    progressBar.style.width = '85%';
                    statusDiv.querySelector('strong').textContent = 'Downloading CSV file...';
                    
                    // Give the UI time to update
                    setTimeout(() => {
                        // Download the file
                        downloadFile(csvContent, filename, 'text/csv');
                        
                        // Complete progress and remove status after a delay
                        progressBar.style.width = '100%';
                        statusDiv.className = 'alert alert-success export-status';
                        statusDiv.querySelector('strong').textContent = 'CSV export complete!';
                        
                        setTimeout(() => {
                            document.body.removeChild(statusDiv);
                        }, 3000);
                        
                        // Restore button state
                        exportButton.textContent = originalText;
                        exportButton.disabled = false;
                    }, 300);
                } catch (err) {
                    console.error("Error generating CSV content:", err);
                    showExportError(statusDiv, exportButton, originalText);
                }
            }, 300);
        } catch (err) {
            console.error("Error in CSV export process:", err);
            showExportError(statusDiv, exportButton, originalText);
        }
    }).catch(error => {
        console.error("Error fetching all results:", error);
        showExportError(statusDiv, exportButton, originalText);
    });
}

// Helper function to show export errors
function showExportError(statusDiv, button, originalText) {
    if (statusDiv && statusDiv.parentNode) {
        statusDiv.className = 'alert alert-danger export-status';
        statusDiv.innerHTML = '<strong>Export failed!</strong><p>There was an error exporting the results. Please try again.</p>';
        
        setTimeout(() => {
            if (statusDiv.parentNode) {
                document.body.removeChild(statusDiv);
            }
        }, 5000);
    }
    
    // Restore button state
    if (button) {
        button.textContent = originalText;
        button.disabled = false;
    }
}

// Function to fetch all search results using the all_results parameter
async function fetchAllSearchResults() {
    const query = document.getElementById('searchInput')?.value || '';
    
    // Get current search parameters
    const searchParams = new URLSearchParams(window.location.search);
    const filters = {};
    
    // Copy all search parameters except page and per_page
    for (const [key, value] of searchParams.entries()) {
        if (key !== 'page' && key !== 'per_page') {
            filters[key] = value;
        }
    }
    
    // Add query and all_results parameter
    filters.q = query;
    filters.all_results = 'true';
    
    // Get the selected index from the dropdown
    const indexSelector = document.getElementById('indexSelector');
    let searchEndpoint = '/api/search'; // Default endpoint for match index
    
    if (indexSelector && indexSelector.value) {
        if (indexSelector.value === 'basic_index') {
            // For basic index, use the basic search endpoint
            searchEndpoint = '/api/basic_search';
            console.log(`[Export] Using basic search endpoint for basic_index`);
        } else {
            // For other indices, use the regular search endpoint
            filters.index = indexSelector.value;
            console.log(`[Export] Using regular endpoint with index=${indexSelector.value}`);
        }
    }
    
    // Build query string
    const queryString = Object.entries(filters)
        .map(([key, value]) => `${encodeURIComponent(key)}=${encodeURIComponent(value)}`)
        .join('&');
    
    console.log(`[Export] Fetching all results with URL: ${searchEndpoint}?${queryString}`);
    
    try {
        const response = await fetch(`${searchEndpoint}?${queryString}`);
        
        if (!response.ok) {
            throw new Error(`Server returned ${response.status}: ${response.statusText}`);
        }
        
        const data = await response.json();
        console.log(`[Export] Server response data:`, data);
        console.log(`[Export] Received ${data.hits?.length || 0} hits from server`);
        console.log(`[Export] all_results flag in response: ${data.all_results}`);
        console.log(`[Export] total_docs in response: ${data.total_docs}`);
        
        // Check if we got all results or just a paginated subset
        if (!data.all_results) {
            console.warn(`[Export] Server did not return all results! Check backend implementation.`);
        }
        
        // If we have hits but they're nested in a way we're not expecting,
        // try to extract them
        if (data.hits?.length === 0 && data.total_docs > 0) {
            console.warn(`[Export] Hits array is empty but total_docs is ${data.total_docs}. Looking for hits in alternate locations...`);
            
            // Check if results are in a different location in the response
            if (data.results && Array.isArray(data.results)) {
                console.log(`[Export] Found ${data.results.length} hits in data.results`);
                data.hits = data.results;
            }
        }
        
        // Create a copy of data to process
        const dataToProcess = {...data};
        
        // Process the results using the existing function
        const processedData = processSearchResults(dataToProcess);
        console.log(`[Export] Processed data contains ${processedData.hits?.length || 0} hits`);
        
        // If the processed data still has no hits, but the original data had some,
        // try to use the original hits directly
        if (processedData.hits?.length === 0 && data.hits?.length > 0) {
            console.warn(`[Export] Processing removed all hits. Using original data.hits directly.`);
            processedData.hits = data.hits;
        }
        
        // Return the hits (all results)
        return {
            hits: processedData.hits || [],
            indexName: data.index_name || 'veritrace_search',
            totalIndexDocs: data.total_index_docs || 0
        };
    } catch (error) {
        console.error("[Export] Error fetching all search results:", error);
        
        // Fallback to current results if we can't get all
        console.log("[Export] Falling back to current results");
        return {
            hits: allResults,
            indexName: 'veritrace_search',
            totalIndexDocs: 0
        };
    }
}

// Updated exportToMarkdown function
function exportToMarkdown() {
    const query = document.getElementById('searchInput')?.value || 'all-documents';
    
    // Create a consistent formatted date/time string for both filename and content
    const now = new Date();
    // Create a formatted date string like "2025-05-20-1012PM"
    const formattedDate = now.toLocaleString('en-US', {
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
        hour12: false
    }).replace(/[/:,\s]/g, '-');
    
    // Create a sanitized version of the query for the filename
    const sanitizedQuery = query.replace(/[\W_]+/g, '-').substring(0, 30);
    
    // Create the filename
    const filename = `veritrace-search_query-${sanitizedQuery}-${formattedDate}.md`;
    
    // Show processing indicator
    const exportButton = document.getElementById('saveAsMarkdown');
    const originalText = exportButton.textContent;
    exportButton.innerHTML = '<span class="spinner-border spinner-border-sm me-1"></span> Preparing Report...';
    exportButton.disabled = true;
    
    // Create status display in the UI
    const statusDiv = document.createElement('div');
    statusDiv.className = 'alert alert-info export-status';
    statusDiv.style.position = 'fixed';
    statusDiv.style.bottom = '20px';
    statusDiv.style.right = '20px';
    statusDiv.style.zIndex = '1050';
    statusDiv.style.maxWidth = '300px';
    statusDiv.style.boxShadow = '0 4px 8px rgba(0,0,0,0.1)';
    statusDiv.innerHTML = '<strong>Fetching all search results...</strong><div class="progress mt-2"><div class="progress-bar progress-bar-striped progress-bar-animated" role="progressbar" style="width: 25%"></div></div>';
    document.body.appendChild(statusDiv);
    
    // Get all search results from the server
    fetchAllSearchResults().then(results => {
        try {
            // Make sure we have a valid array of hits
            const fullResults = Array.isArray(results.hits) ? results.hits : [];
            const indexName = results.indexName || 'veritrace_search';
            const totalIndexDocs = results.totalIndexDocs || 0;
            
            // Calculate total matches manually without using reduce
            let manualTotalMatches = 0;
            for (let i = 0; i < fullResults.length; i++) {
                const hit = fullResults[i];
                if (hit && typeof hit === 'object' && typeof hit.hit_count === 'number') {
                    manualTotalMatches += hit.hit_count;
                }
            }
            
            // Get the total matches from the UI if available, otherwise use our manual count
            let totalMatches = manualTotalMatches;
            const totalMatchesEl = document.querySelector('.results-count .fw-bold:nth-of-type(2)');
            if (totalMatchesEl) {
                // Extract the number from something like "2,476" to get a consistent count
                const uiMatches = parseInt(totalMatchesEl.textContent.replace(/,/g, ''), 10);
                if (!isNaN(uiMatches)) {
                    totalMatches = uiMatches;
                    console.log(`[Export] Using total matches from UI: ${totalMatches}`);
                }
            }
            
            // Calculate total snippets manually without using reduce
            let totalSnippets = 0;
            for (let i = 0; i < fullResults.length; i++) {
                const hit = fullResults[i];
                if (hit && hit.snippets && Array.isArray(hit.snippets)) {
                    totalSnippets += hit.snippets.length;
                }
            }
            
            // Calculate average matches per document
            const avgHitsPerDoc = fullResults.length > 0 ? manualTotalMatches / fullResults.length : 0;
            
            // Calculate relevance score distribution
            const scoreRanges = {
                "90-100%": 0,
                "80-89%": 0,
                "70-79%": 0,
                "60-69%": 0,
                "50-59%": 0,
                "0-49%": 0
            };
            
            for (let i = 0; i < fullResults.length; i++) {
                const score = fullResults[i].relative_score || 0;
                if (score >= 90) scoreRanges["90-100%"]++;
                else if (score >= 80) scoreRanges["80-89%"]++;
                else if (score >= 70) scoreRanges["70-79%"]++;
                else if (score >= 60) scoreRanges["60-69%"]++;
                else if (score >= 50) scoreRanges["50-59%"]++;
                else scoreRanges["0-49%"]++;
            }
            
            // Find top documents by match count
            const topDocsByMatches = [...fullResults]
                .sort((a, b) => (b.hit_count || 0) - (a.hit_count || 0))
                .slice(0, 5); // Top 5 documents
            
            // Update progress
            const progressBar = statusDiv.querySelector('.progress-bar');
            progressBar.style.width = '60%';
            statusDiv.querySelector('strong').textContent = 'Building Markdown report...';
            
            // Give the UI time to update
            setTimeout(() => {
                try {
                    // Helper function to safely convert values to string and escape markdown special chars
                    const safeMarkdown = (value) => {
                        if (value === null || value === undefined) return '';
                        // Escape markdown special characters
                        return String(value).replace(/([*_`#[\]])/g, '\\$1');
                    };
                    
                    // Build the markdown content directly
                    let mdContent = `# VERITRACE Search Results\n\n`;
                    
                    // Add search information section
                    mdContent += `## Search Information\n\n`;
                    mdContent += `- **Query:** \`${safeMarkdown(query)}\`\n`;
                    mdContent += `- **Index:** ${safeMarkdown(indexName)} (${(totalIndexDocs || 0).toLocaleString()} documents)\n`;
                    mdContent += `- **Date Generated:** ${now.toLocaleString()}\n`;
                    mdContent += `- **Total Documents:** ${fullResults.length} (results capped at 500 maximum)\n`;
                    mdContent += `- **Total Matches:** ${totalMatches.toLocaleString()}\n`;
                    mdContent += `- **Total Snippets:** ${totalSnippets}\n`;
                    mdContent += `- **Average Matches Per Document:** ${avgHitsPerDoc.toFixed(2)}\n\n`;
                    
                    // Add language distribution if we have language data
                    const languages = {};
                    for (let i = 0; i < fullResults.length; i++) {
                        const doc = fullResults[i];
                        if (doc && typeof doc === 'object') {
                            const lang = doc.language || 'Unknown';
                            languages[lang] = (languages[lang] || 0) + 1;
                        }
                    }
                    
                    if (Object.keys(languages).length > 0) {
                        mdContent += `## Language Distribution\n\n`;
                        mdContent += `| Language | Document Count | Percentage |\n`;
                        mdContent += `|----------|----------------|------------|\n`;
                        
                        Object.entries(languages).forEach(([language, count]) => {
                            const percentage = ((count / fullResults.length) * 100).toFixed(1);
                            mdContent += `| ${safeMarkdown(language)} | ${count} | ${percentage}% |\n`;
                        });
                        
                        mdContent += `\n`;
                    }
                    
                    // Add relevance score distribution
                    mdContent += `## Relevance Score Distribution\n\n`;
                    mdContent += `| Score Range | Document Count | Percentage |\n`;
                    mdContent += `|-------------|----------------|------------|\n`;
                    
                    Object.entries(scoreRanges).forEach(([range, count]) => {
                        const percentage = ((count / fullResults.length) * 100).toFixed(1);
                        mdContent += `| ${range} | ${count} | ${percentage}% |\n`;
                    });
                    
                    mdContent += `\n`;
                    
                    // Add top documents by match count
                    if (topDocsByMatches.length > 0) {
                        mdContent += `## Top Documents by Match Count\n\n`;
                        mdContent += `| # | Document | Matches |\n`;
                        mdContent += `|---|----------|--------|\n`;
                        
                        topDocsByMatches.forEach((doc, idx) => {
                            mdContent += `| ${idx + 1} | ${safeMarkdown(doc.title || doc.filename || 'Unnamed')} | ${doc.hit_count || 0} |\n`;
                        });
                        
                        mdContent += `\n`;
                    }
                    
                    // Add results section
                    mdContent += `## Results\n\n`;
                    
                    // Add each document with its metadata and snippets
                    for (let i = 0; i < fullResults.length; i++) {
                        const result = fullResults[i];
                        
                        // Skip if result is not an object
                        if (!result || typeof result !== 'object') {
                            console.warn(`[Export] Skipping invalid result at index ${i}`);
                            continue;
                        }
                        
                        mdContent += `### ${i + 1}. ${safeMarkdown(result.filename || 'Unnamed Document')}\n\n`;
                        
                        // Add document metadata
                        mdContent += `**Title:** ${safeMarkdown(result.title || 'Untitled')}\n\n`;
                        mdContent += `**Author:** ${safeMarkdown(result.author || 'Unknown')}\n\n`;
                        mdContent += `**Date:** ${safeMarkdown(result.date || 'Unknown')}\n\n`;
                        mdContent += `**Language:** ${safeMarkdown(result.language || 'Unknown')}\n\n`;
                        
                        // Safely extract score information
                        let scoreDisplay = 'N/A';
                        if (result.relative_score) {
                            scoreDisplay = `${result.relative_score}%`;
                        } else if (result.score !== undefined && result.score !== null) {
                            scoreDisplay = result.score.toFixed(2);
                        }
                        mdContent += `**Relevance Score:** ${scoreDisplay}\n\n`;
                        
                        mdContent += `**Matches:** ${result.hit_count || 0}\n\n`;
                        
                        // Add snippets if available (limited to 3)
                        if (result.snippets && Array.isArray(result.snippets) && result.snippets.length > 0) {
                            mdContent += `#### Snippets:\n\n`;
                            
                            // Determine how many snippets to show (max 3)
                            const snippetsToShow = Math.min(result.snippets.length, 3);
                            const remainingSnippets = result.snippets.length - snippetsToShow;
                            
                            for (let j = 0; j < snippetsToShow; j++) {
                                const snippet = result.snippets[j];
                                try {
                                    // Remove HTML tags from snippets for Markdown format
                                    const cleanSnippet = snippet ? String(snippet).replace(/<[^>]*>/g, '') : '';
                                    mdContent += `> ${j + 1}. ${safeMarkdown(cleanSnippet)}\n>\n`;
                                } catch (err) {
                                    console.error("Error processing snippet:", err, snippet);
                                    mdContent += `> ${j + 1}. [Error: Could not process snippet]\n>\n`;
                                }
                            }
                            
                            // Add note about additional snippets if needed
                            if (remainingSnippets > 0) {
                                mdContent += `\n*${remainingSnippets} additional ${remainingSnippets === 1 ? 'snippet' : 'snippets'} not shown*\n\n`;
                            }
                        } else {
                            mdContent += `*No snippets available*\n\n`;
                        }
                        
                        // Add separator between documents
                        if (i < fullResults.length - 1) {
                            mdContent += `---\n\n`;
                        }
                    }
                    
                    // Update progress
                    progressBar.style.width = '85%';
                    statusDiv.querySelector('strong').textContent = 'Downloading report...';
                    
                    // Give the UI time to update
                    setTimeout(() => {
                        // Download the file
                        downloadFile(mdContent, filename, 'text/markdown');
                        
                        // Complete progress and remove status after a delay
                        progressBar.style.width = '100%';
                        statusDiv.className = 'alert alert-success export-status';
                        statusDiv.querySelector('strong').textContent = 'Markdown report complete!';
                        
                        setTimeout(() => {
                            document.body.removeChild(statusDiv);
                        }, 3000);
                        
                        // Restore button state
                        exportButton.textContent = originalText;
                        exportButton.disabled = false;
                    }, 300);
                } catch (err) {
                    console.error("Error generating Markdown content:", err);
                    showExportError(statusDiv, exportButton, originalText);
                }
            }, 300);
        } catch (err) {
            console.error("Error in Markdown export process:", err);
            showExportError(statusDiv, exportButton, originalText);
        }
    }).catch(error => {
        console.error("Error fetching all results:", error);
        showExportError(statusDiv, exportButton, originalText);
    });
}

// Update sort indicators in table headers
function updateSortIndicators() {
    document.querySelectorAll('th[data-sort]').forEach(th => {
        th.classList.remove('sort-arrow', 'asc');
        if (th.dataset.sort === currentSort.column) {
            th.classList.add('sort-arrow');
            if (currentSort.ascending) th.classList.add('asc');
        }
    });
}

// Add CSS styles for snippets and highlights
function addSnippetStyles() {
    const style = document.createElement('style');
    style.textContent = `
        .snippet {
            padding: 0.5rem;
            background-color: #f8f9fa;
            border-radius: 4px;
            font-size: 0.9rem;
            white-space: normal;
            word-wrap: break-word;
        }
        .snippet .highlight {
            background-color: #fff3cd;
            padding: 2px;
            border-radius: 2px;
            font-weight: bold;
        }
        .snippets-column {
            max-width: 400px;
            min-width: 200px;
        }
        .toggle-snippets {
            padding: 2px 8px;
            font-size: 0.85rem;
        }
        .toggle-snippets .arrow {
            display: inline-block;
            width: 12px;
            transition: transform 0.2s;
        }
        .additional-snippets {
            margin-top: 0.5rem;
            padding-top: 0.5rem;
            border-top: 1px solid #eee;
        }
        .sort-arrow::after {
            content: " ▼";
            font-size: 0.75em;
            color: #6c757d;
        }
        .sort-arrow.asc::after {
            content: " ▲";
        }
        th[data-sort] {
            cursor: pointer;
        }
        th[data-sort]:hover {
            background-color: #f1f1f1;
        }
        
    `;
    document.head.appendChild(style);
}

function attachActionButtonListeners() {
    document.querySelectorAll('.action-btn').forEach(button => {
        button.addEventListener('click', (e) => {
            e.preventDefault();
            e.stopPropagation();
            
            const action = button.dataset.action;
            const docId = button.dataset.docId;
            
            switch(action) {
                case 'document-view':
                    // Switch to Document View tab and load the document
                    const docViewTab = document.getElementById('document-view-tab');
                    if (docViewTab) {
                        docViewTab.click(); // Switch to the tab
                    }
                    if (docId) {
                        loadDocument(docId); // Load the document
                    }
                    break;
                    
                case 'analytics':
                    // Switch to Results Analytics tab
                    const analyticsTab = document.getElementById('results-analytics-tab');
                    if (analyticsTab) {
                        analyticsTab.click();
                    }
                    break;
                    
                case 'iiif':
                    // Open in IIIF viewer - you'll need to implement this based on your IIIF setup
                    if (docId) {
                        openInIIIFViewer(docId);
                    }
                    break;
            }
        });
    });
}

function openInIIIFViewer(docId) {
    console.log('Opening in IIIF viewer:', docId);
    
    if (!docId) {
        showError('No document ID provided for IIIF viewer.');
        return;
    }
    
    // Extract BSB ID from the filename if possible (same logic as in document.js)
    let bsbId = '';
    if (docId.startsWith('bsb') && docId.includes('.')) {
        bsbId = docId.split('.')[0]; // Get the part before the extension
    } else if (docId.startsWith('bsb')) {
        bsbId = docId; // Already in the right format
    }
    
    // If we have a BSB ID, open in Mirador viewer
    if (bsbId) {
        openDocumentInMirador(bsbId);
    } else {
        showError('This document does not appear to be from BSB or cannot be viewed in the original format.');
    }
}

// Add this function (copied from document.js)
function openDocumentInMirador(bsbId) {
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
        setTimeout(() => {
            // Import the read module
            import('../read/index.js').then(readModule => {
                // Use the replaceManifest function
                if (typeof readModule.replaceManifest === 'function') {
                    console.log("Calling replaceManifest with manifest:", manifestUrl);
                    readModule.replaceManifest(manifestUrl, 0);
                } else {
                    console.error("replaceManifest function not found in read module");
                    showError("Could not replace the current document. Try refreshing the page.");
                }
            }).catch(error => {
                console.error('Error importing read module:', error);
                showError('Could not load the document viewer. Please try again.');
            });
        }, 1000); // Timeout to ensure mode switching completes
    } else {
        console.error('Read mode button not found');
        showError('Could not find the document viewer tab. Please navigate to the Read tab manually.');
    }
}

// Analyze search results distribution
export function analyzeResultsDistribution() {
    if (!allResults || !allResults.length) {
        return { error: "No results to analyze" };
    }
    
    const scores = allResults.map(result => result.score || 0);
    const maxScore = Math.max(...scores);
    
    const analysis = {
        score_distribution: {
            max: maxScore,
            min: Math.min(...scores),
            mean: scores.reduce((sum, score) => sum + score, 0) / scores.length,
            total_hits: calculateTotalHits(allResults)
        },
        results_quality: {
            high_relevance: scores.filter(score => score > 0.8 * maxScore).length,
            medium_relevance: scores.filter(score => score >= 0.4 * maxScore && score <= 0.8 * maxScore).length,
            low_relevance: scores.filter(score => score < 0.4 * maxScore).length
        }
    };
    
    return analysis;
}

// Calculate document-level statistics for results analytics
export function calculateResultsStats() {
    // This now gets called automatically when analytics tab is opened
    // The full analysis is done in renderResultsAnalytics()
    return null;
}

// Make sure analytics refresh when new search results are loaded
export function refreshAnalytics() {
    // Check if analytics tab is currently active
    const analyticsTab = document.getElementById('results-analytics-tab');
    if (analyticsTab && analyticsTab.classList.contains('active')) {
        renderResultsAnalytics();
    }
}

function updateRelevanceThreshold(newThreshold) {
    ANALYTICS_CONFIG.relevanceThreshold = newThreshold;
    console.log(`Updated relevance threshold to ${ANALYTICS_CONFIG.relevanceThreshold}%`);
    renderResultsAnalytics();
}

// Enhanced function to render results analytics using ALL results
export async function renderResultsAnalytics() {
    const analyticsContainer = document.getElementById('results-analytics');
    if (!analyticsContainer) return;
    
    // Show loading state
    analyticsContainer.innerHTML = `
        <div class="d-flex justify-content-center align-items-center" style="min-height: 200px;">
            <div class="text-center">
                <div class="spinner-border text-primary" role="status">
                    <span class="visually-hidden">Loading analytics...</span>
                </div>
                <div class="mt-2">Analyzing all results...</div>
            </div>
        </div>
    `;
    
    try {
        // Fetch ALL search results (up to 500) for analytics
        const allResultsData = await fetchAllSearchResults();
        const fullResults = allResultsData.hits || [];
        
        if (fullResults.length === 0) {
            analyticsContainer.innerHTML = `
                <div class="alert alert-info">
                    No results available for analysis
                </div>
            `;
            return;
        }
        
        // Calculate comprehensive stats using ALL results
        const stats = calculateComprehensiveStats(fullResults);
        
        // Render the analytics with full dataset
        renderAnalyticsContent(stats, fullResults.length);
        
    } catch (error) {
        console.error('Error loading analytics:', error);
        analyticsContainer.innerHTML = `
            <div class="alert alert-danger">
                <h5>Analytics Error</h5>
                <p>Unable to load results analytics: ${error.message}</p>
                <button class="btn btn-outline-danger btn-sm" onclick="renderResultsAnalytics()">
                    Try Again
                </button>
            </div>
        `;
    }
}

function addThresholdControlListeners() {
    const slider = document.getElementById('thresholdSlider');
    const resetButton = document.getElementById('resetThreshold');
    const thresholdLabel = document.getElementById('thresholdLabel');
    
    if (slider) {
        // Update the label as user moves the slider
        slider.addEventListener('input', function() {
            if (thresholdLabel) {
                thresholdLabel.textContent = `${this.value}%`;
            }
        });
        
        // Update the analytics when user releases the slider
        slider.addEventListener('change', function() {
            const newThreshold = parseInt(this.value);
            if (newThreshold !== ANALYTICS_CONFIG.relevanceThreshold) {
                // Show a brief loading indicator
                const container = document.getElementById('results-analytics');
                const originalContent = container.innerHTML;
                
                // Add loading overlay
                container.innerHTML = `
                    <div class="d-flex justify-content-center align-items-center" style="min-height: 200px;">
                        <div class="text-center">
                            <div class="spinner-border text-primary" role="status">
                                <span class="visually-hidden">Updating analysis...</span>
                            </div>
                            <div class="mt-2">Updating analysis for ${newThreshold}% threshold...</div>
                        </div>
                    </div>
                `;
                
                // Update threshold and re-render after a brief delay
                setTimeout(() => {
                    updateRelevanceThreshold(newThreshold);
                }, 300);
            }
        });
    }
    
    if (resetButton) {
        resetButton.addEventListener('click', function() {
            // Reset to default (60%)
            if (slider) {
                slider.value = 60;
            }
            if (thresholdLabel) {
                thresholdLabel.textContent = '60%';
            }
            updateRelevanceThreshold(60);
        });
    }
}

// Enhanced stats calculation for all results vs relevant results only
function calculateComprehensiveStats(fullResults) {
    if (!fullResults || fullResults.length === 0) {
        return null;
    }
    
    const totalDocuments = fullResults.length;
    const totalMatches = fullResults.reduce((sum, doc) => sum + (doc.hit_count || 0), 0);
    const avgMatchesPerDoc = totalMatches / totalDocuments;
    
    // Filter for relevant results using the configurable threshold
    const relevantResults = ANALYTICS_CONFIG.relevanceThreshold === 0 
    ? fullResults  // If threshold is 0, include ALL results
    : fullResults.filter(doc => (doc.relative_score || 0) > ANALYTICS_CONFIG.relevanceThreshold);
    const relevantCount = relevantResults.length;
    const relevancePercentage = ((relevantCount / totalDocuments) * 100).toFixed(1);
    
    console.log(`Analytics: ${totalDocuments} total documents, ${relevantCount} relevant (>${ANALYTICS_CONFIG.relevanceThreshold}%), ${relevancePercentage}%`);
    
    // Score analysis (use ALL results)
    const scores = fullResults.map(doc => doc.score || 0).filter(score => score > 0);
    const relativeScores = fullResults.map(doc => doc.relative_score || 0).filter(score => score > 0);
    
    const highestScore = Math.max(...scores.concat([0]));
    const lowestScore = Math.min(...scores.concat([0]));
    const avgScore = scores.length > 0 ? scores.reduce((sum, score) => sum + score, 0) / scores.length : 0;
    
    const highestRelativeScore = Math.max(...relativeScores.concat([0]));
    const avgRelativeScore = relativeScores.length > 0 ? relativeScores.reduce((sum, score) => sum + score, 0) / relativeScores.length : 0;
    
    // Score distribution (use ALL results)
    const scoreDistribution = calculateScoreDistribution(fullResults);
    
    // Language analysis (use RELEVANT results only)
    const languageStats = calculateLanguageDistribution(relevantResults);
    
    // Author analysis (use RELEVANT results only)
    const authorStats = calculateAuthorStats(relevantResults);
    
    // Date analysis (use RELEVANT results only)
    const dateStats = calculateDateDistribution(relevantResults);
    
    // Title analysis (use RELEVANT results only)
    const titleStats = analyzeTitles(relevantResults);
    
    // Content analysis for ALL results
    const totalSnippets = fullResults.reduce((sum, doc) => sum + (doc.snippets ? doc.snippets.length : 0), 0);
    const avgSnippetsPerDoc = totalSnippets / totalDocuments;
    
    // Content analysis for RELEVANT results only
    const relevantSnippets = relevantResults.reduce((sum, doc) => sum + (doc.snippets ? doc.snippets.length : 0), 0);
    const avgSnippetsPerRelevantDoc = relevantCount > 0 ? relevantSnippets / relevantCount : 0;
    
    // Documents with complete metadata (use RELEVANT results only)
    const completeMetadata = relevantResults.filter(doc => 
        doc.title && doc.title !== 'Untitled' &&
        doc.author && doc.author !== 'Unknown' &&
        doc.date && doc.date !== 'Unknown' &&
        doc.language && doc.language !== 'Unknown'
    ).length;
    
    return {
        // Overall stats (all results)
        total_documents: totalDocuments,
        total_matches: totalMatches,
        total_snippets: totalSnippets,
        avg_matches_per_doc: avgMatchesPerDoc,
        avg_snippets_per_doc: avgSnippetsPerDoc,
        highest_score: highestScore,
        lowest_score: lowestScore,
        avg_score: avgScore,
        highest_relative_score: highestRelativeScore,
        avg_relative_score: avgRelativeScore,
        score_distribution: scoreDistribution,
        
        // Relevant results stats
        relevant_documents: relevantCount,
        relevance_percentage: parseFloat(relevancePercentage),
        relevant_snippets: relevantSnippets,
        avg_snippets_per_relevant_doc: avgSnippetsPerRelevantDoc,
        language_stats: languageStats,
        author_stats: authorStats,
        date_stats: dateStats,
        title_stats: titleStats,
        complete_metadata_count: completeMetadata,
        metadata_completeness_rate: relevantCount > 0 ? (completeMetadata / relevantCount) * 100 : 0
    };
}

// Calculate score distribution
function calculateScoreDistribution(results) {
    const distribution = {
        'Highly Relevant (90-100%)': 0,
        'Very Relevant (80-89%)': 0,
        'Relevant (70-79%)': 0,
        'Somewhat Relevant (60-69%)': 0,
        'Marginally Relevant (50-59%)': 0,
        'Not Likely Relevant (<50%)': 0
    };
    
    results.forEach(doc => {
        const score = doc.relative_score || 0;
        
        if (score >= 90) distribution['Highly Relevant (90-100%)']++;
        else if (score >= 80) distribution['Very Relevant (80-89%)']++;
        else if (score >= 70) distribution['Relevant (70-79%)']++;
        else if (score >= 60) distribution['Somewhat Relevant (60-69%)']++;
        else if (score >= 50) distribution['Marginally Relevant (50-59%)']++;
        else distribution['Not Likely Relevant (<50%)']++;
    });
    
    return distribution;
}

// Calculate language distribution
function calculateLanguageDistribution(results) {
    if (!results || results.length === 0) {
        return {
            distribution: [],
            total_languages: 0,
            most_common: 'None',
            total_analyzed: 0
        };
    }
    
    const languages = {};
    const totalDocs = results.length;
    
    results.forEach(doc => {
        const lang = doc.language || 'Unknown';
        languages[lang] = (languages[lang] || 0) + 1;
    });
    
    // Convert to percentages and sort
    const languageStats = Object.entries(languages)
        .map(([lang, count]) => ({
            language: lang,
            count: count,
            percentage: ((count / totalDocs) * 100).toFixed(1)
        }))
        .sort((a, b) => b.count - a.count);
    
    return {
        distribution: languageStats,
        total_languages: Object.keys(languages).length,
        most_common: languageStats[0]?.language || 'Unknown',
        total_analyzed: totalDocs
    };
}

// Calculate author statistics
function calculateAuthorStats(results) {
    if (!results || results.length === 0) {
        return {
            total_unique_authors: 0,
            known_authors: 0,
            unknown_authors: 0,
            top_authors: [],
            most_productive: 'None',
            total_analyzed: 0
        };
    }
    
    const authors = {};
    const authorDetails = {};
    
    results.forEach(doc => {
        const author = doc.author || 'Unknown';
        
        if (!authors[author]) {
            authors[author] = 0;
            authorDetails[author] = {
                totalMatches: 0,
                totalScore: 0,
                documents: []
            };
        }
        
        authors[author]++;
        authorDetails[author].totalMatches += (doc.hit_count || 0);
        authorDetails[author].totalScore += (doc.relative_score || 0);
        authorDetails[author].documents.push({
            filename: doc.filename,
            title: doc.title,
            score: doc.relative_score || 0
        });
    });
    
    // Get top authors with additional stats
    const topAuthors = Object.entries(authors)
        .filter(([author]) => author !== 'Unknown')
        .map(([author, count]) => ({
            author: author,
            document_count: count,
            total_matches: authorDetails[author].totalMatches,
            avg_score: authorDetails[author].totalScore / count,
            avg_matches_per_doc: authorDetails[author].totalMatches / count
        }))
        .sort((a, b) => b.document_count - a.document_count)
        .slice(0, 10);
    
    return {
        total_unique_authors: Object.keys(authors).length,
        known_authors: Object.keys(authors).filter(author => author !== 'Unknown').length,
        unknown_authors: authors['Unknown'] || 0,
        top_authors: topAuthors,
        most_productive: topAuthors[0]?.author || 'None',
        total_analyzed: results.length
    };
}

// Extract and analyze dates from messy date strings
function extractYear(dateString) {
    // Ensure we have a valid string to work with
    if (!dateString || typeof dateString !== 'string' || dateString === 'Unknown') {
        return null;
    }
    
    // Convert to string and trim whitespace just in case
    const dateStr = String(dateString).trim();
    if (dateStr.length === 0) {
        return null;
    }
    
    // Try to extract 4-digit years from various formats
    // Patterns like: 1641, [1641], [1641.], (1641), 1641-1642, etc.
    const yearPatterns = [
        /\b(1[0-9]{3}|20[0-9]{2})\b/,  // Basic 4-digit year (1000-2099)
        /\[(\d{4})\]/,                  // [1641]
        /\((\d{4})\)/,                  // (1641)
        /(\d{4})-\d{4}/,                // 1641-1642 (take first year)
        /(\d{4})\./,                    // 1641.
        /(\d{4})\?/,                    // 1641?
        /c\.?\s*(\d{4})/,              // c. 1641 or c.1641
        /ca\.?\s*(\d{4})/              // ca. 1641 or ca.1641
    ];
    
    for (const pattern of yearPatterns) {
        try {
            const match = dateStr.match(pattern);
            if (match && match[1]) {
                const year = parseInt(match[1]);
                // Sanity check: reasonable year range
                if (year >= 1000 && year <= new Date().getFullYear()) {
                    return year;
                }
            }
        } catch (error) {
            // Skip this pattern if it causes an error
            console.warn('Date pattern matching error:', error);
            continue;
        }
    }
    
    return null;
}

// Calculate date distribution
function calculateDateDistribution(results) {
    if (!results || results.length === 0) {
        return {
            total_documents: 0,
            documents_with_dates: 0,
            documents_without_dates: 0,
            years_extracted: 0,
            earliest_year: null,
            latest_year: null,
            year_span: 0,
            centuries: [],
            decades: [],
            coverage_rate: 0,
            extraction_success_rate: 0,
            total_analyzed: 0
        };
    }
    
    const years = [];
    const dateStrings = [];
    const centuries = {};
    const decades = {};
    
    results.forEach(doc => {
        const dateField = doc.date;
        
        // Skip if no date field or if it's clearly not a date
        if (!dateField) {
            return;
        }
        
        // Convert to string and check if it's meaningful
        const dateStr = String(dateField).trim();
        if (dateStr && dateStr !== 'Unknown' && dateStr !== 'null' && dateStr !== 'undefined') {
            dateStrings.push(dateStr);
            
            try {
                const year = extractYear(dateStr);
                if (year) {
                    years.push(year);
                    
                    // Calculate century (e.g., 1641 -> 17th century)
                    const century = Math.ceil(year / 100);
                    const centuryName = `${century}${getOrdinalSuffix(century)} century`;
                    centuries[centuryName] = (centuries[centuryName] || 0) + 1;
                    
                    // Calculate decade (e.g., 1641 -> 1640s)
                    const decade = Math.floor(year / 10) * 10;
                    const decadeName = `${decade}s`;
                    decades[decadeName] = (decades[decadeName] || 0) + 1;
                }
            } catch (error) {
                console.warn('Error processing date:', dateStr, error);
            }
        }
    });
    
    // Sort centuries and decades
    const sortedCenturies = Object.entries(centuries)
        .sort(([a], [b]) => {
            const numA = parseInt(a);
            const numB = parseInt(b);
            return numA - numB;
        })
        .slice(0, 10);
    
    const sortedDecades = Object.entries(decades)
        .sort(([a], [b]) => {
            const numA = parseInt(a);
            const numB = parseInt(b);
            return numB - numA; // Most recent first
        })
        .slice(0, 10);
    
    return {
        total_documents: results.length,
        documents_with_dates: dateStrings.length,
        documents_without_dates: results.length - dateStrings.length,
        years_extracted: years.length,
        earliest_year: years.length > 0 ? Math.min(...years) : null,
        latest_year: years.length > 0 ? Math.max(...years) : null,
        year_span: years.length > 0 ? Math.max(...years) - Math.min(...years) : 0,
        centuries: sortedCenturies,
        decades: sortedDecades,
        coverage_rate: ((dateStrings.length / results.length) * 100).toFixed(1),
        extraction_success_rate: dateStrings.length > 0 ? ((years.length / dateStrings.length) * 100).toFixed(1) : 0,
        total_analyzed: results.length
    };
}

// Helper function for ordinal suffixes
function getOrdinalSuffix(num) {
    const j = num % 10;
    const k = num % 100;
    if (j === 1 && k !== 11) return 'st';
    if (j === 2 && k !== 12) return 'nd';
    if (j === 3 && k !== 13) return 'rd';
    return 'th';
}

// Analyze titles
function analyzeTitles(results) {
    if (!results || results.length === 0) {
        return {
            total_titles: 0,
            unique_titles: 0,
            avg_length: 0,
            common_words: [],
            longest_titles: [],
            shortest_titles: [],
            title_coverage: 0,
            total_analyzed: 0
        };
    }
    
    const titles = results
        .map(doc => doc.title)
        .filter(title => title && 
                        typeof title === 'string' && 
                        title !== 'Untitled' && 
                        title.trim().length > 0);
    
    if (titles.length === 0) {
        return {
            total_titles: 0,
            unique_titles: 0,
            avg_length: 0,
            common_words: [],
            longest_titles: [],
            shortest_titles: [],
            title_coverage: 0,
            total_analyzed: results.length
        };
    }
    
    // Basic stats
    const uniqueTitles = [...new Set(titles)];
    const lengths = titles.map(title => title.length);
    const avgLength = lengths.reduce((a, b) => a + b, 0) / lengths.length;
    
    // Extract words from titles for frequency analysis
    const allWords = [];
    titles.forEach(title => {
        try {
            // Extract words, remove common articles/prepositions, convert to lowercase
            const words = String(title).toLowerCase()
                .replace(/[^\w\s]/g, ' ') // Replace punctuation with spaces
                .split(/\s+/)
                .filter(word => 
                    word.length > 2 && // At least 3 characters
                    !['the', 'and', 'for', 'are', 'but', 'not', 'you', 'all', 'can', 
                      'had', 'her', 'was', 'one', 'our', 'out', 'day', 'get', 'has', 
                      'him', 'his', 'how', 'its', 'may', 'new', 'now', 'old', 'see', 
                      'two', 'who', 'boy', 'did', 'does', 'let', 'put', 'say', 'she', 
                      'too', 'use', 'that', 'with', 'this', 'have', 'from', 'they', 
                      'been', 'said', 'each', 'which', 'their', 'time', 'will', 'way',
                      'about', 'would', 'there', 'could', 'other', 'after', 'first',
                      'well', 'water', 'call', 'come', 'made', 'part', 'upon', 'into',
                      'over', 'such', 'very', 'what', 'when', 'where', 'while', 'than'].includes(word)
                );
            allWords.push(...words);
        } catch (error) {
            console.warn('Error processing title:', title, error);
        }
    });
    
    // Count word frequencies
    const wordCounts = {};
    allWords.forEach(word => {
        wordCounts[word] = (wordCounts[word] || 0) + 1;
    });
    
    // Get most common words
    const commonWords = Object.entries(wordCounts)
        .filter(([word, count]) => count > 1) // Only words that appear more than once
        .sort(([,a], [,b]) => b - a)
        .slice(0, 15)
        .map(([word, count]) => ({ word, count }));
    
    // Get longest and shortest titles (with their scores for context)
    const titlesWithScores = results
        .filter(doc => doc.title && 
                      typeof doc.title === 'string' && 
                      doc.title !== 'Untitled' && 
                      doc.title.trim().length > 0)
        .map(doc => ({
            title: String(doc.title),
            length: String(doc.title).length,
            score: doc.relative_score || 0,
            filename: doc.filename
        }));
    
    const longestTitles = titlesWithScores
        .sort((a, b) => b.length - a.length)
        .slice(0, 5);
    
    const shortestTitles = titlesWithScores
        .sort((a, b) => a.length - b.length)
        .slice(0, 5);
    
    return {
        total_titles: titles.length,
        unique_titles: uniqueTitles.length,
        avg_length: Math.round(avgLength),
        common_words: commonWords,
        longest_titles: longestTitles,
        shortest_titles: shortestTitles,
        title_coverage: ((titles.length / results.length) * 100).toFixed(1),
        total_analyzed: results.length
    };
}

// Complete updated renderAnalyticsContent function with dynamic threshold labels:
function renderAnalyticsContent(stats, totalResults) {
    const container = document.getElementById('results-analytics');
    
    const html = `
        <!-- Threshold control at the top -->
        <div class="row mb-4">
            <div class="col-12">
                <div class="card bg-light">
                    <div class="card-body py-3">
                        <div class="row align-items-center">
                            <div class="col-md-8">
                                <h6 class="mb-1">📊 Relevance Analysis Threshold</h6>
                                <small class="text-muted">
                                    Detailed analysis below focuses on results scoring above this threshold. 
                                    Lower values include more results, higher values focus on most relevant only.
                                </small>
                            </div>
                            <div class="col-md-4">
                                <div class="d-flex align-items-center">
                                    <label for="thresholdSlider" class="form-label me-3 mb-0 text-nowrap">
                                        <strong id="thresholdLabel">${ANALYTICS_CONFIG.relevanceThreshold}%</strong>
                                    </label>
                                    <input type="range" 
                                           class="form-range flex-grow-1" 
                                           id="thresholdSlider" 
                                           min="0" 
                                           max="95" 
                                           step="5" 
                                           value="${ANALYTICS_CONFIG.relevanceThreshold}">
                                    <div class="ms-3">
                                        <button class="btn btn-outline-primary btn-sm" id="resetThreshold">
                                            Reset
                                        </button>
                                    </div>
                                </div>
                                <div class="mt-1">
                                    <small class="text-muted" id="thresholdSummary">
                                        ${stats.relevant_documents} documents above ${ANALYTICS_CONFIG.relevanceThreshold}% 
                                        (${stats.relevance_percentage}% of results)
                                    </small>
                                </div>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        </div>
        
        <div class="row">
            <div class="col-md-3">
                <div class="card text-center">
                    <div class="card-body">
                        <h5 class="card-title text-primary">${stats.total_documents.toLocaleString()}</h5>
                        <p class="card-text small mb-0">Total Documents</p>
                        <small class="text-muted">All search results</small>
                    </div>
                </div>
            </div>
            <div class="col-md-3">
                <div class="card text-center">
                    <div class="card-body">
                        <h5 class="card-title text-success">${stats.total_matches.toLocaleString()}</h5>
                        <p class="card-text small mb-0">Total Matches</p>
                        <small class="text-muted">${stats.avg_matches_per_doc.toFixed(1)} avg per doc</small>
                    </div>
                </div>
            </div>
            <div class="col-md-3">
                <div class="card text-center">
                    <div class="card-body">
                        <h5 class="card-title text-info">${stats.avg_relative_score.toFixed(1)}%</h5>
                        <p class="card-text small mb-0">Avg Relevance</p>
                        <small class="text-muted">${stats.highest_relative_score}% highest</small>
                    </div>
                </div>
            </div>
            <div class="col-md-3">
                <div class="card text-center">
                    <div class="card-body">
                        <h5 class="card-title text-warning">${stats.relevant_documents}</h5>
                        <p class="card-text small mb-0">Relevant Results</p>
                        <small class="text-muted">${stats.relevance_percentage}% >${ANALYTICS_CONFIG.relevanceThreshold}%</small>
                    </div>
                </div>
            </div>
        </div>
        
        <div class="row mt-4">
            <div class="col-md-6">
                <div class="card">
                    <div class="card-header">
                        <h6 class="mb-0">Score Distribution <small class="text-muted">(all results)</small></h6>
                    </div>
                    <div class="card-body">
                        <div class="table-responsive">
                            <table class="table table-sm">
                                <thead>
                                    <tr>
                                        <th>Score Range</th>
                                        <th>Documents</th>
                                        <th>%</th>
                                        <th>Visual</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    ${Object.entries(stats.score_distribution).map(([range, count]) => {
                                        const percentage = ((count / stats.total_documents) * 100).toFixed(1);
                                        const width = Math.max(5, (count / stats.total_documents) * 100);
                                        return `
                                            <tr>
                                                <td>${range}</td>
                                                <td>${count}</td>
                                                <td>${percentage}%</td>
                                                <td>
                                                    <div class="progress" style="height: 15px;">
                                                        <div class="progress-bar bg-primary" style="width: ${width}%"></div>
                                                    </div>
                                                </td>
                                            </tr>
                                        `;
                                    }).join('')}
                                </tbody>
                            </table>
                        </div>
                    </div>
                </div>
            </div>
            <div class="col-md-6">
                <div class="card">
                    <div class="card-header">
                        <h6 class="mb-0">Language Distribution <small class="text-muted">(>${ANALYTICS_CONFIG.relevanceThreshold}% relevance)</small></h6>
                    </div>
                    <div class="card-body">
                        ${stats.language_stats.total_analyzed > 0 ? `
                            <div class="mb-2">
                                <small class="text-muted">${stats.language_stats.total_languages} languages in ${stats.language_stats.total_analyzed} relevant documents</small>
                            </div>
                            <div class="table-responsive">
                                <table class="table table-sm">
                                    <thead>
                                        <tr>
                                            <th>Language</th>
                                            <th>Docs</th>
                                            <th>%</th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        ${stats.language_stats.distribution.slice(0, 8).map(lang => `
                                            <tr>
                                                <td>${getLanguageBadge(lang.language)}</td>
                                                <td>${lang.count}</td>
                                                <td>${lang.percentage}%</td>
                                            </tr>
                                        `).join('')}
                                    </tbody>
                                </table>
                            </div>
                        ` : `
                            <div class="text-muted text-center py-3">
                                <p>No results above ${ANALYTICS_CONFIG.relevanceThreshold}% relevance</p>
                                <small>Try lowering the threshold or broadening your search</small>
                            </div>
                        `}
                    </div>
                </div>
            </div>
        </div>
        
        <div class="row mt-4">
            <div class="col-md-4">
                <div class="card">
                    <div class="card-header">
                        <h6 class="mb-0">Data Quality <small class="text-muted">(>${ANALYTICS_CONFIG.relevanceThreshold}% relevance)</small></h6>
                    </div>
                    <div class="card-body">
                        ${stats.relevant_documents > 0 ? `
                            <p><strong>Complete Metadata:</strong> ${stats.complete_metadata_count} documents (${stats.metadata_completeness_rate.toFixed(1)}%)</p>
                            <p><strong>Content Coverage:</strong> ${stats.relevant_snippets.toLocaleString()} snippets (${stats.avg_snippets_per_relevant_doc.toFixed(1)} avg per doc)</p>
                            <p><strong>Analyzed Documents:</strong> ${stats.relevant_documents} relevant results</p>
                            
                            <div class="mt-3">
                                <strong>Quality Assessment:</strong>
                                <div class="progress mt-2">
                                    <div class="progress-bar ${getQualityColor(stats.metadata_completeness_rate)}" 
                                         style="width: ${stats.metadata_completeness_rate}%">
                                        ${stats.metadata_completeness_rate.toFixed(1)}%
                                    </div>
                                </div>
                                <small class="text-muted">Metadata Completeness</small>
                            </div>
                        ` : `
                            <div class="text-muted text-center py-3">
                                <p>No results above ${ANALYTICS_CONFIG.relevanceThreshold}%</p>
                                <small>Lower the threshold to see quality metrics</small>
                            </div>
                        `}
                    </div>
                </div>
            </div>
            <div class="col-md-4">
                <div class="card">
                    <div class="card-header">
                        <h6 class="mb-0">Date Distribution <small class="text-muted">(>${ANALYTICS_CONFIG.relevanceThreshold}% relevance)</small></h6>
                    </div>
                    <div class="card-body">
                        ${stats.date_stats.total_analyzed > 0 ? `
                            <div class="mb-2">
                                <small class="text-muted">
                                    ${stats.date_stats.documents_with_dates}/${stats.date_stats.total_analyzed} relevant documents have dates 
                                    (${stats.date_stats.coverage_rate}% coverage)
                                </small>
                            </div>
                            
                            ${stats.date_stats.years_extracted > 0 ? `
                                <p><strong>Time Span:</strong> ${stats.date_stats.earliest_year} - ${stats.date_stats.latest_year} (${stats.date_stats.year_span} years)</p>
                                <p><strong>Date Extraction:</strong> ${stats.date_stats.years_extracted} years extracted (${stats.date_stats.extraction_success_rate}% success)</p>
                                
                                ${stats.date_stats.centuries.length > 0 ? `
                                    <div class="mt-3">
                                        <strong>By Century:</strong>
                                        <div class="table-responsive" style="max-height: 120px; overflow-y: auto;">
                                            <table class="table table-sm">
                                                <tbody>
                                                    ${stats.date_stats.centuries.slice(0, 6).map(([century, count]) => `
                                                        <tr>
                                                            <td style="font-size: 0.8rem;">${century}</td>
                                                            <td style="font-size: 0.8rem;">${count}</td>
                                                        </tr>
                                                    `).join('')}
                                                </tbody>
                                            </table>
                                        </div>
                                    </div>
                                ` : ''}
                            ` : `
                                <div class="text-muted text-center py-2">
                                    <p><i>No extractable dates found</i></p>
                                    <small>Date formats may be too varied in relevant results</small>
                                </div>
                            `}
                        ` : `
                            <div class="text-muted text-center py-3">
                                <p>No results above ${ANALYTICS_CONFIG.relevanceThreshold}%</p>
                                <small>Lower the threshold to see date analysis</small>
                            </div>
                        `}
                    </div>
                </div>
            </div>
            <div class="col-md-4">
                <div class="card">
                    <div class="card-header">
                        <h6 class="mb-0">Top Authors <small class="text-muted">(>${ANALYTICS_CONFIG.relevanceThreshold}% relevance)</small></h6>
                    </div>
                    <div class="card-body">
                        ${stats.author_stats.total_analyzed > 0 ? `
                            ${stats.author_stats.top_authors.length > 0 ? `
                                <div class="table-responsive" style="max-height: 200px; overflow-y: auto;">
                                    <table class="table table-sm">
                                        <thead>
                                            <tr>
                                                <th style="font-size: 0.8rem;">Author</th>
                                                <th style="font-size: 0.8rem;">Docs</th>
                                                <th style="font-size: 0.8rem;">Score</th>
                                            </tr>
                                        </thead>
                                        <tbody>
                                            ${stats.author_stats.top_authors.slice(0, 8).map(author => `
                                                <tr>
                                                    <td style="font-size: 0.8rem;">${escapeHtml(author.author)}</td>
                                                    <td style="font-size: 0.8rem;">${author.document_count}</td>
                                                    <td style="font-size: 0.8rem;"><span class="badge bg-primary" style="font-size: 0.7rem;">${author.avg_score.toFixed(1)}%</span></td>
                                                </tr>
                                            `).join('')}
                                        </tbody>
                                    </table>
                                </div>
                            ` : `
                                <div class="text-muted text-center py-3">
                                    <p>No author information available</p>
                                    <small>Relevant documents may lack author metadata</small>
                                </div>
                            `}
                            
                            <div class="mt-2">
                                <small class="text-muted">
                                    <strong>${stats.author_stats.known_authors}</strong> known • 
                                    <strong>${stats.author_stats.unknown_authors}</strong> unknown
                                    from ${stats.author_stats.total_analyzed} relevant documents
                                </small>
                            </div>
                        ` : `
                            <div class="text-muted text-center py-3">
                                <p>No results above ${ANALYTICS_CONFIG.relevanceThreshold}%</p>
                                <small>Lower the threshold to see author analysis</small>
                            </div>
                        `}
                    </div>
                </div>
            </div>
        </div>
        
        <div class="row mt-4">
            <div class="col-md-12">
                <div class="card">
                    <div class="card-header">
                        <h6 class="mb-0">Title Analysis <small class="text-muted">(>${ANALYTICS_CONFIG.relevanceThreshold}% relevance)</small></h6>
                    </div>
                    <div class="card-body">
                        ${stats.title_stats.total_analyzed > 0 ? `
                            <div class="row">
                                <div class="col-md-4">
                                    <p><strong>Coverage:</strong> ${stats.title_stats.total_titles} titles (${stats.title_stats.title_coverage}%) from ${stats.title_stats.total_analyzed} relevant documents</p>
                                    <p><strong>Unique Titles:</strong> ${stats.title_stats.unique_titles}</p>
                                    <p><strong>Average Length:</strong> ${stats.title_stats.avg_length} characters</p>
                                </div>
                                <div class="col-md-4">
                                    ${stats.title_stats.common_words.length > 0 ? `
                                        <strong>Common Terms:</strong>
                                        <div class="mt-2">
                                            ${stats.title_stats.common_words.slice(0, 10).map(word => `
                                                <span class="badge bg-secondary me-1 mb-1" style="font-size: 0.7rem;">
                                                    ${escapeHtml(word.word)} (${word.count})
                                                </span>
                                            `).join('')}
                                        </div>
                                    ` : `
                                        <div class="text-muted">
                                            <p><i>No common terms found</i></p>
                                            <small>Titles may be very diverse</small>
                                        </div>
                                    `}
                                </div>
                                <div class="col-md-4">
                                    ${stats.title_stats.longest_titles.length > 0 ? `
                                        <strong>Longest Titles:</strong>
                                        <div style="max-height: 120px; overflow-y: auto; font-size: 0.8rem;">
                                            ${stats.title_stats.longest_titles.slice(0, 3).map(item => `
                                                <div class="mb-1">
                                                    <div style="font-weight: 500;">${escapeHtml(item.title.substring(0, 60))}${item.title.length > 60 ? '...' : ''}</div>
                                                    <small class="text-muted">${item.length} chars • Score: ${item.score}%</small>
                                                </div>
                                            `).join('')}
                                        </div>
                                    ` : ''}
                                </div>
                            </div>
                        ` : `
                            <div class="text-muted text-center py-3">
                                <p>No results above ${ANALYTICS_CONFIG.relevanceThreshold}%</p>
                                <small>Lower the threshold to see title analysis</small>
                            </div>
                        `}
                    </div>
                </div>
            </div>
        </div>
        
        <div class="row mt-3">
            <div class="col-12">
                <div class="alert alert-info">
                    <small>
                        <strong>Analysis Summary:</strong> 
                        Analyzed ${stats.total_documents.toLocaleString()} total documents with ${stats.total_matches.toLocaleString()} total matches. 
                        ${stats.relevant_documents} documents (${stats.relevance_percentage}%) scored above ${ANALYTICS_CONFIG.relevanceThreshold}% relevance.
                        ${stats.relevant_documents > 0 ? `
                            Relevant results show ${stats.metadata_completeness_rate.toFixed(1)}% metadata completeness across 
                            ${stats.language_stats.total_languages} languages with ${stats.author_stats.known_authors} known authors.
                            ${stats.date_stats.years_extracted > 0 ? 
                                `Temporal range: ${stats.date_stats.earliest_year}-${stats.date_stats.latest_year} (${stats.date_stats.coverage_rate}% dated). ` : 
                                'Limited temporal data in relevant results. '
                            }
                            ${stats.title_stats.total_titles > 0 ? 
                                `${stats.title_stats.unique_titles} unique titles analyzed.` : 
                                'Limited title data in relevant results.'
                            }
                        ` : `No results found above ${ANALYTICS_CONFIG.relevanceThreshold}% - try lowering the threshold or broadening your search.`}
                    </small>
                </div>
            </div>
        </div>
    `;
    
    container.innerHTML = html;
    
    // Add event listeners for the threshold controls
    addThresholdControlListeners();
}

// Helper function to determine quality color
function getQualityColor(percentage) {
    if (percentage >= 80) return 'bg-success';
    if (percentage >= 60) return 'bg-warning';
    if (percentage >= 40) return 'bg-info';
    return 'bg-danger';
}

// Export additional utility functions for results data
export function getResultsData() {
    return {
        results: allResults,
        sorts: currentSort
    };
}

// Add highlight to search terms in document content
export function highlightSearchTerms(content, searchTerms) {
    if (!content || !searchTerms) return content;
    
    let html = content;
    searchTerms.forEach(term => {
        if (!term.trim()) return;
        
        const regex = new RegExp(`(${escapeRegExp(term)})`, 'gi');
        html = html.replace(regex, '<mark class="highlight">$1</mark>');
    });
    
    return html;
}

// Helper to escape special regex characters
function escapeRegExp(string) {
    return string.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

// Function to generate a language badge with color based on language name
function getLanguageBadge(language, isMultilingual) {
    if (!language || language === 'Unknown') {
        return 'Unknown';
    }
    
    // Define color mapping for common languages with distinct colors
    const languageColors = {
        'English': 'primary',      // Blue
        'Latin': 'danger',         // Red (changed from success/green)
        'Greek': 'warning',        // Yellow (changed from danger/red)
        'French': 'info',          // Light blue
        'German': 'success',       // Green (changed from warning/yellow)
        'Italian': 'purple',       // Purple (custom)
        'Spanish': 'orange',       // Orange (custom)
        'Dutch': 'teal',           // Teal (custom)
        'Portuguese': 'pink',      // Pink (custom)
        'Hebrew': 'indigo',        // Indigo (custom)
        'Arabic': 'cyan',          // Cyan (custom)
    };
    
    // Get color class or default to secondary
    const colorClass = languageColors[language] || getConsistentColorForLanguage(language);
    const safeLanguage = escapeHtml(language);
    
    // Create the language badge
    let result = `<span class="badge bg-${colorClass}">${safeLanguage}</span>`;
    
    // Add multilingual indicator if applicable
    if (isMultilingual) {
        result += ' <span class="badge bg-dark ms-1">Multilingual</span>';
    }
    
    return result;
}

// Generate a consistent color for languages not in our predefined list
function getConsistentColorForLanguage(language) {
    // Create a simple hash of the language name
    let hash = 0;
    for (let i = 0; i < language.length; i++) {
        hash = language.charCodeAt(i) + ((hash << 5) - hash);
    }
    
    // Map the hash to one of our color classes, including custom ones
    const colorClasses = [
        'primary',    // Blue
        'secondary',  // Gray
        'success',    // Green
        'danger',     // Red
        'warning',    // Yellow
        'info',       // Light blue
        'purple',     // Purple
        'orange',     // Orange
        'teal',       // Teal
        'indigo',     // Indigo
        'pink',       // Pink
        'cyan'        // Cyan
    ];
    
    const index = Math.abs(hash) % colorClasses.length;
    return colorClasses[index];
}

// Add custom language colors to the page
function addCustomLanguageColors() {
    // Check if we've already added the styles
    if (document.getElementById('language-badge-styles')) {
        return;
    }
    
    const style = document.createElement('style');
    style.id = 'language-badge-styles';
    style.textContent = `
        .badge.bg-purple {
            background-color: #6f42c1;
            color: white;
        }
        .badge.bg-teal {
            background-color: #20c997;
            color: white;
        }
        .badge.bg-orange {
            background-color: #fd7e14;
            color: white;
        }
        .badge.bg-indigo {
            background-color: #6610f2;
            color: white;
        }
        .badge.bg-pink {
            background-color: #d63384;
            color: white;
        }
        .badge.bg-cyan {
            background-color: #0dcaf0;
            color: black;
        }
        
        /* Make the badges slightly larger and more readable */
        .badge {
            font-size: 0.85rem;
            padding: 0.35em 0.65em;
        }
        
        /* Add a subtle hover effect */
        .badge:hover {
            opacity: 0.9;
        }
    `;
    document.head.appendChild(style);
}

// Add to results.js

// Initialize column filters
export function initializeColumnFilters() {
    // Add filter inputs to the table headers
    const tableHeaders = document.querySelectorAll('#results table thead th');
    
    // Define which columns should have filters
    const filterableColumns = ['Filename', 'Title', 'Author', 'Date', 'Language'];
    
    // Add filter inputs
    tableHeaders.forEach((header, index) => {
        const columnName = header.textContent.trim();
        
        // Check if this column should have a filter
        if (filterableColumns.includes(columnName)) {
            // Create a filter input container
            const filterContainer = document.createElement('div');
            filterContainer.className = 'column-filter mt-2';
            
            // Create the input
            const input = document.createElement('input');
            input.type = 'text';
            input.className = 'form-control form-control-sm';
            input.placeholder = `Filter ${columnName}...`;
            input.dataset.column = index;
            input.dataset.columnName = columnName.toLowerCase();
            
            // Add the input to the container
            filterContainer.appendChild(input);
            
            // Add the filter to the header
            header.appendChild(filterContainer);
            
            // Add event listener
            input.addEventListener('input', applyColumnFilters);
        }
    });
    
    // Add clear filters button to the table
    const searchContainer = document.querySelector('.search-container');
    if (searchContainer) {
        const clearButton = document.createElement('button');
        clearButton.className = 'btn btn-outline-secondary btn-sm mt-2 ms-2';
        clearButton.textContent = 'Clear Filters';
        clearButton.id = 'clearFilters';
        clearButton.addEventListener('click', clearColumnFilters);
        
        // Find a good place to add the button
        const resetButton = document.getElementById('resetSearch');
        if (resetButton) {
            resetButton.parentNode.insertBefore(clearButton, resetButton.nextSibling);
        } else {
            searchContainer.appendChild(clearButton);
        }
    }
    
    // // Add a tooltip or help text for using metadata search
    // const searchInput = document.getElementById('searchInput');
    // if (searchInput) {
    //     const helpText = document.createElement('div');
    //     helpText.className = 'form-text small text-muted mt-1';
    //     helpText.innerHTML = 'Pro tip: Search specific fields with <code>field:term</code> syntax. Example: <code>author:kepler language:latin</code>';
    //     searchInput.parentNode.appendChild(helpText);
    // }
}

// Apply column filters to the search results
function applyColumnFilters() {
    // Get all active filters
    const filters = {};
    document.querySelectorAll('.column-filter input').forEach(input => {
        const value = input.value.trim().toLowerCase();
        if (value) {
            filters[input.dataset.column] = value;
        }
    });
    
    // If no filters, show all rows
    if (Object.keys(filters).length === 0) {
        document.querySelectorAll('#resultsBody tr').forEach(row => {
            row.style.display = '';
        });
        return;
    }
    
    // Apply filters to each row
    document.querySelectorAll('#resultsBody tr').forEach(row => {
        let showRow = true;
        
        // Check each filter
        for (const [columnIndex, filterValue] of Object.entries(filters)) {
            const cell = row.cells[columnIndex];
            if (!cell) continue;
            
            // Get cell text (including badge text for language column)
            let cellText = cell.textContent.toLowerCase();
            
            // For language column, handle badges
            if (cell.querySelector('.badge')) {
                cellText = Array.from(cell.querySelectorAll('.badge'))
                    .map(badge => badge.textContent.toLowerCase())
                    .join(' ');
            }
            
            // If cell text doesn't include filter value, hide row
            if (!cellText.includes(filterValue)) {
                showRow = false;
                break;
            }
        }
        
        // Show or hide the row
        row.style.display = showRow ? '' : 'none';
    });
    
    // Update results count
    updateFilteredResultsCount();
}

// Clear all column filters
function clearColumnFilters() {
    document.querySelectorAll('.column-filter input').forEach(input => {
        input.value = '';
    });
    
    // Show all rows
    document.querySelectorAll('#resultsBody tr').forEach(row => {
        row.style.display = '';
    });
    
    // Update results count
    updateFilteredResultsCount();
}

// Update the results count after filtering
function updateFilteredResultsCount() {
    const visibleRows = Array.from(document.querySelectorAll('#resultsBody tr'))
        .filter(row => row.style.display !== 'none').length;
    
    const totalRows = document.querySelectorAll('#resultsBody tr').length;
    
    // Update the results count if necessary
    const resultsCount = document.getElementById('resultsCount');
    if (resultsCount) {
        if (visibleRows < totalRows) {
            resultsCount.innerHTML = `${visibleRows} of ${totalRows} documents <span class="text-muted">(filtered)</span>`;
        } else {
            resultsCount.innerHTML = `${totalRows} documents`;
        }
    }
}