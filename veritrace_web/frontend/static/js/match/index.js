// frontend/static/js/match/index.js

/**
 * Text matching functionality for VERITRACE
 */

// Import any needed dependencies
import { CONFIG, FEATURES } from '../config.js';
import { showError, showLoading, hideLoading } from "../utils.js";

// Check if Chart.js is available, if not, load it dynamically
function ensureChartJsLoaded() {
    return new Promise((resolve, reject) => {
      if (typeof Chart !== 'undefined') {
        resolve();
        return;
      }
      
      console.log("Loading Chart.js dynamically");
      const script = document.createElement('script');
      script.src = 'https://cdn.jsdelivr.net/npm/chart.js@3.9.1/dist/chart.min.js';
      // Remove the integrity attribute to fix the hash mismatch issue
      script.crossOrigin = 'anonymous';
      script.onload = resolve;
      script.onerror = () => reject(new Error('Failed to load Chart.js'));
      document.head.appendChild(script);
    });
  }

// State variables
let documents = [];
let selectedQueryDocument = null;
let selectedComparisonDocument = null;
let vectorFields = [];
let matchInitialized = false;
let selectedVectorField = 'vector_setu4993/labse';

// State variables for match results
let matchResults = [];
let currentPage = 1;
let totalPages = 1;
let totalMatches = 0;

// Variables to cache results
let cachedResults = {
  semantic: {},
  lexical: {},
  hybrid: {}
};

/**
 * Initialize the match mode functionality
 */
export async function initializeMatch() {
  // Prevent multiple initializations
  if (matchInitialized) {
    console.log("Match mode already initialized, skipping");
    return;
  }
  
  console.log("Initializing Match mode");
  matchInitialized = true;
  
  // Reset state variables
  matchResults = [];
  currentPage = 1;
  totalPages = 1;
  totalMatches = 0;
  selectedQueryDocument = null;
  selectedComparisonDocument = null;
  selectedVectorField = 'vector_setu4993/labse';
  
  // Hide any existing loading indicator
  hideLoading();
  
  try {
    // Initialize enhanced document selectors if available
    if (FEATURES && typeof FEATURES.enhancedDocumentSelectors === 'function') {
      console.log("Using enhanced document selectors from FEATURES");
      FEATURES.enhancedDocumentSelectors();
    } else {
      console.warn("Enhanced document selectors not available, using standard selectors");
      setupDocumentSelectors();
    }
    
    // Set up event listeners for document selection
    setupDocumentSelectionEvents();
    
    // Initialize UI features
    initializeUIFeatures();
    
    // Fetch vector fields
    await fetchVectorFields().catch(error => {
      console.error("Error initializing vector fields:", error);
    });
    
    // Set up event listeners for buttons and other controls
    await setupMatchButtons();
    
    // Initialize translation feature if available
    if (FEATURES && FEATURES.passageTranslation) {
      console.log("Initializing passage translation from FEATURES");
      FEATURES.passageTranslation();
    }
    
    // Dispatch an event to signal that match initialization is complete
    document.dispatchEvent(new CustomEvent('match-initialized', {
      detail: { timestamp: new Date().getTime() }
    }));
    
    console.log("Match mode initialization complete");
  } catch (error) {
    console.error("Error during match initialization:", error);
    matchInitialized = false; // Reset so we can try again
  }
}

function updateThresholdForTypeAndMode(matchType, mode, config) {
  const similarityThreshold = document.getElementById('similarityThreshold');
  const similarityThresholdValue = document.getElementById('similarityThresholdValue');
  const maxResults = document.getElementById('maxResults');
  
  if (!similarityThreshold || !similarityThresholdValue || !config) return;
  
  let threshold, resultsLimit;
  
  // Get threshold from the configuration for the specific mode
  if (matchType === 'lexical') {
    const lexicalConfig = config.lexical[mode] || config.lexical.standard;
    threshold = lexicalConfig?.min_similarity_score || 0.65;
    resultsLimit = lexicalConfig?.max_results || 100;
  } else if (matchType === 'hybrid') {
    const hybridConfig = config.hybrid[mode] || config.hybrid.standard;
    threshold = hybridConfig?.min_similarity_score || 0.45;
    resultsLimit = hybridConfig?.max_results || 100;
    
    // Also update semantic weight for hybrid
    const semanticWeight = document.getElementById('semanticWeight');
    const semanticWeightValue = document.getElementById('semanticWeightValue');
    if (semanticWeight && semanticWeightValue) {
      const weight = hybridConfig?.default_semantic_weight || 0.6;
      semanticWeight.value = weight;
      semanticWeightValue.textContent = weight;
      
      // Add visual indication of preset values for non-standard modes
      if (mode !== 'standard') {
        semanticWeight.classList.add('preset-value');
      } else {
        semanticWeight.classList.remove('preset-value');
      }
    }
  } else {
    const semanticConfig = config.semantic[mode] || config.semantic.standard;
    threshold = semanticConfig?.min_similarity_score || 0.85;
    resultsLimit = semanticConfig?.max_results || 100;
  }
  
  // Update UI
  similarityThreshold.value = threshold;
  similarityThresholdValue.textContent = threshold;
  
  if (maxResults) {
    maxResults.value = resultsLimit;
  }
  
  // Add visual indication of preset values for non-standard modes
  if (mode !== 'standard') {
    similarityThreshold.classList.add('preset-value');
    if (maxResults) maxResults.classList.add('preset-value');
  } else {
    similarityThreshold.classList.remove('preset-value');
    if (maxResults) maxResults.classList.remove('preset-value');
  }
}

function setupModeRadioListeners() {
  console.log("Setting up mode radio listeners");
  
  // Get radio buttons and hidden input
  const modeRadios = document.querySelectorAll('input[name="matchModeRadio"]');
  const currentModeInput = document.getElementById('currentMatchMode');
  
  if (!modeRadios.length || !currentModeInput) {
    console.error("Mode elements not found");
    setTimeout(setupModeRadioListeners, 500);
    return;
  }
  
  // Set initial mode from hidden input if available
  const initialMode = currentModeInput.value || 'standard';
  
  // Find and select the radio button matching the initial mode
  const initialRadio = document.querySelector(`input[name="matchModeRadio"][value="${initialMode}"]`);
  if (initialRadio) {
    initialRadio.checked = true;
  }
  
  // Add event listeners
  modeRadios.forEach(radio => {
    radio.addEventListener('change', async function() {
      const selectedMode = this.value;
      console.log("Mode changed to:", selectedMode);
      
      // Update hidden input
      if (currentModeInput) {
        currentModeInput.value = selectedMode;
      }
      
      // Update configuration display and parameters
      try {
        const config = await fetchMatchingConfiguration();
        updateConfigDisplay(config, selectedMode);
        
        // Also update threshold based on match type and selected mode
        const matchTypeRadio = document.querySelector('input[name="matchTypeRadio"]:checked');
        const matchType = matchTypeRadio ? matchTypeRadio.value : 'semantic';
        updateThresholdForTypeAndMode(matchType, selectedMode, config);
        
        // Add visual indication that we're using preset parameters for non-standard modes
        if (selectedMode !== 'standard') {
          // Add a class to the sliders to indicate they're using preset values
          const sliders = document.querySelectorAll('.form-range');
          sliders.forEach(slider => {
            slider.classList.add('preset-value');
          });
          
          // Add a note about using preset values
          const optionsContainer = document.getElementById('optionsContent');
          if (optionsContainer) {
            const presetNote = document.getElementById('presetModeNote') || document.createElement('div');
            presetNote.id = 'presetModeNote';
            presetNote.className = 'alert alert-info mt-2';
            presetNote.innerHTML = `
              <small><strong>Note:</strong> Using ${selectedMode} mode preset values. 
              Switch to standard mode to use custom parameters.</small>
            `;
            
            if (!document.getElementById('presetModeNote')) {
              optionsContainer.prepend(presetNote);
            }
          }
        } else {
          // Remove preset indicators for standard mode
          const sliders = document.querySelectorAll('.form-range');
          sliders.forEach(slider => {
            slider.classList.remove('preset-value');
          });
          
          // Remove the preset note
          const presetNote = document.getElementById('presetModeNote');
          if (presetNote) {
            presetNote.remove();
          }
        }
      } catch (error) {
        console.error("Error updating for mode change:", error);
      }
    });
  });
  
  console.log("Mode radio setup complete");
}

function setupDocumentSelectionEvents() {
  // Clear any existing event listeners to prevent duplicates
  const existingSourceListener = window._sourceDocSelectedListener;
  const existingComparisonListener = window._comparisonDocSelectedListener;
  
  if (existingSourceListener) {
    document.removeEventListener('source-document-selected', existingSourceListener);
  }
  
  if (existingComparisonListener) {
    document.removeEventListener('comparison-document-selected', existingComparisonListener);
  }
  
  // Create new event listeners
  window._sourceDocSelectedListener = (e) => {
    console.log("Received source-document-selected event:", e.detail);
    if (e.detail) {
      selectedQueryDocument = e.detail;
    } else {
      selectedQueryDocument = null;
    }
  };
  
  window._comparisonDocSelectedListener = (e) => {
    console.log("Received comparison-document-selected event:", e.detail);
    if (e.detail) {
      selectedComparisonDocument = e.detail;
    } else {
      selectedComparisonDocument = null;
    }
    console.log("Updated selectedComparisonDocument:", selectedComparisonDocument);
  };
  
  // Add event listeners for document selection
  document.addEventListener('source-document-selected', window._sourceDocSelectedListener);
  document.addEventListener('comparison-document-selected', window._comparisonDocSelectedListener);
}

async function setupMatchButtons() {
  try {
    const runMatchButton = await waitForElement('#runMatch');
    
    // Remove existing listeners to prevent duplicates
    const newButton = runMatchButton.cloneNode(true);
    if (runMatchButton.parentNode) {
      runMatchButton.parentNode.replaceChild(newButton, runMatchButton);
    }
    
    console.log("Run Match button found, attaching click listener");
    newButton.addEventListener('click', () => {
      console.log("Run Match button clicked!");
      runTextMatching();
    });
    
    // Set up other buttons like file loading
    const loadComparisonFromFile = await waitForElement('#loadComparisonFromFile');
    if (loadComparisonFromFile) {
      const newFileButton = loadComparisonFromFile.cloneNode(true);
      if (loadComparisonFromFile.parentNode) {
        loadComparisonFromFile.parentNode.replaceChild(newFileButton, loadComparisonFromFile);
      }
      
      newFileButton.addEventListener('click', () => loadDocumentFromFile('comparison'));
    }
  } catch (error) {
    console.error("Error setting up match buttons:", error);
  }
}

/**
 * Set up advanced options panel
 */
function setupAdvancedOptions() {
  console.log("Setting up options panel");
  
  // Find the toggle button and content with updated IDs
  const toggleButton = document.querySelector('[data-bs-toggle="collapse"][data-bs-target="#optionsContent"]');
  const optionsContent = document.getElementById('optionsContent');
  const optionsIcon = document.getElementById('optionsIcon');
  
  if (!toggleButton || !optionsContent || !optionsIcon) {
    console.error("Options panel elements not found:", {
      toggleButton: !!toggleButton,
      content: !!optionsContent,
      icon: !!optionsIcon
    });
    
    // Add retry mechanism - try again in 500ms
    setTimeout(setupAdvancedOptions, 500);
    return;
  }
  
  // Use Bootstrap's collapse events instead of manual toggle
  optionsContent.addEventListener('show.bs.collapse', function() {
    optionsIcon.textContent = '−';
    console.log('Options panel opened');
  });
  
  optionsContent.addEventListener('hide.bs.collapse', function() {
    optionsIcon.textContent = '+';
    console.log('Options panel closed');
  });
  
  // Add event listener for similarity threshold slider
  const similarityThreshold = document.getElementById('similarityThreshold');
  const similarityThresholdValue = document.getElementById('similarityThresholdValue');
  if (similarityThreshold && similarityThresholdValue) {
    similarityThreshold.addEventListener('input', (e) => {
      similarityThresholdValue.textContent = e.target.value;
    });
  }
  
  // Add event listener for vector field selector
  const vectorFieldSelector = document.getElementById('vectorFieldSelector');
  if (vectorFieldSelector) {
    vectorFieldSelector.addEventListener('change', (e) => {
      selectedVectorField = e.target.value;
    });
  }

  // We don't need to look for the match type selector for toggling hybrid options anymore
  // That's handled by the radio buttons now
  
  // Add event listener for semantic weight slider
  const semanticWeight = document.getElementById('semanticWeight');
  const semanticWeightValue = document.getElementById('semanticWeightValue');
  if (semanticWeight && semanticWeightValue) {
    semanticWeight.addEventListener('input', (e) => {
      semanticWeightValue.textContent = e.target.value;
    });
  }
  
  console.log("Options panel setup complete");
}

/**
 * Fetch available vector fields
 */
// Function to fetch available vector fields
async function fetchVectorFields() {
    try {
        const response = await fetch(`${CONFIG.API_URL}/match/vector-fields`, {
            method: 'GET',
            headers: {
                'Content-Type': 'application/json',
            },
            credentials: 'include'
        });
        
        if (!response.ok) {
            throw new Error(`Failed to fetch vector fields: ${response.status}`);
        }
        
        const data = await response.json();
        
        // Populate the vector field selector
        const vectorFieldSelector = document.getElementById('vectorFieldSelector');
        if (vectorFieldSelector && data.vector_fields && data.vector_fields.length > 0) {
            // Clear existing options
            vectorFieldSelector.innerHTML = '';
            
            // Add options for each vector field
            data.vector_fields.forEach(field => {
                const option = document.createElement('option');
                option.value = field.name;
                option.textContent = `${field.name} (${field.dimensions}D)`;
                
                // Explicitly select the vector_setu4993/labse field
                if (field.name === 'vector_setu4993/labse') {
                    option.selected = true;
                    selectedVectorField = field.name;
                }
                
                vectorFieldSelector.appendChild(option);
            });
            
            // Add event listener for changes
            vectorFieldSelector.addEventListener('change', (e) => {
                selectedVectorField = e.target.value;
                console.log(`Vector field changed to: ${selectedVectorField}`);
            });
        }
        
        return data.vector_fields || [];
    } catch (error) {
        console.error("Error fetching vector fields:", error);
        return [];
    }
}

/**
 * Update the vector field selector with available options
 */
function updateVectorFieldSelector() {
    const selector = document.getElementById('vectorFieldSelector');
    
    // Clear existing options
    selector.innerHTML = '';
    
    // Add options for each vector field
    vectorFields.forEach(field => {
        const option = document.createElement('option');
        option.value = field.name;
        option.textContent = `${field.name} (${field.dimensions}D)`;
        selector.appendChild(option);
    });
    
    // Set the default selection
    selector.value = selectedVectorField;
}

/**
 * Fetch available documents from the server
 */
async function fetchDocuments() {
  try {
      const response = await fetch(`${CONFIG.API_URL}/match/documents`, {
          method: 'GET',
          headers: {
              'Content-Type': 'application/json',
          },
          credentials: 'include'
      });
      
      if (!response.ok) {
          throw new Error(`Failed to fetch documents: ${response.status}`);
      }
      
      const data = await response.json();
      console.log("Available documents:", data);
      
      // Find the select elements
      const sourceDocSelector = document.getElementById('sourceDocumentSelector');
      const comparisonDocSelector = document.getElementById('comparisonDocumentSelector');
      
      // Check if they're available and still select elements
      const isSourceSelectElement = sourceDocSelector && sourceDocSelector.tagName === 'SELECT';
      const isComparisonSelectElement = comparisonDocSelector && comparisonDocSelector.tagName === 'SELECT';
      
      if (!isSourceSelectElement || !isComparisonSelectElement) {
          console.log("Document selectors aren't select elements anymore, enhanced selectors might be in use");
          // Skip updating the selectors if they're not select elements
          return data.documents || [];
      }
      
      console.log("Populating document selectors");
      
      // Check if the documents array exists and has items
      if (!data.documents || data.documents.length === 0) {
          console.warn("No documents returned from API");
          return [];
      }
      
      // Clear existing options
      sourceDocSelector.innerHTML = '<option value="">Select a document...</option>';
      comparisonDocSelector.innerHTML = '<option value="">Select a document...</option>';
      
      // Add options for each document
      data.documents.forEach(doc => {
          // Make sure we're consistent with how we store the document ID
          // Store the filename (with .txt) as the value
          const docId = doc.filename;
          const displayName = doc.title || doc.filename;
          
          console.log(`Adding document option: ${displayName} (${docId})`);
          
          // Create option for source selector
          const sourceOption = document.createElement('option');
          sourceOption.value = docId;
          sourceOption.textContent = displayName;
          sourceDocSelector.appendChild(sourceOption);
          
          // Create option for comparison selector
          const comparisonOption = document.createElement('option');
          comparisonOption.value = docId;
          comparisonOption.textContent = displayName;
          comparisonDocSelector.appendChild(comparisonOption);
      });
      
      console.log("Document selectors populated:", {
          sourceOptions: sourceDocSelector.options.length,
          comparisonOptions: comparisonDocSelector.options.length
      });
      
      // Add event listeners for document selection
      sourceDocSelector.addEventListener('change', handleSourceDocumentChange);
      comparisonDocSelector.addEventListener('change', handleComparisonDocumentChange);
      
      return data.documents || [];
  } catch (error) {
      console.error("Error fetching documents:", error);
      showError("Failed to load documents. Please try again later.");
      return [];
  }
}


/**
 * Apply highlighting to text using backend-provided highlighting info
 * or falling back to client-side detection
 * 
 * @param {string} sourceText - Original source text
 * @param {string} comparisonText - Original comparison text
 * @param {object|null} highlightInfo - Highlighting info from backend
 * @returns {object} - Highlighted source and comparison texts
 */
function applyHighlighting(sourceText, comparisonText, highlightInfo) {
  let highlightedSource = sourceText;
  let highlightedComparison = comparisonText;
  
  if (highlightInfo && (highlightInfo.phrases || highlightInfo.terms)) {
    console.log(`Applying backend-defined highlighting`);
    
    // Get color configuration from backend
    const config = highlightInfo.config || {
      term_color: "rgba(173, 216, 230, 0.5)",
      phrase_color: "rgba(173, 216, 230, 0.5)"
    };
    
    // Apply highlights for phrases first
    if (highlightInfo.phrases && highlightInfo.phrases.length > 0) {
      highlightInfo.phrases.forEach(phraseObj => {
        const phrase = phraseObj.phrase;
        
        // Create a regex that respects word boundaries
        const regex = new RegExp(`\\b${phrase.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}\\b`, 'gi');
        
        // Get color from backend config
        const bgColor = config.phrase_color;
        
        // Apply highlighting
        highlightedSource = highlightedSource.replace(
          regex, 
          `<span class="highlight highlight-phrase" style="background-color: ${bgColor};">$&</span>`
        );
        
        highlightedComparison = highlightedComparison.replace(
          regex, 
          `<span class="highlight highlight-phrase" style="background-color: ${bgColor};">$&</span>`
        );
      });
    }
    
    // Then apply highlights for terms
    if (highlightInfo.terms && highlightInfo.terms.length > 0) {
      highlightInfo.terms.forEach(termObj => {
        const term = termObj.term;
        
        // Only highlight if not already part of a highlighted phrase
        const regex = new RegExp(`\\b${term.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}\\b(?![^<]*>)`, 'gi');
        
        // Get color from backend config
        const bgColor = config.term_color;
        
        // Apply highlighting
        highlightedSource = highlightedSource.replace(
          regex, 
          `<span class="highlight highlight-term" style="background-color: ${bgColor};">$&</span>`
        );
        
        highlightedComparison = highlightedComparison.replace(
          regex, 
          `<span class="highlight highlight-term" style="background-color: ${bgColor};">$&</span>`
        );
      });
    }
  } else {
    // Fall back to client-side detection if backend data isn't available
    console.log("No backend highlighting data, therefore none applied");
    // const matchingPhrases = findMatchingPhrases(sourceText, comparisonText);
    
    // // Sort by length (longest first)
    // matchingPhrases.sort((a, b) => b.length - a.length);
    
    // matchingPhrases.forEach(({phrase}) => {
    //   const regex = new RegExp(`\\b${phrase.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}\\b`, 'gi');
    //   const opacity = Math.min(0.9, 0.3 + (phrase.split(' ').length * 0.1));
    //   const bgColor = `rgba(255, 215, 0, ${opacity})`;
      
    //   highlightedSource = highlightedSource.replace(
    //     regex, 
    //     `<span class="highlight" style="background-color: ${bgColor};">$&</span>`
    //   );
      
    //   highlightedComparison = highlightedComparison.replace(
    //     regex, 
    //     `<span class="highlight" style="background-color: ${bgColor};">$&</span>`
    //   );
    // });
  }
  
  return { highlightedSource, highlightedComparison };
}
/**
 * Set up the document selection dropdowns
 */
function setupDocumentSelectors() {
  console.log("Setting up document selectors");
  
  // Just use the enhanced document selectors if available
  if (FEATURES && typeof FEATURES.enhancedDocumentSelectors === 'function') {
    console.log("Using enhanced document selectors from FEATURES");
    FEATURES.enhancedDocumentSelectors();
    return;
  }
  
  console.warn("Enhanced document selectors not available - this is a critical issue!");
  // You could add a very basic fallback here if absolutely necessary
}

/**
 * Fetch the metadata of a document
 */

export function updateDocumentMetadata(doc, type) {
  // Extract bibliographic title if available
  const bibTitle = doc.metadata?.bib_metadata?.titles && 
                  doc.metadata.bib_metadata.titles.length > 0 ? 
                  doc.metadata.bib_metadata.titles[0].text : null;
  
  // Prioritize bibliographic title over filename for display
  const displayTitle = bibTitle || doc.title || doc.filename;
  
  // Set the title for the card header
  document.getElementById(`${type}Title`).textContent = displayTitle;

  // Set filename
  document.getElementById(`${type}Filename`).textContent = doc.filename || "-";
  
  // Set author
  const author = doc.metadata?.author || 
                (doc.metadata?.bib_metadata?.authors && 
                 doc.metadata.bib_metadata.authors.length > 0 ? 
                 doc.metadata.bib_metadata.authors[0].name : "-");
  document.getElementById(`${type}Author`).textContent = author;

  // Set title in metadata list - show both bibliographic title and filename
  document.getElementById(`${type}TitleMeta`).textContent = bibTitle || "-";
  
  // Set date
  const date = doc.metadata?.date || 
              doc.metadata?.bib_metadata?.date || "-";
  document.getElementById(`${type}Date`).textContent = date;
  
  // Set language
  const language = doc.metadata?.language || 
                  (doc.metadata?.bib_metadata?.languages && 
                   doc.metadata.bib_metadata.languages.length > 0 ? 
                   doc.metadata.bib_metadata.languages[0].text : "-");
  document.getElementById(`${type}Language`).textContent = language;
  
  // Set printer
  const printer = doc.metadata?.bib_metadata?.printers && 
                 doc.metadata.bib_metadata.printers.length > 0 ? 
                 doc.metadata.bib_metadata.printers[0].name : "-";
  document.getElementById(`${type}Printer`).textContent = printer;
}

export async function fetchDocumentMetadata(docId) {
  try {
      console.log(`Fetching document metadata for: ${docId}`);
      
      // Encode the document ID to handle special characters
      const encodedDocId = encodeURIComponent(docId);
      
      const response = await fetch(`${CONFIG.API_URL}/match/documents/${encodedDocId}`, {
          method: 'GET',
          headers: {
              'Content-Type': 'application/json',
          },
          credentials: 'include'
      });
      
      if (!response.ok) {
          if (response.status === 404) {
              console.warn(`Document not found in API, creating minimal metadata for ${docId}`);
              
              // Create a minimal document object as a fallback
              return {
                  id: docId,
                  filename: docId,
                  title: docId,
                  metadata: {}
              };
          }
          throw new Error(`Failed to fetch document metadata: ${response.status}`);
      }
      
      const data = await response.json();
      console.log(`Document metadata received:`, data);
      
      // Prioritize bibliographic title over filename
      if (!data.title && data.metadata && data.metadata.bib_metadata && 
          data.metadata.bib_metadata.titles && data.metadata.bib_metadata.titles.length > 0) {
          data.title = data.metadata.bib_metadata.titles[0].text;
          console.log(`Using bibliographic title: ${data.title}`);
      }
      
      return data;
  } catch (error) {
      console.error(`Error fetching document metadata for ${docId}:`, error);
      
      // Return a minimal document object to prevent UI errors
      return {
          id: docId,
          filename: docId,
          title: docId,
          metadata: {}
      };
  }
}

/**
 * Fetch the content of a document by ID
 */
async function fetchDocumentContent(docId) {
    const response = await fetch(`${CONFIG.API_URL}/match/documents/${docId}`, {
        method: 'GET',
        headers: {
            'Content-Type': 'application/json',
        },
        credentials: 'include'
    });
    
    if (!response.ok) {
        throw new Error(`Failed to fetch document content: ${response.status}`);
    }
    
    return await response.json();
}

/**
 * Run the text matching process
 */
async function runTextMatching() {
  console.log("runTextMatching called");
  
  // Validate source document selection
  if (!selectedQueryDocument || !selectedQueryDocument.id) {
    showError("Please select a query document.");
    return;
  }
  
  // Validate comparison selection
  if (!selectedComparisonDocument) {
    showError("Please select a comparison document, multiple documents, or the entire corpus.");
    return;
  }
  
  // Get match type from radio buttons
  const matchTypeRadio = document.querySelector('input[name="matchTypeRadio"]:checked');
  const matchType = matchTypeRadio ? matchTypeRadio.value : 'semantic';

  // Get match mode from radio buttons
  const matchModeRadio = document.querySelector('input[name="matchModeRadio"]:checked');
  const matchMode = matchModeRadio ? matchModeRadio.value : 'standard';
  
  try {
    // Show initial progress
    updateMatchingProgress(0, "Preparing text matching analysis...");
    
    // Log the comparison type to help with debugging
    console.log("Comparison type:", selectedComparisonDocument.type);
    console.log("Comparison details:", selectedComparisonDocument);
    console.log("Using match type:", matchType);
    console.log("Using match mode:", matchMode);
    
    // Determine comparison type and handle accordingly
    const comparisonType = selectedComparisonDocument.type;
    
    if (comparisonType === 'single') {
      // Single document comparison - only pass essential parameters
      await runSingleDocumentComparison(
        selectedQueryDocument.id,
        selectedComparisonDocument.id,
        null, // No threshold - use config
        null, // No max results - use config
        matchType,
        null, // No semantic weight - use config
        matchMode
      );
    }
    else if (comparisonType === 'multi') {
      // Multiple document comparison - only pass essential parameters
      await runMultiDocumentComparison(
        selectedQueryDocument.id,
        selectedComparisonDocument.ids,
        null, // No threshold - use config
        null, // No max results - use config
        matchType,
        null, // No semantic weight - use config
        matchMode
      );
    }
    else if (comparisonType === 'corpus') {
      // Corpus comparison - only pass essential parameters
      console.log("Starting corpus comparison with query document:", selectedQueryDocument.id);
      await runCorpusComparison(
        selectedQueryDocument.id,
        null, // No threshold - use config
        null, // No max results - use config
        matchType,
        null, // No semantic weight - use config
        matchMode
      );
    } else {
      showError(`Unknown comparison type: ${comparisonType}`);
    }
    
  } catch (error) {
    console.error("Error in text matching:", error);
    showError("Text matching failed: " + error.message);
    updateMatchingProgress(100, "Analysis failed");
  }
}

// Modify the runSingleDocumentComparison function
async function runSingleDocumentComparison(sourceDocId, comparisonDocId, 
  threshold, maxResults, 
  matchType, semanticWeight, matchMode) {
  
  // Create cache key - use just the essential parameters
  const cacheKey = `${sourceDocId}_${comparisonDocId}_${matchType}_${matchMode}`;
  
  // Check cache
  if (cachedResults[matchType][cacheKey]) {
    // Use cached results
    updateMatchingProgress(20, "Loading cached results...");
    const data = cachedResults[matchType][cacheKey];
    displayMatchResults(data);
    updateMatchingProgress(100, "Loaded from cache!");
    return;
  }
  
  // Prepare and send request
  updateMatchingProgress(20, "Comparing documents...");
  
  // Create the simplified request with only essential parameters
  const request = {
    source_doc_id: sourceDocId,
    comparison_doc_id: comparisonDocId,
    match_type: matchType,
    mode: matchMode,
    page: 1,
    page_size: 20,
    vector_field: selectedVectorField  // This is still needed for vector selection
  };
  
  const csrfToken = getCsrfToken();
  
  const response = await fetch(`${CONFIG.API_URL}/match/text`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': csrfToken
    },
    body: JSON.stringify(request),
    credentials: 'include'
  });
  
  updateMatchingProgress(60, "Processing results...");
  
  if (!response.ok) {
    const errorText = await response.text();
    throw new Error(`API error: ${errorText}`);
  }
  
  const data = await response.json();
  
  // Cache the results
  cachedResults[matchType][cacheKey] = data;
  
  // Display results
  displayMatchResults(data);
  updateMatchingProgress(100, "Analysis complete!");
}

// Multiple document comparison (new functionality)
async function runMultiDocumentComparison(sourceDocId, comparisonDocIds, 
  threshold, maxResults, 
  matchType, semanticWeight, matchMode) {
  try {
    // Fetch configuration if we haven't already
    if (!window.matchConfig) {
      window.matchConfig = await fetchMatchingConfiguration();
    }
    
    updateMatchingProgress(10, `Comparing query document to ${comparisonDocIds.length} documents...`);
    
    // Create a cache key for the whole multi-comparison
    const effectiveThreshold = matchMode !== 'standard' ? null : threshold;
    const effectiveMaxResults = matchMode !== 'standard' ? null : maxResults;
    
    const multiCacheKey = `${sourceDocId}_MULTI_${comparisonDocIds.join('-')}_${effectiveThreshold}_${effectiveMaxResults}_${matchMode}`;
    
    // Check if we have cached results for the entire multi-comparison
    if (cachedResults[matchType][multiCacheKey]) {
      updateMatchingProgress(20, "Loading cached multi-comparison results...");
      const data = cachedResults[matchType][multiCacheKey];
      displayMatchResults(data);
      updateMatchingProgress(100, "Loaded from cache!");
      return;
    }
    
    // Container for all matches
    let allMatches = [];
    let processedDocs = 0;
    
    // Process each comparison document
    for (const comparisonDocId of comparisonDocIds) {
      updateMatchingProgress(
        10 + Math.floor((processedDocs / comparisonDocIds.length) * 70), 
        `Processing document ${processedDocs + 1} of ${comparisonDocIds.length}...`
      );
      
      // Check if we have cached results for this specific pair
      const pairCacheKey = `${sourceDocId}_${comparisonDocId}_${threshold}_${maxResults}_${matchMode}`;
      let docMatches;
      
      if (cachedResults[matchType][pairCacheKey]) {
        console.log(`Using cached results for ${sourceDocId} vs ${comparisonDocId}`);
        docMatches = cachedResults[matchType][pairCacheKey].matches || [];
      } else {
        
        // If not cached, request from server
        // Prepare the request based on comparison type
        const request = {
          source_doc_id: sourceDocId,
          comparison_doc_id: comparisonDocId,
          vector_field: selectedVectorField,
          page: 1,
          match_type: matchType,
          mode: matchMode
        };
        
        // Get configuration for the current match type and mode
        const typeConfig = window.matchConfig && window.matchConfig[matchType] ? 
                          window.matchConfig[matchType][matchMode] || {} : 
                          {};
        
        // Only add optional parameters if we're using standard mode or they're explicitly provided
        if (matchMode === 'standard' || threshold !== null) {
          request.min_similarity_score = threshold || typeConfig.min_similarity_score || 
                                         (matchType === 'semantic' ? 0.85 : 
                                          matchType === 'hybrid' ? 0.45 : 0.65);
        }
        
        if (matchMode === 'standard' || maxResults !== null) {
          // Get default max_results from config
          const defaultMaxResults = typeConfig.max_results || 100;
          request.max_results = Math.ceil((maxResults || defaultMaxResults) / comparisonDocIds.length);
          request.page_size = request.max_results;
        } else {
          // Use a reasonable default if not specified
          request.page_size = Math.ceil(100 / comparisonDocIds.length);
        }
        
        // Add semantic weight only for hybrid matching
        if (matchType === 'hybrid') {
          const hybridConfig = window.matchConfig && window.matchConfig.hybrid ? 
                              window.matchConfig.hybrid[matchMode] || {} : 
                              {};
          request.semantic_weight = semanticWeight || hybridConfig.default_semantic_weight || 0.6;
        }
        
        const csrfToken = getCsrfToken();
        
        const response = await fetch(`${CONFIG.API_URL}/match/text`, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': csrfToken
          },
          body: JSON.stringify(request),
          credentials: 'include'
        });
        
        if (!response.ok) {
          console.warn(`Error comparing with ${comparisonDocId}:`, await response.text());
          processedDocs++;
          continue; // Skip this document but continue with others
        }
        
        const data = await response.json();
        
        // Cache individual result
        cachedResults[matchType][pairCacheKey] = data;
        
        // Extract matches
        docMatches = data.matches || [];
      }
      
      // Add document info to each match
      for (const match of docMatches) {
        match.doc_info = {
          id: comparisonDocId,
          filename: match.doc_info?.filename || comparisonDocId,
          title: match.doc_info?.title || await getDocumentTitle(comparisonDocId)
        };
        allMatches.push(match);
      }
      
      processedDocs++;
    }
    
    updateMatchingProgress(80, "Aggregating results from all documents...");
    
    // Sort all matches by similarity score
    allMatches.sort((a, b) => b.similarity_score - a.similarity_score);
    
    // Limit to requested max results
    if (maxResults > 0 && allMatches.length > maxResults) {
      allMatches = allMatches.slice(0, maxResults);
    }
    
    // Get source document info
    const sourceInfo = await fetchDocumentMetadata(sourceDocId);
    
    // Create aggregated result
    const aggregatedResult = {
      matches: allMatches,
      source_doc: sourceInfo,
      comparison_doc: { id: "multi", title: `${comparisonDocIds.length} documents`, filename: "multiple" },
      query_time_ms: 0, // We don't track this for multi
      total_matches: allMatches.length,
      page: 1,
      page_size: allMatches.length,
      total_pages: 1,
      vector_field_used: selectedVectorField,
      match_type: matchType,
      mode: matchMode,
      multi_document_comparison: true,
      documents_processed: processedDocs,
      total_documents: comparisonDocIds.length,
      average_similarity: allMatches.length > 0 
        ? allMatches.reduce((sum, match) => sum + match.similarity_score, 0) / allMatches.length 
        : 0
    };
    
    // Cache the aggregated result
    cachedResults[matchType][multiCacheKey] = aggregatedResult;
    
    // Display results
    displayMatchResults(aggregatedResult);
    updateMatchingProgress(100, "Multi-document analysis complete!");
    
  } catch (error) {
    console.error("Error in multi-document comparison:", error);
    throw error;
  }
}

// Helper function to get document title
async function getDocumentTitle(docId) {
  try {
    const metadata = await fetchDocumentMetadata(docId);
    return metadata.title || metadata.filename || docId;
  } catch (error) {
    console.warn(`Could not get title for document ${docId}:`, error);
    return docId;
  }
}

// Corpus comparison (batch)
async function runCorpusComparison(sourceDocId, threshold, maxResults, matchType, semanticWeight, matchMode) {
  console.log("Running corpus comparison with progressive loading:", {
    sourceDocId,
    threshold,
    maxResults,
    matchType,
    semanticWeight,
    matchMode
  });
  
  // Create cache key - use null values for non-standard modes
  const effectiveThreshold = matchMode !== 'standard' ? null : threshold;
  const effectiveMaxResults = matchMode !== 'standard' ? null : maxResults;
  
  const cacheKey = `${sourceDocId}_CORPUS_${effectiveThreshold}_${effectiveMaxResults}_${matchType}_${matchMode}`;
  
  // Check cache
  if (cachedResults[matchType] && cachedResults[matchType][cacheKey]) {
    console.log("Using cached corpus results");
    updateMatchingProgress(20, "Loading cached corpus results...");
    const data = cachedResults[matchType][cacheKey];
    displayMatchResults(data);
    updateMatchingProgress(100, "Loaded from cache!");
    return;
  }
  
  // Clear previous results if any
  const summaryContainer = document.getElementById('matchSummaryContent');
  const detailsContainer = document.getElementById('matchDetailsContent');
  
  if (summaryContainer) {
    summaryContainer.innerHTML = `
      <div class="alert alert-info">
        <h5>Corpus Comparison in Progress</h5>
        <p>Comparing document against the entire corpus. Results will appear as they become available.</p>
        <div class="progress mt-3">
          <div id="corpusProgressBar" class="progress-bar progress-bar-striped progress-bar-animated" 
               role="progressbar" style="width: 0%;" aria-valuenow="0" aria-valuemin="0" aria-valuemax="100">
            0%
          </div>
        </div>
        <p class="mt-2" id="corpusProgressStatus">Initializing comparison...</p>
      </div>
      <div id="progressiveResults">
        <h5 class="mt-4">Top Matches (Updated Live)</h5>
        <div class="text-center text-muted py-3" id="noMatchesYet">
          Searching for matches...
        </div>
        <div class="list-group" id="liveResultsList"></div>
      </div>
    `;
  }
  
  if (detailsContainer) {
    detailsContainer.innerHTML = `
      <div class="alert alert-info">
        <p>Detailed results will appear here as the comparison progresses...</p>
      </div>
      <div class="table-responsive">
        <table class="table table-striped">
          <thead>
            <tr>
              <th>#</th>
              <th>Source Passage</th>
              <th>Comparison Passage</th>
              <th>Document</th>
              <th>Similarity Score</th>
            </tr>
          </thead>
          <tbody id="liveDetailsTable">
          </tbody>
        </table>
      </div>
    `;
  }
  
  // Switch to the summary tab to show progress
  const summaryTab = document.getElementById('match-summary-tab');
  if (summaryTab) {
    const tab = bootstrap.Tab.getOrCreateInstance(summaryTab);
    if (tab) {
      tab.show();
    } else {
      summaryTab.click(); // Fallback
    }
  }
  
  // Initialize results array and counters
  let allMatches = [];
  let processedDocuments = 0;
  let totalDocuments = 0;
  let documentsWithMatches = new Set();
  
  // Function to update progress UI
  function updateCorpusProgress(percent, status, currentMatches) {
    const progressBar = document.getElementById('corpusProgressBar');
    const progressStatus = document.getElementById('corpusProgressStatus');
    
    if (progressBar && progressStatus) {
      progressBar.style.width = `${percent}%`;
      progressBar.setAttribute('aria-valuenow', percent);
      progressBar.textContent = `${Math.round(percent)}%`;
      progressStatus.textContent = status;
    }
    
    const noMatchesYet = document.getElementById('noMatchesYet');
    const liveResultsList = document.getElementById('liveResultsList');
    
    if (currentMatches && currentMatches.length > 0 && noMatchesYet && liveResultsList) {
      noMatchesYet.style.display = 'none';
      
      // Take top 5 matches to display in live feed
      const displayMatches = currentMatches.slice(0, 5);
      
      // Update the live results list
      liveResultsList.innerHTML = displayMatches.map((match, index) => {
        // Add document to the set of documents with matches
        if (match.doc_info) {
          documentsWithMatches.add(match.doc_info.id || match.doc_info.filename);
        }
        
        return `
          <div class="list-group-item">
            <div class="d-flex justify-content-between align-items-center mb-2">
              <span class="fw-bold">Match #${index + 1}</span>
              <span class="badge rounded-pill" style="background-color: ${getScoreColor(match.similarity_score)}; color: ${getTextColor(match.similarity_score)};">
                ${(match.similarity_score * 100).toFixed(2)}%
              </span>
            </div>
            <div class="small text-muted mb-1">
              From: <strong>${match.doc_info?.title || match.doc_info?.filename || 'Unknown document'}</strong>
            </div>
            <div class="row">
              <div class="col-md-6">
                <div class="small text-muted mb-1">Source Passage:</div>
                <div class="match-preview p-2 bg-light rounded">
                  ${match.source_passage.substring(0, 150)}${match.source_passage.length > 150 ? '...' : ''}
                </div>
              </div>
              <div class="col-md-6">
                <div class="small text-muted mb-1">Comparison Passage:</div>
                <div class="match-preview p-2 bg-light rounded">
                  ${match.comparison_passage.substring(0, 150)}${match.comparison_passage.length > 150 ? '...' : ''}
                </div>
              </div>
            </div>
          </div>
        `;
      }).join('');
    }
    
    // Update the details table as well
    const liveDetailsTable = document.getElementById('liveDetailsTable');
    if (liveDetailsTable && currentMatches && currentMatches.length > 0) {
      // Take top 10 matches for the details table
      const detailMatches = currentMatches.slice(0, 10);
      
      liveDetailsTable.innerHTML = detailMatches.map((match, index) => {
        return `
          <tr>
            <td>${index + 1}</td>
            <td>
              <div class="passage-content">
                ${match.source_passage.substring(0, 150)}${match.source_passage.length > 150 ? '...' : ''}
              </div>
            </td>
            <td>
              <div class="passage-content">
                ${match.comparison_passage.substring(0, 150)}${match.comparison_passage.length > 150 ? '...' : ''}
              </div>
            </td>
            <td>
              <div class="document-info">
                ${match.doc_info ? (match.doc_info.title || match.doc_info.filename) : 'Unknown Document'}
              </div>
            </td>
            <td>
              <div class="similarity-score" style="background-color: ${getScoreColor(match.similarity_score)}; padding: 5px; border-radius: 4px; color: ${getTextColor(match.similarity_score)};">
                ${(match.similarity_score * 100).toFixed(2)}%
              </div>
            </td>
          </tr>
        `;
      }).join('');
    }
  }
  
  try {
    // Get a fresh CSRF token
    const csrfToken = await getFreshCsrfToken();
    
    // Step 1: Get document count first
    updateCorpusProgress(5, "Getting corpus information...");
    
    const countRequest = {
      source_doc_id: sourceDocId,
      get_doc_count_only: true,
      mode: matchMode
    };
    
    const countResponse = await fetch(`${CONFIG.API_URL}/match/corpus-batch`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-CSRFToken': csrfToken
      },
      body: JSON.stringify(countRequest),
      credentials: 'include'
    });
    
    if (!countResponse.ok) {
      // Fall back to existing method if the new endpoint isn't available
      if (countResponse.status === 404) {
        console.warn("Corpus batch endpoint not found, falling back to standard method");
        return runStandardCorpusComparison(sourceDocId, threshold, maxResults, matchType, semanticWeight);
      }
      
      throw new Error(`API error: ${countResponse.status} ${countResponse.statusText}`);
    }
    
    const countData = await countResponse.json();
    
    if (countData.error) {
      throw new Error(countData.error);
    }
    
    totalDocuments = countData.total_documents || 0;
    const sourceInfo = countData.source_doc;
    
    if (totalDocuments === 0) {
      throw new Error("No documents available for corpus comparison");
    }
    
    updateCorpusProgress(10, `Starting comparison with ${totalDocuments} documents...`);
    
    // Step 2: Process in batches
    const batchSize = 5; // Process 5 documents at a time
    let batchIndex = 0;
    let batchComplete = false;
    
    while (!batchComplete) {
      // Get a fresh token for each batch to avoid expiration
      const batchCsrfToken = await getFreshCsrfToken();
      
      const batchRequest = {
        source_doc_id: sourceDocId,
        vector_field: selectedVectorField,
        match_type: matchType,
        batch_index: batchIndex,
        batch_size: batchSize,
        mode: matchMode
      };
      
      // Only add optional parameters if we're using standard mode or they're explicitly provided
      if (matchMode === 'standard' || threshold !== null) {
        batchRequest.min_similarity_score = threshold;
      }
      
      if (matchMode === 'standard' || maxResults !== null) {
        batchRequest.max_results = maxResults;
      }
      
      // Add semantic weight only for hybrid matching
      if (matchType === 'hybrid' && (matchMode === 'standard' || semanticWeight !== null)) {
        batchRequest.semantic_weight = semanticWeight;
      }
      
      try {
        const batchResponse = await fetch(`${CONFIG.API_URL}/match/corpus-batch`, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': batchCsrfToken
          },
          body: JSON.stringify(batchRequest),
          credentials: 'include'
        });
        
        if (!batchResponse.ok) {
          console.warn(`Error processing batch ${batchIndex}: ${batchResponse.status}`);
          batchIndex += batchSize;
          continue; // Try next batch
        }
        
        const batchData = await batchResponse.json();
        
        if (batchData.error) {
          console.warn(`Error in batch: ${batchData.error}`);
          batchIndex += batchSize;
          continue; // Try next batch
        }
        
        // Update processed count
        processedDocuments += batchData.batch_processed || 0;
        
        // Get batch complete flag
        batchComplete = batchData.batch_complete || false;
        
        // Get matches from this batch
        const batchMatches = batchData.matches || [];
        
        // Add these matches to our accumulated set
        allMatches = allMatches.concat(batchMatches);
        
        // Sort by similarity score
        allMatches.sort((a, b) => b.similarity_score - a.similarity_score);
        
        // Keep only the top matches if we're over our limit
        if (maxResults > 0 && allMatches.length > maxResults) {
          allMatches = allMatches.slice(0, maxResults);
        }
        
        // Calculate progress percentage
        const progress = Math.min(95, Math.round((processedDocuments / totalDocuments) * 100));
        
        // Update status message with counts
        const matchesText = allMatches.length === 1 ? "match" : "matches";
        const documentsText = processedDocuments === 1 ? "document" : "documents";
        
        updateCorpusProgress(
          progress, 
          `Found ${allMatches.length} ${matchesText} in ${processedDocuments} ${documentsText} (${documentsWithMatches.size} with matches)`,
          allMatches
        );
        
        // Move to next batch
        batchIndex += batchSize;
        
      } catch (batchError) {
        console.warn(`Error processing batch: ${batchError}`);
        batchIndex += batchSize; // Try next batch
      }
    }
    
    // Final update
    updateCorpusProgress(
      100, 
      `Completed! Found ${allMatches.length} matches in ${documentsWithMatches.size} documents.`,
      allMatches
    );
    
    // Prepare final results object for display and caching
    const finalResults = {
      matches: allMatches,
      source_doc: sourceInfo,
      comparison_doc: {'id': '__CORPUS__', 'title': 'Entire Corpus', 'filename': 'corpus'},
      query_time_ms: 0, // We don't track the total time in this progressive approach
      total_matches: allMatches.length,
      page: 1,
      page_size: allMatches.length,
      total_pages: 1,
      vector_field_used: selectedVectorField,
      match_type: matchType,
      corpus_comparison: true,
      processed_documents: processedDocuments,
      total_documents: totalDocuments,
      unique_matching_documents: documentsWithMatches.size,
      comparisonType: 'corpus'
    };
    
    // Cache the results
    if (!cachedResults[matchType]) {
      cachedResults[matchType] = {};
    }
    cachedResults[matchType][cacheKey] = finalResults;
    
    // After a short delay, switch to the formal display
    setTimeout(() => {
      displayMatchResults(finalResults);
    }, 1000);
    
  } catch (error) {
    console.error("Error in corpus comparison:", error);
    
    // Show error in UI
    if (summaryContainer) {
      summaryContainer.innerHTML = `
        <div class="alert alert-danger">
          <h5>Corpus Comparison Error</h5>
          <p>${error.message}</p>
          <div class="mt-3">
            <p><strong>Possible solutions:</strong></p>
            <ul>
              <li>Check that other documents exist in the corpus</li>
              <li>Make sure other documents have the same vector embeddings</li>
              <li>Try a different query document</li>
              <li>Try a single document comparison instead</li>
            </ul>
          </div>
        </div>
      `;
    }
  }
}

// Fallback function that uses the existing endpoint if the new one isn't available
async function runStandardCorpusComparison(sourceDocId, threshold, maxResults, matchType, semanticWeight) {
  // Set up the UI for simulated progressive loading
  const summaryContainer = document.getElementById('matchSummaryContent');
  if (summaryContainer) {
    summaryContainer.innerHTML = `
      <div class="alert alert-info">
        <h5>Corpus Comparison in Progress</h5>
        <p>Comparing document against the entire corpus. Please wait...</p>
        <div class="progress mt-3">
          <div id="corpusProgressBar" class="progress-bar progress-bar-striped progress-bar-animated" 
               role="progressbar" style="width: 5%;" aria-valuenow="5" aria-valuemin="0" aria-valuemax="100">
            5%
          </div>
        </div>
        <p class="mt-2" id="corpusProgressStatus">Initializing corpus comparison...</p>
      </div>
    `;
  }
  
  // Function to update progress UI
  function updateCorpusProgress(percent, status) {
    const progressBar = document.getElementById('corpusProgressBar');
    const progressStatus = document.getElementById('corpusProgressStatus');
    
    if (progressBar && progressStatus) {
      progressBar.style.width = `${percent}%`;
      progressBar.setAttribute('aria-valuenow', percent);
      progressBar.textContent = `${Math.round(percent)}%`;
      progressStatus.textContent = status;
    }
  }
  
  try {
    // Show progress updates
    updateCorpusProgress(10, "Starting corpus-wide comparison...");
    await new Promise(resolve => setTimeout(resolve, 500));
    updateCorpusProgress(20, "Loading document list...");
    await new Promise(resolve => setTimeout(resolve, 700));
    updateCorpusProgress(30, "Preparing to compare passages...");
    await new Promise(resolve => setTimeout(resolve, 500));
    updateCorpusProgress(40, "Running comparison (this may take a while)...");
    
    // Get a fresh CSRF token
    const csrfToken = await getFreshCsrfToken();
    
    // Build the corpus comparison request
    const request = {
      source_doc_id: sourceDocId,
      comparison_doc_id: "__CORPUS__",
      corpus_comparison: true,
      min_similarity_score: threshold,
      max_results: maxResults,
      vector_field: selectedVectorField,
      page: 1,
      page_size: maxResults > 20 ? 20 : maxResults,
      match_type: matchType,
      semantic_weight: semanticWeight,
      mode: matchMode
    };
    
    console.log("Sending corpus comparison request:", request);
    
    // Send request to existing endpoint
    const response = await fetch(`${CONFIG.API_URL}/match/text`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-CSRFToken': csrfToken
      },
      body: JSON.stringify(request),
      credentials: 'include'
    });
    
    updateCorpusProgress(80, "Processing results...");
    
    if (!response.ok) {
      throw new Error(`API error: ${response.status} ${response.statusText}`);
    }
    
    const data = await response.json();
    console.log("Corpus comparison results received:", data);
    
    // Check if there's an error in the response
    if (data.error) {
      throw new Error(data.error);
    }
    
    updateCorpusProgress(90, "Preparing display...");
    
    // Ensure data is in expected format
    if (!data.matches) {
      data.matches = [];
    }
    
    // Add corpus-specific flags
    data.comparisonType = 'corpus';
    data.corpus_comparison = true;
    
    // Add additional information
    const uniqueDocuments = new Set();
    data.matches.forEach(match => {
      if (match.doc_info) {
        uniqueDocuments.add(match.doc_info.id || match.doc_info.filename);
      }
    });
    data.unique_matching_documents = uniqueDocuments.size;
    
    // Update final progress
    updateCorpusProgress(100, `Completed! Found ${data.matches.length} matches in ${uniqueDocuments.size} documents.`);
    
    // Short delay for transition
    await new Promise(resolve => setTimeout(resolve, 600));
    
    // Display results
    displayMatchResults(data);
    
    return data;
  } catch (error) {
    console.error("Error in standard corpus comparison:", error);
    
    // Show error in UI
    if (summaryContainer) {
      summaryContainer.innerHTML = `
        <div class="alert alert-danger">
          <h5>Corpus Comparison Error</h5>
          <p>${error.message}</p>
          <div class="mt-3">
            <p><strong>Possible solutions:</strong></p>
            <ul>
              <li>Check that other documents exist in the corpus</li>
              <li>Make sure other documents have the same vector embeddings</li>
              <li>Try a different query document</li>
              <li>Try a single document comparison instead</li>
            </ul>
          </div>
        </div>
      `;
    }
    
    throw error;
  }
}

// Function to get color for similarity score
function getScoreColor(score) {
    // Use a more readable color gradient
    if (score >= 0.9) {
      return '#006400';  // Dark green for very high scores (90%+)
    } else if (score >= 0.8) {
      return '#228B22';  // Forest green for high scores (80-89%)
    } else if (score >= 0.7) {
      return '#32CD32';  // Lime green for good scores (70-79%)
    } else if (score >= 0.6) {
      return '#FFA500';  // Orange for moderate scores (60-69%)
    } else if (score >= 0.5) {
      return '#FF8C00';  // Dark orange for low-moderate scores (50-59%)
    } else {
      return '#FF4500';  // Orange-red for low scores (below 50%)
    }
  }
  
  // Function to determine text color based on background
  function getTextColor(score) {
    return score >= 0.5 ? 'white' : 'black';
  }

/**
 * Get CSRF token from the page
 * @returns {string} CSRF token
 */
function getCsrfToken() {
  // Try to get the token from a meta tag
  const csrfMeta = document.querySelector('meta[name="csrf-token"]');
  if (csrfMeta) {
    return csrfMeta.getAttribute('content');
  }
  
  // Try to get it from a hidden input
  const csrfInput = document.querySelector('input[name="csrf_token"]');
  if (csrfInput) {
    return csrfInput.value;
  }
  
  // If we have the getFreshCsrfToken function, use it
  if (typeof getFreshCsrfToken === 'function') {
    return getFreshCsrfToken();
  }
  
  // Fallback to an empty string (though requests will likely fail)
  console.warn("No CSRF token found on the page");
  return '';
}

// Function to get a fresh CSRF token
async function getFreshCsrfToken() {
  try {
    // Request a new CSRF token from the server - fix the double slash in the URL
    const response = await fetch(`${CONFIG.API_URL}match/csrf-token`, {
      method: 'GET',
      credentials: 'include'
    });
    
    if (!response.ok) {
      console.warn("Could not refresh CSRF token");
      return getCsrfToken(); // Fall back to existing token
    }
    
    const data = await response.json();
    return data.csrf_token;
  } catch (error) {
    console.warn("Error refreshing CSRF token:", error);
    return getCsrfToken(); // Fall back to existing token
  }
}

// Helper function to show matching progress
 function showMatchingProgress(percent, message) {
    updateMatchingProgress(percent, message);
  }


/**
 * Set up the match type radio buttons and synchronize with the hidden selector
 */
/**
 * Set up the match type radio buttons and sync with the hidden selector
 */
function setupMatchTypeRadios() {
  console.log("Setting up match type radio buttons");
  
  // Get radio buttons and hidden selector
  const matchTypeRadios = document.querySelectorAll('input[name="matchTypeRadio"]');
  const matchTypeSelector = document.getElementById('matchTypeSelector');
  
  if (!matchTypeRadios.length || !matchTypeSelector) {
    console.error("Match type elements not found:", {
      radios: !!matchTypeRadios.length,
      selector: !!matchTypeSelector
    });
    // Try again in 500ms
    setTimeout(setupMatchTypeRadios, 500);
    return;
  }
  
  // Set initial state: sync with hidden selector
  const currentValue = matchTypeSelector.value || 'semantic';
  console.log("Current match type from selector:", currentValue);
  
  const radio = document.querySelector(`input[name="matchTypeRadio"][value="${currentValue}"]`);
  if (radio) {
    radio.checked = true;
    
    // Show/hide hybrid options
    const hybridOptionsContainer = document.getElementById('hybridOptionsContainer');
    if (hybridOptionsContainer) {
      hybridOptionsContainer.style.display = currentValue === 'hybrid' ? 'block' : 'none';
    }
    
    console.log("Initial match type radio set to:", currentValue);
  }
  
  // Add event listeners
  matchTypeRadios.forEach(radio => {
    radio.addEventListener('change', function(e) {
      const selectedValue = this.value;
      console.log("Match type radio changed to:", selectedValue);
      
      // Update hidden selector
      if (matchTypeSelector) {
        matchTypeSelector.value = selectedValue;
        
        // Dispatch change event to maintain compatibility
        const event = new Event('change');
        matchTypeSelector.dispatchEvent(event);
      }
      
      // Show/hide hybrid options
      const hybridOptionsContainer = document.getElementById('hybridOptionsContainer');
      if (hybridOptionsContainer) {
        hybridOptionsContainer.style.display = selectedValue === 'hybrid' ? 'block' : 'none';
      }
      
      // Update threshold based on match type
      updateThresholdForMatchType(selectedValue);
    });
  });
  
  console.log("Match type radio setup complete");
}

// Add this function to update the initializeMatch function
function initializeUIFeatures() {
  // Delay the initialization slightly to ensure DOM is ready
  setTimeout(() => {
    // Setup match type radio buttons
    setupMatchTypeRadios();
    
    // Setup match mode radio buttons
    setupModeRadioListeners();
    
    // Fetch configuration data
    fetchMatchingConfiguration().catch(err => {
      console.warn("Error fetching match configuration:", err);
    });
    
    // Set up options panel
    setupOptionsPanel();
    
    // Set up advanced options
    setupAdvancedOptions();
  }, 100);
}

function debugDocumentSelectors() {
  console.group("Document Selector Debug");
  console.log("Source search:", document.getElementById('sourceDocumentSearch'));
  console.log("Source select:", document.getElementById('sourceDocumentSelector'));
  console.log("Comparison search:", document.getElementById('comparisonDocumentSearch'));
  console.log("Comparison select:", document.getElementById('comparisonDocumentSelector'));
  console.groupEnd();
  
  // Check if document-selector.js is loaded
  console.log("FEATURES.enhancedDocumentSelectors available:", 
    typeof FEATURES !== 'undefined' && typeof FEATURES.enhancedDocumentSelectors === 'function');
}

/**
 * Update the similarity threshold based on the selected match type
 */
function updateThresholdForMatchType(matchType) {
  const similarityThreshold = document.getElementById('similarityThreshold');
  const similarityThresholdValue = document.getElementById('similarityThresholdValue');
  
  if (!similarityThreshold || !similarityThresholdValue) return;
  
  let threshold;
  
  // Get threshold from the configuration display spans
  if (matchType === 'lexical') {
    threshold = parseFloat(document.getElementById('lexicalMinSimilarity').textContent || 0.5);
  } else if (matchType === 'hybrid') {
    threshold = parseFloat(document.getElementById('hybridMinSimilarity').textContent || 0.5);
  } else {
    threshold = parseFloat(document.getElementById('semanticMinSimilarity').textContent || 0.65);
  }
  
  // Update slider and display value
  similarityThreshold.value = threshold;
  similarityThresholdValue.textContent = threshold;
}


/**
 * Setup the options panel behavior
 */
function setupOptionsPanel() {
  // Get the options icon and content elements
  const optionsIcon = document.getElementById('optionsIcon');
  const optionsContent = document.getElementById('optionsContent');
  
  if (optionsContent && optionsIcon) {
    // Use Bootstrap's collapse events
    optionsContent.addEventListener('show.bs.collapse', function() {
      optionsIcon.textContent = '−';
    });
    
    optionsContent.addEventListener('hide.bs.collapse', function() {
      optionsIcon.textContent = '+';
    });
  }
  
  // Set up event listeners for the semantic weight slider
  const semanticWeight = document.getElementById('semanticWeight');
  const semanticWeightValue = document.getElementById('semanticWeightValue');
  
  if (semanticWeight && semanticWeightValue) {
    semanticWeight.addEventListener('input', function(e) {
      semanticWeightValue.textContent = this.value;
    });
  }
}

/**
 * Fetch and display the matching configuration values
 */
async function fetchMatchingConfiguration() {
  try {
      const response = await fetch(`${CONFIG.API_URL}/match/config`, {
          method: 'GET',
          headers: {
              'Content-Type': 'application/json',
          },
          credentials: 'include'
      });
      
      if (!response.ok) {
          throw new Error(`Failed to fetch configuration: ${response.status}`);
      }
      
      const config = await response.json();
      console.log("Fetched matching configuration:", config);
      
      // Get the currently selected mode
      const modeRadio = document.querySelector('input[name="matchModeRadio"]:checked');
      const currentMode = modeRadio ? modeRadio.value : 'standard';
      
      // Update the configuration display with the current mode
      updateConfigDisplay(config, currentMode);
      
      try {
          // Use these values for the actual matching
          updateMatchParameters(config, currentMode);
      } catch (paramError) {
          console.warn("Error updating match parameters:", paramError);
          // Continue execution even if parameter update fails
      }
      
      return config;
  } catch (error) {
      console.error("Error fetching matching configuration:", error);
      showError("Failed to load matching configuration. Using default values.");
      return null;
  }
}

// Function to update the configuration display in the UI
function updateConfigurationDisplay(config) {
  console.warn("updateConfigurationDisplay is deprecated. Use updateConfigDisplay instead.");
  // Helper function to safely update an element
  function safeUpdateElement(id, value) {
    const element = document.getElementById(id);
    if (element) {
      element.textContent = value;
    }
  }

  // Populate semantic matching configuration
  const semanticConfig = config.semantic || {};
  safeUpdateElement('semanticMinSimilarity', semanticConfig.min_similarity_score || 0.70);
  safeUpdateElement('semanticMaxResults', semanticConfig.max_results || 100);
  safeUpdateElement('semanticShortThreshold', semanticConfig.short_passage_threshold || 15);
  safeUpdateElement('semanticShortScore', semanticConfig.short_passage_min_score || 0.75);
  safeUpdateElement('semanticLengthFactor', semanticConfig.length_ratio_factor || 0.20);
  safeUpdateElement('semanticLengthThreshold', semanticConfig.length_ratio_threshold || 0.50);
  safeUpdateElement('currentVectorField', config.vector_fields?.default || "vector_setu4993/labse");
  // New semantic parameters
  safeUpdateElement('semanticNormalizeVectors', semanticConfig.normalize_vectors || false);
  safeUpdateElement('semanticMagnitudeFactor', semanticConfig.magnitude_factor || 0.4);
  
  // Populate lexical matching configuration
  const lexicalConfig = config.lexical || {};
  safeUpdateElement('lexicalMinSimilarity', lexicalConfig.min_similarity_score || 0.70); // Corrected default value
  safeUpdateElement('lexicalMaxResults', lexicalConfig.max_results || 100);
  safeUpdateElement('lexicalMinTerms', lexicalConfig.min_terms_overlap || 3);
  safeUpdateElement('lexicalJaccardWeight', lexicalConfig.jaccard_weight || 0.5);
  safeUpdateElement('lexicalBm25Weight', lexicalConfig.bm25_weight || 0.5);
  safeUpdateElement('lexicalMinMatchPercent', lexicalConfig.minimum_should_match_percent || 30);
  // New lexical parameters
  safeUpdateElement('lexicalMinWordLength', lexicalConfig.min_word_length || 3);
  safeUpdateElement('lexicalMinTermLength', lexicalConfig.min_term_length || 3);
  safeUpdateElement('lexicalOverlapMinWordLength', lexicalConfig.overlap_min_word_length || 3);
  
  // Populate hybrid matching configuration
  const hybridConfig = config.hybrid || {};
  safeUpdateElement('hybridMinSimilarity', hybridConfig.min_similarity_score || 0.45);
  safeUpdateElement('hybridMaxResults', hybridConfig.max_results || 100);
  safeUpdateElement('hybridSemanticWeight', hybridConfig.default_semantic_weight || 0.6);
  safeUpdateElement('hybridSemanticThreshold', hybridConfig.semantic_threshold || 0.30);
  safeUpdateElement('hybridLexicalThreshold', hybridConfig.lexical_threshold || 0.25);
  
  // Populate corpus matching configuration
  const corpusConfig = config.corpus || {};
  safeUpdateElement('corpusBatchSize', corpusConfig.batch_size || 10);
  safeUpdateElement('corpusProgressInterval', corpusConfig.progress_update_interval || 2000);
  
  // Populate query settings
  const queryConfig = config.query || {};
  safeUpdateElement('queryDefaultSize', queryConfig.default_size || 100);
  safeUpdateElement('queryPassageSize', queryConfig.passage_query_size || 5000);
}

// Function to update match parameters based on configuration
function updateMatchParameters(config) {
  // Set the match type parameters based on the selected type
  const matchTypeRadio = document.querySelector('input[name="matchTypeRadio"]:checked');
  const matchType = matchTypeRadio ? matchTypeRadio.value : 'semantic';
  
  // Get elements with null checks
  const similarityThreshold = document.getElementById('similarityThreshold');
  const similarityThresholdValue = document.getElementById('similarityThresholdValue');
  const maxResults = document.getElementById('maxResults');
  const semanticWeight = document.getElementById('semanticWeight');
  const semanticWeightValue = document.getElementById('semanticWeightValue');
  
  // Only update if elements exist
  if (matchType === 'semantic') {
    if (similarityThreshold) similarityThreshold.value = config.semantic?.min_similarity_score || 0.70;
    if (similarityThresholdValue) similarityThresholdValue.textContent = config.semantic?.min_similarity_score || 0.70;
    if (maxResults) maxResults.value = config.semantic?.max_results || 100;
  }
  else if (matchType === 'lexical') {
    // Corrected default value to match the Python config
    if (similarityThreshold) similarityThreshold.value = config.lexical?.min_similarity_score || 0.70;
    if (similarityThresholdValue) similarityThresholdValue.textContent = config.lexical?.min_similarity_score || 0.70;
    if (maxResults) maxResults.value = config.lexical?.max_results || 100;
  }
  else if (matchType === 'hybrid') {
    if (similarityThreshold) similarityThreshold.value = config.hybrid?.min_similarity_score || 0.45;
    if (similarityThresholdValue) similarityThresholdValue.textContent = config.hybrid?.min_similarity_score || 0.45;
    if (maxResults) maxResults.value = config.hybrid?.max_results || 100;
    if (semanticWeight) semanticWeight.value = config.hybrid?.default_semantic_weight || 0.6;
    if (semanticWeightValue) semanticWeightValue.textContent = config.hybrid?.default_semantic_weight || 0.6;
  }
  
  if (matchType === 'hybrid' && semanticWeight && semanticWeightValue) {
    semanticWeight.value = config.hybrid?.default_semantic_weight || 0.6;
    semanticWeightValue.textContent = config.hybrid?.default_semantic_weight || 0.6;
  }
}

// Utility function to wait for an element to exist
function waitForElement(selector, timeout = 5000) {
  return new Promise((resolve, reject) => {
    if (document.querySelector(selector)) {
      return resolve(document.querySelector(selector));
    }
    
    const observer = new MutationObserver(() => {
      if (document.querySelector(selector)) {
        observer.disconnect();
        resolve(document.querySelector(selector));
      }
    });
    
    observer.observe(document.body, {
      childList: true,
      subtree: true
    });
    
    // Set timeout to avoid infinite waiting
    setTimeout(() => {
      observer.disconnect();
      reject(new Error(`Element ${selector} not found within ${timeout}ms`));
    }, timeout);
  });
}

// Function to show loading progress above pagination
function showPaginationLoading(percent, message) {
  try {
    // Get or create progress container above pagination
    let paginationProgressContainer = document.getElementById('paginationProgressContainer');
    
    if (!paginationProgressContainer) {
      // Find the pagination container
      const paginationContainer = document.querySelector('.pagination-container');
      if (!paginationContainer) {
        console.warn("Could not find pagination container, skipping progress display");
        return;
      }
      
      // Create a container right before the pagination
      paginationProgressContainer = document.createElement('div');
      paginationProgressContainer.id = 'paginationProgressContainer';
      paginationProgressContainer.className = 'pagination-progress-container mb-3';
      paginationProgressContainer.style.display = 'none';
      paginationProgressContainer.innerHTML = `
        <div class="progress" style="height: 25px;">
          <div id="paginationProgressBar" class="progress-bar progress-bar-striped progress-bar-animated" 
               role="progressbar" style="width: 0%; background-color: #FFD700;" aria-valuenow="0" aria-valuemin="0" aria-valuemax="100">
            <span id="paginationProgressMessage" style="color: #000; font-weight: bold;">Loading...</span>
          </div>
        </div>
      `;
      
      // Insert before the pagination
      paginationContainer.parentNode.insertBefore(paginationProgressContainer, paginationContainer);
    }
    
    // Update the progress bar and message
    const progressBar = document.getElementById('paginationProgressBar');
    const progressMessage = document.getElementById('paginationProgressMessage');
    
    if (progressBar && progressMessage) {
      progressBar.style.width = `${percent}%`;
      progressBar.setAttribute('aria-valuenow', percent);
      // Add percentage to the message if not explicitly included
      const messageWithPercent = message && !message.includes('%') ? 
        `${message} (${Math.round(percent)}%)` : 
        message || `Loading... ${Math.round(percent)}%`;
      progressMessage.textContent = messageWithPercent;
    }
    
    // If 100%, hide after a delay
    if (percent >= 100) {
      setTimeout(() => {
        if (paginationProgressContainer) {
          paginationProgressContainer.style.display = 'none';
        }
      }, 2000);
    } else if (paginationProgressContainer) {
      paginationProgressContainer.style.display = 'block';
    }
  } catch (error) {
    console.warn("Error showing pagination loading:", error);
    // Continue execution even if this fails
  }
}

// Function to load more results (pagination)
async function loadMatchResultsPage(page, matchMode) {
  try {
    console.log(`Loading page ${page}...`);
    
    // Show loading indicator for both progress bars
    updateMatchingProgress(20, `Loading page ${page}...`);
    showPaginationLoading(20, `Loading page ${page}...`);
    
    // Get match type with null checks - use a default if element doesn't exist
    let matchType = 'semantic';
    const matchTypeElement = document.getElementById('matchTypeSelector');
    if (matchTypeElement) {
      matchType = matchTypeElement.value || 'semantic';
    } else {
      console.warn("matchTypeSelector element not found, using default 'semantic'");
    }

    // If matchMode not provided, get from UI
    if (!matchMode) {
      const modeRadio = document.querySelector('input[name="matchModeRadio"]:checked');
      matchMode = modeRadio ? modeRadio.value : 'standard';
    }
    
    // Determine comparison type and create appropriate cache key
    const comparisonType = selectedComparisonDocument.type || 'single';
    let cacheKey;
    
    if (comparisonType === 'corpus') {
      cacheKey = `${selectedQueryDocument.id}_CORPUS_${matchType}_${matchMode}_page${page}`;
    } else if (comparisonType === 'multi') {
      const documentIds = selectedComparisonDocument.ids || [];
      cacheKey = `${selectedQueryDocument.id}_MULTI_${documentIds.join('-')}_${matchType}_${matchMode}_page${page}`;
    } else {
      cacheKey = `${selectedQueryDocument.id}_${selectedComparisonDocument.id}_${matchType}_${matchMode}_page${page}`;
    }
    
    console.log(`Pagination with params:`, {
      page,
      matchType,
      matchMode,
      comparisonType,
      cacheKey,
      sourceDoc: selectedQueryDocument?.id,
      comparisonDoc: (comparisonType === 'single') ? selectedComparisonDocument?.id : comparisonType
    });
    
    // Initialize cache object if it doesn't exist
    if (!cachedResults[matchType]) {
      cachedResults[matchType] = {};
    }
    
    // Check if we have the specific page in cache
    if (cachedResults[matchType][cacheKey]) {
      console.log(`Using cached ${matchType} page ${page} results`);
      
      const cachedData = cachedResults[matchType][cacheKey];
      
      // Ensure comparisonType is set
      if (!cachedData.comparisonType) {
        cachedData.comparisonType = comparisonType;
      }
      
      // Store match data
      matchResults = cachedData.matches || [];
      currentPage = cachedData.page;
      totalPages = cachedData.total_pages || 1;
      
      // Update the match details with cached page data
      updateMatchDetails(cachedData);
      
      updateMatchingProgress(100, `Page ${page} loaded from cache`);
      showPaginationLoading(100, `Page ${page} loaded from cache`);
      return;
    }
    
    // Prepare the request based on comparison type
    const request = {
      source_doc_id: selectedQueryDocument.id,
      vector_field: selectedVectorField,
      page: page,
      page_size: 20,
      match_type: matchType,
      mode: matchMode
    };
    
    // Add specific fields based on comparison type
    if (comparisonType === 'corpus') {
      request.comparison_doc_id = "__CORPUS__";
      request.corpus_comparison = true;
    } else if (comparisonType === 'multi') {
      showError("Pagination for multi-document comparisons is not supported yet");
      updateMatchingProgress(100, "Operation not supported");
      showPaginationLoading(100, "Operation not supported");
      return;
    } else {
      // Standard single document comparison
      request.comparison_doc_id = selectedComparisonDocument.id;
    }
    
    console.log(`Sending pagination request:`, request);
    
    // Get CSRF token
    const csrfToken = getCsrfToken();
    
    // Send the request
    const response = await fetch(`${CONFIG.API_URL}/match/text`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-CSRFToken': csrfToken
      },
      body: JSON.stringify(request),
      credentials: 'include'
    });
    
    // Update loading progress
    updateMatchingProgress(60, `Processing page ${page} results...`);
    showPaginationLoading(60, `Processing page ${page} results...`);
    
    if (!response.ok) {
      const errorText = await response.text();
      console.error(`API error (${response.status}): ${errorText}`);
      throw new Error(`API error: ${response.status} ${response.statusText}`);
    }
    
    const data = await response.json();
    console.log(`Page ${page} data received:`, data);
    
    // Add/ensure comparisonType
    data.comparisonType = comparisonType;
    
    // Ensure page number is correct
    data.page = page;
    
    // Cache this page's results - using the correct cacheKey variable
    cachedResults[matchType][cacheKey] = data;
    
    // Store match data
    matchResults = data.matches || [];
    currentPage = data.page;
    totalPages = data.total_pages || 1;
    
    // Update the match details with new page data
    updateMatchDetails(data);
    
    // Final update
    updateMatchingProgress(100, `Page ${page} loaded successfully`);
    showPaginationLoading(100, `Page ${page} loaded successfully`);
    
  } catch (error) {
    console.error("Error loading results page:", error);
    showError(`Failed to load page ${page}: ${error.message}`);
    updateMatchingProgress(100, "Loading failed");
    showPaginationLoading(100, "Loading failed");
  }
}

// Improved updatePagination function
function updatePagination(currentPage, totalPages) {
  console.log(`Updating pagination: page ${currentPage} of ${totalPages}`);
  
  const paginationElement = document.getElementById('matchPagination');
  if (!paginationElement) {
    console.error("Pagination element not found");
    return;
  }
  
  // Clear existing pagination
  paginationElement.innerHTML = '';
  
  // Don't show pagination if only one page
  if (totalPages <= 1) {
    return;
  }
  
  // Add Previous button
  const prevLi = document.createElement('li');
  prevLi.className = `page-item ${currentPage <= 1 ? 'disabled' : ''}`;
  prevLi.innerHTML = `<a class="page-link" href="#" data-page="${currentPage - 1}" aria-label="Previous"><span aria-hidden="true">&laquo;</span></a>`;
  paginationElement.appendChild(prevLi);
  
  // Add page numbers (up to 5 pages)
  const maxPagesToShow = 5;
  let startPage = Math.max(1, currentPage - Math.floor(maxPagesToShow / 2));
  let endPage = Math.min(totalPages, startPage + maxPagesToShow - 1);
  
  // Adjust if we're near the end
  if (endPage - startPage + 1 < maxPagesToShow) {
    startPage = Math.max(1, endPage - maxPagesToShow + 1);
  }
  
  // First page link if not showing first page
  if (startPage > 1) {
    const firstLi = document.createElement('li');
    firstLi.className = 'page-item';
    firstLi.innerHTML = `<a class="page-link" href="#" data-page="1">1</a>`;
    paginationElement.appendChild(firstLi);
    
    // Add ellipsis if needed
    if (startPage > 2) {
      const ellipsisLi = document.createElement('li');
      ellipsisLi.className = 'page-item disabled';
      ellipsisLi.innerHTML = `<a class="page-link" href="#">&hellip;</a>`;
      paginationElement.appendChild(ellipsisLi);
    }
  }
  
  // Page links
  for (let i = startPage; i <= endPage; i++) {
    const pageLi = document.createElement('li');
    pageLi.className = `page-item ${i === currentPage ? 'active' : ''}`;
    pageLi.innerHTML = `<a class="page-link" href="#" data-page="${i}">${i}</a>`;
    paginationElement.appendChild(pageLi);
  }
  
  // Last page link if not showing last page
  if (endPage < totalPages) {
    // Add ellipsis if needed
    if (endPage < totalPages - 1) {
      const ellipsisLi = document.createElement('li');
      ellipsisLi.className = 'page-item disabled';
      ellipsisLi.innerHTML = `<a class="page-link" href="#">&hellip;</a>`;
      paginationElement.appendChild(ellipsisLi);
    }
    
    const lastLi = document.createElement('li');
    lastLi.className = 'page-item';
    lastLi.innerHTML = `<a class="page-link" href="#" data-page="${totalPages}">${totalPages}</a>`;
    paginationElement.appendChild(lastLi);
  }
  
  // Add Next button
  const nextLi = document.createElement('li');
  nextLi.className = `page-item ${currentPage >= totalPages ? 'disabled' : ''}`;
  nextLi.innerHTML = `<a class="page-link" href="#" data-page="${currentPage + 1}" aria-label="Next"><span aria-hidden="true">&raquo;</span></a>`;
  paginationElement.appendChild(nextLi);
  
  // Add event listeners to pagination links
  paginationElement.querySelectorAll('.page-link').forEach(link => {
    link.addEventListener('click', (e) => {
      e.preventDefault();
      const pageElement = e.target.closest('[data-page]');
      if (!pageElement) return;
      
      const page = parseInt(pageElement.dataset.page);
      console.log(`Page link clicked: ${page}`);
      
      if (page && page !== currentPage && page > 0 && page <= totalPages) {
        loadMatchResultsPage(page);
      }
    });
  });
}


/**
 * Display the match results
 */
function displayMatchResults(data) {
  console.log("Displaying match results:", data);

  // Store the current match data for other functions to access
  window.currentMatchData = data;
  
  // Add comparison type info to the data if not already present
  if (data.corpus_comparison) {
    data.comparisonType = 'corpus';
  } else if (data.multi_document_comparison) {
    data.comparisonType = 'multi';
  } else {
    data.comparisonType = 'single';
  }
  
  // Check if there are matches (not just if matches array exists)
  if (!data.matches || data.matches.length === 0) {
    console.log("No matches found in results");
    const summaryContainer = document.getElementById('matchSummaryContent');
    if (summaryContainer) {
      summaryContainer.innerHTML = `
        <div class="alert alert-info">
          <h5>No matches found</h5>
          <p>No significant matches were found between the query document and the ${data.comparisonType} comparison.</p>
          <p>Try adjusting the similarity threshold to a lower value or try a different comparison.</p>
        </div>
      `;
    }
    return;
  }
  
  // Update the match summary
  updateMatchSummary(data);
  
  // Update the match details
  updateMatchDetails(data);
  
  // Update the match visualization
  updateMatchVisualization(data);
  
  // Switch to the summary tab
  const summaryTab = document.getElementById('match-summary-tab');
  if (summaryTab) {
    const tab = bootstrap.Tab.getOrCreateInstance(summaryTab);
    if (tab) {
      tab.show();
    } else {
      console.warn("Bootstrap Tab instance not available");
      summaryTab.click(); // Fallback
    }
  }
}

/**
 * Update the match summary tab
 */
// Update the match summary

function updateMatchSummary(data) {
  const summaryContainer = document.getElementById('matchSummaryContent');
  
  // Exit if summary container doesn't exist
  if (!summaryContainer) {
    console.error("Match summary container not found");
    return;
  }
  
  // Check if this is a multi-document comparison
  const isMultiDocComparison = data.multi_document_comparison === true;

  const matches = data.matches || [];
  const comparisonType = data.comparisonType || 'single';

  // Check for matches length, not just if array exists
  if (matches.length === 0) {
    summaryContainer.innerHTML = `
      <div class="alert alert-info">
        No significant matches found between the documents.
      </div>
    `;
    return;
  }
  
  // Get basic match info
  const matchType = data.match_type || 'semantic';
  const totalMatches = data.total_matches || 0;
  const totalPotentialMatches = data.total_potential_matches || totalMatches;
  const averageSimilarity = data.average_similarity || 0;
  const matchMode = data.mode || 'standard';
  
  // Get metrics if available
  const metrics = data.metrics || {};

  // Get document stats and settings
  const sourceDocInfo = data.source_doc || selectedQueryDocument;
  const modeText = data.mode ? (data.mode.charAt(0).toUpperCase() + data.mode.slice(1)) : 'Standard';
  
  // Create a readable match type label
  let matchTypeLabel = 'Semantic (Vector Embeddings)';
  if (matchType === 'lexical') {
      matchTypeLabel = 'Lexical (Keyword Matching)';
  } else if (matchType === 'hybrid') {
      matchTypeLabel = 'Hybrid (Combined Approach)';
  }
  
  // For single document comparison, use standard comparison info
  const comparisonDocInfo = (comparisonType === 'single') ? 
      (data.comparison_doc || selectedComparisonDocument) : 
      { title: (comparisonType === 'corpus' ? 'Entire Corpus' : 'Multiple Documents') };

  // Calculate statistics or use metrics from backend
  const totalMatchingPassages = data.total_matches || 0;
  const sourcePassageCount = metrics.source_passage_count || data.source_passage_count || 0;
  const comparisonPassageCount = metrics.comparison_passage_count || data.comparison_passage_count || 0;
  const totalComparisons = metrics.total_comparisons || data.total_comparisons || (sourcePassageCount * comparisonPassageCount);
  
  // Get values from metrics or calculate if metrics aren't available
  const coverageScore = metrics.coverage_score || 
  (metrics.total_potential_matches && comparisonPassageCount ? 
  Math.min(1.0, metrics.total_potential_matches / comparisonPassageCount) : 
  (totalMatchingPassages && comparisonPassageCount ? 
    Math.min(1.0, totalMatchingPassages / comparisonPassageCount) : 0));
  
  const qualityScore = metrics.quality_score || 0;
  const normalizedScore = metrics.normalized_score || 0;
  
  // Get color for normalized score
  const scoreColor = getNormalizedScoreColor(normalizedScore);
  const textColor = normalizedScore > 0.4 ? 'white' : 'black';
  
  // Get score distribution data from metrics or prepare a default
  const scoreDistribution = metrics.score_distribution || [
    { min: 0.9, max: 1.01, label: '90-100%', count: 0, midpoint: 0.95 },
    { min: 0.8, max: 0.9, label: '80-90%', count: 0, midpoint: 0.85 },
    { min: 0.7, max: 0.8, label: '70-80%', count: 0, midpoint: 0.75 },
    { min: 0.6, max: 0.7, label: '60-70%', count: 0, midpoint: 0.65 },
    { min: 0.5, max: 0.6, label: '50-60%', count: 0, midpoint: 0.55 },
    { min: 0.0, max: 0.5, label: '0-50%', count: 0, midpoint: 0.25 }
  ];
  
  // If no distribution data from backend, calculate it from matches
  if (!metrics.score_distribution && matches.length > 0) {
    // Count matches in each range
    const scores = matches.map(m => m.similarity_score);
    scoreDistribution.forEach(range => {
      range.count = scores.filter(score => score >= range.min && score < range.max).length;
    });
  }
  
  // Find the maximum count for scaling distribution bars
  let maxCount;
  if (data.score_distribution_all && data.score_distribution_all.length > 0) {
    // Use backend-provided distribution
    maxCount = Math.max(...data.score_distribution_all.map(r => r.count || 0), 1);
  } else {
    // Fallback to metrics distribution
    maxCount = Math.max(...scoreDistribution.map(r => r.count || 0), 1);
  }
  
  // Get document IDs for tooltips
  const sourceDocId = sourceDocInfo.id || sourceDocInfo.filename;
  const comparisonDocId = comparisonDocInfo.id || comparisonDocInfo.filename;
  
  // Load document metadata with caching if not already loaded
  async function loadDocumentMetadata() {
    try {
      // Ensure source document has metadata
      if (!metadataCache[sourceDocId]) {
        await getDocumentMetadata(sourceDocId);
      }
      
      // Ensure comparison document has metadata
      if (comparisonType === 'single' && !metadataCache[comparisonDocId]) {
        await getDocumentMetadata(comparisonDocId);
      }
      
      // Update display with loaded metadata
      updateDocDisplays();
    } catch (error) {
      console.error("Error loading document metadata:", error);
    }
  }

  function calculateScoreDistribution(matches) {
    const bins = [
        { min: 0.9, max: 1.01, label: "90-100%" },
        { min: 0.8, max: 0.9, label: "80-90%" },
        { min: 0.7, max: 0.8, label: "70-80%" },
        { min: 0.6, max: 0.7, label: "60-70%" },
        { min: 0.5, max: 0.6, label: "50-60%" },
        { min: 0.0, max: 0.5, label: "0-50%" }
    ];
    
    const distribution = bins.map(bin => ({
        ...bin,
        count: 0
    }));
    
    matches.forEach(match => {
        const score = match.similarity_score || 0;
        for (const bin of distribution) {
            if (score >= bin.min && score < bin.max) {
                bin.count++;
                break;
            }
        }
    });
    
    return distribution;
  }
  
  // Function to update document displays with metadata
  function updateDocDisplays() {
    const sourceMetadataDiv = document.getElementById('sourceDocDisplay');
    const comparisonMetadataDiv = document.getElementById('comparisonDocDisplay');
    
    if (sourceMetadataDiv && metadataCache[sourceDocId]) {
      const sourceDoc = metadataCache[sourceDocId];
      // Extract bibliographic title from metadata
      const bibTitle = sourceDoc.metadata?.bib_metadata?.titles && 
                      sourceDoc.metadata.bib_metadata.titles.length > 0 ? 
                      sourceDoc.metadata.bib_metadata.titles[0].text : null;
      
      // Extract author from metadata
      const author = sourceDoc.metadata?.author || 
                    (sourceDoc.metadata?.bib_metadata?.authors && 
                    sourceDoc.metadata.bib_metadata.authors.length > 0 ? 
                    sourceDoc.metadata.bib_metadata.authors[0].name : null);
      
      // Extract date from metadata
      const date = sourceDoc.metadata?.date || 
                  sourceDoc.metadata?.bib_metadata?.date || null;
      
      sourceMetadataDiv.innerHTML = `
        <strong>${bibTitle || sourceDoc.title || sourceDoc.filename}</strong>
        ${author ? `<div class="small text-muted">Author: ${author}</div>` : ''}
        ${date ? `<div class="small text-muted">Date: ${date}</div>` : ''}
      `;
    }
    
    if (comparisonType === 'single' && comparisonMetadataDiv && metadataCache[comparisonDocId]) {
      const compDoc = metadataCache[comparisonDocId];
      // Extract bibliographic title from metadata
      const bibTitle = compDoc.metadata?.bib_metadata?.titles && 
                      compDoc.metadata.bib_metadata.titles.length > 0 ? 
                      compDoc.metadata.bib_metadata.titles[0].text : null;
      
      // Extract author from metadata
      const author = compDoc.metadata?.author || 
                    (compDoc.metadata?.bib_metadata?.authors && 
                    compDoc.metadata.bib_metadata.authors.length > 0 ? 
                    compDoc.metadata.bib_metadata.authors[0].name : null);
      
      // Extract date from metadata
      const date = compDoc.metadata?.date || 
                  compDoc.metadata?.bib_metadata?.date || null;
      
      comparisonMetadataDiv.innerHTML = `
        <strong>${bibTitle || compDoc.title || compDoc.filename}</strong>
        ${author ? `<div class="small text-muted">Author: ${author}</div>` : ''}
        ${date ? `<div class="small text-muted">Date: ${date}</div>` : ''}
      `;
    }
  }
  
  // Create placeholder tooltips (will be populated by fetchAndApplyTooltipMetadata)
  const sourceTooltip = 'Loading metadata...';
  const comparisonTooltip = 'Loading metadata...';
  
  // Metrics completeness indicator
  const metricsFromFullDataset = metrics.uses_full_dataset === true;
  const scoreDistributionComplete = metrics.score_distribution_complete === true;
  const metricsCalculationCount = metrics.metrics_calculation_count || matches.length;
  
  // Metrics explanation
  let metricsExplanation = '';
  if (metricsFromFullDataset) {
    metricsExplanation = `
      <div class="alert alert-info mt-3 mb-0">
        <small>
          <strong>Complete metrics:</strong> These statistics reflect all ${(data.total_potential_matches || totalMatchingPassages).toLocaleString()} potential matching passages.
        </small>
      </div>
    `;
  } else {
    metricsExplanation = `
      <div class="small text-muted mt-3 mb-0 text-end">
        Statistics based on displayed matches (${metricsCalculationCount.toLocaleString()} of ${(data.total_potential_matches || totalMatchingPassages).toLocaleString()} total)
        <button id="calculateFullMetricsBtn" class="btn btn-sm btn-link p-0 ms-2">
          Calculate Full Metrics
        </button>
      </div>
    `;
  }
  
  // Build the HTML for the single document comparison summary
  if (comparisonType === 'single') {
    summaryContainer.innerHTML = `
      <div class="card mb-4">
        <div class="card-header bg-light">
          <h5 class="card-title mb-0">Match Overview</h5>
        </div>
        <div class="card-body">
          <div class="row mb-4">
            <div class="col-md-6">
              <h6 class="mb-2">Query Document</h6>
              <div id="sourceDocDisplay" class="tooltip-container" data-bs-toggle="tooltip" data-bs-html="true" 
                  title="${sourceTooltip}" data-doc-id="${sourceDocId}">
                <strong>${sourceDocInfo.filename}</strong>
                <div class="small text-muted">Loading metadata...</div>
              </div>
            </div>
            <div class="col-md-6">
              <h6 class="mb-2">Comparison Document</h6>
              <div id="comparisonDocDisplay" class="tooltip-container" data-bs-toggle="tooltip" data-bs-html="true" 
                  title="${comparisonTooltip}" data-doc-id="${comparisonDocId}">
                <strong>${comparisonDocInfo.filename}</strong>
                <div class="small text-muted">Loading metadata...</div>
              </div>
            </div>
          </div>
          
          <div class="row mb-4">
            <div class="col-md-6">
              <strong>Match Type:</strong> ${matchTypeLabel}
            </div>
            <div class="col-md-6">
              <strong>Match Mode:</strong> ${modeText}
            </div>
          </div>
          
          <div class="summary-statistics p-3 bg-light rounded mb-4">
            <h5 class="border-bottom pb-2 mb-3">SUMMARY STATISTICS</h5>
            
            <div class="row mb-3">
              <div class="col-md-4">
                <div class="card h-100">
                  <div class="card-body text-center">
                    <h6 class="card-title">Normalized Match Score</h6>
                    <div class="display-4 mb-2" style="background-color: ${scoreColor}; color: ${textColor}; padding: 5px; border-radius: 4px;">
                      ${(normalizedScore * 100).toFixed(0)}%
                    </div>
                    <div class="small text-muted">Geometric mean of coverage and quality scores</div>
                  </div>
                </div>
              </div>
              
              <div class="col-md-4">
                <div class="card h-100">
                  <div class="card-body text-center">
                    <h6 class="card-title">Coverage Score</h6>
                    <div class="display-5 mb-2">
                      ${(coverageScore * 100).toFixed(1)}%
                    </div>
                    <div class="small text-muted">Percentage of document with matches (above threshold)</div>
                  </div>
                </div>
              </div>
              
              <div class="col-md-4">
                <div class="card h-100">
                  <div class="card-body text-center">
                    <h6 class="card-title">Quality Score</h6>
                    <div class="display-5 mb-2">
                      ${(qualityScore * 100).toFixed(1)}%
                    </div>
                    <div class="small text-muted">Average similarity of matches (above threshold)</div>
                  </div>
                </div>
              </div>
            </div>
            
            <div class="row">
              <div class="col-md-5">
                <div class="match-stats">
                  <p>
                    <strong>Document Structure:</strong><br>
                    <span class="small text-muted">Query document: ${sourcePassageCount.toLocaleString()} passages</span><br>
                    <span class="small text-muted">Comparison document: ${comparisonPassageCount.toLocaleString()} passages</span>
                  </p>
                  <p>
                    <strong>Query Time:</strong> ${formatQueryTime(data.query_time_ms)}<br>
                    <span class="small text-muted">Time taken to perform the comparison</span>
                  </p>
                  <p>
                    <strong>Total Passages:</strong> ${comparisonPassageCount.toLocaleString()}<br>
                    <span class="small text-muted">
                      ${(data.total_potential_matches || totalMatchingPassages) < comparisonPassageCount ? 
                        `${(comparisonPassageCount - (data.total_potential_matches || totalMatchingPassages)).toLocaleString()} passages below similarity threshold` : 'All passages meet similarity threshold'}
                    </span>
                  </p>
                  <p>
                    <strong>Total Comparisons:</strong> ${totalComparisons.toLocaleString()}<br>
                    <span class="small text-muted">Each query passage compared against each comparison passage (${sourcePassageCount.toLocaleString()} × ${comparisonPassageCount.toLocaleString()})</span>
                  </p>
                  <p>
                    <strong>Total Estimated Matches:</strong> ${(data.total_potential_matches || totalMatchingPassages).toLocaleString()}<br>
                    <span class="small text-muted">
                      Total passages above the similarity threshold
                    </span>
                  </p>
                  <p>
                    <strong>Displayed Matches:</strong> ${matches.length.toLocaleString()} of ${totalMatchingPassages.toLocaleString()} total matches<br>
                    <span class="small text-muted">
                      Matches currently shown in the results view
                    </span>
                  </p>
                </div>
              </div>
              
              <div class="col-md-7">
                <div>
                  <h6 class="mb-2">
                    Similarity Score Distribution
                    ${data.score_distribution_all ? 
                      `<span class="small text-muted">(all ${data.total_potential_matches.toLocaleString()} potential matches)</span>` : 
                      (scoreDistributionComplete ? 
                        `<span class="small text-muted">(all ${totalMatchingPassages.toLocaleString()} matches)</span>` : 
                        `<span class="small text-muted">(based on ${metricsCalculationCount.toLocaleString()} matches)</span>`)}
                  </h6>
                  <div class="score-distribution" style="height: 100px;">
                    ${data.score_distribution_all && data.score_distribution_all.length > 0 ? 
                      // Use backend-provided distribution
                      data.score_distribution_all.map(range => {
                        const percentage = maxCount > 0 ? ((range.count || 0) / maxCount * 100) : 0;
                        const hasMatches = (range.count || 0) > 0;
                        return `
                          <div class="distribution-bar" style="display: inline-block; width: ${100 / data.score_distribution_all.length}%; text-align: center;">
                            <div class="bar" style="height: ${Math.max(percentage, hasMatches ? 10 : 5)}%; 
                                background-color: ${getScoreColor(range.midpoint)}; 
                                margin: 0 5px; 
                                ${!hasMatches ? 'opacity: 0.3;' : ''}">
                            </div>
                            <div class="small mt-1">${range.label}</div>
                            <div class="small ${hasMatches ? 'fw-bold' : 'text-muted'}">${range.count ? range.count.toLocaleString() : 0}</div>
                          </div>
                        `;
                      }).join('') : 
                      // Fallback to using the metrics distribution or create empty bars
                      (scoreDistribution.length > 0 ? 
                        scoreDistribution.map(range => {
                          const percentage = maxCount > 0 ? ((range.count || 0) / maxCount * 100) : 0;
                          const hasMatches = (range.count || 0) > 0;
                          return `
                            <div class="distribution-bar" style="display: inline-block; width: 16%; text-align: center;">
                              <div class="bar" style="height: ${Math.max(percentage, hasMatches ? 10 : 5)}%; 
                                  background-color: ${getScoreColor(range.midpoint)}; 
                                  margin: 0 5px; 
                                  ${!hasMatches ? 'opacity: 0.3;' : ''}">
                              </div>
                              <div class="small mt-1">${range.label}</div>
                              <div class="small ${hasMatches ? 'fw-bold' : 'text-muted'}">${range.count || 0}</div>
                            </div>
                          `;
                        }).join('') : 
                        `<div class="text-center text-muted w-100 py-3">
                          No distribution data available for current matches
                        </div>`
                      )
                    }
                  </div>
                  <!-- Note about estimated distribution -->
                  ${data.score_distribution_estimated ? 
                    `<div class="small text-muted mt-1 text-center">
                      <i class="fas fa-info-circle"></i> Distribution is estimated based on sampling
                    </div>` : 
                    ''}
              </div>
            </div>
            
            ${metricsExplanation}
          </div>
          
          ${matchType === 'hybrid' ? `
            <div class="hybrid-info mt-3">
              <h6>Hybrid Match Weights</h6>
              <div class="progress mb-2" style="height: 20px;">
                <div class="progress-bar bg-primary" role="progressbar" style="width: ${(data.semantic_weight || 0.5) * 100}%">
                  Semantic: ${((data.semantic_weight || 0.5) * 100).toFixed(0)}%
                </div>
                <div class="progress-bar bg-success" role="progressbar" style="width: ${(1 - (data.semantic_weight || 0.5)) * 100}%">
                  Lexical: ${((1 - (data.semantic_weight || 0.5)) * 100).toFixed(0)}%
                </div>
              </div>
            </div>
          ` : ''}
        </div>
      </div>
      
      <div class="card">
        <div class="card-header bg-light">
          <h5 class="card-title mb-0">Top Matches</h5>
        </div>
        <div class="card-body">
          <div class="list-group">
            ${matches.slice(0, 5).map((match, index) => {
              // Apply highlighting using the helper function
              const { highlightedSource, highlightedComparison } = 
                applyHighlighting(match.source_passage, match.comparison_passage, match.highlighting);
              
              // Add score breakdown for hybrid matches
              let scoreDetails = '';
              if (matchType === 'hybrid' && 'semantic_score' in match && 'lexical_score' in match) {
                scoreDetails = `
                  <div class="small mt-1">
                    <span class="badge bg-primary">Semantic: ${(match.semantic_score * 100).toFixed(1)}%</span>
                    <span class="badge bg-success">Lexical: ${(match.lexical_score * 100).toFixed(1)}%</span>
                  </div>
                `;
              }
              
              // Get document IDs
              const sourceDocId = match.source_doc_id || data.source_doc?.id || data.source_doc?.filename;
              const comparisonDocId = match.doc_info?.id || match.comparison_doc_id || 
                                   data.comparison_doc?.id || data.comparison_doc?.filename;
              
              // Create placeholders for tooltips
              const sourceTooltip = `Loading metadata...`;
              const comparisonTooltip = `Loading metadata...`;
              
              return `
                <div class="list-group-item">
                  <div class="d-flex justify-content-between align-items-center mb-2">
                    <span class="fw-bold">Match #${index + 1}</span>
                    <div>
                      <span class="badge rounded-pill" style="background-color: ${getScoreColor(match.similarity_score)}; color: ${match.similarity_score > 0.6 ? 'white' : 'black'};">
                        ${(match.similarity_score * 100).toFixed(2)}%
                      </span>
                      ${scoreDetails}
                    </div>
                  </div>
                  <div class="row">
                    <div class="col-md-6">
                      <div class="small text-muted mb-1">Source Passage:</div>
                      <div class="match-preview p-2 bg-light rounded tooltip-container" 
                          data-bs-toggle="tooltip" data-bs-html="true" title="${sourceTooltip}" data-doc-id="${sourceDocId}">
                        ${highlightedSource}
                      </div>
                    </div>
                    <div class="col-md-6">
                      <div class="small text-muted mb-1">Comparison Passage:</div>
                      <div class="match-preview p-2 bg-light rounded tooltip-container" 
                          data-bs-toggle="tooltip" data-bs-html="true" title="${comparisonTooltip}" data-doc-id="${comparisonDocId}">
                        ${highlightedComparison}
                      </div>
                    </div>
                  </div>
                </div>
              `;
            }).join('')}
          </div>
        </div>
      </div>
    `;
  }
  // For corpus comparison (placeholder - we'll improve this later)
  else if (comparisonType === 'corpus') {
    // Default to existing format for now
    summaryContainer.innerHTML = `
      <div class="alert alert-info mb-3">
        <h5>Corpus-wide Comparison</h5>
        <p><strong>Documents Processed:</strong> ${data.processed_documents || 0} out of ${data.total_documents || 0} in corpus</p>
        <p><strong>Documents with Matches:</strong> ${metrics.documents_with_matches || countUniqueDocuments(matches)}</p>
      </div>
      
      <!-- Rest of corpus summary here (existing code) -->
    `;
  }
  // Multi-document comparison (placeholder - we'll improve this later)
  else if (comparisonType === 'multi') {
    // Default to existing format for now
    summaryContainer.innerHTML = `
      <div class="alert alert-info mb-3">
        <h5>Multi-document Comparison</h5>
        <p><strong>Documents Processed:</strong> ${data.documents_processed || 0} out of ${data.total_documents || 0} selected</p>
        <p><strong>Documents with Matches:</strong> ${metrics.documents_with_matches || countUniqueDocuments(matches)}</p>
      </div>
      
      <!-- Rest of multi-document summary here (existing code) -->
    `;
  }
  
  // Load metadata and update displays
  loadDocumentMetadata();
  
  // After rendering, fetch and apply metadata for tooltips
  fetchAndApplyTooltipMetadata();
  
  // No need to fetch passage counts if they're already in the response
  if (comparisonType === 'single' && (!data.source_passage_count || !data.comparison_passage_count)) {
    fetchPassageCounts(sourceDocInfo.id, comparisonDocInfo.id);
  }
  
  // Add event listener for Calculate Full Metrics button
  const calcFullMetricsBtn = document.getElementById('calculateFullMetricsBtn');
  if (calcFullMetricsBtn) {
    calcFullMetricsBtn.addEventListener('click', () => calculateFullMetrics(data));
  }
  
  // Add CSS for the score distribution if not already added
  if (!document.getElementById('score-distribution-style')) {
    const style = document.createElement('style');
    style.id = 'score-distribution-style';
    style.textContent = `
      .score-distribution {
        display: flex;
        align-items: flex-end;
        height: 100px;
        padding-top: 10px;
        border-bottom: 1px solid #e0e0e0;
      }
      .distribution-bar {
        position: relative;
        height: 100%;
        display: flex;
        flex-direction: column;
        justify-content: flex-end;
        align-items: center;
      }
      .bar {
        width: 80%;
        border-radius: 3px 3px 0 0;
        transition: height 0.5s ease;
      }
      .metrics-loading-overlay {
        position: absolute;
        top: 0;
        left: 0;
        right: 0;
        bottom: 0;
        background-color: rgba(255, 255, 255, 0.8);
        display: flex;
        align-items: center;
        justify-content: center;
        z-index: 10;
        border-radius: 0.25rem;
      }
      .loading-metrics {
        position: relative;
      }
    `;
    document.head.appendChild(style);
  }
}

// Helper function to get color for normalized score
function getNormalizedScoreColor(score) {
  if (score >= 0.8) return '#1a5276'; // Dark blue for very high scores
  else if (score >= 0.6) return '#2980b9'; // Medium blue for high scores
  else if (score >= 0.4) return '#3498db'; // Light blue for moderate scores
  else if (score >= 0.2) return '#85c1e9'; // Very light blue for low scores
  else return '#d6eaf8'; // Pale blue for very low scores
}

// Function to count unique documents in matches
function countUniqueDocuments(matches) {
  const uniqueDocs = new Set();
  
  matches.forEach(match => {
    if (match.doc_info) {
      uniqueDocs.add(match.doc_info.id || match.doc_info.filename);
    }
  });
  
  return uniqueDocs.size;
}
    
// Function to fetch passage counts and update summary
// async function fetchPassageCounts(sourceDocId, comparisonDocId) {
//   try {
//     // For source document
//     const sourceCheckResponse = await fetch(`${CONFIG.API_URL}/match/document-check/${sourceDocId}`, {
//       method: 'GET',
//       headers: {
//         'Content-Type': 'application/json',
//       },
//       credentials: 'include'
//     });
    
//     // For comparison document
//     const comparisonCheckResponse = await fetch(`${CONFIG.API_URL}/match/document-check/${comparisonDocId}`, {
//       method: 'GET',
//       headers: {
//         'Content-Type': 'application/json',
//       },
//       credentials: 'include'
//     });
    
//     // Process results
//     if (sourceCheckResponse.ok && comparisonCheckResponse.ok) {
//       const sourceData = await sourceCheckResponse.json();
//       const comparisonData = await comparisonCheckResponse.json();
      
//       // Get passage counts
//       const sourceCount = sourceData.total_segments || 1;
//       const comparisonCount = comparisonData.total_segments || 1;
//       const totalComparisons = sourceCount * comparisonCount;
      
//       // Update the UI
//       document.getElementById('sourcePassageCount').textContent = sourceCount;
//       document.getElementById('comparisonPassageCount').textContent = comparisonCount;
//       document.getElementById('totalComparisons').textContent = totalComparisons.toLocaleString();
//     }
//   } catch (error) {
//     console.error("Error fetching passage counts:", error);
//     document.getElementById('sourcePassageCount').textContent = "Unknown";
//     document.getElementById('comparisonPassageCount').textContent = "Unknown";
//     document.getElementById('totalComparisons').textContent = "Unknown";
//   }
// }

function fetchPassageCounts(sourceDocId, comparisonDocId) {
    console.log("Fetching passage counts for:", sourceDocId, comparisonDocId);
    
    // Check if required DOM elements exist before trying to access them
    const sourceCountElement = document.getElementById('source-passage-count');
    const comparisonCountElement = document.getElementById('comparison-passage-count');
    
    if (!sourceCountElement) {
        console.warn("Source passage count element not found - this may be expected on some pages");
        return Promise.resolve(); // Don't fail, just skip
    }
    
    if (!comparisonCountElement) {
        console.warn("Comparison passage count element not found - this may be expected on some pages");
        return Promise.resolve(); // Don't fail, just skip
    }
    
    // Make the API call to get passage counts
    return fetch('/api/match/debug-passage-counts', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
        },
        body: JSON.stringify({
            source_doc_id: sourceDocId,
            comparison_doc_id: comparisonDocId
        })
    })
    .then(response => response.json())
    .then(data => {
        if (data.error) {
            console.error('Error fetching passage counts:', data.error);
            return;
        }
        
        // Update the DOM elements if they exist
        if (sourceCountElement && data.source_passages) {
            sourceCountElement.textContent = data.source_passages.filtered || data.source_passages.all || 0;
        }
        
        if (comparisonCountElement && data.comparison_passages) {
            comparisonCountElement.textContent = data.comparison_passages.filtered || data.comparison_passages.all || 0;
        }
        
        console.log("Updated passage counts:", {
            source: data.source_passages?.filtered || 0,
            comparison: data.comparison_passages?.filtered || 0
        });
    })
    .catch(error => {
        console.error('Error fetching passage counts:', error);
        // Don't throw the error, just log it to prevent breaking the match flow
    });
}

// Function to request full metrics calculation
async function calculateFullMetrics(data) {
  try {
    // Show loading indicator in the metrics area
    const metricsContainer = document.querySelector('.summary-statistics');
    if (metricsContainer) {
      metricsContainer.classList.add('loading-metrics');
      const loadingOverlay = document.createElement('div');
      loadingOverlay.id = 'metricsLoadingOverlay';
      loadingOverlay.className = 'metrics-loading-overlay';
      loadingOverlay.innerHTML = `
        <div class="text-center p-4">
          <div class="spinner-border text-primary" role="status"></div>
          <div class="mt-2 text-primary">Calculating full metrics...</div>
          <div class="small text-muted mt-1">This may take a moment for large documents</div>
        </div>
      `;
      metricsContainer.appendChild(loadingOverlay);
    }
    
    // Get the necessary parameters from the current data
    const sourceDocId = data.source_doc?.id || selectedQueryDocument?.id;
    const comparisonDocId = data.comparison_doc?.id || selectedComparisonDocument?.id;
    const comparisonType = data.comparisonType || 'single';
    const matchType = data.match_type || 'semantic';
    const matchMode = data.mode || 'standard';
    
    // Get the threshold and other parameters from the UI or data
    const similarityThreshold = parseFloat(document.getElementById('similarityThreshold')?.value || data.min_similarity_score || 0.7);
    const semanticWeight = parseFloat(document.getElementById('semanticWeight')?.value || data.semantic_weight || 0.6);
    
    // Prepare the request
    const request = {
      source_doc_id: sourceDocId,
      comparison_type: comparisonType,
      match_type: matchType,
      mode: matchMode,
      min_similarity_score: similarityThreshold,
      vector_field: selectedVectorField
    };
    
    // Add comparison-specific parameters
    if (comparisonType === 'single') {
      request.comparison_doc_id = comparisonDocId;
    } else if (comparisonType === 'multi') {
      request.document_ids = data.document_ids || selectedComparisonDocument?.ids || [];
    }
    
    // Add semantic weight for hybrid matching
    if (matchType === 'hybrid') {
      request.semantic_weight = semanticWeight;
    }
    
    // Get CSRF token
    const csrfToken = getCsrfToken();
    
    // Send the request
    const response = await fetch(`${CONFIG.API_URL}/match/full-metrics`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-CSRFToken': csrfToken
      },
      body: JSON.stringify(request),
      credentials: 'include'
    });
    
    if (!response.ok) {
      throw new Error(`Failed to calculate full metrics: ${response.status}`);
    }
    
    const fullMetrics = await response.json();
    
    // Update the data with the full metrics
    data.metrics = {...data.metrics, ...fullMetrics, uses_full_dataset: true};
    data.total_potential_matches = fullMetrics.total_potential_matches || data.total_potential_matches;
    
    // Update the display
    updateMatchSummary(data);
    
    // Remove loading indicator
    const loadingOverlay = document.getElementById('metricsLoadingOverlay');
    if (loadingOverlay) {
      loadingOverlay.remove();
    }
    if (metricsContainer) {
      metricsContainer.classList.remove('loading-metrics');
    }
    
    return fullMetrics;
  } catch (error) {
    console.error("Error calculating full metrics:", error);
    showError(`Failed to calculate full metrics: ${error.message}`);
    
    // Remove loading indicator
    const loadingOverlay = document.getElementById('metricsLoadingOverlay');
    if (loadingOverlay) {
      loadingOverlay.remove();
    }
    const metricsContainer = document.querySelector('.summary-statistics');
    if (metricsContainer) {
      metricsContainer.classList.remove('loading-metrics');
    }
    
    return null;
  }
}

// Add this function to format the query time
function formatQueryTime(milliseconds) {
  if (!milliseconds) return "N/A";
  
  const totalSeconds = Math.floor(milliseconds / 1000);
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = totalSeconds % 60;
  
  if (minutes > 0) {
    return `${minutes}m ${seconds}s`;
  } else {
    return `${seconds}s`;
  }
}

// Function to help with showing match progress
function updateMatchingProgress(percent, message) {
    // Get or create progress container
    let progressContainer = document.getElementById('matchingProgressContainer');
    
    if (!progressContainer) {
      // Find the Run Text Matching button
      const runMatchButton = document.getElementById('runMatch');
      if (!runMatchButton) {
        console.error("Could not find the Run Text Matching button");
        return;
      }
      
      // Create a container right after the button
      progressContainer = document.createElement('div');
      progressContainer.id = 'matchingProgressContainer';
      progressContainer.className = 'match-progress-container mt-3 mb-4';
      progressContainer.style.display = 'none';
      progressContainer.innerHTML = `
        <div class="progress" style="height: 25px;">
          <div id="matchProgressBar" class="progress-bar progress-bar-striped progress-bar-animated" 
               role="progressbar" style="width: 0%; background-color: #FFD700;" aria-valuenow="0" aria-valuemin="0" aria-valuemax="100">
            <span id="matchProgressMessage" style="color: #000; font-weight: bold;">Initializing...</span>
          </div>
        </div>
      `;
      
      // Insert after the run match button
      runMatchButton.parentNode.insertBefore(progressContainer, runMatchButton.nextSibling);
      
      console.log("Created progress container after Run Match button");
    }
    
    // Initialize tooltips
    setTimeout(() => {
      const tooltips = document.querySelectorAll('[data-bs-toggle="tooltip"]');
      if (tooltips.length) {
        tooltips.forEach(tooltip => {
          new bootstrap.Tooltip(tooltip, {
            placement: 'top',
            trigger: 'hover'
          });
        });
      }
    }, 100);

    // Add CSS styles for tooltips
    const tooltipStyle = document.createElement('style');
    tooltipStyle.textContent = `
      .tooltip-container {
        position: relative;
        cursor: help;
      }
      .tooltip {
        font-size: 0.85rem;
        max-width: 300px;
      }
      .tooltip-inner {
        text-align: left;
        max-width: 300px;
        box-shadow: 0 2px 10px rgba(0,0,0,0.1);
      }
    `;
    document.head.appendChild(tooltipStyle);

    // Update the progress bar and message
    const progressBar = document.getElementById('matchProgressBar');
    const progressMessage = document.getElementById('matchProgressMessage');
    
    if (progressBar && progressMessage) {
      progressBar.style.width = `${percent}%`;
      progressBar.setAttribute('aria-valuenow', percent);
      // Add percentage to the message if not explicitly included
      const messageWithPercent = message && !message.includes('%') ? 
        `${message} (${Math.round(percent)}%)` : 
        message || `Processing... ${Math.round(percent)}%`;
      progressMessage.textContent = messageWithPercent;
    } else {
      console.warn("Could not find progress bar or message elements");
    }
    
    // If 100%, hide after a delay
    if (percent >= 100) {
      setTimeout(() => {
        if (progressContainer) {
          progressContainer.style.display = 'none';
        }
      }, 2000);
    } else if (progressContainer) {
      progressContainer.style.display = 'block';
    }
  }
  

// Function to safely initialize tooltips
function initializeTooltips() {
  setTimeout(() => {
    const tooltips = document.querySelectorAll('[data-bs-toggle="tooltip"]');
    if (tooltips.length) {
      tooltips.forEach(tooltip => {
        // Check if Bootstrap is available
        if (typeof bootstrap !== 'undefined' && bootstrap.Tooltip) {
          new bootstrap.Tooltip(tooltip, {
            placement: 'top',
            trigger: 'hover',
            html: true
          });
        } else {
          // Fallback: use title attribute for native browser tooltips
          const content = tooltip.getAttribute('data-bs-original-title') || tooltip.getAttribute('title');
          if (content) {
            // Convert HTML to plain text for native tooltip
            const div = document.createElement('div');
            div.innerHTML = content;
            tooltip.setAttribute('title', div.textContent);
          }
        }
      });
    }
  }, 100);
}


/**
 * Update the match details tab
 */
// Add this utility function for finding matching words/phrases
function findMatchingPhrases(text1, text2, minPhraseLength = 2) {
  // If texts are identical, consider the entire text as a match
  if (text1 === text2 && text1.trim() !== '') {
    return [{
      phrase: text1,
      length: text1.split(/\s+/).length
    }];
  }
  
  // Tokenize texts into words - use a better tokenization approach
  const words1 = text1.toLowerCase().split(/\s+/).filter(w => w.length > 1);
  const words2 = text2.toLowerCase().split(/\s+/).filter(w => w.length > 1);
  
  const matches = [];
  
  // First try to find exact phrases (multiple consecutive words)
  for (let i = 0; i < words1.length - minPhraseLength + 1; i++) {
    for (let j = 0; j < words2.length - minPhraseLength + 1; j++) {
      let matchLength = 0;
      
      // Count consecutive matching words
      while (
        i + matchLength < words1.length && 
        j + matchLength < words2.length && 
        words1[i + matchLength] === words2[j + matchLength]
      ) {
        matchLength++;
      }
      
      // If we found a phrase of sufficient length
      if (matchLength >= minPhraseLength) {
        const phrase = words1.slice(i, i + matchLength).join(' ');
        matches.push({
          phrase,
          length: matchLength
        });
        
        // Skip ahead to avoid finding subphrases of this match
        i += matchLength - 1;
        break;
      }
    }
  }
  
  // If we couldn't find good phrases, look for individual matching terms
  if (matches.length === 0) {
    // Find common words between the two texts
    const commonWords = words1.filter(word => words2.includes(word));
    
    // Only include words that are meaningful (longer than 2 chars)
    const significantWords = commonWords.filter(word => word.length > 2);
    
    // Add each significant word as a "phrase" of length 1
    significantWords.forEach(word => {
      matches.push({
        phrase: word,
        length: 1
      });
    });
  }
  
  return matches;
}

function updateMatchDetails(data) {
  const detailsContainer = document.getElementById('matchDetailsContent');
  const matches = data.matches || [];
  const comparisonType = data.comparisonType || 'single';
  const currentPage = data.page || 1;
  const pageSize = data.page_size || 20;
  const startIndex = (currentPage - 1) * pageSize;
  const matchType = data.match_type || 'semantic';
  
  // Check for matches length, not just if array exists
  if (matches.length === 0) {
    detailsContainer.innerHTML = `
      <div class="alert alert-info">
        No significant matches found between the documents.
      </div>
    `;
    return;
  }
  
  // Determine if we need to show score breakdown for hybrid matches
  // Check if at least one match has both scores, not all matches
  const isHybrid = matchType === 'hybrid' && 
                  (matches.some(m => 'semantic_score' in m) && 
                   matches.some(m => 'lexical_score' in m));
  
  // Add comparison-specific information
  let comparisonInfo = '';
  if (comparisonType === 'corpus') {
    comparisonInfo = `
      <div class="alert alert-info mb-3">
        <h5>Corpus-wide Comparison Results</h5>
        <p>Showing top matches across <strong>${data.processed_documents || 0}</strong> documents in the corpus.</p>
        <p>Found matches in <strong>${countUniqueDocuments(matches)}</strong> different documents.</p>
      </div>
    `;
  } else if (comparisonType === 'multi') {
    comparisonInfo = `
      <div class="alert alert-info mb-3">
        <h5>Multi-document Comparison Results</h5>
        <p>Showing top matches across <strong>${data.documents_processed || 0}</strong> selected documents.</p>
        <p>Found matches in <strong>${countUniqueDocuments(matches)}</strong> different documents.</p>
      </div>
    `;
  } else if (matchType === 'lexical') {
    comparisonInfo = `
      <div class="alert alert-info mb-3">
        <h5>Lexical Matching Information</h5>
        <p>Matches are based on term overlap and BM25 relevance ranking.</p>
        ${data.processed_passages ? `<p><strong>Processed passages:</strong> ${data.processed_passages}, <strong>Skipped passages:</strong> ${data.skipped_passages} (too short to match)</p>` : ''}
      </div>
    `;
  }
  
  // Generate table rows for each match
  const matchRows = matches.map((match, index) => {
    // Calculate continuous match number
    const matchNumber = startIndex + index + 1;
    
    // Apply highlighting using the helper function
    const { highlightedSource, highlightedComparison } = 
      applyHighlighting(match.source_passage, match.comparison_passage, match.highlighting);
    
    // Get document IDs
    const sourceDocId = match.source_doc_id || data.source_doc?.id || data.source_doc?.filename;
    const comparisonDocId = match.doc_info?.id || match.comparison_doc_id || 
                           data.comparison_doc?.id || data.comparison_doc?.filename;
    
    // Create document info column for multi/corpus comparisons
    let documentColumn = '';
    if (comparisonType !== 'single') {
      documentColumn = `
        <td>
          <div class="document-info">
            ${match.doc_info ? (match.doc_info.title || match.doc_info.filename) : 'Unknown Document'}
          </div>
        </td>
      `;
    }
    
    // Create score breakdown for hybrid matches
    // For hybrid matches, check if the scores exist before displaying them
    let scoreBreakdown = '';
    if (isHybrid) {
      scoreBreakdown = `
        <td>
          <div class="score-breakdown">
            <div class="mb-1">
              <span class="badge bg-primary">Semantic: ${('semantic_score' in match) ? (match.semantic_score * 100).toFixed(1) : '0.0'}%</span>
            </div>
            <div>
              <span class="badge ${('lexical_score' in match && match.lexical_score > 0) ? 'bg-success' : 'bg-secondary'}">Lexical: ${('lexical_score' in match) ? (match.lexical_score * 100).toFixed(1) : '0.0'}%</span>
            </div>
          </div>
        </td>
      `;
    }
    
    // Add common terms info for lexical matches
    let commonTerms = '';
    if (matchType === 'lexical' && 'common_terms' in match) {
      commonTerms = `
        <td>
          <div class="common-terms">
            <span class="badge bg-info">${match.common_terms || 0} common</span>
            <span class="badge bg-secondary">${match.total_terms || 0} total</span>
          </div>
        </td>
      `;
    }
    
    // Create placeholders for tooltips
    const sourceTooltip = `Loading metadata...`;
    const comparisonTooltip = `Loading metadata...`;
    
    return `
      <tr>
        <td>${matchNumber}</td>
        <td>
          <div class="passage-content tooltip-container" 
               data-bs-toggle="tooltip" data-bs-html="true" title="${sourceTooltip}" data-doc-id="${sourceDocId}">
            ${highlightedSource}
          </div>
        </td>
        <td>
          <div class="passage-content tooltip-container" 
               data-bs-toggle="tooltip" data-bs-html="true" title="${comparisonTooltip}" data-doc-id="${comparisonDocId}">
            ${highlightedComparison}
          </div>
        </td>
        ${documentColumn}
        <td>
          <div class="similarity-score" style="background-color: ${getScoreColor(match.similarity_score)}; padding: 5px; border-radius: 4px; color: ${getTextColor(match.similarity_score)};">
            ${(match.similarity_score * 100).toFixed(2)}%
          </div>
        </td>
        ${scoreBreakdown}
        ${commonTerms}
      </tr>
    `;
  }).join('');
  
  // Create full details HTML
  detailsContainer.innerHTML = `
    ${comparisonInfo}
    <div class="table-responsive">
      <table class="table table-striped">
        <thead>
          <tr>
            <th>#</th>
            <th>Source Passage</th>
            <th>Comparison Passage</th>
            ${comparisonType !== 'single' ? '<th>Document</th>' : ''}
            <th>Similarity Score</th>
            ${isHybrid ? '<th>Score Breakdown</th>' : ''}
            ${matchType === 'lexical' && 'common_terms' in matches[0] ? '<th>Common Terms</th>' : ''}
          </tr>
        </thead>
        <tbody>
          ${matchRows}
        </tbody>
      </table>
    </div>
    
    <div class="pagination-container mt-4 d-flex justify-content-center">
      <nav aria-label="Match results pagination">
        <ul class="pagination" id="matchPagination"></ul>
      </nav>
    </div>
  `;

  // Dispatch an event when done
  document.dispatchEvent(new CustomEvent('match-details-updated', { detail: data }));
  
  // Set up pagination
  updatePagination(data.page, data.total_pages);

  // After rendering, fetch and apply metadata for tooltips
  fetchAndApplyTooltipMetadata();

  // Add Load More button after the pagination
  const loadMoreContainer = document.createElement('div');
  loadMoreContainer.className = 'text-center mt-4 mb-4';
  
  // Only show the button if there are more total matches than we're currently showing
  if (data.total_matches > matches.length) {
    const remainingMatches = data.total_matches - matches.length;
    
    loadMoreContainer.innerHTML = `
      <button id="loadMoreResults" class="btn btn-primary">
        Load More Results <span class="badge bg-light text-dark">${Math.min(remainingMatches, 100)}</span>
      </button>
      <p class="text-muted mt-2 small">
        Showing ${matches.length} of ${data.total_matches} total matches
      </p>
    `;
  } else {
    loadMoreContainer.innerHTML = `
      <p class="text-muted">All ${data.total_matches} matches loaded</p>
    `;
  }
  
  // Add the container after the pagination
  const paginationContainer = document.querySelector('.pagination-container');
  if (paginationContainer) {
    paginationContainer.parentNode.insertBefore(loadMoreContainer, paginationContainer.nextSibling);
    
    // Add event listener for the button
    const loadMoreButton = document.getElementById('loadMoreResults');
    if (loadMoreButton) {
      loadMoreButton.addEventListener('click', () => loadMoreResults(data));
    }
  }
}

// Utility function to truncate text to a max length
function truncateText(text, maxLength) {
  if (!text) return '';
  if (text.length <= maxLength) return text;
  return text.substring(0, maxLength) + '...';
}

// Cache for document metadata to avoid multiple requests for the same document
const metadataCache = {};

// Function to fetch document metadata with caching
async function getDocumentMetadata(docId) {
  // If we already have cached metadata for this document, use it
  if (metadataCache[docId]) {
    return metadataCache[docId];
  }
  
  try {
    console.log(`Fetching metadata for tooltip: ${docId}`);
    
    // Encode the document ID to handle special characters
    const encodedDocId = encodeURIComponent(docId);
    
    const response = await fetch(`${CONFIG.API_URL}/match/documents/${encodedDocId}`, {
      method: 'GET',
      headers: {
        'Content-Type': 'application/json',
      },
      credentials: 'include'
    });
    
    if (!response.ok) {
      if (response.status === 404) {
        console.warn(`Document not found in API, creating minimal metadata for ${docId}`);
        
        // Create a minimal document object as a fallback
        const minimalData = {
          id: docId,
          filename: docId,
          title: docId,
          metadata: {}
        };
        
        // Cache the result
        metadataCache[docId] = minimalData;
        return minimalData;
      }
      throw new Error(`Failed to fetch document metadata: ${response.status}`);
    }
    
    const data = await response.json();
    
    // Prioritize bibliographic title over filename
    if (!data.title && data.metadata && data.metadata.bib_metadata && 
        data.metadata.bib_metadata.titles && data.metadata.bib_metadata.titles.length > 0) {
      data.title = data.metadata.bib_metadata.titles[0].text;
    }
    
    // Cache the result
    metadataCache[docId] = data;
    return data;
  } catch (error) {
    console.error(`Error fetching document metadata for ${docId}:`, error);
    
    // Return a minimal document object to prevent UI errors
    const minimalData = {
      id: docId,
      filename: docId,
      title: docId,
      metadata: {}
    };
    
    // Cache the result even if it's an error
    metadataCache[docId] = minimalData;
    return minimalData;
  }
}

// Extract metadata from document for tooltip
function createTooltipContent(doc) {
  // Extract bibliographic title if available
  const bibTitle = doc.metadata?.bib_metadata?.titles && 
                  doc.metadata.bib_metadata.titles.length > 0 ? 
                  doc.metadata.bib_metadata.titles[0].text : null;
  
  // Prioritize bibliographic title
  const displayTitle = bibTitle || doc.title || doc.filename;
  
  // Extract author
  const author = doc.metadata?.author || 
                (doc.metadata?.bib_metadata?.authors && 
                 doc.metadata.bib_metadata.authors.length > 0 ? 
                 doc.metadata.bib_metadata.authors[0].name : "Unknown");
  
  // Extract date
  const date = doc.metadata?.date || 
              doc.metadata?.bib_metadata?.date || "Unknown";
  
  return `
    <strong>Title:</strong> ${truncateText(displayTitle, 60)}<br>
    <strong>Author:</strong> ${author}<br>
    <strong>Date:</strong> ${date}<br>
    <strong>Filename:</strong> ${doc.filename || "Unknown"}
  `;
}

// New function to fetch and apply metadata for tooltips
function fetchAndApplyTooltipMetadata() {
  // Find all tooltip containers
  const tooltipContainers = document.querySelectorAll('.tooltip-container[data-doc-id]');
  
  // Process each container
  tooltipContainers.forEach(async (container) => {
    const docId = container.dataset.docId;
    if (!docId) return;
    
    try {
      // Fetch metadata
      const metadata = await getDocumentMetadata(docId);
      
      // Create tooltip content
      const tooltipContent = createTooltipContent(metadata);
      
      // Update the container's title attribute
      container.setAttribute('title', tooltipContent);
      container.setAttribute('data-bs-original-title', tooltipContent);
      
      // If Bootstrap tooltip is already initialized, update it
      const tooltipInstance = bootstrap.Tooltip.getInstance(container);
      if (tooltipInstance) {
        tooltipInstance.dispose();
      }
      
      // Create new tooltip
      new bootstrap.Tooltip(container, {
        placement: 'top',
        trigger: 'hover',
        html: true
      });
    } catch (error) {
      console.error(`Error applying tooltip metadata for ${docId}:`, error);
    }
  });
}

// Function to load more results
async function loadMoreResults(currentData, matchMode) {
  try {
    // Show loading indicator
    const loadMoreButton = document.getElementById('loadMoreResults');
    if (loadMoreButton) {
      loadMoreButton.innerHTML = `
        <span class="spinner-border spinner-border-sm" role="status" aria-hidden="true"></span>
        Loading More Results...
      `;
      loadMoreButton.disabled = true;
    }

    // Calculate the next page
    const nextPage = currentData.page + 1;
    
    // Get match type
    const matchType = currentData.match_type || 'semantic';
    
    // If matchMode not provided, get from UI or data
    if (!matchMode) {
      matchMode = currentData.mode || 'standard'; 
    }
    
    // Make a request for the next page of results
    const request = {
      source_doc_id: selectedQueryDocument.id,
      comparison_doc_id: selectedComparisonDocument.id,
      vector_field: selectedVectorField,
      page: nextPage,
      page_size: currentData.page_size,
      match_type: matchType,
      mode: matchMode
    };
    
    // Only add optional parameters for standard mode
    if (matchMode === 'standard') {
      const similarityThreshold = document.getElementById('similarityThreshold')?.value;
      if (similarityThreshold) {
        request.min_similarity_score = parseFloat(similarityThreshold);
      }
      
      const maxResults = document.getElementById('maxResults')?.value;
      if (maxResults) {
        request.max_results = parseInt(maxResults);
      }
      
      // Add semantic weight for hybrid matching
      if (matchType === 'hybrid') {
        const semanticWeight = document.getElementById('semanticWeight')?.value;
        if (semanticWeight) {
          request.semantic_weight = parseFloat(semanticWeight);
        }
      }
    }
    
    // Get CSRF token
    const csrfToken = getCsrfToken();
    
    // Send request
    const response = await fetch(`${CONFIG.API_URL}/match/text`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-CSRFToken': csrfToken
      },
      body: JSON.stringify(request),
      credentials: 'include'
    });
    
    if (!response.ok) {
      throw new Error(`Failed to load more results: ${response.status}`);
    }
    
    const newData = await response.json();
    
    // Combine the new matches with existing ones
    const combinedMatches = [...currentData.matches, ...newData.matches];
    
    // Update the data object
    const updatedData = {
      ...currentData,
      matches: combinedMatches,
      page: nextPage
    };
    
    // Update the display with combined results
    updateMatchDetails(updatedData);
    
    // If it's a single document comparison, also update the summary
    if (updatedData.comparisonType === 'single') {
      updateMatchSummary(updatedData);
    }
    
    // Update visualization if needed
    if (document.getElementById('similarityChart')) {
      initializeSimilarityChart(combinedMatches);
    }
    
  } catch (error) {
    console.error("Error loading more results:", error);
    showError(`Failed to load more results: ${error.message}`);
    
    // Reset the button
    const loadMoreButton = document.getElementById('loadMoreResults');
    if (loadMoreButton) {
      loadMoreButton.innerHTML = 'Load More Results';
      loadMoreButton.disabled = false;
    }
  }
}  

// Update the configuration display based on the selected mode
function updateConfigDisplay(config, mode) {
  if (!config) return;
  
  // Helper function to safely update an element
  function safeUpdateElement(id, value) {
      const element = document.getElementById(id);
      if (element) {
          element.textContent = value;
      }
  }
  
  // Get configs for the specific mode
  const semanticConfig = config.semantic[mode] || config.semantic.standard;
  const lexicalConfig = config.lexical[mode] || config.lexical.standard;
  const hybridConfig = config.hybrid[mode] || config.hybrid.standard;
  const corpusConfig = config.corpus[mode] || config.corpus.standard;
  const queryConfig = config.query[mode] || config.query.standard;
  
  // Update display for semantic config
  if (semanticConfig) {
      safeUpdateElement('semanticMinSimilarity', semanticConfig.min_similarity_score || 0.70);
      safeUpdateElement('semanticMaxResults', semanticConfig.max_results || 100);
      safeUpdateElement('semanticShortThreshold', semanticConfig.short_passage_threshold || 15);
      safeUpdateElement('semanticShortScore', semanticConfig.short_passage_min_score || 0.75);
      safeUpdateElement('semanticLengthFactor', semanticConfig.length_ratio_factor || 0.20);
      safeUpdateElement('semanticLengthThreshold', semanticConfig.length_ratio_threshold || 0.50);
      safeUpdateElement('semanticNormalizeVectors', semanticConfig.normalize_vectors || false);
      safeUpdateElement('semanticMagnitudeFactor', semanticConfig.magnitude_factor || 0.4);
  }
  
  // Update display for lexical config
  if (lexicalConfig) {
      safeUpdateElement('lexicalMinSimilarity', lexicalConfig.min_similarity_score || 0.70);
      safeUpdateElement('lexicalMaxResults', lexicalConfig.max_results || 100);
      safeUpdateElement('lexicalMinTerms', lexicalConfig.min_terms_overlap || 3);
      safeUpdateElement('lexicalJaccardWeight', lexicalConfig.jaccard_weight || 0.5);
      safeUpdateElement('lexicalBm25Weight', lexicalConfig.bm25_weight || 0.5);
      safeUpdateElement('lexicalMinMatchPercent', lexicalConfig.minimum_should_match_percent || 30);
      safeUpdateElement('lexicalMinWordLength', lexicalConfig.min_word_length || 3);
      safeUpdateElement('lexicalMinTermLength', lexicalConfig.min_term_length || 3);
      safeUpdateElement('lexicalOverlapMinWordLength', lexicalConfig.overlap_min_word_length || 3);
  }
  
  // Update display for hybrid config
  if (hybridConfig) {
      safeUpdateElement('hybridMinSimilarity', hybridConfig.min_similarity_score || 0.45);
      safeUpdateElement('hybridMaxResults', hybridConfig.max_results || 100);
      safeUpdateElement('hybridSemanticWeight', hybridConfig.default_semantic_weight || 0.6);
      safeUpdateElement('hybridSemanticThreshold', hybridConfig.semantic_threshold || 0.30);
      safeUpdateElement('hybridLexicalThreshold', hybridConfig.lexical_threshold || 0.25);
  }
  
  // Update display for corpus config
  if (corpusConfig) {
      safeUpdateElement('corpusBatchSize', corpusConfig.batch_size || 10);
      safeUpdateElement('corpusProgressInterval', corpusConfig.progress_update_interval || 2000);
  }
  
  // Update display for query config
  if (queryConfig) {
      safeUpdateElement('queryDefaultSize', queryConfig.default_size || 100);
      safeUpdateElement('queryPassageSize', queryConfig.passage_query_size || 5000);
  }
  
  // Update current mode indicator
  document.getElementById('currentMatchMode').value = mode;
}


/**
 * Update the match visualization tab
 */
// Enhanced visualization for hybrid matches
function updateMatchVisualization(data) {
  const visualizationContainer = document.getElementById('matchVisualizationContent');
  const matches = data.matches || [];
  const matchType = data.match_type || 'semantic';
  const totalMatches = data.total_potential_matches || data.total_matches || 0;
  
  if (matches.length === 0) {
    visualizationContainer.innerHTML = `
      <div class="alert alert-info">
        No significant matches found between the documents.
      </div>
    `;
    return;
  }
  
  // Store the data for chart access
  window.currentMatchData = data;
  
  // Create different visualizations based on match type
  if (matchType === 'hybrid' && 'semantic_score' in matches[0] && 'lexical_score' in matches[0]) {
    // For hybrid matches, show both score distributions
    visualizationContainer.innerHTML = `
      <div class="row">
        <div class="col-md-6">
          <div class="card">
            <div class="card-body">
              <h5 class="card-title">Similarity Distribution</h5>
              <p class="text-muted">Distribution of all ${totalMatches.toLocaleString()} matches by similarity score range${
                matches.length < totalMatches ? ` (showing ${matches.length.toLocaleString()} matches)` : ''
              }</p>
              <div class="chart-container" style="height: 300px;">
                <canvas id="similarityChart"></canvas>
              </div>
            </div>
          </div>
        </div>
        <div class="col-md-6">
          <div class="card">
            <div class="card-body">
              <h5 class="card-title">Score Comparison</h5>
              <p class="text-muted">Semantic vs Lexical scores for top matches</p>
              <div class="chart-container" style="height: 300px;">
                <canvas id="scoreComparisonChart"></canvas>
              </div>
            </div>
          </div>
        </div>
      </div>
      <div class="row mt-4">
        <div class="col-12">
          <div class="card">
            <div class="card-body">
              <h5 class="card-title">Score Contribution</h5>
              <p class="text-muted">Relative contribution of semantic and lexical matching to final scores</p>
              <div class="chart-container" style="height: 300px;">
                <canvas id="contributionChart"></canvas>
              </div>
            </div>
          </div>
        </div>
      </div>
    `;
    
    // Initialize all charts for hybrid matching
    setTimeout(() => {
      fetchAllMatches()
        .then(allMatches => {
          initializeSimilarityChart(allMatches || matches); // The original chart with all matches
          initializeScoreComparisonChart(matches); // New chart for comparing scores
          initializeContributionChart(matches, data.semantic_weight || 0.5); // Chart showing contribution
        });
    }, 100);
  } else {
    // For semantic or lexical, show just the similarity distribution
    visualizationContainer.innerHTML = `
      <div class="card">
        <div class="card-body">
          <h5 class="card-title">Similarity Distribution</h5>
          <p class="text-muted">Distribution of all ${totalMatches} matches by similarity score range</p>
          <div class="chart-container" style="height: 300px;">
            <canvas id="similarityChart"></canvas>
          </div>
        </div>
      </div>
    `;
    
    // Initialize the similarity chart with all matches
    setTimeout(() => {
      fetchAllMatches()
        .then(allMatches => {
          initializeSimilarityChart(allMatches || matches);
        });
    }, 100);
  }
}

// Add a function to fetch all matches for visualizations
async function fetchAllMatches(limit = 1000) {
  // Only fetch all matches if we have more than one page
  if (totalPages <= 1) return matchResults;
  
  // Get match type and mode
  const matchType = document.getElementById('matchTypeSelector')?.value || 'semantic';
  const modeRadio = document.querySelector('input[name="matchModeRadio"]:checked');
  const matchMode = modeRadio ? modeRadio.value : 'standard';
  
  // Check if we have a cached version of all matches
  let cacheKey;
  
  if (matchMode === 'standard') {
    const similarityThreshold = parseFloat(document.getElementById('similarityThreshold').value);
    const maxResults = parseInt(document.getElementById('maxResults').value);
    cacheKey = `${selectedQueryDocument.id}_${selectedComparisonDocument.id}_${similarityThreshold}_${maxResults}_${matchMode}_all`;
  } else {
    cacheKey = `${selectedQueryDocument.id}_${selectedComparisonDocument.id}_${matchMode}_all`;
  }
  
  if (cachedResults[matchType][cacheKey]) {
    console.log("Using cached complete match set for visualization");
    return cachedResults[matchType][cacheKey];
  }
  
  // If we're going to fetch all matches, show a loading indicator
  const canvas = document.getElementById('similarityChart');
  if (canvas) {
    const ctx = canvas.getContext('2d');
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.font = '16px Arial';
    ctx.fillStyle = '#666';
    ctx.textAlign = 'center';
    ctx.fillText('Loading all matches for visualization...', canvas.width / 2, canvas.height / 2);
  }
  
  try {
    console.log("Fetching all matches for visualization...");
    
    // Prepare the request to get all matches (with a reasonable limit)
    const request = {
      source_doc_id: selectedQueryDocument.id,
      comparison_doc_id: selectedComparisonDocument.id,
      vector_field: selectedVectorField,
      page: 1,
      page_size: limit,  // Get all in one page if possible
      match_type: matchType,
      mode: matchMode,
      visualization_request: true  // Flag to indicate this is for visualization
    };
    
    // Only add optional parameters for standard mode
    if (matchMode === 'standard') {
      const similarityThreshold = document.getElementById('similarityThreshold')?.value;
      if (similarityThreshold) {
        request.min_similarity_score = parseFloat(similarityThreshold);
      }
      
      const maxResults = document.getElementById('maxResults')?.value;
      if (maxResults) {
        request.max_results = parseInt(maxResults);
      }
      
      // Add semantic weight for hybrid matching
      if (matchType === 'hybrid') {
        const semanticWeight = document.getElementById('semanticWeight')?.value;
        if (semanticWeight) {
          request.semantic_weight = parseFloat(semanticWeight);
        }
      }
    }
    
    // Get CSRF token
    const csrfToken = getCsrfToken();

    const response = await fetch(`${CONFIG.API_URL}/match/text`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-CSRFToken': csrfToken
      },
      body: JSON.stringify(request),
      credentials: 'include'
    });
    
    if (!response.ok) {
      throw new Error(`Failed to fetch all matches: ${response.status}`);
    }
    
    const data = await response.json();
    const allMatches = data.matches || [];
    
    // Cache the complete set for future use
    cachedResults[matchType][cacheKey] = allMatches;
    console.log(`Cached complete set of ${allMatches.length} matches for visualization`);
    
    return allMatches;
      } catch (error) {
        console.error("Error fetching all matches for visualization:", error);
        // Return current page matches as fallback
        return matchResults;
      }
    }

// Add new chart functions for hybrid visualization
async function initializeScoreComparisonChart(matches) {
  const canvas = document.getElementById('scoreComparisonChart');
  if (!canvas) return;
  
  try {
    // Ensure Chart.js is loaded
    await ensureChartJsLoaded();
    
    // Destroy existing chart if any
    if (window.scoreComparisonChart && typeof window.scoreComparisonChart.destroy === 'function') {
      window.scoreComparisonChart.destroy();
    }
    
    // Get top 10 matches for the comparison
    const topMatches = matches.slice(0, 10);
    
    // Prepare data for the chart
    const labels = topMatches.map((_, i) => `Match ${i + 1}`);
    const semanticScores = topMatches.map(m => m.semantic_score * 100);
    const lexicalScores = topMatches.map(m => m.lexical_score * 100);
    
    // Create the chart
    window.scoreComparisonChart = new Chart(canvas, {
      type: 'bar',
      data: {
        labels: labels,
        datasets: [
          {
            label: 'Semantic Score',
            data: semanticScores,
            backgroundColor: 'rgba(54, 162, 235, 0.7)',
            borderColor: 'rgba(54, 162, 235, 1)',
            borderWidth: 1
          },
          {
            label: 'Lexical Score',
            data: lexicalScores,
            backgroundColor: 'rgba(75, 192, 192, 0.7)',
            borderColor: 'rgba(75, 192, 192, 1)',
            borderWidth: 1
          }
        ]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          y: {
            beginAtZero: true,
            title: {
              display: true,
              text: 'Score (%)'
            },
            max: 100
          },
          x: {
            title: {
              display: true,
              text: 'Top Matches'
            }
          }
        },
        plugins: {
          title: {
            display: true,
            text: 'Semantic vs Lexical Scores for Top Matches'
          },
          tooltip: {
            callbacks: {
              label: function(context) {
                return `${context.dataset.label}: ${context.parsed.y.toFixed(1)}%`;
              }
            }
          }
        }
      }
    });
  } catch (error) {
    console.error('Error initializing score comparison chart:', error);
    // Add fallback display
    canvas.parentElement.innerHTML = `
      <div class="alert alert-warning">
        Unable to load visualization. Top matches have varying semantic and lexical scores.
      </div>
    `;
  }
}

async function initializeContributionChart(matches, semanticWeight) {
  const canvas = document.getElementById('contributionChart');
  if (!canvas) return;
  
  try {
    // Ensure Chart.js is loaded
    await ensureChartJsLoaded();
    
    // Destroy existing chart if any
    if (window.contributionChart && typeof window.contributionChart.destroy === 'function') {
      window.contributionChart.destroy();
    }
    
    // Get top 10 matches for the chart
    const topMatches = matches.slice(0, 10);
    
    // Calculate the contribution of each score type to the final score
    const labels = topMatches.map((_, i) => `Match ${i + 1}`);
    const semanticContributions = topMatches.map(m => m.semantic_score * semanticWeight * 100);
    const lexicalContributions = topMatches.map(m => m.lexical_score * (1 - semanticWeight) * 100);
    
    // Create the stacked bar chart
    window.contributionChart = new Chart(canvas, {
      type: 'bar',
      data: {
        labels: labels,
        datasets: [
          {
            label: 'Semantic Contribution',
            data: semanticContributions,
            backgroundColor: 'rgba(54, 162, 235, 0.7)',
            borderColor: 'rgba(54, 162, 235, 1)',
            borderWidth: 1
          },
          {
            label: 'Lexical Contribution',
            data: lexicalContributions,
            backgroundColor: 'rgba(75, 192, 192, 0.7)',
            borderColor: 'rgba(75, 192, 192, 1)',
            borderWidth: 1
          }
        ]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          y: {
            beginAtZero: true,
            stacked: true,
            title: {
              display: true,
              text: 'Contribution to Final Score (%)'
            }
          },
          x: {
            stacked: true,
            title: {
              display: true,
              text: 'Top Matches'
            }
          }
        },
        plugins: {
          title: {
            display: true,
            text: 'Score Contribution for Top Matches'
          },
          tooltip: {
            callbacks: {
              label: function(context) {
                return `${context.dataset.label}: ${context.parsed.y.toFixed(1)}%`;
              }
            }
          }
        }
      }
    });
  } catch (error) {
    console.error('Error initializing contribution chart:', error);
    // Add fallback display
    canvas.parentElement.innerHTML = `
      <div class="alert alert-warning">
        Unable to load visualization. Semantic weight: ${semanticWeight}, Lexical weight: ${(1-semanticWeight).toFixed(1)}.
      </div>
    `;
  }
}

/**
 * Highlight the matching passages in the document content
 */
function highlightPassagesInDocument(docContent, passages) {
    if (!docContent) return "<p>Document content not available</p>";
    
    let result = docContent;
    
    // Sort passages by length (descending) to avoid issues with overlapping highlights
    const sortedPassages = [...passages].sort((a, b) => b.length - a.length);
    
    sortedPassages.forEach(passage => {
        // Make sure passage is not empty
        if (!passage || passage.trim() === '') return;
        
        try {
            // Escape special characters in the passage for regex
            const escapedPassage = passage.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
            const regex = new RegExp(`(${escapedPassage})`, 'gi');
            result = result.replace(regex, '<span class="bg-warning">$1</span>');
        } catch (e) {
            console.error("Error highlighting passage:", e);
            // Continue with other passages if one fails
        }
    });
    
    return result;
}

/**
 * Initialize the similarity distribution chart
 */
// Initialize the similarity distribution chart
async function initializeSimilarityChart(matches) {
  const canvas = document.getElementById('similarityChart');
  if (!canvas) return;
  
  try {
    // Ensure Chart.js is loaded
    await ensureChartJsLoaded();
    
    // Destroy existing chart if any
    if (window.similarityChart && typeof window.similarityChart.destroy === 'function') {
      window.similarityChart.destroy();
    }
    
    // Clear the canvas to be safe
    const ctx = canvas.getContext('2d');
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    
    // Check if we have backend-provided distribution data
    const useBackendDistribution = window.currentMatchData && 
                                  window.currentMatchData.score_distribution_all && 
                                  window.currentMatchData.score_distribution_all.length > 0;
    
    console.log("Current match data:", window.currentMatchData);
    console.log("Has backend distribution:", useBackendDistribution);
    
    let ranges, counts, isEstimated;
    
    if (useBackendDistribution) {
      // Use the backend-provided distribution
      const distribution = window.currentMatchData.score_distribution_all;
      console.log("Using backend-provided score distribution:", distribution);
      
      ranges = distribution.map(item => ({
        min: item.min,
        max: item.max,
        label: item.label
      }));
      counts = distribution.map(item => item.count);
      isEstimated = window.currentMatchData.score_distribution_estimated === true;
    } else {
      // Fall back to calculating distribution from available matches
      console.log("Calculating score distribution from available matches:", matches.length);
      
      // Group similarity scores into ranges
      ranges = [
        { min: 0.95, max: 1.0, label: '95-100%' },
        { min: 0.9, max: 0.95, label: '90-95%' },
        { min: 0.8, max: 0.9, label: '80-90%' },
        { min: 0.7, max: 0.8, label: '70-80%' },
        { min: 0.6, max: 0.7, label: '60-70%' },
        { min: 0.5, max: 0.6, label: '50-60%' },
        { min: 0.0, max: 0.5, label: '0-50%' }
      ];
      
      counts = ranges.map(range => {
        return matches.filter(match => 
          match.similarity_score >= range.min && 
          match.similarity_score < range.max
        ).length;
      });
      
      isEstimated = true; // Client-side calculation is always an estimate
    }
    
    // Calculate percentage of total for each range
    const totalCount = counts.reduce((sum, count) => sum + count, 0);
    const percentages = counts.map(count => ((count / totalCount) * 100).toFixed(1));
    
    // Create gradient colors for bars
    const backgroundColors = ranges.map(range => {
      const midpoint = (range.min + range.max) / 2;
      // Use our getScoreColor function for consistency
      const baseColor = getScoreColor(midpoint);
      
      // Convert hex to rgba with 0.7 opacity
      const r = parseInt(baseColor.slice(1, 3), 16);
      const g = parseInt(baseColor.slice(3, 5), 16);
      const b = parseInt(baseColor.slice(5, 7), 16);
      
      return `rgba(${r}, ${g}, ${b}, 0.7)`;
    });
    
    const borderColors = ranges.map(range => {
      const midpoint = (range.min + range.max) / 2;
      return getScoreColor(midpoint);
    });
    
    // Get total matches count for the title
    const totalMatches = window.currentMatchData ? 
                        (window.currentMatchData.total_potential_matches || 
                         window.currentMatchData.total_matches || 
                         matches.length) : 
                        matches.length;
    
    // Create the chart
    window.similarityChart = new Chart(canvas, {
      type: 'bar',
      data: {
        labels: ranges.map(r => r.label),
        datasets: [{
          label: 'Number of Matches',
          data: counts,
          backgroundColor: backgroundColors,
          borderColor: borderColors,
          borderWidth: 1
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          y: {
            beginAtZero: true,
            title: {
              display: true,
              text: 'Number of Matches'
            },
            ticks: {
              precision: 0
            }
          },
          x: {
            title: {
              display: true,
              text: 'Similarity Score Range'
            }
          }
        },
        plugins: {
          title: {
            display: true,
            text: `Distribution of Similarity Scores (${totalMatches.toLocaleString()} matches${isEstimated ? ', estimated' : ''})`
          },
          tooltip: {
            callbacks: {
              label: function(context) {
                const count = context.parsed.y;
                const percentage = percentages[context.dataIndex];
                return [
                  `${count.toLocaleString()} matches with ${context.label} similarity`,
                  `${percentage}% of all matches`
                ];
              }
            }
          }
        }
      }
    });
  } catch (error) {
    console.error('Error initializing chart:', error);
    // Add a fallback display since chart failed
    const container = canvas.parentElement;
    container.innerHTML = `
      <div class="alert alert-warning">
        Unable to load visualization. Here's a text summary instead:
        <ul>${matches.slice(0, 5).map(m => 
          `<li>Match with ${(m.similarity_score * 100).toFixed(2)}% similarity</li>`
        ).join('')}</ul>
      </div>
    `;
  }
}


/**
 * Add document loading from selected search results
 */
function loadDocumentFromSearchResults(target) {
    // This function would be implemented to load a document from search results
    // For now, we'll just log a placeholder message
    console.log(`Loading ${target} document from search results not implemented yet`);
    
    // Show message to user
    showError(`Loading ${target} document from search results is not implemented yet.`);
}

/**
 * Add document loading from file upload
 */
function loadDocumentFromFile(target) {
    // Create a file input element
    const fileInput = document.createElement('input');
    fileInput.type = 'file';
    fileInput.accept = '.txt,.doc,.docx,.pdf';
    fileInput.style.display = 'none';
    document.body.appendChild(fileInput);
    
    // Handle file selection
    fileInput.addEventListener('change', async (event) => {
        if (event.target.files.length > 0) {
            const file = event.target.files[0];
            
            try {
                showLoading(`Loading ${file.name}...`);
                
                // Read the file content
                const content = await readFileContent(file);
                
                // Update the appropriate text area
                if (target === 'source') {
                    document.getElementById('sourceText').value = content;
                    // Reset the document selector
                    document.getElementById('sourceDocumentSelector').value = '';
                    // Update the selected document
                    selectedQueryDocument = { 
                        id: 'local-file',
                        filename: file.name,
                        content: content
                    };
                } else {
                    document.getElementById('comparisonText').value = content;
                    // Reset the document selector
                    document.getElementById('comparisonDocumentSelector').value = '';
                    // Update the selected document
                    selectedComparisonDocument = {
                        id: 'local-file',
                        filename: file.name,
                        content: content
                    };
                }
                
                hideLoading();
            } catch (error) {
                console.error(`Error reading ${target} file:`, error);
                showError(`Failed to load ${file.name}. ${error.message}`);
                hideLoading();
            }
        }
        
        // Remove the file input element
        document.body.removeChild(fileInput);
    });
    
    // Trigger file selection
    fileInput.click();
}

/**
 * Read the content of a file
 */
function readFileContent(file) {
    return new Promise((resolve, reject) => {
        const reader = new FileReader();
        
        reader.onload = (event) => {
            resolve(event.target.result);
        };
        
        reader.onerror = (error) => {
            reject(new Error('Error reading file'));
        };
        
        // Read the file as text
        reader.readAsText(file);
    });
}

// Set up additional event listeners
document.addEventListener('DOMContentLoaded', () => {
    // Add event listeners for loading documents from search results
    const loadSourceFromSearch = document.getElementById('loadSourceFromSearch');
    if (loadSourceFromSearch) {
        loadSourceFromSearch.addEventListener('click', () => loadDocumentFromSearchResults('source'));
    }
    
    const loadComparisonFromSearch = document.getElementById('loadComparisonFromSearch');
    if (loadComparisonFromSearch) {
        loadComparisonFromSearch.addEventListener('click', () => loadDocumentFromSearchResults('comparison'));
    }
    
    // Add event listener for loading documents from file
    const loadComparisonFromFile = document.getElementById('loadComparisonFromFile');
    if (loadComparisonFromFile) {
        loadComparisonFromFile.addEventListener('click', () => loadDocumentFromFile('comparison'));
    }
    
    // Add CSS styles for preset mode values
    const presetStyle = document.createElement('style');
    presetStyle.textContent = `
      .form-range.preset-value {
        opacity: 0.7;
      }
      .preset-value + .form-text::after {
        content: " (preset)";
        color: #6c757d;
        font-style: italic;
      }
    `;
    document.head.appendChild(presetStyle);
    
    // Styling for 'Load More'
    const loadMoreStyle = document.createElement('style');
    loadMoreStyle.textContent = `
        #loadMoreResults {
            min-width: 180px;
            transition: all 0.3s ease;
        }
        #loadMoreResults:hover {
            background-color: #0056b3;
        }
    `;
    document.head.appendChild(loadMoreStyle);

    // Add CSS styles for highlighted text
    const highlightStyle = document.createElement('style');
    highlightStyle.textContent = `
        .highlight {
            background-color: #ffff99;
            padding: 2px 0;
        }
        .passage-content {
            max-height: 150px;
            overflow-y: auto;
            padding: 8px;
            background-color: #f8f9fa;
            border-radius: 4px;
        }
        .advanced-options {
            background-color: #f8f9fa;
        }
        .advanced-options h5 {
            color: #495057;
        }
    `;
    document.head.appendChild(highlightStyle);
});

// Add this at the end of index.js (outside any functions)
document.addEventListener('DOMContentLoaded', () => {
  console.log("DOMContentLoaded in index.js");
  console.log("FEATURES status:", JSON.stringify(CONFIG.FEATURES));
  
  // Try to directly initialize from the files (in case module loading is the issue)
  try {
    if (typeof initializeEnhancedDocumentSelectors === 'function') {
      console.log("Directly calling initializeEnhancedDocumentSelectors");
      initializeEnhancedDocumentSelectors();
    } else {
      console.log("initializeEnhancedDocumentSelectors not found as global function");
    }
    
    if (typeof initializeTranslationFeature === 'function') {
      console.log("Directly calling initializeTranslationFeature");
      initializeTranslationFeature();
    } else {
      console.log("initializeTranslationFeature not found as global function");
    }
  } catch (error) {
    console.error("Error directly calling initialization functions:", error);
  }
}),
document.addEventListener('DOMContentLoaded', () => {
  // Add CSS styles for document search filtering
  const searchStyle = document.createElement('style');
  searchStyle.textContent = `
    .hidden-option {
      display: none !important;
    }
    select option[style*="display: none"] {
      display: none !important;
    }
  `;
  document.head.appendChild(searchStyle);
});