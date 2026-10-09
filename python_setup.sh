#!/bin/bash

# First make this script executable by running: chmod u+x python_setup.sh

# Exit on error
set -e

# Name of the virtual environment directory
VENV_DIR=".venv"

# Check if Python 3.14 is installed
if ! command -v python3.14 &> /dev/null; then
    echo "Python 3.14 is not installed. Please install it and rerun this script."
    exit 1
fi

# Remove existing virtual environment if it exists
if [ -d "$VENV_DIR" ]; then
    echo "Removing existing virtual environment in $VENV_DIR"
    rm -rf "$VENV_DIR"
fi

# Create virtual environment
python3.14 -m venv "$VENV_DIR"

echo "Virtual environment created in $VENV_DIR"

# Activate virtual environment (Unix)
if [ -f "$VENV_DIR/bin/activate" ]; then
    source "$VENV_DIR/bin/activate"
else
    echo "Could not find activate script in $VENV_DIR"
    exit 1
fi

# Install poetry
pip install --upgrade pip --index-url https://nexus3.rabobank.nl/repository/pypi-group/simple
pip install --index-url https://nexus3.rabobank.nl/repository/pypi-group/simple poetry

# Configure poetry to use in-project virtualenvs
poetry config virtualenvs.in-project true

# Install dependencies
poetry install

echo "Setup complete. Run 'source $VENV_DIR/bin/activate' to activate the virtual environment."