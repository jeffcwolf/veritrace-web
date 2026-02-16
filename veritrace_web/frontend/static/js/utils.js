// Utility functions shared across modules

export function escapeHtml(unsafe) {
    if (unsafe == null) return '';
    return String(unsafe)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
}

export function showError(message) {
    const errorContainer = document.getElementById('errorContainer');
    if (errorContainer) {
        errorContainer.innerHTML = `<div class="alert alert-danger">${message}</div>`;
    }
}

export function clearError() {
    const errorContainer = document.getElementById('errorContainer');
    if (errorContainer) {
        errorContainer.innerHTML = '';
    }
}

export function showSuccess(message) {
    // Try to use a success container if it exists
    const successContainer = document.getElementById('successContainer');
    if (successContainer) {
        successContainer.innerHTML = `<div class="alert alert-success alert-dismissible fade show">
            ${message}
            <button type="button" class="btn-close" data-bs-dismiss="alert" aria-label="Close"></button>
        </div>`;
        return;
    }
    
    // Fallback: create a temporary toast-like notification
    const successDiv = document.createElement('div');
    successDiv.className = 'alert alert-success alert-dismissible fade show position-fixed';
    successDiv.style.cssText = 'top: 20px; right: 20px; z-index: 9999; max-width: 400px;';
    successDiv.innerHTML = `
        ${message}
        <button type="button" class="btn-close" data-bs-dismiss="alert" aria-label="Close"></button>
    `;
    
    document.body.appendChild(successDiv);
    
    // Auto-remove after 3 seconds
    setTimeout(() => {
        if (successDiv.parentNode) {
            successDiv.parentNode.removeChild(successDiv);
        }
    }, 3000);
}

export function formatNumber(num) {
    return num?.toLocaleString() || '0';
}

export function downloadFile(content, filename, type) {
    const blob = new Blob([content], { type });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
}

/**
 * Show a loading indicator with a message
 * @param {string} message - The message to display
 */
export function showLoading(message) {
    // Check if the loading indicator already exists
    let loadingIndicator = document.getElementById('loadingIndicator');
    
    if (!loadingIndicator) {
        // Create the loading indicator
        loadingIndicator = document.createElement('div');
        loadingIndicator.id = 'loadingIndicator';
        loadingIndicator.className = 'position-fixed top-50 start-50 translate-middle bg-white p-3 rounded shadow-lg d-flex align-items-center';
        loadingIndicator.style.zIndex = '9999';
        loadingIndicator.innerHTML = `
            <div class="spinner-border text-primary me-3" role="status">
                <span class="visually-hidden">Loading...</span>
            </div>
            <span id="loadingMessage">Loading...</span>
        `;
        document.body.appendChild(loadingIndicator);
    }
    
    // Update the loading message
    document.getElementById('loadingMessage').textContent = message || 'Loading...';
    
    // Show the loading indicator
    loadingIndicator.style.display = 'flex';
}

/**
 * Hide the loading indicator
 */
export function hideLoading() {
    const loadingIndicator = document.getElementById('loadingIndicator');
    if (loadingIndicator) {
        loadingIndicator.style.display = 'none';
    }
}

// Debug utilities
// Fixed updateDebugPanel function with correct time unit handling

export function updateDebugPanel(debugInfo) {
    const debugPanel = document.getElementById('debugPanel');
    if (!debugPanel) return;
    
    console.log("Updating debug panel with:", JSON.stringify(debugInfo, null, 2));


    
    // Handle case where debugInfo is undefined/null
    if (!debugInfo) {
        debugPanel.innerHTML = '<div class="alert alert-warning">No debug information available</div>';
        return;
    }
    
    // Create content for debug panel
    let content = `
        <div class="card mb-3">
            <div class="card-header">
                Search Debug Information
            </div>
            <div class="card-body">
                <p><strong>Search Time:</strong> ${debugInfo.searchTime || 'N/A'} ms</p>
            </div>
        </div>
    `;
    
    // Add performance profile if available
    if (debugInfo.rawResponse && debugInfo.rawResponse.performance) {
        console.log("Performance data found:", JSON.stringify(debugInfo.rawResponse.performance, null, 2));
        
        const perf = debugInfo.rawResponse.performance;
        
        // Extract values, being careful about units
        // es_time might be in ms already, but total_execution_time is in seconds
        const esTime = perf.es_time || 0; // Elasticsearch time - typically in milliseconds
        const appTime = perf.app_processing_time || 0; // App time - typically in seconds
        const totalTime = perf.total_execution_time || 0; // Total time - in seconds
        
        // Convert everything to milliseconds for consistent comparison
        const esTimeMs = esTime; // Already in ms
        const appTimeMs = appTime * 1000; // Convert seconds to ms
        const totalTimeMs = totalTime * 1000; // Convert seconds to ms
        
        // Alternative calculation: if the provided times don't add up to the total,
        // we might need to handle a different unit structure
        const calculatedTotalMs = esTimeMs + appTimeMs;
        
        console.log("Time calculations:", {
            provided: {
                esTimeMs,
                appTimeMs,
                totalTimeMs
            },
            calculated: {
                calculatedTotalMs
            }
        });
        
        // Calculate percentages - use the larger of the provided total or calculated total
        // This helps handle cases where the provided metrics might not align
        const effectiveTotalMs = Math.max(totalTimeMs, calculatedTotalMs);
        
        let esPercentage = Math.round((esTimeMs / effectiveTotalMs) * 100);
        let appPercentage = Math.round((appTimeMs / effectiveTotalMs) * 100);
        
        // Handle edge cases
        if (isNaN(esPercentage)) esPercentage = 0;
        if (isNaN(appPercentage)) appPercentage = 0;
        
        // If a large portion is unaccounted for, add a third category
        const unaccountedMs = effectiveTotalMs - esTimeMs - appTimeMs;
        const unaccountedPercentage = Math.max(0, 100 - esPercentage - appPercentage);
        
        console.log("Percentage calculations:", {
            esPercentage,
            appPercentage,
            unaccountedPercentage,
            unaccountedMs
        });
        
        // Helper function to format percentage bars
        const getBar = (percentage, color) => {
            if (typeof percentage !== 'number' || isNaN(percentage) || percentage <= 0) return '';
            // Ensure percentage is a valid number between 0-100
            const validPercent = Math.max(0, Math.min(100, percentage));
            return `<div class="progress-bar ${color}" role="progressbar" style="width: ${validPercent}%" 
                   aria-valuenow="${validPercent}" aria-valuemin="0" aria-valuemax="100">${validPercent}%</div>`;
        };
        
        content += `
            <div class="card mb-3">
                <div class="card-header">
                    Performance Profile
                </div>
                <div class="card-body">
                    <h5>Total Query Time: ${totalTime.toFixed(3)}s (${effectiveTotalMs.toFixed(2)} ms)</h5>
                    <p>Elasticsearch internal time: ${esTimeMs.toFixed(2)} ms</p>
                    <p>Application processing time: ${appTimeMs.toFixed(2)} ms</p>
                    
                    <h6 class="mt-3">Time Breakdown</h6>
                    <table class="table table-sm">
                        <thead>
                            <tr>
                                <th>Component</th>
                                <th>Time (ms)</th>
                                <th>Percentage</th>
                                <th width="40%">Visualization</th>
                            </tr>
                        </thead>
                        <tbody>`;
        
        // Only show components with meaningful time values
        if (esTimeMs > 0) {
            content += `
                <tr>
                    <td>Elasticsearch</td>
                    <td>${esTimeMs.toFixed(2)}</td>
                    <td>${esPercentage}%</td>
                    <td>
                        <div class="progress">
                            ${getBar(esPercentage, 'bg-warning')}
                        </div>
                    </td>
                </tr>`;
        }
        
        if (appTimeMs > 0) {
            content += `
                <tr>
                    <td>App Processing</td>
                    <td>${appTimeMs.toFixed(2)}</td>
                    <td>${appPercentage}%</td>
                    <td>
                        <div class="progress">
                            ${getBar(appPercentage, 'bg-info')}
                        </div>
                    </td>
                </tr>`;
        }
        
        // Add unaccounted time if significant
        if (unaccountedMs > 10 && unaccountedPercentage > 5) {
            content += `
                <tr>
                    <td>Other/Network</td>
                    <td>${unaccountedMs.toFixed(2)}</td>
                    <td>${unaccountedPercentage}%</td>
                    <td>
                        <div class="progress">
                            ${getBar(unaccountedPercentage, 'bg-secondary')}
                        </div>
                    </td>
                </tr>`;
        }
        
        content += `
                        </tbody>
                    </table>
                </div>
            </div>`;
            
        // Add search features information
        if (perf.search_features) {
            content += `
                <div class="card mb-3">
                    <div class="card-header">
                        Search Features
                    </div>
                    <div class="card-body">
                        <table class="table table-sm">
                            <tbody>`;
                            
            for (const [feature, value] of Object.entries(perf.search_features)) {
                content += `
                    <tr>
                        <td><strong>${feature}</strong></td>
                        <td>${value === true ? '✅ Enabled' : value === false ? '❌ Disabled' : value}</td>
                    </tr>`;
            }
            
            content += `
                            </tbody>
                        </table>
                    </div>
                </div>`;
        }
        
        // Add performance analysis
        content += `
            <div class="card mb-3">
                <div class="card-header">
                    Performance Analysis
                </div>
                <div class="card-body">`;
                
        // Determine the main bottleneck
        let bottleneckComponent = "Unknown";
        let bottleneckPercentage = 0;
        
        if (esPercentage > bottleneckPercentage) {
            bottleneckComponent = "Elasticsearch";
            bottleneckPercentage = esPercentage;
        }
        
        if (appPercentage > bottleneckPercentage) {
            bottleneckComponent = "Application Processing";
            bottleneckPercentage = appPercentage;
        }
        
        if (unaccountedPercentage > bottleneckPercentage) {
            bottleneckComponent = "Network/Other";
            bottleneckPercentage = unaccountedPercentage;
        }
        
        // Only consider it a clear bottleneck if it's over 50%
        if (bottleneckPercentage > 50) {
            content += `
                <div class="alert alert-warning">
                    <h6>Performance Bottleneck: ${bottleneckComponent}</h6>
                    <p>${bottleneckComponent} is using <strong>${bottleneckPercentage}%</strong> of the total query time.</p>
                    <p><strong>Optimization Tips:</strong></p>
                    <ul>`;
                    
            if (bottleneckComponent === "Elasticsearch") {
                content += `
                    <li>Simplify your query structure - complex queries take longer to execute</li>
                    <li>Limit the number of fields being searched</li>
                    <li>Use filter context for non-scoring clauses</li>
                    <li>Check if indices need to be optimized</li>
                    <li>Verify your Elasticsearch server resources (CPU, memory, I/O)</li>
                    <li>Consider adding more shards or nodes if you have high query volume</li>
                    <li>Enable request caching for frequent searches</li>`;
            } else if (bottleneckComponent === "Application Processing") {
                content += `
                    <li>Optimize your application's result processing code</li>
                    <li>Reduce highlight processing or fragment counts</li>
                    <li>Consider pagination to reduce the number of results processed at once</li>
                    <li>Check for inefficient algorithms in your post-processing code</li>`;
            } else {
                content += `
                    <li>Check network latency between your application and Elasticsearch</li>
                    <li>Consider co-locating your application with Elasticsearch</li>
                    <li>Optimize request/response sizes</li>
                    <li>Implement connection pooling</li>`;
            }
                
            content += `
                    </ul>
                </div>`;
        } else {
            // If no clear bottleneck, provide general info
            content += `
                <div class="alert alert-info">
                    <h6>No Clear Single Bottleneck</h6>
                    <p>The query processing time is distributed across multiple components:</p>
                    <ul>
                        <li>Elasticsearch: ${esPercentage}%</li>
                        <li>Application processing: ${appPercentage}%</li>
                        ${unaccountedPercentage > 5 ? `<li>Other/Network: ${unaccountedPercentage}%</li>` : ''}
                    </ul>
                    <p>Total execution time: ${totalTime.toFixed(3)}s</p>
                </div>`;
        }
        
        // Add specific advice based on total time
        if (totalTime > 5) {
            content += `
                <div class="alert alert-danger">
                    <h6>Critical Performance Issue</h6>
                    <p>Your total query time of ${totalTime.toFixed(3)}s is extremely high. 
                    Users typically expect search results in under 1 second.</p>
                    <p><strong>Primary improvements to consider:</strong></p>
                    <ul>
                        <li>Implement search query caching</li>
                        <li>Reduce the index size or splitting into smaller indices</li>
                        <li>Add more hardware resources (CPU, memory) to your Elasticsearch cluster</li>
                        <li>Use async search for long-running queries</li>
                        <li>Implement pagination and smaller result sets</li>
                        <li>Check for expensive scripted fields or aggregations</li>
                        <li>Review your mapping and consider adding more specific field types</li>
                        <li>Profile your query using Elasticsearch's _profile API</li>
                    </ul>
                </div>`;
        } else if (totalTime > 1) {
            content += `
                <div class="alert alert-warning">
                    <h6>Performance Concern</h6>
                    <p>Your total query time of ${totalTime.toFixed(3)}s is higher than ideal. 
                    Consider optimizing to bring it under 1 second.</p>
                    <p><strong>Suggestions:</strong></p>
                    <ul>
                        <li>Simplify your query if possible</li>
                        <li>Use filter context for non-scoring clauses</li>
                        <li>Limit the number of fields being searched</li>
                        <li>Consider caching frequent searches</li>
                    </ul>
                </div>`;
        }
        
        content += `</div></div>`;
    }
    
    // Add raw response data if available
    if (debugInfo.rawResponse) {
        const cleanResponse = {...debugInfo.rawResponse};
        
        content += `
            <div class="card">
                <div class="card-header">
                    Raw Response Data
                </div>
                <div class="card-body">
                    <pre class="debug-json">${JSON.stringify(cleanResponse, null, 2)}</pre>
                </div>
            </div>
        `;
    }
    
    // Add error information if available
    if (debugInfo.error) {
        content += `
            <div class="card border-danger mt-3">
                <div class="card-header bg-danger text-white">
                    Error Information
                </div>
                <div class="card-body">
                    <p class="text-danger">${debugInfo.error}</p>
                </div>
            </div>
        `;
    }
    
    // Set the content
    debugPanel.innerHTML = content;
    
}