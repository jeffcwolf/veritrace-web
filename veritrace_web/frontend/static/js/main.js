// main.js
import { CONFIG, MODES, FEATURES } from './config.js';
import { initializeMatch } from './match/index.js';
import { initializeExplore } from './explore/index.js';
import { performSearch, initializeSearch } from './search/index.js';
import { initializeSnippetToggles } from './search/results.js';
import { loadDocument, initializeDocumentHandlers } from './document/document.js';
import { loadStats, initializeAnalytics } from './analyse/analytics.js';
import { initializeRead } from './read/index.js';
import { showError } from './utils.js';
import { initializeColumnFilters } from './search/results.js';
import './explore/corpus-stats.js';
import { initializeReadSearch, checkUrlForReadDocument } from './read/read-search.js';


// Explicitly import feature modules to ensure they load
import './match/document-selector.js'; 
import './match/passage-translation.js';

// Initialize all modules when DOM is loaded
document.addEventListener('DOMContentLoaded', () => {
    try {
        initializeSearch();
        initializeDocumentHandlers();
        initializeAnalytics();
        
        // Load initial data
        loadStats();
        
        // Additional initialization
        initializeSnippetToggles();
        initializeTabHandlers();
        
        // Initialize modes switching
        initializeModes();
        initializeColumnFilters();
        
        // Initialize Explore mode if it's the default
        const activeMode = document.querySelector('.mode-btn.active');
        if (activeMode && activeMode.getAttribute('data-mode') === 'explore') {
            initializeExplore();
        }
        
    } catch (error) {
        console.error('Initialization error:', error);
        showError('Failed to initialize application: ' + error.message);
    }
});

// Handle tab switching
function initializeTabHandlers() {
    const tabs = document.querySelectorAll('button[data-bs-toggle="tab"]');
    tabs.forEach(tab => {
        tab.addEventListener('shown.bs.tab', event => {
            const targetId = event.target.getAttribute('data-bs-target');
            handleTabChange(targetId);
        });
    });
}

document.addEventListener('comparison-document-selected', function(e) {
    console.log('Global listener caught comparison-document-selected event:', e.detail);
}, true); // Use capturing phase to ensure we see it first

document.addEventListener('source-document-selected', function(e) {
    console.log('Global listener caught source-document-selected event:', e.detail);
}, true);

function handleTabChange(targetId) {
    switch(targetId) {
        case '#results-analytics':
            if (typeof updateResultsAnalytics === 'function') {
                updateResultsAnalytics();
            }
            break;
        case '#corpus-analytics':
            if (typeof updateCorpusAnalytics === 'function') {
                updateCorpusAnalytics();
            }
            break;
        case '#document-analytics':
            const documentContent = document.getElementById('documentContent').textContent;
            if (documentContent && typeof calculateDocumentStats === 'function') {
                calculateDocumentStats(documentContent);
            }
            break;
        case '#guide':
            if (typeof loadGuide === 'function') {
                loadGuide();
            }
            break;
    }
}

/**
 * VERITRACE Mode Switching Functionality
 * Handles switching between Search, Match, and Analyse modes
 */

export function initializeModes() {
    console.log("Initializing application modes");
    
    // Mode switching buttons
    const modeButtons = document.querySelectorAll('.mode-btn');
    const modeContainers = document.querySelectorAll('.mode-container');
    
    // Track if modes have been initialized
    let exploreInitialized = false;
    let searchInitialized = false;
    let matchInitialized = false;
    let analyseInitialized = false;
    let readInitialized = false;
    
    modeButtons.forEach(button => {
        button.addEventListener('click', function() {
            const mode = this.getAttribute('data-mode');
            console.log(`Switching to ${mode} mode`);
            
            // Update buttons
            modeButtons.forEach(btn => {
                btn.classList.remove('btn-primary');
                btn.classList.add('btn-outline-primary');
                btn.classList.remove('active');
            });
            this.classList.remove('btn-outline-primary');
            this.classList.add('btn-primary');
            this.classList.add('active');
            
            // Show the selected mode container
            modeContainers.forEach(container => {
                container.style.display = 'none';
            });
            const modeContainer = document.getElementById(`${mode}-mode`);
            if (modeContainer) {
                modeContainer.style.display = 'block';
            } else {
                console.error(`Container for mode ${mode} not found`);
            }
            
            // Update page title
            document.title = `VERITRACE ${mode.charAt(0).toUpperCase() + mode.slice(1)}`;
            
            // Initialize mode-specific functionality
            if (mode === 'explore' && !exploreInitialized) {
                console.log('Initializing explore mode...');
                if (typeof initializeExplore === 'function') {
                    initializeExplore();
                    exploreInitialized = true;
                } else {
                    console.error('initializeExplore function not found');
                }
            } else if (mode === 'match' && !matchInitialized) {
                console.log('Initializing match mode...');
                if (typeof initializeMatch === 'function') {
                    initializeMatch();
                    matchInitialized = true;
                    
                    // Make sure features are properly initialized
                    console.log("Available features:", Object.keys(FEATURES));
                    
                    // Check if features exist before calling them
                    if (FEATURES.enhancedDocumentSelectors) {
                        console.log("Initializing enhanced document selectors");
                        FEATURES.enhancedDocumentSelectors();
                    } else {
                        console.warn("Enhanced document selectors feature not registered");
                    }
                    
                    if (FEATURES.passageTranslation) {
                        console.log("Initializing passage translation");
                        FEATURES.passageTranslation();
                    } else {
                        console.warn("Passage translation feature not registered");
                    }
                } else {
                    console.error('initializeMatch function not found');
                }
            } else if (mode === 'read' && !readInitialized) {
                console.log('👉 Attempting to initialize read mode...');
                try {
                    if (typeof initializeRead === 'function') {
                        console.log('✅ initializeRead is available');
                        initializeRead();
                        
                        console.log('👉 Attempting to call initializeReadSearch');
                        if (typeof initializeReadSearch === 'function') {
                            console.log('✅ initializeReadSearch is available');
                            initializeReadSearch();
                        } else {
                            console.error('❌ initializeReadSearch is not a function');
                        }
                        
                        console.log('👉 Attempting to call checkUrlForReadDocument');
                        if (typeof checkUrlForReadDocument === 'function') {
                            checkUrlForReadDocument();
                        } else {
                            console.error('❌ checkUrlForReadDocument is not a function');
                        }
                        
                        readInitialized = true;
                    } else {
                        console.error('❌ initializeRead is not a function');
                    }
                } catch (err) {
                    console.error('❌ ERROR during read mode initialization:', err);
                }
            }
            
            // Custom event to notify other components about mode change
            document.dispatchEvent(new CustomEvent('veritrace-mode-changed', { 
                detail: { mode: mode }
            }));
        });
    });

    // Set Explore as the default/active mode
    const exploreButton = document.querySelector('.mode-btn[data-mode="explore"]');
    if (exploreButton) {
        exploreButton.click();
    }
    
    // Add event listeners for section buttons in Explore mode
    const exploreSectionButtons = document.querySelectorAll('.explore-section-btn');
    exploreSectionButtons.forEach(button => {
        button.addEventListener('click', function() {
            const section = this.getAttribute('data-section');
            showExploreSection(section);
        });
    });
    
    // Analysis tool selection
    const analyseToolButtons = document.querySelectorAll('.analyse-tool-btn');
    analyseToolButtons.forEach(button => {
        button.addEventListener('click', function() {
            const tool = this.getAttribute('data-tool');
            loadAnalysisTool(tool);
            
            // Update active state
            analyseToolButtons.forEach(btn => {
                btn.classList.remove('btn-primary');
                btn.classList.add('btn-outline-primary');
            });
            this.classList.remove('btn-outline-primary');
            this.classList.add('btn-primary');
        });
    });
}

// Function to show selected section in Explore mode
function showExploreSection(section) {
    // Hide all sections first
    document.querySelectorAll('.explore-section-content').forEach(el => {
        el.style.display = 'none';
    });
    
    // Show the selected section
    const sectionEl = document.getElementById(`${section}-section`);
    if (sectionEl) {
        sectionEl.style.display = 'block';
        
        // Initialize specific section content if needed
        if (section === 'corpus-stats') {
            if (typeof CorpusStats !== 'undefined' && typeof CorpusStats.init === 'function') {
                CorpusStats.init();
            } else {
                console.error('CorpusStats module not found or initialization method not available');
            }
        }
        else if (section === 'metadata-explorer') {
            if (typeof ESIndexStats !== 'undefined' && typeof ESIndexStats.init === 'function') {
                ESIndexStats.init();
            } else {
                console.error('ESIndexStats module not found or initialization method not available');
            }
        }
    } else {
        console.error(`Section ${section} not found`);
    }
}

// Function to load analysis tool content
function loadAnalysisTool(tool) {
    const contentArea = document.getElementById('analysis-tool-content');
    
    // Show loading state
    contentArea.innerHTML = '<div class="text-center"><div class="spinner-border" role="status"></div><p>Loading tool...</p></div>';
    
    // For corpus-stats, delegate to the CorpusStats module if available
    if (tool === 'corpus-stats') {
        if (typeof window.CorpusStats !== 'undefined') {
            console.log("Initializing CorpusStats via global object");
            setTimeout(() => window.CorpusStats.init(), 100);
            return;
        } else {
            console.error("CorpusStats module not loaded");
        }
    }
    
    // Handle other tools or fallback for corpus-stats if module isn't loaded
    setTimeout(() => {
        if (tool === 'topic-modeling') {
            contentArea.innerHTML = `
                <h3>Topic Modeling</h3>
                <div class="row">
                    <div class="col-md-6">
                        <div class="mb-3">
                            <label for="numTopics" class="form-label">Number of Topics</label>
                            <input type="number" class="form-control" id="numTopics" value="10" min="2" max="50">
                        </div>
                        <button class="btn btn-primary">Generate Topics</button>
                    </div>
                    <div class="col-md-6">
                        <div class="card">
                            <div class="card-body">
                                <h5 class="card-title">Documents to Analyze</h5>
                                <p>Select documents from search results or upload files</p>
                                <button class="btn btn-outline-secondary">Select from Search</button>
                                <button class="btn btn-outline-secondary">Upload Files</button>
                            </div>
                        </div>
                    </div>
                </div>
            `;
        } else if (tool === 'lsa') {
            contentArea.innerHTML = `
                <h3>Latent Semantic Analysis</h3>
                <p>Configure LSA parameters and select documents to analyze</p>
            `;
        } else if (tool === 'corpus-stats') {
            contentArea.innerHTML = `
                <h3>Corpus Statistics</h3>
                <p>Error: Could not load the corpus statistics module. Please check the console for details.</p>
            `;
        }
    }, 500);
}

// Additional debugging
function checkFeaturesStatus(label) {
    console.group(`FEATURES Status [${label}]`);
    console.log("enhancedDocumentSelectors:", typeof FEATURES.enhancedDocumentSelectors);
    console.log("passageTranslation:", typeof FEATURES.passageTranslation);
    console.log("Complete FEATURES object:", FEATURES);
    console.groupEnd();
}

// Then call it at various points
document.addEventListener('DOMContentLoaded', () => {
    checkFeaturesStatus("DOM Loaded");
    
    setTimeout(() => {
        checkFeaturesStatus("After Timeout");
    }, 500);
});

// Add to the end of main.js
document.addEventListener('DOMContentLoaded', () => {
    console.log("DOM Content Loaded in main.js");
    console.log("FEATURES status at startup:", Object.keys(FEATURES));
    
    // Check again after a short delay
    setTimeout(() => {
        console.log("FEATURES status after delay:", 
                    Object.keys(FEATURES),
                    "enhancedDocumentSelectors:", typeof FEATURES.enhancedDocumentSelectors,
                    "passageTranslation:", typeof FEATURES.passageTranslation);
    }, 500);
});

// Make certain functions globally available
window.performSearch = performSearch;
window.loadDocument = loadDocument;