// document-selector.js

import { CONFIG } from '../config.js';
import { showError } from '../utils.js';

// Track selected documents
let selectedQueryDocument = null;
let selectedComparisonDocument = null;
let documents = [];

/**
 * Initialize the enhanced document selectors
 */
export function initializeEnhancedDocumentSelectors() {
  console.log("Initializing enhanced document selectors");
  
  // Check if containers exist
  const sourceContainer = document.getElementById('sourceDocumentContainer');
  const comparisonContainer = document.getElementById('comparisonDocumentContainer');
  
  if (!sourceContainer || !comparisonContainer) {
    console.log("Document selector containers not found yet, waiting...");
    setTimeout(initializeEnhancedDocumentSelectors, 500);
    return;
  }
  
  // Add enhanced selector styles
  addEnhancedSelectorStyles();
  
  // Fetch all documents first
  fetchDocuments().then(async docs => {
    documents = docs;
    
    console.log("Documents fetched:", documents.length);
    
    // For better performance, we'll first create the selectors with basic info
    initializeSourceSelector(documents);
    initializeComparisonSelector(documents);
    
    console.log("Basic document selectors initialized, now enriching metadata...");
    
    // Process documents in batches to get full metadata
    try {
      // Process documents in small batches (5 at a time) for better performance
      const batchSize = 5;
      for (let i = 0; i < documents.length; i += batchSize) {
        const batch = documents.slice(i, Math.min(i + batchSize, documents.length));
        
        // Process the batch in parallel
        await Promise.all(batch.map(async doc => {
          try {
            // Fetch metadata for each document
            const metadata = await fetchDocumentMetadata(doc.filename);
            
            // Update document with full metadata
            doc.metadata = metadata.metadata || {};
            if (metadata.title) doc.title = metadata.title;
            
            // Also get these common fields for easier access
            const bibTitle = doc.metadata?.bib_metadata?.titles?.[0]?.text;
            if (bibTitle) doc.bibTitle = bibTitle;
            
            const author = doc.metadata?.author || doc.metadata?.bib_metadata?.authors?.[0]?.name;
            if (author) doc.author = author;
            
            const date = doc.metadata?.date || doc.metadata?.bib_metadata?.date;
            if (date) doc.date = date;
          } catch (error) {
            console.warn(`Could not fetch metadata for ${doc.filename}:`, error);
          }
        }));
        
        // Update the displayed options with new metadata
        if (i % (batchSize * 4) === 0) { // Update UI every 4 batches
          // Re-populate the options with the updated documents
          updateDocumentDisplays();
        }
      }
      
      // Final update after all documents are processed
      updateDocumentDisplays();
      console.log("Enhanced document selectors fully initialized with metadata");
    } catch (error) {
      console.error("Error enriching documents with metadata:", error);
    }
  }).catch(error => {
    console.error("Failed to fetch documents:", error);
    showError("Failed to load document list. Please try again later.");
  });
  
  // Function to update the document displays with current metadata
  function updateDocumentDisplays() {
    // Re-populate source document options
    const sourceOptions = sourceContainer.querySelector('.selector-options');
    if (sourceOptions) {
      populateOptions(sourceOptions, documents);
    }
    
    // Re-populate comparison document options
    const comparisonSingleOptions = comparisonContainer.querySelector('#singleComparisonContainer .selector-options');
    if (comparisonSingleOptions) {
      populateOptions(comparisonSingleOptions, documents);
    }
    
    // Re-populate multi-select options if they exist
    const multiOptions = comparisonContainer.querySelector('#multiComparisonContainer .multi-select-options');
    if (multiOptions) {
      populateMultiOptions(multiOptions, documents);
    }
  }
}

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
    
    return data.documents || [];
  } catch (error) {
    console.error("Error fetching documents:", error);
    showError("Failed to load documents. Please try again later.");
    return [];
  }
}

function initializeSourceSelector(documents) {
  // Get the source container
  const container = document.getElementById('sourceDocumentContainer');
  if (!container) {
    console.error("Query document container not found");
    return;
  }
  
  // Clear the container but preserve any label
  const label = container.querySelector('label');
  const labelHTML = label ? label.outerHTML : '<label class="form-label">Query Document</label>';
  
  // Create the enhanced UI
  container.innerHTML = `
    ${labelHTML}
    <div class="source-selector enhanced-selector mb-3">
      <div class="selector-header form-select mb-2">
        <div class="selector-placeholder">Select a query document...</div>
        <div class="selector-selected-item" style="display: none;"></div>
        <div class="selector-controls">
          <button type="button" class="btn btn-sm btn-outline-secondary selector-clear" title="Clear selection">×</button>
          <span class="selector-arrow">▼</span>
        </div>
      </div>
      <div class="selector-dropdown" style="display: none;">
        <div class="selector-search p-2">
          <input type="text" class="form-control form-control-sm" placeholder="Search documents (title, author, filename)...">
        </div>
        <div class="selector-options"></div>
      </div>
    </div>
    <div class="source-doc-info mt-2" id="sourceDocInfo"></div>
  `;
  
  // Add hidden select element for backward compatibility
  const hiddenSelect = document.createElement('select');
  hiddenSelect.id = 'sourceDocumentSelector';
  hiddenSelect.className = 'form-select d-none';
  hiddenSelect.innerHTML = '<option value="">Select a document...</option>';
  container.appendChild(hiddenSelect);
  
  // Populate options
  const optionsContainer = container.querySelector('.selector-options');
  populateOptions(optionsContainer, documents);
  
  // Set up event listeners
  setupSourceSelectorEvents(container, documents, hiddenSelect);
}

function initializeComparisonSelector(documents) {
  // Get the comparison container
  const container = document.getElementById('comparisonDocumentContainer');
  if (!container) {
    console.error("Comparison document container not found");
    return;
  }
  
  // Clear the container but preserve any label
  const label = container.querySelector('label');
  const labelHTML = label ? label.outerHTML : '<label class="form-label">Comparison Document</label>';
  
  // Create the enhanced UI with selection modes
  container.innerHTML = `
    ${labelHTML}
    <div class="comparison-mode mb-3">
      <div class="form-check form-check-inline">
        <input class="form-check-input" type="radio" name="comparisonType" id="singleDocComparison" value="single" checked>
        <label class="form-check-label" for="singleDocComparison">Single document</label>
      </div>
      <div class="form-check form-check-inline">
        <input class="form-check-input" type="radio" name="comparisonType" id="multiDocComparison" value="multi">
        <label class="form-check-label" for="multiDocComparison">Multiple documents</label>
      </div>
      <div class="form-check form-check-inline">
        <input class="form-check-input" type="radio" name="comparisonType" id="corpusComparison" value="corpus">
        <label class="form-check-label" for="corpusComparison">Entire corpus</label>
      </div>
    </div>
    
    <!-- Single Document Selector -->
    <div id="singleComparisonContainer" class="comparison-selector enhanced-selector mb-3">
      <div class="selector-header form-select mb-2">
        <div class="selector-placeholder">Select a comparison document...</div>
        <div class="selector-selected-item" style="display: none;"></div>
        <div class="selector-controls">
          <button type="button" class="btn btn-sm btn-outline-secondary selector-clear" title="Clear selection">×</button>
          <span class="selector-arrow">▼</span>
        </div>
      </div>
      <div class="selector-dropdown" style="display: none;">
        <div class="selector-search p-2">
          <input type="text" class="form-control form-control-sm" placeholder="Search documents (title, author, filename)...">
        </div>
        <div class="selector-options"></div>
      </div>
    </div>
    
    <!-- Multiple Document Selector -->
    <div id="multiComparisonContainer" class="multi-selector-container mb-3" style="display:none;">
      <div class="mb-2">
        <div class="selector-search">
          <input type="text" class="form-control form-control-sm" placeholder="Search documents to add...">
        </div>
      </div>
      <div class="multi-select-area border rounded p-2 mb-2" style="max-height: 200px; overflow-y: auto;">
        <div class="multi-select-options"></div>
      </div>
      <div class="selected-docs mb-2">
        <div class="selected-count mb-1">0 documents selected</div>
        <div class="selected-list border rounded p-2" style="max-height: 150px; overflow-y: auto;"></div>
      </div>
      <div class="d-flex justify-content-between">
        <button type="button" class="btn btn-sm btn-outline-primary select-all-btn">Select All</button>
        <button type="button" class="btn btn-sm btn-outline-secondary clear-all-btn">Clear All</button>
      </div>
    </div>
    
    <!-- Corpus Selection -->
    <div id="corpusComparisonContainer" style="display:none;">
      <div class="alert alert-info">
        <p>The query document will be compared against the entire corpus.</p>
        <p><strong>Total documents in corpus:</strong> <span class="corpus-doc-count">${documents.length}</span></p>
      </div>
    </div>
    
    <div class="comparison-doc-info mt-2" id="comparisonDocInfo"></div>
  `;
  
  // Add hidden select element for backward compatibility
  const hiddenSelect = document.createElement('select');
  hiddenSelect.id = 'comparisonDocumentSelector';
  hiddenSelect.className = 'form-select d-none';
  hiddenSelect.innerHTML = '<option value="">Select a document...</option>';
  container.appendChild(hiddenSelect);
  
  // Populate options for single selector
  const singleOptionsContainer = container.querySelector('#singleComparisonContainer .selector-options');
  populateOptions(singleOptionsContainer, documents);
  
  // Populate options for multi selector
  const multiOptionsContainer = container.querySelector('.multi-select-options');
  populateMultiOptions(multiOptionsContainer, documents);
  
  // Set up event listeners
  setupComparisonSelectorEvents(container, documents, hiddenSelect);
}

// Helper function to populate a selector with documents
function populateSelector(selectElement, documents) {
  if (!selectElement) return;
  
  // Keep the first option (placeholder)
  while (selectElement.options.length > 1) {
    selectElement.remove(1);
  }
  
  // Add options for each document
  documents.forEach(doc => {
    const option = document.createElement('option');
    option.value = doc.id || doc.filename;
    option.setAttribute('data-title', doc.title || '');
    option.setAttribute('data-filename', doc.filename || '');
    
    // Determine display name from metadata if available
    const bibTitle = doc.metadata?.bib_metadata?.titles && 
                   doc.metadata.bib_metadata.titles.length > 0 ? 
                   doc.metadata.bib_metadata.titles[0].text : null;
    option.textContent = bibTitle || doc.title || doc.filename;
    
    selectElement.appendChild(option);
  });
}





function populateOptions(container, documents) {
  container.innerHTML = '';
  
  // Sort documents by author, then title, then date
  const sortedDocs = [...documents].sort((a, b) => {
    // Extract author information
    const authorA = a.author || 
                   a.metadata?.author || 
                   (a.metadata?.bib_metadata?.authors && 
                    a.metadata.bib_metadata.authors.length > 0 ? 
                    a.metadata.bib_metadata.authors[0].name : "");
    
    const authorB = b.author || 
                   b.metadata?.author || 
                   (b.metadata?.bib_metadata?.authors && 
                    b.metadata.bib_metadata.authors.length > 0 ? 
                    b.metadata.bib_metadata.authors[0].name : "");
    
    // If authors are different, sort by author
    if (authorA !== authorB) {
      return authorA.localeCompare(authorB);
    }
    
    // Extract title information
    const titleA = a.bibTitle || a.title || a.filename || '';
    const titleB = b.bibTitle || b.title || b.filename || '';
    
    // If authors are the same but titles differ, sort by title
    if (titleA !== titleB) {
      return titleA.localeCompare(titleB);
    }
    
    // Extract date information
    const dateA = a.date || a.metadata?.date || a.metadata?.bib_metadata?.date || "";
    const dateB = b.date || b.metadata?.date || b.metadata?.bib_metadata?.date || "";
    
    // If both author and title are the same, sort by date
    return dateA.localeCompare(dateB);
  });
  
  sortedDocs.forEach(doc => {
    const option = document.createElement('div');
    option.className = 'selector-option';
    option.dataset.docId = doc.id || doc.filename;
    
    // Extract bibliographic title if available
    const bibTitle = doc.bibTitle || 
                    (doc.metadata?.bib_metadata?.titles && 
                     doc.metadata.bib_metadata.titles.length > 0 ? 
                     doc.metadata.bib_metadata.titles[0].text : null);
    
    // Extract other metadata
    const language = doc.language || 
                    doc.metadata?.language || 
                    (doc.metadata?.bib_metadata?.languages && 
                     doc.metadata.bib_metadata.languages.length > 0 ? 
                     doc.metadata.bib_metadata.languages[0].text : "");
    
    const author = doc.author || 
                  doc.metadata?.author || 
                  (doc.metadata?.bib_metadata?.authors && 
                   doc.metadata.bib_metadata.authors.length > 0 ? 
                   doc.metadata.bib_metadata.authors[0].name : "");
    
    const date = doc.date || 
                doc.metadata?.date || 
                doc.metadata?.bib_metadata?.date || "";
    
    // Create display title
    const displayTitle = bibTitle || doc.title || doc.filename;
    
    // Set the HTML content with all metadata
    option.innerHTML = `
      <div class="option-title">${displayTitle}</div>
      <div class="option-metadata">
        ${author ? `<span class="option-author">${author}</span>` : ''}
        ${date ? `<span class="option-date">${date}</span>` : ''}
        ${language ? `<span class="option-language badge bg-secondary">${language}</span>` : ''}
        <span class="option-filename text-muted">${doc.filename}</span>
      </div>
    `;
    
    // Store metadata as data attributes for searching
    option.dataset.title = displayTitle || '';
    option.dataset.author = author || '';
    option.dataset.filename = doc.filename || '';
    option.dataset.language = language || '';
    option.dataset.date = date || '';
    
    container.appendChild(option);
  });
}

function populateMultiOptions(container, documents) {
  container.innerHTML = '';
  
  // Sort documents by title/filename
  const sortedDocs = [...documents].sort((a, b, c) => {
    const titleA = a.title || a.filename || '';
    const titleB = b.title || b.filename || '';
    return titleA.localeCompare(titleB);
  });
  
  sortedDocs.forEach(doc => {
    const option = document.createElement('div');
    option.className = 'multi-select-option';
    option.dataset.docId = doc.id || doc.filename;
    
    // Extract bibliographic title if available
    const bibTitle = doc.metadata?.bib_metadata?.titles && 
                    doc.metadata.bib_metadata.titles.length > 0 ? 
                    doc.metadata.bib_metadata.titles[0].text : null;
    
    // Extract author
    const author = doc.metadata?.author || 
                  (doc.metadata?.bib_metadata?.authors && 
                   doc.metadata.bib_metadata.authors.length > 0 ? 
                   doc.metadata.bib_metadata.authors[0].name : "");
    
    // Create display title
    const displayTitle = bibTitle || doc.title || doc.filename;
    
    // Set HTML content with checkbox
    option.innerHTML = `
      <div class="form-check">
        <input class="form-check-input" type="checkbox" value="${doc.id || doc.filename}" id="doc-${doc.id || doc.filename}">
        <label class="form-check-label" for="doc-${doc.id || doc.filename}">
          <div class="fw-bold">${displayTitle}</div>
          ${author ? `<div class="small text-muted">by ${author}</div>` : ''}
          <div class="small text-muted">${doc.filename}</div>
        </label>
      </div>
    `;
    
    // Add all metadata as data attributes for searching
    option.dataset.title = displayTitle;
    option.dataset.author = author;
    option.dataset.filename = doc.filename;
    
    container.appendChild(option);
  });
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

// Use the updateDocumentMetadata function from index.js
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

function checkDocumentStructure(documents) {
  console.log("Total documents:", documents.length);
  
  if (documents.length > 0) {
    const firstDoc = documents[0];
    console.log("First document:", firstDoc);
    console.log("Document properties:", Object.keys(firstDoc));
    console.log("Has 'metadata':", 'metadata' in firstDoc);
    console.log("Has 'title':", 'title' in firstDoc);
    console.log("Has 'filename':", 'filename' in firstDoc);
    
    if (firstDoc.metadata) {
      console.log("Metadata properties:", Object.keys(firstDoc.metadata));
      console.log("Has 'author':", 'author' in firstDoc.metadata);
      console.log("Has 'bib_metadata':", 'bib_metadata' in firstDoc.metadata);
      
      if (firstDoc.metadata.bib_metadata) {
        console.log("Bib metadata properties:", Object.keys(firstDoc.metadata.bib_metadata));
        console.log("Has 'titles':", 'titles' in firstDoc.metadata.bib_metadata);
        console.log("Has 'authors':", 'authors' in firstDoc.metadata.bib_metadata);
      }
    }
  }
}

function setupSourceSelectorEvents(container, documents, hiddenSelect) {
  const header = container.querySelector('.selector-header');
  const dropdown = container.querySelector('.selector-dropdown');
  const searchInput = container.querySelector('.selector-search input');
  const clearButton = container.querySelector('.selector-clear');
  
  // Toggle dropdown
  header.addEventListener('click', (e) => {
    if (e.target.closest('.selector-clear')) return;
    
    const isOpen = dropdown.style.display !== 'none';
    dropdown.style.display = isOpen ? 'none' : 'block';
    
    if (!isOpen) {
      searchInput.focus();
      positionDropdown(dropdown, header, 'standard');
    }
  });
  
  // Clear selection
  clearButton.addEventListener('click', (e) => {
    e.stopPropagation();
    
    // Clear display
    container.querySelector('.selector-placeholder').style.display = 'block';
    container.querySelector('.selector-selected-item').style.display = 'none';
    
    // Clear hidden select
    if (hiddenSelect) {
      hiddenSelect.value = '';
      hiddenSelect.dispatchEvent(new Event('change'));
    }
    
    // Dispatch event
    document.dispatchEvent(new CustomEvent('source-document-selected', {
      detail: null
    }));
  });
  
  // Document selection
  container.addEventListener('click', (e) => {
    const option = e.target.closest('.selector-option');
    if (!option) return;
    
    const docId = option.dataset.docId;
    const doc = documents.find(d => (d.id || d.filename) === docId);
    
    if (!doc) return;
    
    // Update display
    const selectedItem = container.querySelector('.selector-selected-item');
    const placeholder = container.querySelector('.selector-placeholder');
    selectedItem.textContent = doc.title || doc.filename;
    selectedItem.style.display = 'block';
    placeholder.style.display = 'none';
    
    // Close dropdown
    dropdown.style.display = 'none';
    
    // Update hidden select
    if (hiddenSelect) {
      hiddenSelect.value = docId;
      hiddenSelect.dispatchEvent(new Event('change'));
    }
    
    // Dispatch event
    document.dispatchEvent(new CustomEvent('source-document-selected', {
      detail: {
        id: docId,
        title: doc.title || doc.filename,
        filename: doc.filename
      }
    }));
    
    // Fetch and update metadata display
    fetchDocumentMetadata(docId).then(metadata => {
      updateDocumentMetadata(metadata, 'source');
    });
  });
  
  // Search functionality
  searchInput.addEventListener('input', () => {
    const searchText = searchInput.value.toLowerCase().trim();
    filterOptions(container.querySelector('.selector-options'), searchText);
  });
  
  // Close dropdown when clicking outside
  document.addEventListener('click', (e) => {
    if (!container.contains(e.target)) {
      dropdown.style.display = 'none';
    }
  });
}

function setupComparisonSelectorEvents(container, documents, hiddenSelect) {
  // Single document selector events
  setupSingleComparisonEvents(container, documents, hiddenSelect);
  
  // Multi-document selector events
  setupMultiComparisonEvents(container, documents, hiddenSelect);
  
  // Set up radio button toggling
  const radioButtons = container.querySelectorAll('input[name="comparisonType"]');
  radioButtons.forEach(radio => {
    radio.addEventListener('change', function() {
      const comparisonType = this.value;
      
      // Toggle visibility of different containers
      document.getElementById('singleComparisonContainer').style.display = 
        comparisonType === 'single' ? 'block' : 'none';
      
      document.getElementById('multiComparisonContainer').style.display = 
        comparisonType === 'multi' ? 'block' : 'none';
      
      document.getElementById('corpusComparisonContainer').style.display = 
        comparisonType === 'corpus' ? 'block' : 'none';
      
      // Update the selection based on type
      updateComparisonSelection(comparisonType, documents, hiddenSelect, container);
    });
  });
}

function setupSingleComparisonEvents(container, documents, hiddenSelect) {
  const singleContainer = document.getElementById('singleComparisonContainer');
  const header = singleContainer.querySelector('.selector-header');
  const dropdown = singleContainer.querySelector('.selector-dropdown');
  const searchInput = singleContainer.querySelector('.selector-search input');
  const clearButton = singleContainer.querySelector('.selector-clear');
  
  // Toggle dropdown
  header.addEventListener('click', (e) => {
    if (e.target.closest('.selector-clear')) return;
    
    const isOpen = dropdown.style.display !== 'none';
    dropdown.style.display = isOpen ? 'none' : 'block';
    
    if (!isOpen) {
      searchInput.focus();
      positionDropdown(dropdown, header, 'standard');
    }
  });
  
  // Clear selection
  clearButton.addEventListener('click', (e) => {
    e.stopPropagation();
    
    // Clear display
    singleContainer.querySelector('.selector-placeholder').style.display = 'block';
    singleContainer.querySelector('.selector-selected-item').style.display = 'none';
    
    // Clear hidden select
    if (hiddenSelect) {
      hiddenSelect.value = '';
      hiddenSelect.dispatchEvent(new Event('change'));
    }
    
    // Dispatch event
    document.dispatchEvent(new CustomEvent('comparison-document-selected', {
      detail: null
    }));
  });
  
  // Document selection
  singleContainer.addEventListener('click', (e) => {
    const option = e.target.closest('.selector-option');
    if (!option) return;
    
    const docId = option.dataset.docId;
    const doc = documents.find(d => (d.id || d.filename) === docId);
    
    if (!doc) return;
    
    // Update display
    const selectedItem = singleContainer.querySelector('.selector-selected-item');
    const placeholder = singleContainer.querySelector('.selector-placeholder');
    selectedItem.textContent = doc.title || doc.filename;
    selectedItem.style.display = 'block';
    placeholder.style.display = 'none';
    
    // Close dropdown
    dropdown.style.display = 'none';
    
    // Update hidden select
    if (hiddenSelect) {
      hiddenSelect.value = docId;
      hiddenSelect.dispatchEvent(new Event('change'));
    }
    
    // Dispatch event
    document.dispatchEvent(new CustomEvent('comparison-document-selected', {
      detail: {
        id: docId,
        title: doc.title || doc.filename,
        filename: doc.filename,
        type: 'single'
      }
    }));
    
    // Fetch and update metadata display
    fetchDocumentMetadata(docId).then(metadata => {
      updateDocumentMetadata(metadata, 'comparison');
    });
  });
  
  // Search functionality
  searchInput.addEventListener('input', () => {
    const searchText = searchInput.value.toLowerCase().trim();
    filterOptions(singleContainer.querySelector('.selector-options'), searchText);
  });
}

function setupMultiComparisonEvents(container, documents, hiddenSelect) {
  const multiContainer = document.getElementById('multiComparisonContainer');
  const searchInput = multiContainer.querySelector('.selector-search input');
  const selectAllBtn = multiContainer.querySelector('.select-all-btn');
  const clearAllBtn = multiContainer.querySelector('.clear-all-btn');
  const optionsContainer = multiContainer.querySelector('.multi-select-options');
  const selectedList = multiContainer.querySelector('.selected-list');
  const selectedCount = multiContainer.querySelector('.selected-count');
  
  // Keep track of selected documents
  let selectedDocs = [];
  
  // Search functionality
  searchInput.addEventListener('input', () => {
    const searchText = searchInput.value.toLowerCase().trim();
    filterMultiOptions(optionsContainer, searchText);
  });
  
  // Handle checkbox changes
  optionsContainer.addEventListener('change', (e) => {
    if (e.target.type === 'checkbox') {
      const checkbox = e.target;
      const docId = checkbox.value;
      const doc = documents.find(d => (d.id || d.filename) === docId);
      
      if (checkbox.checked) {
        // Add to selected
        if (doc && !selectedDocs.some(d => d.id === docId)) {
          selectedDocs.push({
            id: docId,
            title: doc.title || doc.filename,
            filename: doc.filename
          });
        }
      } else {
        // Remove from selected
        selectedDocs = selectedDocs.filter(d => d.id !== docId);
      }
      
      // Update UI
      updateSelectedDocsList();
      
      // Dispatch event
      document.dispatchEvent(new CustomEvent('comparison-document-selected', {
        detail: {
          ids: selectedDocs.map(d => d.id),
          type: 'multi',
          documents: selectedDocs
        }
      }));
    }
  });
  
  // Select All button
  selectAllBtn.addEventListener('click', () => {
    const checkboxes = optionsContainer.querySelectorAll('input[type="checkbox"]:not(:checked)');
    checkboxes.forEach(checkbox => {
      checkbox.checked = true;
      const docId = checkbox.value;
      const doc = documents.find(d => (d.id || d.filename) === docId);
      
      if (doc && !selectedDocs.some(d => d.id === docId)) {
        selectedDocs.push({
          id: docId,
          title: doc.title || doc.filename,
          filename: doc.filename
        });
      }
    });
    
    // Update UI
    updateSelectedDocsList();
    
    // Dispatch event
    document.dispatchEvent(new CustomEvent('comparison-document-selected', {
      detail: {
        ids: selectedDocs.map(d => d.id),
        type: 'multi',
        documents: selectedDocs
      }
    }));
  });
  
  // Clear All button
  clearAllBtn.addEventListener('click', () => {
    const checkboxes = optionsContainer.querySelectorAll('input[type="checkbox"]:checked');
    checkboxes.forEach(checkbox => {
      checkbox.checked = false;
    });
    
    // Clear selected docs
    selectedDocs = [];
    
    // Update UI
    updateSelectedDocsList();
    
    // Dispatch event
    document.dispatchEvent(new CustomEvent('comparison-document-selected', {
      detail: {
        ids: [],
        type: 'multi',
        documents: []
      }
    }));
  });
  
  // Function to update the selected documents list
  function updateSelectedDocsList() {
    // Update count
    selectedCount.textContent = `${selectedDocs.length} documents selected`;
    
    // Update list
    if (selectedDocs.length === 0) {
      selectedList.innerHTML = '<div class="text-muted">No documents selected</div>';
    } else {
      selectedList.innerHTML = selectedDocs.map(doc => `
        <div class="selected-doc-item d-flex justify-content-between align-items-center mb-1">
          <span>${doc.title || doc.filename}</span>
          <button type="button" class="btn btn-sm btn-link text-danger remove-doc" data-doc-id="${doc.id}">
            &times;
          </button>
        </div>
      `).join('');
      
      // Add event listeners to remove buttons
      selectedList.querySelectorAll('.remove-doc').forEach(btn => {
        btn.addEventListener('click', () => {
          const docId = btn.dataset.docId;
          // Uncheck corresponding checkbox
          const checkbox = optionsContainer.querySelector(`input[value="${docId}"]`);
          if (checkbox) checkbox.checked = false;
          
          // Remove from selected docs
          selectedDocs = selectedDocs.filter(d => d.id !== docId);
          
          // Update UI
          updateSelectedDocsList();
          
          // Dispatch event
          document.dispatchEvent(new CustomEvent('comparison-document-selected', {
            detail: {
              ids: selectedDocs.map(d => d.id),
              type: 'multi',
              documents: selectedDocs
            }
          }));
        });
      });
    }
  }
}

function updateComparisonSelection(comparisonType, documents, hiddenSelect) {
  // Get the appropriate containers based on type
  const singleContainer = document.getElementById('singleComparisonContainer');
  const multiContainer = document.getElementById('multiComparisonContainer');
  const corpusContainer = document.getElementById('corpusComparisonContainer');
  
  if (comparisonType === 'single') {
    // Get selected document from single selector
    const selectedItem = singleContainer.querySelector('.selector-selected-item');
    if (selectedItem && selectedItem.style.display !== 'none') {
      const docId = hiddenSelect.value;
      if (docId) {
        const doc = documents.find(d => (d.id || d.filename) === docId);
        
        // Dispatch event
        document.dispatchEvent(new CustomEvent('comparison-document-selected', {
          detail: {
            id: docId,
            title: doc?.title || doc?.filename || docId,
            filename: doc?.filename || docId,
            type: 'single'
          }
        }));
      }
    } else {
      // Nothing selected
      document.dispatchEvent(new CustomEvent('comparison-document-selected', {
        detail: null
      }));
    }
  } 
  else if (comparisonType === 'multi') {
    // Get selected documents from checkboxes
    const checkboxes = multiContainer.querySelectorAll('input[type="checkbox"]:checked');
    const selectedIds = Array.from(checkboxes).map(cb => cb.value);
    
    if (selectedIds.length > 0) {
      const selectedDocs = selectedIds.map(id => {
        const doc = documents.find(d => (d.id || d.filename) === id);
        return {
          id: id,
          title: doc?.title || doc?.filename || id,
          filename: doc?.filename || id
        };
      });
      
      // Dispatch event
      document.dispatchEvent(new CustomEvent('comparison-document-selected', {
        detail: {
          ids: selectedIds,
          type: 'multi',
          documents: selectedDocs
        }
      }));
    } else {
      // Nothing selected
      document.dispatchEvent(new CustomEvent('comparison-document-selected', {
        detail: {
          ids: [],
          type: 'multi',
          documents: []
        }
      }));
    }
  }
  else if (comparisonType === 'corpus') {
    // Dispatch event for corpus selection
    document.dispatchEvent(new CustomEvent('comparison-document-selected', {
      detail: {
        id: '__CORPUS__',
        type: 'corpus',
        title: 'Entire Corpus'
      }
    }));
    
    // Update the document info to show corpus info
    const docInfo = document.getElementById('comparisonDocInfo');
    if (docInfo) {
      docInfo.innerHTML = `
        <div class="alert alert-info">
          <strong>Corpus Selected</strong>
          <div class="mt-2">
            <p><strong>Documents in corpus:</strong> ${documents.length}</p>
          </div>
        </div>
      `;
    }
  }
}

// Filter options based on search text
function filterOptions(container, searchText) {
  if (!searchText) {
    // Show all
    container.querySelectorAll('.selector-option').forEach(option => {
      option.style.display = '';
    });
    return;
  }
  
  let matchCount = 0;
  
  // Check each option
  container.querySelectorAll('.selector-option').forEach(option => {
    // Get all metadata from data attributes
    const title = option.dataset.title?.toLowerCase() || '';
    const author = option.dataset.author?.toLowerCase() || '';
    const filename = option.dataset.filename?.toLowerCase() || '';
    const language = option.dataset.language?.toLowerCase() || '';
    const date = option.dataset.date?.toLowerCase() || '';
    
    // Also check visible text content as a fallback
    const textContent = option.textContent.toLowerCase();
    
    // Determine if option matches search
    const match = 
      title.includes(searchText) ||
      author.includes(searchText) ||
      filename.includes(searchText) ||
      language.includes(searchText) ||
      date.includes(searchText) ||
      textContent.includes(searchText);
    
    // Show/hide based on match
    option.style.display = match ? '' : 'none';
    
    if (match) matchCount++;
  });
  
  // Add "no results" message if needed
  if (matchCount === 0) {
    let noResults = container.querySelector('.no-results');
    if (!noResults) {
      noResults = document.createElement('div');
      noResults.className = 'no-results p-2 text-center text-muted';
      container.appendChild(noResults);
    }
    noResults.textContent = 'No matching documents found';
  } else {
    // Remove "no results" message if it exists
    const existingNoResults = container.querySelector('.no-results');
    if (existingNoResults) {
      container.removeChild(existingNoResults);
    }
  }
}

// Filter multi-select options (continued)
function filterMultiOptions(container, searchText) {
  if (!searchText) {
    // Show all
    container.querySelectorAll('.multi-select-option').forEach(option => {
      option.style.display = '';
    });
    return;
  }
  
  let matchCount = 0;
  
  // Check each option
  container.querySelectorAll('.multi-select-option').forEach(option => {
    // Check all data attributes
    const title = option.dataset.title?.toLowerCase() || '';
    const author = option.dataset.author?.toLowerCase() || '';
    const filename = option.dataset.filename?.toLowerCase() || '';
    
    // Also check visible text content as fallback
    const textContent = option.textContent.toLowerCase();
    
    // Determine if option matches search
    const match = 
      title.includes(searchText) ||
      author.includes(searchText) ||
      filename.includes(searchText) ||
      textContent.includes(searchText);
    
    // Show/hide based on match
    option.style.display = match ? '' : 'none';
    
    if (match) matchCount++;
  });
  
  // Add no results message if needed
  if (matchCount === 0) {
    const noResults = document.createElement('div');
    noResults.className = 'no-results p-2 text-center text-muted';
    noResults.textContent = 'No matching documents found';
    
    // Remove existing no-results message
    const existingNoResults = container.querySelector('.no-results');
    if (existingNoResults) {
      container.removeChild(existingNoResults);
    }
    
    container.appendChild(noResults);
  } else {
    // Remove no-results message if it exists
    const existingNoResults = container.querySelector('.no-results');
    if (existingNoResults) {
      container.removeChild(existingNoResults);
    }
  }
}

function setSelectedDocument(container, doc) {
  const selectedItem = container.querySelector('.selector-selected-item');
  const placeholder = container.querySelector('.selector-placeholder');
  
  // Extract bibliographic title
  const bibTitle = doc.metadata?.bib_metadata?.titles && 
                  doc.metadata.bib_metadata.titles.length > 0 ? 
                  doc.metadata.bib_metadata.titles[0].text : null;
  
  // Extract author
  const author = doc.metadata?.author || 
                (doc.metadata?.bib_metadata?.authors && 
                 doc.metadata.bib_metadata.authors.length > 0 ? 
                 doc.metadata.bib_metadata.authors[0].name : "");
  
  // Create display title
  const displayTitle = bibTitle || doc.title || doc.filename;
  
  // Update the selected item
  if (author) {
    selectedItem.innerHTML = `<strong>${displayTitle}</strong> <span class="text-muted">by ${author}</span>`;
  } else {
    selectedItem.textContent = displayTitle;
  }
  
  selectedItem.style.display = 'block';
  placeholder.style.display = 'none';
}

// Position dropdown relative to header
function positionDropdown(dropdown, header, context = 'standard') {
  // Get header dimensions and position
  const headerRect = header.getBoundingClientRect();
  
  // Calculate viewport dimensions
  const viewportHeight = window.innerHeight;
  const viewportWidth = window.innerWidth;
  
  // Set width to match header
  dropdown.style.width = `${headerRect.width}px`;
  
  // Determine position based on context
  if (context === 'standard') {
    // Standard dropdown below the header
    // Calculate space below header
    const spaceBelow = viewportHeight - headerRect.bottom;
    
    // Set max height based on available space (min 200px, max 400px)
    dropdown.style.maxHeight = `${Math.max(200, Math.min(400, spaceBelow - 20))}px`;
    
    // Position directly below header
    dropdown.style.position = 'absolute';
    dropdown.style.top = `${headerRect.height}px`;
    dropdown.style.left = '0';
    
    // If dropdown would be cut off, position it above
    if (spaceBelow < 200 && headerRect.top > 250) {
      dropdown.style.top = 'auto';
      dropdown.style.bottom = `${headerRect.height}px`;
    }
  } 
  else if (context === 'multi-comparison') {
    // Special case for multi-comparison dropdown
    // We'll position this one in the center, above the "Run Text Matching" button
    
    // Get the "Run Text Matching" button
    const runButton = document.getElementById('runMatch');
    let targetPosition;
    
    if (runButton) {
      // Position above the run button
      const runButtonRect = runButton.getBoundingClientRect();
      targetPosition = {
        top: runButtonRect.top - 20, // 20px above the button
        left: runButtonRect.left + (runButtonRect.width / 2) - (headerRect.width / 2)
      };
    } else {
      // Fallback: position in center of viewport
      targetPosition = {
        top: viewportHeight / 2 - 200,
        left: viewportWidth / 2 - (headerRect.width / 2)
      };
    }
    
    // Make sure it stays on screen
    targetPosition.left = Math.max(20, Math.min(targetPosition.left, viewportWidth - headerRect.width - 20));
    
    // Position the dropdown with fixed position for center-screen appearance
    dropdown.style.position = 'fixed';
    dropdown.style.top = `${targetPosition.top}px`;
    dropdown.style.left = `${targetPosition.left}px`;
    dropdown.style.maxHeight = '400px'; // Allow more space for this modal
    
    // Add a slight shadow to make it stand out
    dropdown.style.boxShadow = '0 4px 12px rgba(0,0,0,0.15)';
    dropdown.style.zIndex = '1050';
  }
  
  // Ensure dropdown is visible
  dropdown.style.display = 'block';
}

// Add CSS styles for enhanced selectors
function addEnhancedSelectorStyles() {
  // Check if styles already exist
  if (document.getElementById('enhanced-selector-styles')) {
    return;
  }
  
  const styleElement = document.createElement('style');
  styleElement.id = 'enhanced-selector-styles';
  styleElement.textContent = `
    .enhanced-selector {
      position: relative;
    }
    
    .selector-header {
      display: flex;
      justify-content: space-between;
      align-items: center;
      cursor: pointer;
      user-select: none;
      padding: 0.375rem 0.75rem;
      border: 1px solid #ced4da;
      border-radius: 0.25rem;
      background-color: white;
    }
    
    .selector-controls {
      display: flex;
      align-items: center;
    }
    
    .selector-dropdown {
      position: absolute;
      z-index: 1000;
      background: white;
      border: 1px solid #ced4da;
      border-radius: 0.25rem;
      overflow-y: auto;
      box-shadow: 0 2px 5px rgba(0,0,0,0.2);
    }
    
    .selector-options {
      max-height: 300px;
      overflow-y: auto;
    }
    
    .selector-option, .multi-select-option {
      padding: 8px 12px;
      cursor: pointer;
      border-bottom: 1px solid #f0f0f0;
    }
    
    .selector-option:hover, .multi-select-option:hover {
      background-color: #f8f9fa;
    }
    
    .selector-option .option-title {
      font-weight: bold;
      margin-bottom: 4px;
    }
    
    .selector-option .option-metadata {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      font-size: 0.85rem;
    }
    
    .option-author {
      font-style: italic;
    }
    
    .option-date {
      color: #6c757d;
    }
    
    .option-filename {
      font-family: monospace;
      font-size: 0.8rem;
    }
    
    .selected-doc-item {
      padding: 4px 8px;
      border-bottom: 1px solid #eee;
    }
    
    .selected-doc-item:last-child {
      border-bottom: none;
    }
    
    .no-results {
      padding: 12px;
      color: #6c757d;
      text-align: center;
      font-style: italic;
    }

    .selector-option {
      padding: 10px 12px;
      cursor: pointer;
      border-bottom: 1px solid #f0f0f0;
      transition: background-color 0.2s;
    }

    .selector-option:hover {
      background-color: #f8f9fa;
    }

    .selector-option .option-title {
      font-weight: bold;
      margin-bottom: 4px;
      font-size: 1rem;
    }

    .selector-option .option-metadata {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      font-size: 0.85rem;
      color: #6c757d;
    }

    .option-author {
      font-style: italic;
    }

    .option-date {
      color: #6c757d;
    }

    .option-filename {
      font-family: monospace;
      font-size: 0.8rem;
      opacity: 0.7;
    }

    .option-language {
      font-size: 0.7rem;
      padding: 0.2em 0.5em;
    }

    .selector-dropdown {
      position: absolute;
      z-index: 1000;
      background: white;
      border: 1px solid #ced4da;
      border-radius: 0.25rem;
      overflow-y: auto;
      box-shadow: 0 2px 5px rgba(0,0,0,0.2);
      width: 100%;
    }

    .multi-comparison-dropdown {
      position: fixed;
      z-index: 1050;
      background: white;
      border: 1px solid #ced4da;
      border-radius: 0.25rem;
      overflow-y: auto;
      box-shadow: 0 4px 12px rgba(0,0,0,0.15);
      width: 400px;
      max-width: 90vw;
    }
  `;
  
  document.head.appendChild(styleElement);
}
  
// Export functions and variables for other modules to use
export {
  documents,
  registerFeature
};

// Function to register the feature
function registerFeature() {
  console.log("Registering enhancedDocumentSelectors feature");
  
  // Add CSS styles
  addEnhancedSelectorStyles();
  
  if (typeof window !== 'undefined') {
    if (!window.FEATURES) {
      window.FEATURES = {};
    }
    window.FEATURES.enhancedDocumentSelectors = initializeEnhancedDocumentSelectors;
    console.log("Successfully registered enhancedDocumentSelectors with window.FEATURES");
    return true;
  }
  
  console.warn("FEATURES object not available - feature not registered");
  return false;
}

// Call registration immediately
registerFeature();

// Call initialization on load
window.addEventListener('DOMContentLoaded', () => {
  console.log("DOM loaded, initializing enhanced document selectors");
  // Add a slight delay to ensure DOM elements are ready
  setTimeout(initializeEnhancedDocumentSelectors, 500);
});