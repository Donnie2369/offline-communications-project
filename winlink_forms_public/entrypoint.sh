#!/bin/bash
set -e

# Create necessary directories if they don't exist
mkdir -p forms submissions

# Set proper permissions
chmod -R 777 forms submissions

# Execute the command passed to the container
exec "$@"
