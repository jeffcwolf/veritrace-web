/**
 * Passage Translation Feature
 * Provides translation for passages in match results
 */

import { CONFIG, FEATURES } from '../config.js';

console.log("passage-translation.js loaded");

// Use configuration from CONFIG
const TRANSLATION_CONFIG = CONFIG.TRANSLATION;

// Initialize the translation feature
async function initializeTranslationFeature() {
  console.log("Initializing translation feature");
  
  // // Try to load franc library for client-side language detection
  // try {
  //   await loadFrancLibrary();
  //   console.log("Franc library loaded for language detection");
  // } catch (error) {
  //   console.warn("Could not load franc library:", error);
  // }
  
  // Add translation icon library if needed
  if (!document.querySelector('link[href*="bootstrap-icons"]')) {
    const iconLink = document.createElement('link');
    iconLink.rel = 'stylesheet';
    iconLink.href = 'https://cdn.jsdelivr.net/npm/bootstrap-icons@1.8.1/font/bootstrap-icons.css';
    document.head.appendChild(iconLink);
  }
  
  // Add mutation observer to add translation buttons to new passages
  const observer = new MutationObserver((mutations) => {
    // Check if any mutations added new passage content
    const shouldAddButtons = mutations.some(mutation => 
      mutation.type === 'childList' && 
      (mutation.target.querySelector && mutation.target.querySelector('.passage-content'))
    );
    
    if (shouldAddButtons) {
      addTranslationButtons();
    }
  });
  
  // Observe changes to the match details content
  const matchDetailsContent = document.getElementById('matchDetailsContent');
  if (matchDetailsContent) {
    observer.observe(matchDetailsContent, { childList: true, subtree: true });
  }
  
  // Add translation buttons to any existing passages
  addTranslationButtons();
}

// Register function with FEATURES object
// Use setTimeout to ensure FEATURES is available
setTimeout(() => {
  console.log("Registering passageTranslation with FEATURES");
  if (FEATURES) {
      FEATURES.passageTranslation = initializeTranslationFeature;
      console.log("Successfully registered passageTranslation");
  } else {
      console.error("FEATURES object not available for registration");
  }
}, 0);
  
// Add translation buttons to all passages in match details
function addTranslationButtons() {
  // Find all passage content elements
  const passageElements = document.querySelectorAll('.passage-content');
  
  passageElements.forEach((element, index) => {
    // Skip if translation button is already present
    if (element.querySelector('.translation-btn')) return;
    
    // Create translation button
    const translateBtn = document.createElement('button');
    translateBtn.className = 'btn btn-sm btn-outline-secondary translation-btn';
    translateBtn.innerHTML = '<i class="bi bi-translate"></i> Translate';
    translateBtn.title = 'Translate this passage';
    translateBtn.dataset.passageIndex = index;
    
    // Add button to passage container
    const buttonContainer = document.createElement('div');
    buttonContainer.className = 'translation-controls mt-2 text-end';
    buttonContainer.appendChild(translateBtn);
    element.appendChild(buttonContainer);
    
    // Add click event listener - pass the button itself as the sourceElement
    translateBtn.addEventListener('click', (e) => {
      const passageText = element.textContent.trim();
      // Pass the button element as the source
      showTranslationModal(passageText, translateBtn);
    });
  });
}
  
// Create and display the translation modal
function showTranslationModal(text, sourceElement) {
  // Check if modal already exists
  let translationModal = document.getElementById('translationModal');
  
  if (!translationModal) {
    // Create modal element and setup as before
    translationModal = document.createElement('div');
    translationModal.id = 'translationModal';
    translationModal.className = 'translation-modal';
    
    // Set modal HTML with proper source-text container
    translationModal.innerHTML = `
      <div class="translation-modal-content">
        <div class="translation-modal-header">
          <h5>Passage Translation</h5>
          <button type="button" class="btn-close" aria-label="Close"></button>
        </div>
        <div class="translation-modal-body">
          <div class="source-language-container mb-3">
            <label for="sourceLanguage" class="form-label">Source Language:</label>
            <select id="sourceLanguage" class="form-select form-select-sm">
              <option value="auto">Auto-detect</option>
              ${TRANSLATION_CONFIG.languages.map(lang => 
                `<option value="${lang.code}">${lang.name}</option>`
              ).join('')}
            </select>
          </div>
          
          <div class="source-text-container mb-3">
            <label class="form-label">Original Text:</label>
            <div class="source-text p-2 border rounded"></div>
          </div>
          
          <div class="target-language-container mb-3">
            <label for="targetLanguage" class="form-label">Translate to:</label>
            <select id="targetLanguage" class="form-select form-select-sm">
              ${TRANSLATION_CONFIG.languages.map(lang => 
                `<option value="${lang.code}" ${lang.code === TRANSLATION_CONFIG.defaultTargetLanguage ? 'selected' : ''}>${lang.name}</option>`
              ).join('')}
            </select>
          </div>
          
          <div class="translated-text-container">
            <label class="form-label">Translation:</label>
            <div class="translation-loading" style="display: none;">
              <div class="spinner-border spinner-border-sm text-secondary" role="status">
                <span class="visually-hidden">Loading...</span>
              </div>
              <span class="ms-2">Translating...</span>
            </div>
            <div class="translated-text p-2 border rounded"></div>
          </div>
          
          <div class="translation-error alert alert-danger mt-3" style="display: none;"></div>
        </div>
        <div class="translation-modal-footer">
          <button type="button" class="btn btn-secondary btn-sm translation-close-btn">Close</button>
          <button type="button" class="btn btn-primary btn-sm translation-translate-btn">Translate</button>
        </div>
      </div>
    `;
    
    // Add modal to document
    document.body.appendChild(translationModal);
    
    // Add event listeners
    const closeButton = translationModal.querySelector('.btn-close');
    const closeBtn = translationModal.querySelector('.translation-close-btn');
    const translateBtn = translationModal.querySelector('.translation-translate-btn');
    const sourceLanguageSelect = translationModal.querySelector('#sourceLanguage');
    const targetLanguageSelect = translationModal.querySelector('#targetLanguage');
    
    // Improved close handler that properly removes modal and event listeners
    const closeModal = () => {
      // Remove the 'show' class first
      translationModal.classList.remove('show');
      
      // Use setTimeout to wait for any animations to complete
      setTimeout(() => {
        // Check if the modal still exists
        if (document.getElementById('translationModal')) {
          // Remove the modal from the DOM entirely
          document.body.removeChild(translationModal);
        }
      }, 300); // Wait for any CSS transitions (adjust time as needed)
    };
    
    // Assign the close handler to buttons
    closeButton.addEventListener('click', closeModal);
    closeBtn.addEventListener('click', closeModal);
    
    // Also close modal when clicking outside of it
    translationModal.addEventListener('click', (e) => {
      if (e.target === translationModal) {
        closeModal();
      }
    });
    
    // Other event listeners as before
    translateBtn.addEventListener('click', () => {
      const sourceLanguage = sourceLanguageSelect.value;
      const targetLanguage = targetLanguageSelect.value;
      const sourceText = translationModal.querySelector('.source-text').textContent;
      
      translatePassage(sourceText, sourceLanguage, targetLanguage);
    });
    
    // Add ESC key handler to close the modal
    document.addEventListener('keydown', function escHandler(e) {
      if (e.key === 'Escape') {
        closeModal();
        // Remove this event listener when modal is closed
        document.removeEventListener('keydown', escHandler);
      }
    });
  }
  
  // Add debugging to check modal elements
  console.log("Modal elements:", {
    modal: translationModal,
    sourceTextElement: translationModal.querySelector('.source-text'),
    translatedTextElement: translationModal.querySelector('.translated-text'),
    errorElement: translationModal.querySelector('.translation-error')
  });
  
  // Set the source text
  const sourceTextElement = translationModal.querySelector('.source-text');
  
  // Add null check to prevent errors
  if (!sourceTextElement) {
    console.error("Query text element not found in modal");
    // Try to create it if not found
    const sourceTextContainer = translationModal.querySelector('.source-text-container');
    if (sourceTextContainer) {
      const newSourceText = document.createElement('div');
      newSourceText.className = 'source-text p-2 border rounded';
      sourceTextContainer.appendChild(newSourceText);
      sourceTextElement = newSourceText;
    } else {
      console.error("Cannot find or create query text element, aborting");
      return;
    }
  }
  
  // Extract text content without the translation button text
  let cleanText = text;
  if (sourceElement && sourceElement.closest) {
    const parentElement = sourceElement.closest('.passage-content');
    if (parentElement) {
      // Create a clone of the parent element
      const clone = parentElement.cloneNode(true);
      
      // Remove the translation button from the clone
      const buttonToRemove = clone.querySelector('.translation-controls');
      if (buttonToRemove) {
        buttonToRemove.remove();
      }
      
      // Get the clean text content
      cleanText = clone.textContent.trim();
    }
  }
  sourceTextElement.textContent = cleanText;
  
  // Clear any previous translation and error
  const translatedTextElement = translationModal.querySelector('.translated-text');
  if (translatedTextElement) {
    translatedTextElement.textContent = '';
    translatedTextElement.innerHTML = '<p class="text-muted">Click "Translate" to see translation</p>';
  }
  
  const errorElement = translationModal.querySelector('.translation-error');
  if (errorElement) {
    errorElement.style.display = 'none';
    errorElement.textContent = '';
  }
  
  // Position modal relative to source element if provided
  if (sourceElement) {
    positionModalAboveElement(translationModal, sourceElement);
  }
  
  // Show the modal
  translationModal.classList.add('show');
  
  // Attempt to detect language
  detectLanguage(text)
    .then(detectedLang => {
      // Update source language dropdown with detected language
      const sourceLanguageSelect = translationModal.querySelector('#sourceLanguage');
      if (detectedLang && sourceLanguageSelect && sourceLanguageSelect.querySelector(`option[value="${detectedLang}"]`)) {
        sourceLanguageSelect.value = detectedLang;
      }
    })
    .catch(error => {
      console.warn('Language detection failed:', error);
      // Keep auto-detect selected if detection fails
    });
}

// New function to position the modal directly above an element
function positionModalAboveElement(modal, element) {
  // Get the clicked button's position
  const rect = element.getBoundingClientRect();
  const modalContent = modal.querySelector('.translation-modal-content');
  
  // Set initial styles for the modal
  modal.style.position = 'fixed';
  modal.style.zIndex = '1050';
  modal.style.backgroundColor = 'rgba(0,0,0,0.5)';
  modal.style.width = '100%';
  modal.style.height = '100%';
  modal.style.top = '0';
  modal.style.left = '0';
  modal.style.display = 'flex';
  modal.style.justifyContent = 'center';
  modal.style.alignItems = 'center';
  
  // Set styles for the modal content
  modalContent.style.backgroundColor = 'white';
  modalContent.style.borderRadius = '5px';
  modalContent.style.boxShadow = '0 4px 8px rgba(0,0,0,0.2)';
  modalContent.style.width = '500px';
  modalContent.style.maxWidth = '90%';
  modalContent.style.maxHeight = '80vh';
  modalContent.style.overflowY = 'auto';
  modalContent.style.position = 'relative';
  
  // Calculate position above the button
  const modalHeight = 400; // Estimate modal height
  
  // Position modal above the button if there's space
  if (rect.top > modalHeight + 20) {
    // Position above button
    modalContent.style.marginTop = `-${rect.top - modalHeight - 10}px`;
  } else {
    // If not enough space above, position it below
    modalContent.style.marginTop = `${rect.bottom + 10}px`;
  }
  
  // Center horizontally relative to the button
  const leftPosition = Math.max(20, (rect.left + rect.width/2) - 250);
  modalContent.style.marginLeft = `${leftPosition}px`; // 250px is half of modal width
}
  
  // Detect the language of a text
  // Update detectLanguage function to rely solely on API detection
  // Detect the language of a text using the backend API
async function detectLanguage(text) {
  try {
    console.log("Detecting language using backend API");
    
    // Get CSRF token from cookie or meta tag
    const csrfToken = getCsrfToken();
    
    const response = await fetch(`${CONFIG.API_URL}/match/detect-language`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-CSRFToken': csrfToken
      },
      body: JSON.stringify({
        text: text.substring(0, 500) // Limit text length
      }),
      credentials: 'include'
    });
    
    if (!response.ok) {
      throw new Error(`Language detection failed: ${response.status}`);
    }
    
    const data = await response.json();
    console.log("Language detection response:", data);
    
    if (data && data.detected_language) {
      return data.detected_language;
    }
    
    return null;
  } catch (error) {
    console.error('Language detection error:', error);
    return null;
  }
}

// Add a simple language detection fallback
function simpleDetectLanguage(text) {
  // Look for common language patterns
  const patterns = {
    en: /\b(the|and|is|in|to|of|that|this|with|for|on|at|an)\b/i,
    fr: /\b(le|la|les|un|une|des|est|pour|dans|sur|avec|et|que)\b/i,
    de: /\b(der|die|das|ein|eine|zu|mit|und|ist|für|auf|in)\b/i,
    es: /\b(el|la|los|las|un|una|es|para|en|con|por|que)\b/i,
    it: /\b(il|lo|la|un|una|è|per|in|con|su|che)\b/i,
    la: /\b(et|in|ad|est|sunt|cum|non|qui|quod|ut|de)\b/i,
  };
  
  // Count matches for each language
  const counts = {};
  for (const [lang, pattern] of Object.entries(patterns)) {
    const matches = text.match(pattern) || [];
    counts[lang] = matches.length;
  }
  
  // Find the language with the most matches
  let maxCount = 0;
  let detectedLang = 'en'; // Default to English
  
  for (const [lang, count] of Object.entries(counts)) {
    if (count > maxCount) {
      maxCount = count;
      detectedLang = lang;
    }
  }
  
  return detectedLang;
}

// Add a very simple translation fallback
function simpleFallbackTranslation(text, sourceLanguage, targetLanguage) {
  return `[Translation from ${sourceLanguage} to ${targetLanguage}] 
    This is a placeholder translation as the translation service is currently unavailable.
    Original text: ${text.substring(0, 100)}...`;
}

// Translate the passage
// Translate the passage using the backend API
// Translate the passage using the backend API with CSRF token refresh
async function translatePassage(text, sourceLanguage, targetLanguage) {
  // Get UI elements
  const modal = document.getElementById('translationModal');
  const loadingElement = modal.querySelector('.translation-loading');
  const translatedTextElement = modal.querySelector('.translated-text');
  const errorElement = modal.querySelector('.translation-error');
  
  // Show loading, hide errors and previous translations
  loadingElement.style.display = 'flex';
  errorElement.style.display = 'none';
  translatedTextElement.textContent = '';
  
  try {
    console.log(`Translating from ${sourceLanguage} to ${targetLanguage} using backend API`);
    
    // First, get a fresh CSRF token
    let csrfToken = await getFreshCsrfToken();
    
    const response = await fetch(`${CONFIG.API_URL}/match/translate`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-CSRFToken': csrfToken
      },
      body: JSON.stringify({
        text: text,
        source_lang: sourceLanguage,
        target_lang: targetLanguage
      }),
      credentials: 'include'
    });
    
    // If we get a 403 response, the CSRF token might be expired. Try once more with a fresh token.
    if (response.status === 403 || response.status === 400) {
      console.log("CSRF token may be expired, attempting to refresh...");
      
      // Get another fresh token
      csrfToken = await getFreshCsrfToken();
      
      // Retry the request with the new token
      const retryResponse = await fetch(`${CONFIG.API_URL}/match/translate`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-CSRFToken': csrfToken
        },
        body: JSON.stringify({
          text: text,
          source_lang: sourceLanguage,
          target_lang: targetLanguage
        }),
        credentials: 'include'
      });
      
      if (!retryResponse.ok) {
        throw new Error(`Translation failed on retry: ${retryResponse.status}`);
      }
      
      const data = await retryResponse.json();
      
      // Hide loading
      loadingElement.style.display = 'none';
      
      // Show translation
      if (data && data.translated_text) {
        translatedTextElement.textContent = data.translated_text;
      } else {
        throw new Error('No translation returned');
      }
    } else if (!response.ok) {
      throw new Error(`Translation failed: ${response.status}`);
    } else {
      const data = await response.json();
      
      // Hide loading
      loadingElement.style.display = 'none';
      
      // Show translation
      if (data && data.translated_text) {
        translatedTextElement.textContent = data.translated_text;
      } else {
        throw new Error('No translation returned');
      }
    }
  } catch (error) {
    console.error('Translation error:', error);
    
    // Hide loading
    loadingElement.style.display = 'none';
    
    // Show error message
    errorElement.textContent = `Translation failed: ${error.message}. Please try again later.`;
    errorElement.style.display = 'block';
    
    // Show fallback message
    translatedTextElement.innerHTML = '<p class="text-muted">Translation unavailable. Please try again later.</p>';
    
    // Add specific message for CSRF errors
    if (error.message.includes('403') || error.message.includes('CSRF')) {
      errorElement.innerHTML += '<p>Your session may have expired. Try refreshing the page.</p>';
    }
    
    // Suggest alternate translation service
    translatedTextElement.innerHTML += `
      <div class="mt-3">
        <p class="text-muted">Alternatively, you can try:</p>
        <a href="https://translate.google.com/?sl=${sourceLanguage}&tl=${targetLanguage}&text=${encodeURIComponent(text)}" 
           class="btn btn-sm btn-outline-primary" target="_blank">
          Open in Google Translate
        </a>
      </div>
    `;
  }
}

// Enhanced function to get a fresh CSRF token
async function getFreshCsrfToken() {
  try {
    const response = await fetch(`${CONFIG.API_URL}/match/csrf-token`, {
      method: 'GET',
      credentials: 'include'
    });
    
    if (!response.ok) {
      throw new Error(`Failed to get CSRF token: ${response.status}`);
    }
    
    const data = await response.json();
    console.log("Got fresh CSRF token");
    return data.csrf_token;
  } catch (error) {
    console.error("Error getting fresh CSRF token:", error);
    // Fall back to any existing token as last resort
    return getCsrfToken();
  }
}

// Helper function to get CSRF token
function getCsrfToken() {
  // Get from cookie or meta tag
  const tokenCookie = document.cookie
    .split('; ')
    .find(row => row.startsWith('csrf_token='));
    
  if (tokenCookie) {
    return tokenCookie.split('=')[1];
  }
  
  const metaTag = document.querySelector('meta[name="csrf-token"]');
  if (metaTag) {
    return metaTag.getAttribute('content');
  }
  
  return '';
}

// Enhanced version of updateMatchDetails that adds translation buttons
function enhancedUpdateMatchDetails(data) {
  // Call the original function first
  updateMatchDetails(data);
  
  // Then add translation buttons
  setTimeout(() => {
    addTranslationButtons();
  }, 100);
}

FEATURES.enhancedUpdateMatchDetails = enhancedUpdateMatchDetails;

// Listen for match details updating
document.addEventListener('match-details-updated', (e) => {
  // Add translation buttons after a short delay
  setTimeout(() => {
    addTranslationButtons();
  }, 100);
});

// Initialize translation when match mode is shown
document.addEventListener('veritrace-mode-changed', (e) => {
  if (e.detail.mode === 'match') {
    setTimeout(() => {
      initializeTranslationFeature();
    }, 500);
  }
});

// Initialize on page load if we're already in match mode
document.addEventListener('DOMContentLoaded', () => {
  // Check if match mode is active
  const matchModeVisible = document.getElementById('match-mode') && 
                          document.getElementById('match-mode').style.display !== 'none';
  
  if (matchModeVisible) {
    initializeTranslationFeature();
  }
});

// Register function with FEATURES object
setTimeout(() => {
  console.log("Registering passageTranslation with FEATURES");
  if (FEATURES) {
      FEATURES.passageTranslation = initializeTranslationFeature;
      console.log("Successfully registered passageTranslation");
  } else {
      console.error("FEATURES object not available for registration");
  }
}, 0);