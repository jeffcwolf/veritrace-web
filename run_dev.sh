#!/bin/bash
# run_dev.sh - Improved development script with port handling

# Set default port
DEFAULT_PORT=5001
PORT=$DEFAULT_PORT

# Load environment variables
export FLASK_APP=wsgi:app
export FLASK_ENV=development
export ELASTICSEARCH_URL=http://localhost:9200

# Check if the default port is in use
check_port() {
    local port=$1
    if command -v lsof >/dev/null 2>&1; then
        # If lsof is available (Mac/Linux)
        PROCESS_INFO=$(lsof -i :$port -sTCP:LISTEN -t 2>/dev/null)
        if [ -n "$PROCESS_INFO" ]; then
            return 0  # Port is in use
        else
            return 1  # Port is free
        fi
    elif command -v netstat >/dev/null 2>&1; then
        # If netstat is available (Windows/Linux)
        PROCESS_INFO=$(netstat -ano | grep -E "\s*TCP\s+.*:$port\s+.*\s+LISTENING" 2>/dev/null)
        if [ -n "$PROCESS_INFO" ]; then
            return 0  # Port is in use
        else
            return 1  # Port is free
        fi
    else
        echo "Warning: Neither lsof nor netstat is available. Cannot check ports."
        return 1  # Assume port is free to continue
    fi
}

find_free_port() {
    local port=$1
    while check_port $port; do
        port=$((port + 1))
    done
    echo $port
}

# Check if the default port is in use
if check_port $DEFAULT_PORT; then
    echo "⚠️  Port $DEFAULT_PORT is already in use. Options:"
    echo "   1) Kill the existing process and use port $DEFAULT_PORT"
    echo "   2) Use a different port automatically"
    echo "   3) Specify a custom port"
    echo "   q) Quit"
    
    read -p "Choose an option (1/2/3/q): " choice
    
    case $choice in
        1)
            # Try to kill the existing process
            if command -v lsof >/dev/null 2>&1; then
                PID=$(lsof -i :$DEFAULT_PORT -sTCP:LISTEN -t)
                if [ -n "$PID" ]; then
                    echo "Killing process $PID using port $DEFAULT_PORT..."
                    kill $PID
                    sleep 2  # Wait a bit for the process to terminate
                    if check_port $DEFAULT_PORT; then
                        echo "Failed to free port $DEFAULT_PORT. Consider using a different port."
                        PORT=$(find_free_port $DEFAULT_PORT)
                        echo "Automatically selected port $PORT"
                    else
                        echo "Successfully freed port $DEFAULT_PORT"
                    fi
                fi
            else
                echo "lsof command not available. Cannot automatically kill the process."
                PORT=$(find_free_port $DEFAULT_PORT)
                echo "Automatically selected port $PORT"
            fi
            ;;
        2)
            # Find an available port
            PORT=$(find_free_port $DEFAULT_PORT)
            echo "Automatically selected port $PORT"
            ;;
        3)
            # Let user specify a port
            read -p "Enter port number: " custom_port
            if [[ "$custom_port" =~ ^[0-9]+$ ]] && [ "$custom_port" -gt 1024 ] && [ "$custom_port" -lt 65536 ]; then
                if check_port $custom_port; then
                    echo "Port $custom_port is also in use. Finding an available port..."
                    PORT=$(find_free_port $DEFAULT_PORT)
                else
                    PORT=$custom_port
                fi
            else
                echo "Invalid port number. Finding an available port..."
                PORT=$(find_free_port $DEFAULT_PORT)
            fi
            echo "Using port $PORT"
            ;;
        q|Q)
            echo "Exiting..."
            exit 0
            ;;
        *)
            echo "Invalid option. Finding an available port..."
            PORT=$(find_free_port $DEFAULT_PORT)
            echo "Automatically selected port $PORT"
            ;;
    esac
fi

echo "========================================================"
echo " Starting Veritrace development server on port $PORT"
echo " URL: http://localhost:$PORT/"
echo "========================================================"

# Start Flask development server with the selected port
flask run --host=0.0.0.0 --port=$PORT