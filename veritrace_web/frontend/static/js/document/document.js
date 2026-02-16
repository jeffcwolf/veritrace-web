// document.js
import { CONFIG } from '../config.js';
import { showError, escapeHtml } from '../utils.js';

// Document state
let currentSearchMatches = [];
let currentMatchIndex = -1;

export async function loadDocument(docId, passageId = null) {
    console.log(`Loading document: docId=${docId}, passageId=${passageId}`);
    
    // Show loading indicator
    const documentContent = document.getElementById('documentContent');
    if (documentContent) {
        documentContent.innerHTML = 
            '<div class="d-flex justify-content-center mt-5"><div class="spinner-border text-primary" role="status"><span class="visually-hidden">Loading document...</span></div></div>';
    }
    
    try {
        // Ensure proper URL construction
        const apiBaseUrl = CONFIG.API_URL.endsWith('/') 
            ? CONFIG.API_URL.slice(0, -1) 
            : CONFIG.API_URL;
        
        // First, try our debugging endpoint to see what's happening
        const debugEndpoint = `${apiBaseUrl}/document/search-vs-direct/${encodeURIComponent(docId)}`;
        console.log(`Checking document retrieval debug info: ${debugEndpoint}`);
        
        try {
            const debugResponse = await fetch(debugEndpoint);
            if (debugResponse.ok) {
                const debugData = await debugResponse.json();
                console.log("Document retrieval debug info:", debugData);
                
                // Look for successful methods in the debug data
                const successfulMethods = debugData.direct_queries.filter(q => q.found);
                if (successfulMethods.length > 0) {
                    console.log(`Found ${successfulMethods.length} successful retrieval methods!`);
                }
            }
        } catch (debugError) {
            console.warn("Debug endpoint error:", debugError);
        }
        
        // Try our direct brute force method as primary approach
        const directEndpoint = `${apiBaseUrl}/document/direct/${encodeURIComponent(docId)}`;
        console.log(`Trying direct document retrieval: ${directEndpoint}`);
        
        const directResponse = await fetch(directEndpoint);
        if (directResponse.ok) {
            const data = await directResponse.json();
            console.log("Document retrieved directly:", data);
            
            // Display the document
            activateDocumentTab();
            displayDocument(data);
            displayMetadata(data);
            
            return data;
        } else {
            console.warn(`Direct document retrieval failed: ${directResponse.status}`);
        }
        
        // Fall back to regular document endpoints if direct method fails
        const currentIndex = document.getElementById('indexSelector')?.value || 'index';
        
        // Choose endpoint based on current index
        let endpoint;
        if (currentIndex === 'index') {
            endpoint = `${apiBaseUrl}/document?doc_id=${encodeURIComponent(docId)}`;
        } else {
            endpoint = `${apiBaseUrl}/document/basic?doc_id=${encodeURIComponent(docId)}`;
        }
        
        console.log(`Falling back to regular endpoint: ${endpoint}`);
        
        // Load document content
        const response = await fetch(endpoint);
        if (!response.ok) {
            // If first attempt fails, try the other endpoint
            console.warn(`Failed to load document from ${currentIndex} index (${response.status})`);
            
            const fallbackEndpoint = currentIndex === 'index'
                ? `${apiBaseUrl}/document/basic?doc_id=${encodeURIComponent(docId)}`
                : `${apiBaseUrl}/document?doc_id=${encodeURIComponent(docId)}`;
                
            console.log(`Trying fallback endpoint: ${fallbackEndpoint}`);
            
            const fallbackResponse = await fetch(fallbackEndpoint);
            if (!fallbackResponse.ok) {
                throw new Error(`Failed to load document from all endpoints (${response.status}, ${fallbackResponse.status})`);
            }
            
            const data = await fallbackResponse.json();
            console.log("Document data received from fallback endpoint:", data);
            
            // Activate tab, display content and metadata
            activateDocumentTab();
            displayDocument(data);
            displayMetadata(data);
            
            return data;
        }
        
        const data = await response.json();
        console.log("Document data received:", data);
        
        // Activate tab, display content and metadata
        activateDocumentTab();
        displayDocument(data);
        displayMetadata(data);
        
        return data;
    } catch (error) {
        console.error('Error loading document:', error);
        
        // Show error in document content area
        if (documentContent) {
            documentContent.innerHTML = `
                <div class="alert alert-danger mt-3">
                    <h4 class="alert-heading">Error Loading Document</h4>
                    <p>${error.message}</p>
                    <hr>
                    <p class="mb-0">Document ID: ${docId}</p>
                    ${passageId ? `<p class="mb-0">Passage ID: ${passageId}</p>` : ''}
                </div>
            `;
        }
        
        // Also show error notification
        showError(`Error loading document: ${error.message}`);
        
        throw error;
    }
}

// Helper function to activate document tab
function activateDocumentTab() {
    console.log("Attempting to activate document tab");
    
    try {
        // Try multiple methods to activate the document tab
        
        // Method 1: Bootstrap 5 Tab API with #document-view-tab
        const documentTab = document.querySelector('#document-view-tab');
        if (documentTab) {
            console.log("Found #document-view-tab, attempting to activate");
            try {
                const tabInstance = new bootstrap.Tab(documentTab);
                tabInstance.show();
                console.log("Tab activated via Bootstrap Tab API");
                return;
            } catch (e) {
                console.warn("Bootstrap Tab API failed for #document-view-tab:", e);
            }
            
            // Fallback to direct click
            try {
                documentTab.click();
                console.log("Tab activated via direct click on #document-view-tab");
                return;
            } catch (e2) {
                console.warn("Direct click failed for #document-view-tab:", e2);
            }
        }
        
        // Method 2: Try any tab that targets #document-view
        const tabByTarget = document.querySelector('button[data-bs-target="#document-view"]');
        if (tabByTarget) {
            console.log("Found tab targeting #document-view, attempting to activate");
            try {
                tabByTarget.click();
                console.log("Tab activated via direct click on target selector");
                return;
            } catch (e3) {
                console.warn("Click failed for tab targeting #document-view:", e3);
            }
        }
        
        // Method 3: Try finding by aria-controls
        const tabByAriaControls = document.querySelector('[aria-controls="document-view"]');
        if (tabByAriaControls) {
            console.log("Found tab with aria-controls=document-view, attempting to activate");
            try {
                tabByAriaControls.click();
                console.log("Tab activated via direct click on aria-controls selector");
                return;
            } catch (e4) {
                console.warn("Click failed for tab with aria-controls=document-view:", e4);
            }
        }
        
        // Method 4: jQuery if available
        if (typeof $ !== 'undefined') {
            try {
                // Try different jQuery selectors
                $('#document-view-tab').tab('show');
                console.log("Tab activated via jQuery #document-view-tab");
                return;
            } catch (e5) {
                console.warn("jQuery activation failed for #document-view-tab:", e5);
                
                try {
                    $('button[data-bs-target="#document-view"]').tab('show');
                    console.log("Tab activated via jQuery target selector");
                    return;
                } catch (e6) {
                    console.warn("jQuery activation failed for target selector:", e6);
                }
            }
        }
        
        console.error("All tab activation methods failed");
        // List all available tabs for debugging
        console.log("Available tabs:", 
            Array.from(document.querySelectorAll('[data-bs-toggle="tab"]'))
                .map(t => ({id: t.id, target: t.getAttribute('data-bs-target')}))
        );
    } catch (tabError) {
        console.error("Error during tab activation:", tabError);
    }
}

// Function to display document content with improved error handling
function displayDocument(docData) {
    const viewer = document.getElementById('documentContent');
    if (!viewer) {
        console.error("Document content viewer element not found!");
        return;
    }

    console.log("Displaying document content, data type:", typeof docData);

    // Store the document ID as a data attribute for later use
    if (docData.filename) {
        viewer.dataset.docId = docData.filename;
    } else if (docData.doc_id) {
        viewer.dataset.docId = docData.doc_id;
    }

    // Try to extract content from various possible properties
    let content = '';
    
    if (typeof docData === 'string') {
        // If docData is directly a string
        content = docData;
    } else if (docData.text) {
        // Primary index uses 'text' field
        content = docData.text;
        console.log("Found content in 'text' field (primary index)");
    } else if (docData.content) {
        // Basic index uses 'content' field
        content = docData.content;
        console.log("Found content in 'content' field (basic index)");
    } else {
        // Try to find any property that might contain the content
        const possibleContentProps = ['document_content', 'raw_text', 'raw_content', 'value', 'text_content'];
        for (const prop of possibleContentProps) {
            if (docData[prop]) {
                content = docData[prop];
                console.log(`Found content in '${prop}' property`);
                break;
            }
        }
    }
    
    if (!content || content.trim() === '') {
        // If we still don't have content, display the raw JSON for debugging
        viewer.innerHTML = `
            <div class="alert alert-warning">
                <h4>No text content found</h4>
                <p>Could not find document content in the API response. Here's the raw data received:</p>
                <pre class="bg-light p-3 mt-3" style="max-height: 400px; overflow: auto;">${JSON.stringify(docData, null, 2)}</pre>
            </div>`;
        return;
    }

    // Display the content
    viewer.textContent = content;
    
    // Calculate document statistics
    calculateDocumentStats(content);

    // Get search query for highlighting
    const searchInput = document.getElementById('searchInput');
    if (searchInput?.value) {
        const documentSearch = document.getElementById('documentSearch');
        if (documentSearch) {
            documentSearch.value = searchInput.value;
            searchInDocument();
        }
    }
}

// Enhanced function to display metadata with improved error handling
function displayMetadata(docData) {
    const metadataPanel = document.getElementById('documentMetadata');
    if (!metadataPanel) {
        console.error("Document metadata panel element not found!");
        return;
    }

    console.log("Displaying document metadata");

    // Extract metadata from different possible structures
    const metadata = {};
    
    try {
        // Document identifiers
        metadata.doc_id = docData.doc_id || docData.id || '';
        metadata.passage_id = docData.passage_id || '';
        metadata.filename = docData.filename || '';
        metadata.path = docData.path || docData.file_path || '';
        
        // Extract title - handle both index structures
        let title = 'Untitled';
        if (docData.title) {
            title = docData.title;
        } else if (docData.bib_metadata && docData.bib_metadata.titles && docData.bib_metadata.titles.length > 0) {
            // Primary index structure
            title = docData.bib_metadata.titles[0].text || 'Untitled';
        } else if (docData.titles && Array.isArray(docData.titles) && docData.titles.length > 0) {
            // Basic index structure
            title = docData.titles[0].text || 'Untitled';
        }
        metadata.title = title;
        
        // Extract author information - handle both index structures
        let author = 'Unknown';
        if (docData.author) {
            author = docData.author;
        } else if (docData.bib_metadata && docData.bib_metadata.authors && docData.bib_metadata.authors.length > 0) {
            // Primary index structure
            author = docData.bib_metadata.authors[0].name || 'Unknown';
        } else if (docData.authors && Array.isArray(docData.authors) && docData.authors.length > 0) {
            // Basic index structure
            author = docData.authors[0].name || 'Unknown';
        }
        metadata.author = author;
        
        // Extract date - handle both index structures
        if (docData.date) {
            metadata.date = docData.date;
        } else if (docData.bib_metadata && docData.bib_metadata.date) {
            metadata.date = docData.bib_metadata.date;
        }
        
        // Extract language information - handle both index structures
        if (docData.language) {
            metadata.language = docData.language;
        } else if (docData.language_metadata && docData.language_metadata.primary_language) {
            // Primary index structure
            metadata.primary_language = docData.language_metadata.primary_language;
            
            if (docData.language_metadata.multilingual_content) {
                metadata.multilingual = docData.language_metadata.multilingual_content;
            }
            
            if (docData.language_metadata.secondary_language) {
                metadata.secondary_language = docData.language_metadata.secondary_language;
            }
        } else if (docData.languages && Array.isArray(docData.languages) && docData.languages.length > 0) {
            // Basic index structure
            metadata.language = docData.languages.map(lang => lang.text).join(", ");
        }
        
        // Add document statistics if available
        if (docData.stats) {
            if (docData.stats.file_size) {
                metadata.file_size = `${Math.round(docData.stats.file_size / 1024)} KB`;
            }
            if (docData.stats.word_count) {
                metadata.word_count = docData.stats.word_count.toLocaleString();
            }
            if (docData.stats.char_count) {
                metadata.character_count = docData.stats.char_count.toLocaleString();
            }
            if (docData.stats.indexed_date) {
                metadata.indexed_date = new Date(docData.stats.indexed_date).toLocaleString();
            }
        }
        
        // Add content length info (approximate)
        if (docData.text) {
            metadata.text_length = docData.text.length.toLocaleString() + ' characters';
        } else if (docData.content) {
            metadata.content_length = docData.content.length.toLocaleString() + ' characters';
        }

        // Display formatted metadata
        metadataPanel.innerHTML = `
            <div class="card">
                <div class="card-header">Document Metadata</div>
                <div class="card-body">
                    ${formatMetadataFields(metadata)}
                </div>
            </div>
        `;
    } catch (metadataError) {
        console.error("Error processing metadata:", metadataError);
        metadataPanel.innerHTML = `
            <div class="alert alert-warning">
                <h4>Error Processing Metadata</h4>
                <p>${metadataError.message}</p>
                <pre class="bg-light p-2 mt-2" style="max-height: 200px; overflow: auto;">${JSON.stringify(docData, null, 2)}</pre>
            </div>
        `;
    }
}

export function calculateDocumentStats(content) {
    const stats = computeBasicStats(content);
    const dates = findDates(content);
    const biblicalRefs = findBiblicalReferences(content);
    const phrases = analyzeRepeatedPhrases(content);
    
    displayDocumentStats(stats, dates, biblicalRefs, phrases);
}

function computeBasicStats(content) {
    const words = content.trim().split(/\s+/);
    return {
        wordCount: words.length,
        charCount: content.length,
        uniqueWordCount: new Set(words.map(w => w.toLowerCase())).size,
        averageWordLength: words.reduce((sum, word) => sum + word.length, 0) / words.length || 0,
        lineCount: content.split(/\n/).length
    };
}

function findDates(content) {
    return {
        arabicYears: Array.from(content.matchAll(CONFIG.DATE_PATTERNS.arabicYears), m => m[0]) || [],
        regnal: Array.from(content.matchAll(CONFIG.DATE_PATTERNS.regnal), m => m[0]) || []
    };
}

function findBiblicalReferences(content) {
    return {
        references: Array.from(content.matchAll(CONFIG.BIBLICAL_PATTERNS.references), m => m[0]) || [],
        verseMarks: Array.from(content.matchAll(CONFIG.BIBLICAL_PATTERNS.verseMarks), m => m[0]) || []
    };
}

function analyzeRepeatedPhrases(content) {
    const words = content.toLowerCase()
        .replace(/[.,!?;:"'()\[\]{}]/g, '')
        .split(/\s+/)
        .filter(word => word.length > 0);

    const phrases = {
        trigrams: {},
        quadgrams: {}
    };

    // Calculate trigrams and quadgrams
    for (let i = 0; i < words.length - 2; i++) {
        const trigram = `${words[i]} ${words[i + 1]} ${words[i + 2]}`;
        phrases.trigrams[trigram] = (phrases.trigrams[trigram] || 0) + 1;
        
        if (i < words.length - 3) {
            const quadgram = `${words[i]} ${words[i + 1]} ${words[i + 2]} ${words[i + 3]}`;
            phrases.quadgrams[quadgram] = (phrases.quadgrams[quadgram] || 0) + 1;
        }
    }

    return phrases;
}

function displayDocumentStats(stats, dates, biblicalRefs, phrases) {
    const statsPanel = document.getElementById('documentStats');
    if (!statsPanel) return;

    statsPanel.innerHTML = `
        <div class="card mb-3">
            <div class="card-header">Basic Statistics</div>
            <div class="card-body">
                <p>Words: ${stats.wordCount.toLocaleString()}</p>
                <p>Characters: ${stats.charCount.toLocaleString()}</p>
                <p>Unique words: ${stats.uniqueWordCount.toLocaleString()}</p>
                <p>Average word length: ${stats.averageWordLength.toFixed(2)}</p>
                <p>Lines: ${stats.lineCount.toLocaleString()}</p>
            </div>
        </div>

        <div class="card mb-3">
            <div class="card-header">Date References</div>
            <div class="card-body">
                ${formatDateResults(dates)}
            </div>
        </div>

        <div class="card mb-3">
            <div class="card-header">Biblical References</div>
            <div class="card-body">
                ${formatBiblicalResults(biblicalRefs)}
            </div>
        </div>

        <div class="card mb-3">
            <div class="card-header">Repeated Phrases</div>
            <div class="card-body">
                <h6>Three-Word Phrases</h6>
                ${formatTopItems(phrases.trigrams, 10)}
                
                <h6 class="mt-4">Four-Word Phrases</h6>
                ${formatTopItems(phrases.quadgrams, 10)}
            </div>
        </div>
    `;
}

function formatMetadataFields(metadata) {
    const formatValue = (value) => {
        if (Array.isArray(value)) {
            return `<ul class="list-unstyled mb-0">
                ${value.map(item => `<li>${formatValue(item)}</li>`).join('')}
            </ul>`;
        } else if (typeof value === 'object' && value !== null) {
            return `<div class="ms-3">${formatMetadataFields(value)}</div>`;
        }
        return escapeHtml(String(value));
    };

    // Filter out empty values and internal fields
    return Object.entries(metadata)
        .filter(([key, value]) => {
            if (key === '_id' || key === 'bibliographic_data') return false;
            return value !== undefined && value !== null && value !== '';
        })
        .map(([key, value]) => `
            <div class="metadata-field mb-3">
                <strong>${key.replace(/_/g, ' ')}:</strong>
                <div class="ms-3">${formatValue(value)}</div>
            </div>
        `).join('') + 
        
        // Add bibliographic data in a collapsible section if available
        (metadata.bibliographic_data ? `
            <div class="metadata-field mb-3">
                <button class="btn btn-sm btn-outline-primary" type="button" 
                        data-bs-toggle="collapse" data-bs-target="#biblioMetadata" 
                        aria-expanded="false" aria-controls="biblioMetadata">
                    Show Bibliographic Details
                </button>
                <div class="collapse mt-2" id="biblioMetadata">
                    <div class="card card-body">
                        ${formatMetadataFields(metadata.bibliographic_data)}
                    </div>
                </div>
            </div>
        ` : '');
}

// Search within document functionality
function searchInDocument() {
    const documentContent = document.getElementById('documentContent');
    const searchTerm = document.getElementById('documentSearch')?.value.trim();
    
    if (!documentContent || !searchTerm) {
        updateDocumentSearchUI(0);
        resetDocumentHighlighting();
        return;
    }
    
    const content = documentContent.textContent || '';
    const searchRegex = new RegExp(escapeHtml(searchTerm), 'gi');
    
    // Find all matches
    currentSearchMatches = [];
    let match;
    while ((match = searchRegex.exec(content)) !== null) {
        currentSearchMatches.push(match.index);
    }
    
    // Update UI and highlight matches
    updateDocumentSearchUI(currentSearchMatches.length);
    currentMatchIndex = currentSearchMatches.length > 0 ? 0 : -1;
    highlightDocumentMatches();
}

function resetDocumentHighlighting() {
    const documentContent = document.getElementById('documentContent');
    if (documentContent) {
        documentContent.innerHTML = documentContent.textContent || '';
    }
}

function highlightDocumentMatches() {
    if (currentSearchMatches.length === 0) return;
    
    const documentContent = document.getElementById('documentContent');
    const searchTerm = document.getElementById('documentSearch')?.value.trim();
    
    if (!documentContent || !searchTerm) return;
    
    // Get content and prepare for highlighting
    const content = documentContent.textContent || '';
    let highlightedContent = '';
    let lastIndex = 0;
    
    // Highlight all matches, with special class for current match
    for (let i = 0; i < currentSearchMatches.length; i++) {
        const matchIndex = currentSearchMatches[i];
        const matchEnd = matchIndex + searchTerm.length;
        
        // Add text before match
        highlightedContent += escapeHtml(content.substring(lastIndex, matchIndex));
        
        // Add highlighted match (current match gets different class)
        if (i === currentMatchIndex) {
            highlightedContent += `<mark class="current-match">${escapeHtml(content.substring(matchIndex, matchEnd))}</mark>`;
        } else {
            highlightedContent += `<mark>${escapeHtml(content.substring(matchIndex, matchEnd))}</mark>`;
        }
        
        lastIndex = matchEnd;
    }
    
    // Add remaining content
    highlightedContent += escapeHtml(content.substring(lastIndex));
    
    // Update HTML and scroll to current match
    documentContent.innerHTML = highlightedContent;
    
    // Scroll to current match
    const currentMatchElement = documentContent.querySelector('.current-match');
    if (currentMatchElement) {
        currentMatchElement.scrollIntoView({
            behavior: 'smooth',
            block: 'center'
        });
    }
}

function updateDocumentSearchUI(matchCount) {
    const matchCounter = document.getElementById('documentSearchCount');
    const prevButton = document.getElementById('documentSearchPrev');
    const nextButton = document.getElementById('documentSearchNext');
    
    if (matchCounter) {
        matchCounter.textContent = matchCount > 0 ? 
            `${currentMatchIndex + 1} of ${matchCount} matches` : 
            'No matches';
    }
    
    if (prevButton) prevButton.disabled = matchCount === 0;
    if (nextButton) nextButton.disabled = matchCount === 0;
}

// Initialize document functionality
export function initializeDocumentHandlers() {

    // Document search handlers
    document.getElementById('documentSearch')?.addEventListener('input', searchInDocument);
    document.getElementById('documentSearchPrev')?.addEventListener('click', () => {
        if (currentSearchMatches.length === 0) return;
        currentMatchIndex = (currentMatchIndex - 1 + currentSearchMatches.length) % currentSearchMatches.length;
        highlightDocumentMatches();
        updateDocumentSearchUI(currentSearchMatches.length);
    });
    document.getElementById('documentSearchNext')?.addEventListener('click', () => {
        if (currentSearchMatches.length === 0) return;
        currentMatchIndex = (currentMatchIndex + 1) % currentSearchMatches.length;
        highlightDocumentMatches();
        updateDocumentSearchUI(currentSearchMatches.length);
    });

    // Add handler for the "View in original format" link
    document.getElementById('openInMirador')?.addEventListener('click', (e) => {
        e.preventDefault();
        
        // Get current document information
        const currentDocId = getCurrentDocumentId();
        if (!currentDocId) {
            showError('No document is currently loaded.');
            return;
        }
        
        console.log('Current document ID:', currentDocId);
        
        // Extract BSB ID from the filename if possible
        let bsbId = '';
        if (currentDocId.startsWith('bsb') && currentDocId.includes('.')) {
            bsbId = currentDocId.split('.')[0]; // Get the part before the extension
        } else if (currentDocId.startsWith('bsb')) {
            bsbId = currentDocId; // Already in the right format
        }
        
        // If we have a BSB ID, construct the IIIF manifest URL
        if (bsbId) {
            openDocumentInMirador(bsbId);
        } else {
            showError('This document does not appear to be from BSB or cannot be viewed in the original format.');
        }
    });
}

// Helper function to get the current document ID
function getCurrentDocumentId() {
    // Try different methods to find the current document ID
    
    // Method 1: Look for data attributes in document content
    const documentContent = document.getElementById('documentContent');
    if (documentContent && documentContent.dataset && documentContent.dataset.docId) {
        return documentContent.dataset.docId;
    }
    
    // Method 2: Extract from document metadata if available
    const metadataPanel = document.getElementById('documentMetadata');
    if (metadataPanel) {
        const docIdElements = metadataPanel.querySelectorAll('.metadata-field');
        for (const el of docIdElements) {
            if (el.textContent.includes('filename') || el.textContent.includes('doc_id')) {
                const value = el.querySelector('div')?.textContent.trim();
                if (value) return value;
            }
        }
    }
    
    // Method 3: Parse from URL if it contains document information
    const urlParams = new URLSearchParams(window.location.search);
    if (urlParams.has('doc_id')) {
        return urlParams.get('doc_id');
    }
    
    return null;
}

// Function to open the document in Mirador viewer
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

// Helper formatting functions
function formatDateResults(dates) {
    let html = '';
    
    if (dates.arabicYears.length > 0) {
        html += `<h6>Years Mentioned</h6>
                <p>${dates.arabicYears.join(', ')}</p>`;
    }
    
    if (dates.regnal.length > 0) {
        html += `<h6>Regnal Years</h6>
                <p>${dates.regnal.join(', ')}</p>`;
    }
    
    return html || '<p class="text-muted">No date references found</p>';
}

function formatBiblicalResults(refs) {
    let html = '';
    
    if (refs.references.length > 0) {
        html += `<h6>Scripture Citations</h6>
                <p>${refs.references.join(', ')}</p>`;
    }
    
    if (refs.verseMarks.length > 0) {
        html += `<h6>Verse Marks</h6>
                <p>${refs.verseMarks.join(', ')}</p>`;
    }
    
    return html || '<p class="text-muted">No biblical references found</p>';
}

function formatTopItems(items, count) {
    const sortedItems = Object.entries(items)
        .filter(([phrase, freq]) => freq > 1)
        .sort((a, b) => b[1] - a[1])
        .slice(0, count);
        
    if (sortedItems.length === 0) {
        return '<p class="text-muted">No repeated phrases found</p>';
    }
    
    return sortedItems
        .map(([phrase, freq]) => `
            <div class="d-flex justify-content-between align-items-center mb-1">
                <span class="text-break" style="max-width: 80%;">${phrase}</span>
                <span class="badge bg-secondary ms-2">${freq}</span>
            </div>
        `)
        .join('');
}

// Add a function to get a sample document for debugging
export async function getSampleDocument() {
    try {
        const response = await fetch(`${CONFIG.API_URL}/search/random-sample`);
        if (!response.ok) throw new Error(`Failed to get sample (${response.status})`);
        
        const data = await response.json();
        if (data.samples && data.samples.length > 0) {
            const sampleDoc = data.samples[0];
            return sampleDoc;
        } else {
            throw new Error('No samples available');
        }
    } catch (error) {
        console.error('Error getting sample document:', error);
        return null;
    }
}