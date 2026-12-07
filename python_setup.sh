#!/bin/bash

# First make this script executable by running: chmod u+x python_setup.sh

# Exit on error
set -e

# Name of the virtual environment directory
VENV_DIR=".venv"
PYTHON_VERSION="3.12"
PYTHON_COMMAND="python${PYTHON_VERSION}"
PACKAGE_INDEX_URL="https://nexus3.rabobank.nl/repository/pypi-group/simple"

if ! command -v "$PYTHON_COMMAND" &> /dev/null; then
    echo "Python $PYTHON_VERSION is not installed. Please install it and rerun this script."
    exit 1
fi

if ! "$PYTHON_COMMAND" -c 'import sys; sys.exit(sys.version_info < (3, 12, 16))'; then
    echo "Python 3.12.16 or newer within Python 3.12 is required. Please update Python and rerun this script."
    exit 1
fi

# Remove existing virtual environment if it exists
if [ -d "$VENV_DIR" ]; then
    echo "Removing existing virtual environment in $VENV_DIR"
    rm -rf "$VENV_DIR"
fi

# Create virtual environment
"$PYTHON_COMMAND" -m venv "$VENV_DIR"

echo "Virtual environment created in $VENV_DIR"

# Activate virtual environment (Unix)
if [ -f "$VENV_DIR/bin/activate" ]; then
    source "$VENV_DIR/bin/activate"
else
    echo "Could not find activate script in $VENV_DIR"
    exit 1
fi

# Install poetry
pip install --upgrade pip --index-url "$PACKAGE_INDEX_URL"
pip install --index-url "$PACKAGE_INDEX_URL" poetry

# Configure poetry to use in-project virtualenvs
poetry config virtualenvs.in-project true

# Install dependencies
poetry install

echo "Setup complete. Run 'source $VENV_DIR/bin/activate' to activate the virtual environment."