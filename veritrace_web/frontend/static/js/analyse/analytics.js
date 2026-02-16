// analytics.js
import { CONFIG } from '../config.js';
import { showError, formatNumber } from '../utils.js';

// Analytics state
let statsCache = null;

export async function loadStats() {
    const statsPanel = document.getElementById('statsPanel');
    if (!statsPanel) {
        console.error('Stats panel element not found');
        return;
    }
    
    statsPanel.innerHTML = '<div class="alert alert-info">Loading statistics...</div>';
    
    try {
        // Add debug log
        console.log(`Fetching stats from: ${CONFIG.API_URL}/search/stats`);
        
        const response = await fetch(`${CONFIG.API_URL}/search/stats`);
        
        // Log the response status
        console.log(`Stats response status: ${response.status}`);
        
        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }
        
        // Parse response and log it
        const stats = await response.json();
        console.log('Stats loaded:', stats);
        
        // Check for errors
        if (stats.error) {
            throw new Error(stats.error);
        }
        
        // Display the stats
        displayStats(stats);
        
    } catch (error) {
        console.error('Stats error:', error);
        statsPanel.innerHTML = `
            <div class="alert alert-warning">
                Error loading statistics: ${error.message}
            </div>
        `;
    }
}

function displayStats(stats) {
    // Log the stats for debugging
    console.log('Displaying stats:', stats);
    
    // Find the container
    const statsPanel = document.getElementById('statsPanel');
    if (!statsPanel) {
        console.error('Stats panel not found');
        return;
    }
    
    // Format numbers for display
    const formatNumber = (num) => {
        if (num === undefined || num === null) return "0";
        return new Intl.NumberFormat().format(num);
    };
    
    // Format file size with appropriate unit
    const formatFileSize = (sizeInMB) => {
        if (sizeInMB === undefined || sizeInMB === null) return "0 MB";
        if (sizeInMB < 0.1) return `${Math.round(sizeInMB * 1024)} KB`;
        if (sizeInMB < 1000) return `${Math.round(sizeInMB * 100) / 100} MB`;
        return `${Math.round(sizeInMB / 10) / 100} GB`;
    };
    
    // Update the display with all the new stats
    statsPanel.innerHTML = `
        <div class="stats-grid">
            <div class="stat-card">
                <h4>${formatNumber(stats.unique_files || 0)}</h4>
                <p>Unique Files</p>
            </div>
            <div class="stat-card">
                <h4>${formatNumber(stats.total_segments || 0)}</h4>
                <p>Total Segments</p>
            </div>
            <div class="stat-card">
                <h4>${formatFileSize(stats.index_size_mb || 0)}</h4>
                <p>Index Size</p>
            </div>
        </div>
        <div class="text-center mt-2 text-muted small">
            <p>Index: ${stats.index_name || 'Unknown'}</p>
        </div>
    `;
    
    // Add CSS for better display
    const style = document.createElement('style');
    style.textContent = `
        .stats-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
            gap: 1rem;
            margin-top: 1rem;
        }
        .stat-card {
            background-color: #f8f9fa;
            border-radius: 8px;
            padding: 1rem;
            text-align: center;
            box-shadow: 0 2px 4px rgba(0,0,0,0.05);
            transition: transform 0.2s;
        }
        .stat-card:hover {
            transform: translateY(-2px);
            box-shadow: 0 4px 8px rgba(0,0,0,0.1);
        }
        .stat-card h4 {
            margin: 0;
            font-size: 1.5rem;
            font-weight: 600;
            color: #0d6efd;
        }
        .stat-card p {
            margin: 0.5rem 0 0;
            font-size: 0.875rem;
            color: #6c757d;
        }
    `;
    document.head.appendChild(style);
}

export function updateResultsAnalytics(results) {
    const resultsAnalytics = document.getElementById('results-analytics');
    if (!resultsAnalytics) return;

    // You can expand this to show charts and more detailed analytics
    resultsAnalytics.innerHTML = `
        <div class="row">
            <div class="col-md-6 mb-4">
                <div class="card">
                    <div class="card-body">
                        <h5 class="card-title">Match Distribution</h5>
                        <div class="chart-container">
                            <div id="matchDistributionChart"></div>
                        </div>
                    </div>
                </div>
            </div>
            <div class="col-md-6 mb-4">
                <div class="card">
                    <div class="card-body">
                        <h5 class="card-title">Results by File Size</h5>
                        <div class="chart-container">
                            <div id="fileSizeChart"></div>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    `;
}

export function updateCorpusAnalytics() {
    const corpusAnalytics = document.getElementById('corpus-analytics');
    if (!corpusAnalytics) return;

    corpusAnalytics.innerHTML = `
        <div class="row">
            <div class="col-md-6 mb-4">
                <div class="card">
                    <div class="card-body">
                        <h5 class="card-title">Document Size Distribution</h5>
                        <div class="chart-container">
                            <div id="docSizeChart"></div>
                        </div>
                    </div>
                </div>
            </div>
            <div class="col-md-6 mb-4">
                <div class="card">
                    <div class="card-body">
                        <h5 class="card-title">Term Distribution</h5>
                        <div class="chart-container">
                            <div id="termDistChart"></div>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    `;
}

export function calculateAverageScore(results) {
    if (!results || !results.length) return '0.00';
    const sum = results.reduce((acc, result) => acc + (result.score || 0), 0);
    return (sum / results.length).toFixed(2);
}

// Initialize analytics functionality
export function initializeAnalytics() {
    const tabs = document.querySelectorAll('button[data-bs-toggle="tab"]');
    tabs.forEach(tab => {
        tab.addEventListener('shown.bs.tab', event => {
            const targetId = event.target.getAttribute('data-bs-target');
            if (targetId === '#results-analytics') {
                updateResultsAnalytics();
            } else if (targetId === '#corpus-analytics') {
                updateCorpusAnalytics();
            }
        });
    });
}