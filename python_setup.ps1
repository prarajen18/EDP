# python_setup.ps1
# Creates a Python 3.14 virtual environment for this project and installs Poetry

# Check if Python 3.14 is installed
try {
    py -3.14 --version | Out-Null
} catch {
    Write-Error "Python 3.14 is not installed or not available via the py launcher. Please install Python 3.14 and try again."
    exit 1
}

# Set venv directory name
$venvDir = ".venv"

# Remove existing venv if it exists
if (Test-Path $venvDir) {
    Write-Host "Removing existing virtual environment at $venvDir..."
    Remove-Item $venvDir -Recurse -Force
}

# Create the virtual environment
py -3.14 -m venv $venvDir

Write-Host "Virtual environment created at $venvDir"

# Activate the virtual environment
& "$venvDir\Scripts\Activate.ps1"

# Upgrade pip and install Poetry
Write-Host "Installing Poetry..."
python -m pip install --upgrade pip --index-url https://nexus3.rabobank.nl/repository/pypi-group/simple
python -m pip install --index-url https://nexus3.rabobank.nl/repository/pypi-group/simple poetry

# Configure Poetry to use in-project virtualenvs
Write-Host "Configuring Poetry to use in-project virtualenvs..."
poetry config virtualenvs.in-project true

# Install project dependencies with Poetry
Write-Host "Installing project dependencies with Poetry..."
poetry install

Write-Host "Setup complete."
