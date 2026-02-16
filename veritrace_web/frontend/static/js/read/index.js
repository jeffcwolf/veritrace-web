// read/index.js
import { CONFIG } from '../config.js';
import { showError } from '../utils.js';

// Read mode state
let viewer = null;
let initializeAttempted = false;

// A global state tracker for Mirador
window._miradorState = {
    initialized: false,
    instance: null,
    lastManifestUrl: null,
    lastCanvasIndex: 0
};

/**
 * Initialize the Read mode functionality
 */
export function initializeRead() {
    console.log('🔍 DIAGNOSIS: initializeRead called');
    
    // Prevent duplicate initialization
    if (initializeAttempted) {
        console.log('🔍 DIAGNOSIS: Already attempted initialization, skipping');
        return;
    }
    initializeAttempted = true;

    // Check container existence and visibility
    const viewerElement = document.getElementById('mirador-viewer');
    if (!viewerElement) {
        console.error('❌ ERROR: #mirador-viewer element not found in the DOM');
        showError('Document viewer container not found. Please check your HTML.');
        return;
    }
    
    console.log('✅ DIAGNOSIS: mirador-viewer element found');
    
    // Fix height if needed
    if (viewerElement.offsetHeight < 100) {
        console.log('🔧 REPAIR: Setting height on mirador-viewer container');
        viewerElement.style.height = '600px';
    }
    
    // Check if Mirador is available
    if (typeof Mirador !== 'undefined') {
        console.log('✅ DIAGNOSIS: Mirador global object is already defined');
        initializeMiradorViewer();
        setupEventListeners();
        return;
    }
    
    console.log('🔍 DIAGNOSIS: Loading React dependencies and Mirador...');
    
    // Load dependencies and Mirador
    loadReactDependencies()
        .then(() => {
            console.log('✅ DIAGNOSIS: React dependencies loaded');
            
            // First try local Mirador
            return loadScript('/static/vendor/mirador/mirador.min.js')
                .catch(localError => {
                    console.error('❌ ERROR: Failed to load local Mirador:', localError);
                    console.log('🔧 REPAIR: Falling back to CDN version...');
                    
                    // Try CDN version
                    return loadScript('https://unpkg.com/mirador@3/dist/mirador.min.js');
                });
        })
        .then(() => {
            console.log('✅ DIAGNOSIS: Mirador script loaded');
            
            if (typeof Mirador === 'undefined') {
                console.error('❌ ERROR: Mirador object not available after script loaded');
                throw new Error('Mirador library not available');
            }
            
            initializeMiradorViewer();
            setupEventListeners();
        })
        .catch(error => {
            console.error('❌ ERROR: Failed to initialize Mirador:', error);
            showError('Failed to load document viewer. Please check console for details.');
        });
}

/**
 * Load React dependencies
 */
function loadReactDependencies() {
    if (typeof React !== 'undefined' && typeof ReactDOM !== 'undefined') {
        console.log('✅ DIAGNOSIS: React dependencies already loaded');
        return Promise.resolve();
    }
    
    console.log('🔍 DIAGNOSIS: Loading React from CDN...');
    return Promise.all([
        loadScript('https://unpkg.com/react@16/umd/react.production.min.js'),
        loadScript('https://unpkg.com/react-dom@16/umd/react-dom.production.min.js')
    ]);
}

/**
 * Helper function to load a script
 */
function loadScript(src) {
    return new Promise((resolve, reject) => {
        console.log(`🔍 DIAGNOSIS: Loading script: ${src}`);
        const script = document.createElement('script');
        script.src = src;
        script.async = true;
        
        script.onload = () => {
            console.log(`✅ DIAGNOSIS: Successfully loaded: ${src}`);
            resolve();
        };
        
        script.onerror = (e) => {
            console.error(`❌ ERROR: Failed to load script: ${src}`, e);
            reject(new Error(`Failed to load script: ${src}`));
        };
        
        document.head.appendChild(script);
    });
}



/**
 * Set up event listeners for the read mode
 */
function setupEventListeners() {
    const loadCustomManifestBtn = document.getElementById('loadCustomManifest');
    if (loadCustomManifestBtn) {
        console.log('✅ DIAGNOSIS: Found loadCustomManifest button, setting up listener');
        loadCustomManifestBtn.addEventListener('click', () => {
            const manifestUrl = prompt('Enter IIIF manifest URL:');
            if (manifestUrl) {
                loadManifest(manifestUrl);
            }
        });
    }
    
    // Add a button to load local manifest for testing
    const readContainer = document.getElementById('read-container');
    if (readContainer && !document.getElementById('loadLocalManifest')) {
        console.log('🔧 REPAIR: Adding button to load local manifest');
        const loadLocalBtn = document.createElement('button');
        loadLocalBtn.id = 'loadLocalManifest';
        loadLocalBtn.className = 'btn btn-secondary mr-2 mb-2';
        loadLocalBtn.textContent = 'Load Local Manifest';
        loadLocalBtn.addEventListener('click', () => {
            loadManifest('/static/bsb-local-manifest.json');
        });
        
        // Find the right place to insert the button
        const viewerElement = document.getElementById('mirador-viewer');
        if (viewerElement && viewerElement.parentNode) {
            viewerElement.parentNode.insertBefore(loadLocalBtn, viewerElement);
        } else {
            readContainer.appendChild(loadLocalBtn);
        }
    }
}

/**
 * Initialize the Mirador viewer with default configuration
 */
function initializeMiradorViewer(manifestUrl, canvasIndex = 3) { // Default to page 4 (index is 0-based)
    console.log('🔍 DIAGNOSIS: initializeMiradorViewer called');
    
    if (typeof Mirador === 'undefined') {
        console.error('❌ ERROR: Mirador is not loaded');
        showError('Document viewer library not loaded properly.');
        return;
    }
    
    console.log('✅ DIAGNOSIS: Mirador object is available:', typeof Mirador);
    
    // Priority: 1. Explicitly passed manifestUrl, 2. CONFIG.DEFAULT_MANIFEST_URL, 3. Local fallback
    const primaryManifest = manifestUrl || CONFIG.DEFAULT_MANIFEST_URL || '/static/local-manifest.json';
    const emergencyFallback = 'https://iiif.harvardartmuseums.org/manifests/object/299843';
    
    console.log('🔍 DIAGNOSIS: Attempting to use manifest:', primaryManifest);
    console.log('🔍 DIAGNOSIS: Starting at canvas index:', canvasIndex);
    
    // Initialize Mirador with the primary manifest and specified canvas index
    try {
        console.log('🔍 DIAGNOSIS: Initializing Mirador with primary manifest:', primaryManifest);
        
        // Initialize Mirador with the primary manifest and specified canvas index
        const miradorInstance = Mirador.viewer({
            id: 'mirador-viewer',
            
            // Window configuration with specific canvas index
            windows: [
                {
                    manifestId: primaryManifest,
                    canvasIndex: canvasIndex,
                    view: 'book', // Use book view (2-page spread)
                    viewerConfig: {
                        defaultZoomLevel: 0.7, // Higher default zoom level
                    },
                    hideWindowNavigationControls: false // Show navigation controls
                }
            ],
            
            // CORS config - use default values that are more compatible
            osdConfig: {
                useWebGL: false,
                defaultZoomLevel: 0.7,
                minZoomLevel: 0.1,
                maxZoomLevel: 5,
                showNavigator: false,
                navigatorPosition: 'BOTTOM_RIGHT'
            },
            
            // Window options
            window: {
                allowClose: false,
                allowFullscreen: true,
                allowMaximize: true,
                defaultView: 'book', // Default to book view
                sideBarOpen: false, // Start with sidebar closed for more viewing space
                panels: {
                    info: true,
                    attribution: true,
                    canvas: true
                },
                views: [
                    { key: 'single', behaviors: ['individuals'] },
                    { key: 'book', behaviors: ['paged'] },
                    { key: 'scroll', behaviors: ['continuous'] }
                ]
            },
            
            // Workspace configuration
            workspace: {
                showZoomControls: true,
                type: 'mosaic'
            },
            
            // Theme
            theme: {
                palette: {
                    primary: {
                        main: '#3f51b5'
                    }
                }
            }
        });
        
        // Save the instance to our global state tracker
        window._miradorState = {
            initialized: true,
            instance: miradorInstance,
            lastManifestUrl: primaryManifest,
            lastCanvasIndex: canvasIndex
        };
        
        // Also update the window.viewer reference for backward compatibility
        window.viewer = miradorInstance;
        
        console.log('✅ DIAGNOSIS: Mirador.viewer() initialized successfully');
        console.log('✅ DIAGNOSIS: Saved Mirador instance to global state tracker');
        
        // Update document information with metadata from manifest
        setTimeout(() => {
            updateDocumentInfo(primaryManifest);
        }, 3000); // Wait for manifest to load
        
        // Rest of your existing function...
        
    } catch (error) {
        console.error('❌ ERROR: Mirador initialization error:', error);
        tryFallbackManifest(canvasIndex);
    }
    
    // Function to try loading with fallback manifest
    function tryFallbackManifest(startCanvas = 0) {
        console.log('🔧 REPAIR: Trying Harvard fallback manifest');
        
        try {
            const fallbackInstance = Mirador.viewer({
                id: 'mirador-viewer',
                windows: [{
                    manifestId: emergencyFallback,
                    canvasIndex: startCanvas,
                    view: 'book'
                }],
                window: {
                    allowClose: false,
                    allowFullscreen: true,
                    allowMaximize: true,
                    defaultView: 'book',
                    sideBarOpen: false
                },
                osdConfig: {
                    useWebGL: false,
                    defaultZoomLevel: 0.7
                }
            });
            
            // Save the fallback instance to our tracker
            window._miradorState = {
                initialized: true,
                instance: fallbackInstance,
                lastManifestUrl: emergencyFallback,
                lastCanvasIndex: startCanvas
            };
            
            // Update window.viewer reference
            window.viewer = fallbackInstance;
            
            console.log('✅ DIAGNOSIS: Initialized with Harvard fallback manifest');
            
            // Update document information with metadata from fallback manifest
            setTimeout(() => {
                updateDocumentInfo(emergencyFallback);
            }, 3000);
            
        } catch (fallbackError) {
            console.error('❌ ERROR: Fallback initialization failed:', fallbackError);
            showError('Failed to initialize document viewer with fallback manifest');
        }
    }
}

/**
 * Load a specific manifest into the viewer
 * @param {string} manifestUrl - URL of the IIIF manifest to load
 * @param {number} canvasIndex - Optional index of the canvas/page to show (0-based)
 */
export function loadManifest(manifestUrl, canvasIndex = 0) {
    console.log('🔍 DIAGNOSIS: loadManifest called with:', manifestUrl, 'canvas:', canvasIndex);
    
    if (!manifestUrl) {
        showError('No manifest URL provided');
        return;
    }
    
    // Check if we're replacing a manifest in an existing viewer
    if (window._miradorState && window._miradorState.initialized && window._miradorState.instance) {
        console.log('🔍 DIAGNOSIS: Adding to existing viewer tracked in _miradorState');
        
        try {
            // Add a new window to the existing instance
            window._miradorState.instance.store.dispatch(Mirador.actions.addWindow({
                manifestId: manifestUrl,
                canvasIndex: canvasIndex,
                view: 'book'
            }));
            
            // Update document info after a delay
            setTimeout(() => {
                updateDocumentInfo(manifestUrl);
            }, 3000);
            
            return;
        } catch (e) {
            console.error('❌ ERROR: Could not add window to tracked instance:', e);
            // Continue to standard initialization
        }
    }
    
    // Standard initialization path for when no tracked instance exists
    if (!viewer) {
        // Initialize viewer with the specified manifest and canvas
        initializeMiradorViewer(manifestUrl, canvasIndex);
    } else {
        // Add a new window with the manifest using the global viewer variable
        try {
            viewer.store.dispatch(Mirador.actions.addWindow({
                manifestId: manifestUrl,
                canvasIndex: canvasIndex,
                view: 'book'
            }));
            
            // Update document info after loading new manifest
            setTimeout(() => {
                updateDocumentInfo(manifestUrl);
            }, 3000);
        } catch (error) {
            console.error('Error adding window:', error);
            showError('Failed to load manifest: ' + error.message);
        }
    }
}


/**
 * Replace the current manifest in Mirador
 * @param {string} manifestUrl - URL of the IIIF manifest to load
 * @param {number} canvasIndex - Optional index of the canvas/page to show (0-based)
 */
export function replaceManifest(manifestUrl, canvasIndex = 0) {
    console.log('🔍 DIAGNOSIS: replaceManifest called with:', manifestUrl, 'canvas:', canvasIndex);
    
    // Store manifest URL globally for the metadata update
    window._currentManifestUrl = manifestUrl;
    
    if (!manifestUrl) {
        showError('No manifest URL provided');
        return;
    }
    
    // First check if the read mode view is active
    const readModeContainer = document.getElementById('read-mode');
    const isReadModeVisible = readModeContainer && 
                              window.getComputedStyle(readModeContainer).display !== 'none';
    
    if (!isReadModeVisible) {
        console.log('⚠️ WARNING: Read mode not currently visible, cannot replace manifest');
        return;
    }
    
    // Check if we have a tracked Mirador instance
    if (window._miradorState && window._miradorState.initialized && window._miradorState.instance) {
        console.log('✅ DIAGNOSIS: Found tracked Mirador instance');
        
        try {
            const miradorInstance = window._miradorState.instance;
            
            // Get the current state and windows
            const state = miradorInstance.store.getState();
            if (state.windows) {
                const windowIds = Object.keys(state.windows);
                console.log(`🔍 DIAGNOSIS: Found ${windowIds.length} windows`);
                
                // Remove all existing windows
                if (windowIds.length > 0) {
                    windowIds.forEach(windowId => {
                        try {
                            console.log(`🔧 REPAIR: Removing window ${windowId}`);
                            miradorInstance.store.dispatch(Mirador.actions.removeWindow(windowId));
                        } catch (removeError) {
                            console.warn(`⚠️ WARNING: Could not remove window ${windowId}:`, removeError);
                        }
                    });
                    
                    // Wait for windows to be removed
                    setTimeout(() => {
                        // Add the new window
                        try {
                            console.log(`🔧 REPAIR: Adding new window with manifest: ${manifestUrl}`);
                            miradorInstance.store.dispatch(Mirador.actions.addWindow({
                                manifestId: manifestUrl,
                                canvasIndex: canvasIndex,
                                view: 'book'
                            }));
                            
                            // Update our state tracker
                            window.viewer = miradorInstance;
                            window._miradorState.lastManifestUrl = manifestUrl;
                            window._miradorState.lastCanvasIndex = canvasIndex;
                            
                            // Update document info
                            setTimeout(() => {
                                updateDocumentInfo(manifestUrl);
                            }, 3000);
                            
                            console.log('✅ DIAGNOSIS: Successfully replaced manifest');
                        } catch (addError) {
                            console.error('❌ ERROR: Could not add new window:', addError);
                            resetAndReinitialize();
                        }
                    }, 300);
                } else {
                    // No windows exist, just add a new one
                    try {
                        console.log(`🔧 REPAIR: No existing windows, adding window with manifest: ${manifestUrl}`);
                        miradorInstance.store.dispatch(Mirador.actions.addWindow({
                            manifestId: manifestUrl,
                            canvasIndex: canvasIndex,
                            view: 'book'
                        }));
                        
                        // Update our state tracker
                        window.viewer = miradorInstance;
                        window._miradorState.lastManifestUrl = manifestUrl;
                        window._miradorState.lastCanvasIndex = canvasIndex;
                        
                        // Update document info
                        setTimeout(() => {
                            updateDocumentInfo(manifestUrl);
                        }, 3000);
                        
                        console.log('✅ DIAGNOSIS: Successfully added manifest');
                    } catch (addError) {
                        console.error('❌ ERROR: Could not add window:', addError);
                        resetAndReinitialize();
                    }
                }
            } else {
                console.warn('⚠️ WARNING: No windows property found in state');
                resetAndReinitialize();
            }
        } catch (error) {
            console.error('❌ ERROR: Error accessing Mirador instance:', error);
            resetAndReinitialize();
        }
    } else {
        console.log('⚠️ WARNING: No tracked Mirador instance found');
        resetAndReinitialize();
    }
    
    // Function to reset and reinitialize when errors occur
    function resetAndReinitialize() {
        console.log('🔧 REPAIR: Resetting and reinitializing Mirador');
        
        // Clear the container
        const viewerContainer = document.getElementById('mirador-viewer');
        if (viewerContainer) {
            // Record current height
            const currentHeight = viewerContainer.style.height;
            
            // Clear content
            viewerContainer.innerHTML = '';
            
            // Restore height
            if (currentHeight) {
                viewerContainer.style.height = currentHeight;
            } else {
                viewerContainer.style.height = '700px'; // Default height from your HTML
            }
            
            console.log('🔧 REPAIR: Cleared and reset viewer container');
        }
        
        // Reset state tracking
        window._miradorState = {
            initialized: false,
            instance: null,
            lastManifestUrl: null,
            lastCanvasIndex: 0
        };
        
        // Reset window.viewer reference
        window.viewer = null;
        
        // Give the DOM time to update
        setTimeout(() => {
            // Initialize new instance with the manifest
            initializeMiradorViewer(manifestUrl, canvasIndex);
        }, 100);
    }
}

/** Small helper function to call from console */
window.debugMirador = function() {
    console.log('🔍 DIAGNOSIS: Debug Mirador called');
    
    if (!window.viewer) {
        console.log('⚠️ WARNING: No Mirador viewer instance available');
        return {
            viewer: null,
            state: null,
            windows: null
        };
    }
    
    try {
        const state = window.viewer.store.getState();
        const windows = state.windows ? Object.keys(state.windows) : [];
        
        console.log('🔍 DIAGNOSIS: Viewer instance:', window.viewer);
        console.log('🔍 DIAGNOSIS: Viewer state:', state);
        console.log(`🔍 DIAGNOSIS: Found ${windows.length} windows:`, windows);
        
        return {
            viewer: window.viewer,
            state: state,
            windows: windows
        };
    } catch (e) {
        console.error('❌ ERROR: Error getting Mirador debug info:', e);
        return {
            error: e,
            viewer: window.viewer
        };
    }
};

/**
 * Navigate to a specific canvas/page in the current window
 * @param {number} canvasIndex - Index of the canvas to show (0-based)
 */
export function goToPage(canvasIndex) {
    console.log('🔍 DIAGNOSIS: goToPage called with:', canvasIndex);
    
    if (!viewer) {
        console.warn('⚠️ WARNING: Viewer not initialized');
        return;
    }
    
    // Get the current window ID
    const windowIds = Object.keys(viewer.store.getState().windows);
    if (windowIds.length > 0) {
        const windowId = windowIds[0];
        viewer.store.dispatch(Mirador.actions.setCanvas(windowId, canvasIndex));
    }
}

// Add a global diagnosis function for manual debugging
window.miradorStatus = function() {
    if (!viewer) {
        return "Mirador not initialized";
    }
    
    try {
        const state = viewer.store.getState();
        const windows = Object.keys(state.windows);
        const manifests = Object.keys(state.manifests);
        const canvases = Object.keys(state.canvases || {});
        
        return {
            initialized: true,
            windowCount: windows.length,
            manifestCount: manifests.length,
            canvasCount: canvases.length,
            windows,
            manifests
        };
    } catch (e) {
        return "Error getting Mirador state: " + e.message;
    }
};

// Function to check if local manifest exists
window.checkLocalManifest = function() {
    return fetch('/static/local-manifest.json')
        .then(response => {
            if (!response.ok) {
                throw new Error(`Local manifest not found (${response.status})`);
            }
            return response.json();
        })
        .then(data => {
            console.log('✅ Local manifest exists and is valid JSON');
            return {
                exists: true,
                label: data.label || 'Untitled',
                canvasCount: data.sequences?.[0]?.canvases?.length || 0
            };
        })
        .catch(error => {
            console.error('❌ Error checking local manifest:', error);
            return {
                exists: false,
                error: error.message
            };
        });
};

/**
 * Update document information with metadata from the manifest
 */
function updateDocumentInfo(manifestUrl) {
    console.log('🔍 DIAGNOSIS: Extracting metadata from manifest:', manifestUrl);
    
    // Check both the global viewer and miradorState
    const viewerInstance = window.viewer || (window._miradorState && window._miradorState.instance);
    
    if (!viewerInstance) {
        console.warn('⚠️ WARNING: Viewer not initialized, cannot extract metadata');
        return;
    }
    
    try {
        // Get manifest data from Mirador state
        const state = viewerInstance.store.getState();
        const manifests = state.manifests || {};
        
        // Find the manifest in the state
        const manifestKey = manifestUrl ? 
            Object.keys(manifests).find(key => key === manifestUrl || key.includes(manifestUrl)) : 
            Object.keys(manifests)[0];
            
        if (!manifestKey || !manifests[manifestKey] || !manifests[manifestKey].json) {
            console.warn('⚠️ WARNING: Manifest not found or not loaded yet');
            
            // Try again after a delay if the manifest is still loading
            if (manifests[manifestKey] && manifests[manifestKey].isFetching) {
                setTimeout(() => updateDocumentInfo(manifestUrl), 2000);
            }
            return;
        }
        
        const manifestData = manifests[manifestKey].json;
        console.log('✅ DIAGNOSIS: Manifest data found:', manifestData);
        
        // Helper function to safely convert any type to string
        const safeToString = (value) => {
            if (value === null || value === undefined) return '';
            if (typeof value === 'string') return value;
            if (Array.isArray(value)) {
                return value.map(v => safeToString(v)).join(', ');
            }
            if (typeof value === 'object') {
                // Handle language map objects (common in IIIF)
                if (value['@value']) return value['@value'];
                if (value['en']) return value['en'];
                return JSON.stringify(value);
            }
            return String(value);
        };
        
        // Extract metadata
        const metadata = {
            title: safeToString(manifestData.label) || 'Unknown Title',
            description: safeToString(manifestData.description) || '',
            attribution: safeToString(manifestData.attribution) || '',
            license: safeToString(manifestData.license) || '',
            metadata: manifestData.metadata || []
        };
        
        // Format citation information
        let library = '';
        let callNumber = '';
        let urn = '';
        
        // Extract library, call number, and URN from metadata
        metadata.metadata.forEach(item => {
            const labelStr = safeToString(item.label).toLowerCase();
            const valueStr = safeToString(item.value);
            
            console.log(`Metadata item: ${labelStr} = ${valueStr}`);
            
            if (labelStr.includes('location') || labelStr.includes('library')) {
                library = valueStr;
            } else if (labelStr === 'urn' || labelStr.includes('urn,') || labelStr.includes('urn、')) {
                // Extract URN directly from HTML or plain text
                const urnRegex = /urn:nbn:de:bvb:\d+-[a-zA-Z0-9]+-\d+/;
                const match = valueStr.match(urnRegex);
                if (match) {
                    urn = match[0];
                    console.log('✅ Found URN:', urn);
                } else {
                    // If no match, try to extract from HTML link
                    const htmlMatch = valueStr.match(/href=['"]https:\/\/mdz-nbn-resolving\.de\/(urn:nbn:de:[^'"]+)['"]/);
                    if (htmlMatch) {
                        urn = htmlMatch[1];
                        console.log('✅ Found URN in HTML:', urn);
                    }
                }
            }
        });
        
        // Generate citation
        let citation = '';
        if (library) {
            citation += library;
            if (callNumber) {
                citation += ', ' + callNumber;
            }
            if (urn) {
                citation += ', ' + urn;
            }
        } else {
            citation = 'Source information not available. Please check the manifest metadata.';
        }
        
        // Find the document information section
        let docInfoElement = null;
        
        // Method 1: Look for card header with the text "Document Information"
        const headers = document.querySelectorAll('.card .card-header');
        headers.forEach(header => {
            if (header.textContent.includes('Document Information')) {
                docInfoElement = header.nextElementSibling; // Get the next sibling which should be card-body
            }
        });
        
        // Method 2: If not found, try looking at the second card in the row
        if (!docInfoElement) {
            const cards = document.querySelectorAll('.read-container .row:nth-child(2) .card');
            if (cards.length >= 2) {
                const secondCard = cards[1];
                docInfoElement = secondCard.querySelector('.card-body');
            }
        }
        
        if (docInfoElement) {
            console.log('✅ DIAGNOSIS: Document information section found, updating content');
            
            let html = '<h6>Source Document</h6>';
            html += `<p><strong>${metadata.title}</strong></p>`;
            
            if (metadata.description) {
                html += `<p>${metadata.description}</p>`;
            }
            
            html += '<h6>Citation</h6>';
            html += `<p>${citation}</p>`;
            
            if (metadata.attribution) {
                console.log('📝 Adding attribution with URN:', urn);  // Debug line
                html += '<p><small>';
                if (urn) {
                    const urnLink = `<a href="https://mdz-nbn-resolving.de/${urn}" target="_blank">${urn}</a>`;
                    html += `${metadata.attribution} (${urnLink})`;
                } else {
                    html += metadata.attribution;
                }
                html += '</small></p>';
            }
            
            // Add detailed metadata if available
            if (metadata.metadata.length > 0) {
                html += '<h6>Additional Metadata</h6>';
                html += '<div class="metadata-details" style="max-height: 200px; overflow-y: auto;">';
                html += '<table class="table table-sm">';
                metadata.metadata.forEach(item => {
                    const label = safeToString(item.label);
                    const value = safeToString(item.value);
                    
                    if (label && value) {
                        // Make URNs clickable in the metadata table
                        if (label.toLowerCase().includes('urn')) {
                            const urnLink = `<a href="https://mdz-nbn-resolving.de/${value}" target="_blank">${value}</a>`;
                            html += `<tr><td><strong>${label}</strong></td><td>${urnLink}</td></tr>`;
                        } else {
                            html += `<tr><td><strong>${label}</strong></td><td>${value}</td></tr>`;
                        }
                    }
                });
                html += '</table>';
                html += '</div>';
            }
            
            docInfoElement.innerHTML = html;
            console.log('✅ DIAGNOSIS: Document information updated successfully');
        } else {
            console.warn('⚠️ WARNING: Document information section not found');
            // Log what elements we can find to help debug
            console.log('Read container:', document.querySelector('.read-container') ? 'Found' : 'Not found');
            console.log('Cards:', document.querySelectorAll('.card').length);
            console.log('Card headers:', document.querySelectorAll('.card .card-header').length);
            // Try a more direct approach as last resort
            const allCardBodies = document.querySelectorAll('.card-body');
            if (allCardBodies.length > 0) {
                console.log('✅ DIAGNOSIS: Found card bodies, updating the last one as fallback');
                allCardBodies[allCardBodies.length - 1].innerHTML = 
                    `<h6>Source Document</h6><p><strong>${metadata.title}</strong></p><p>${citation}</p>`;
            }
        }
        
    } catch (error) {
        console.error('❌ ERROR: Failed to extract metadata:', error);
        console.log('Error details:', error.stack);
    }
}