/**
 * VERITRACE Explore Mode Functionality
 * Handles corpus exploration and metadata browsing
 */

// Import dependencies
import { CONFIG } from '../config.js';
import { showError } from '../utils.js';
import { CorpusStats } from './corpus-stats.js';
import { ESIndexStats } from './es-index-stats.js';
import { MetadataSearch } from './metadata-search.js';

// Main explore functionality object
const ExploreMode = {
    // State
    initialized: false,
    activeSection: null,
    
    // Initialize
    init: function() {
        console.log('Initializing Explore mode');
        
        if (this.initialized) {
            console.log('Explore mode already initialized');
            return;
        }
        
        // Set up event listeners
        this.setupEventListeners();
        
        // Load default section (corpus stats)
        this.showSection('corpus-stats');
        
        this.initialized = true;
    },
    
    // Set up event listeners
    setupEventListeners: function() {
        // Section buttons
        document.querySelectorAll('.explore-section-btn').forEach(button => {
            button.addEventListener('click', (e) => {
                const section = e.target.dataset.section;
                this.showSection(section);
            });
        });
        
        // Index selector dropdown
        const loadButton = document.getElementById('load-selected-index');
        if (loadButton) {
            loadButton.addEventListener('click', () => {
                const selector = document.getElementById('es-index-selector');
                if (selector) {
                    const selectedIndex = selector.value;
                    
                    // Update ESIndexStats if active
                    if (typeof ESIndexStats !== 'undefined' && ExploreMode.activeSection === 'metadata-explorer') {
                        ESIndexStats.changeIndex(selectedIndex);
                    }
                    
                    // Update MetadataSearch if active
                    if (typeof MetadataSearch !== 'undefined' && ExploreMode.activeSection === 'metadata-search') {
                        MetadataSearch.data.selectedIndex = selectedIndex;
                        // Fixed: Check if the method exists before calling it
                        if (typeof MetadataSearch.loadAvailableFilters === 'function') {
                            MetadataSearch.loadAvailableFilters();
                        } else if (typeof MetadataSearch.reinitialize === 'function') {
                            MetadataSearch.reinitialize();
                        } else if (typeof MetadataSearch.init === 'function') {
                            MetadataSearch.init();
                        } else {
                            console.log('MetadataSearch index changed to:', selectedIndex);
                            // Reinitialize the table with new index
                            if (MetadataSearch.data && MetadataSearch.data.metadataTable) {
                                MetadataSearch.data.isTableInitialized = false;
                                MetadataSearch.initializeTable();
                            }
                        }
                    }
                }
            });
        }
    },
    
    // Show a specific section
    showSection: function(sectionId) {
        console.log(`Showing explore section: ${sectionId}`);
        this.activeSection = sectionId;
        
        // Hide all sections
        document.querySelectorAll('.explore-section-content').forEach(el => {
            el.style.display = 'none';
        });
        
        // Handle index selector visibility
        const indexSelectorContainer = document.getElementById('index-selector-container');
        if (indexSelectorContainer) {
            indexSelectorContainer.style.display = (sectionId === 'metadata-explorer' || sectionId === 'metadata-search') ? 'block' : 'none';
        }
        
        // Show selected section
        const sectionEl = document.getElementById(`${sectionId}-section`);
        if (sectionEl) {
            sectionEl.style.display = 'block';
            
            // Initialize section-specific content
            if (sectionId === 'corpus-stats') {
                if (typeof CorpusStats !== 'undefined' && typeof CorpusStats.init === 'function') {
                    CorpusStats.init();
                } else {
                    console.error('CorpusStats module not found or initialization method not available');
                }
            } else if (sectionId === 'metadata-explorer') {
                this.initializeMetadataExplorer();
            } else if (sectionId === 'metadata-search') {
                this.initializeMetadataSearch();
            }
        } else {
            console.error(`Section ${sectionId} not found`);
            showError(`Failed to display section: ${sectionId}`);
        }
    },
    
    // Initialize metadata explorer
    initializeMetadataExplorer: function() {
        console.log('Initializing metadata explorer');
        
        // Initialize ESIndexStats
        if (typeof ESIndexStats !== 'undefined' && typeof ESIndexStats.init === 'function') {
            ESIndexStats.init();
        } else {
            console.error('ESIndexStats module not found or initialization method not available');
        }
    },
    
    // Initialize metadata search
    initializeMetadataSearch: function() {
        console.log('Initializing metadata search');
        
        // Initialize MetadataSearch
        if (typeof MetadataSearch !== 'undefined' && typeof MetadataSearch.init === 'function') {
            MetadataSearch.init();
        } else {
            console.error('MetadataSearch module not found or initialization method not available');
        }
    }
};

// Listen for mode changes
document.addEventListener('veritrace-mode-changed', function(e) {
    if (e.detail.mode === 'explore') {
        // If switching to explore mode, make sure the module is initialized
        if (ExploreMode.activeSection === 'corpus-stats') {
            if (typeof CorpusStats !== 'undefined' && typeof CorpusStats.init === 'function') {
                setTimeout(() => CorpusStats.init(), 100);
            }
        } else if (ExploreMode.activeSection === 'metadata-explorer') {
            if (typeof ESIndexStats !== 'undefined' && typeof ESIndexStats.init === 'function') {
                setTimeout(() => ESIndexStats.init(), 100);
            }
        } else if (ExploreMode.activeSection === 'metadata-search') {
            if (typeof MetadataSearch !== 'undefined' && typeof MetadataSearch.init === 'function') {
                setTimeout(() => MetadataSearch.init(), 100);
            }
        }
    }
});

// Export initialization function
export function initializeExplore() {
    ExploreMode.init();
}

// Make modules globally available
window.ExploreMode = ExploreMode;