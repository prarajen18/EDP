# python_setup.ps1
# Creates the configured Python environment for this project and installs Poetry

$pythonVersion = "3.12"
$packageIndexUrl = "https://nexus3.rabobank.nl/repository/pypi-group/simple"

try {
    py "-$pythonVersion" -c 'import sys; sys.exit(sys.version_info < (3, 12, 16))'
    if ($LASTEXITCODE -ne 0) {
        Write-Error "Python 3.12.16 or newer within Python 3.12 is required. Please update Python and try again."
        exit 1
    }
} catch {
    Write-Error "Python $pythonVersion is not available via the py launcher. Please install Python 3.12.16 or newer within Python 3.12 and try again."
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
py "-$pythonVersion" -m venv $venvDir

Write-Host "Virtual environment created at $venvDir"

# Activate the virtual environment
& "$venvDir\Scripts\Activate.ps1"

# Upgrade pip and install Poetry
Write-Host "Installing Poetry..."
python -m pip install --upgrade pip --index-url $packageIndexUrl
python -m pip install --index-url $packageIndexUrl poetry

# Configure Poetry to use in-project virtualenvs
Write-Host "Configuring Poetry to use in-project virtualenvs..."
poetry config virtualenvs.in-project true

# Install project dependencies with Poetry
Write-Host "Installing project dependencies with Poetry..."
poetry install

Write-Host "Setup complete."
