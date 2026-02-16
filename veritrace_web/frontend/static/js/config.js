export const CONFIG = {
    API_URL: '/api/',
    RESULTS_PER_PAGE: 10,
    SORT_FIELDS: [
        { id: 'filename', label: 'Filename', sortable: true },
        { id: 'title', label: 'Title', sortable: true },
        { id: 'author', label: 'Author', sortable: true },
        { id: 'date', label: 'Date', sortable: true },
        { id: 'language', label: 'Language', sortable: true },
        { id: 'score', label: 'Relevance Score', sortable: true },
        { id: 'hit_count', label: 'Hits', sortable: true },
        { id: 'snippet', label: 'Snippet', sortable: false }
    ],
    DEFAULT_MANIFEST_URL: 'https://api.digitale-sammlungen.de/iiif/presentation/v2/bsb11263808/manifest',
    DATE_PATTERNS: {
        arabicYears: /\b1[1-7]\d\d\b/g,  // Years 1100-1799
        regnal: /\b(?:anno|an)\.?\s+(?:dom(?:ini|\.|o)?|reg(?:ni|\.|o)?)\b/gi
    },
    BIBLICAL_PATTERNS: {
        references: /\b(?:Gen|Ex|Lev|Num|Deut|Josh|Judg|Ruth|[1-3]\s*Sam|[1-2]\s*Kings|[1-2]\s*Chron|Ezra|Neh|Est|Job|Ps|Prov|Eccl|Song|Isa|Jer|Lam|Ezek|Dan|Hos|Joel|Amos|Obad|Jonah|Mic|Nah|Hab|Zeph|Hag|Zech|Mal|Matt|Mark|Luke|John|Acts|Rom|[1-2]\s*Cor|Gal|Eph|Phil|Col|[1-2]\s*Thess|[1-3]\s*Tim|Titus|Phlm|Heb|Jas|[1-2]\s*Pet|[1-3]\s*John|Jude|Rev)\b\.?\s*(?:\d+[:.,]?\s*\d+)/gi,
        verseMarks: /[¶§]\s*\d+/g
    },
    // Translation feature configuration
    TRANSLATION: {
        // List of supported languages
        languages: [
            { code: 'en', name: 'English' },
            { code: 'la', name: 'Latin' },
            { code: 'el', name: 'Greek' },
            { code: 'fr', name: 'French' },
            { code: 'de', name: 'German' },
            { code: 'nl', name: 'Dutch' },
            { code: 'it', name: 'Italian' },
            { code: 'es', name: 'Spanish' }
        ],
        // Default target language
        defaultTargetLanguage: 'en',
        // Translation API URL - can be changed as needed
        apiUrl: 'https://libretranslate.de'
    }
};

// Add this export to config.js if you need to share configuration between modes
export const MODES = {
    EXPLORE: 'explore',
    SEARCH: 'search',
    MATCH: 'match',
    ANALYSE: 'analyse',
    READ: 'read'
};

// Initialize FEATURES object
export const FEATURES = {
    enhancedDocumentSelectors: null,
    passageTranslation: null
  };
  
  // Make FEATURES available globally
  if (typeof window !== 'undefined') {
    window.FEATURES = FEATURES;
  }