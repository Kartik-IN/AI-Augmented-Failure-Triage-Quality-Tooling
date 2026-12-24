pipeline {
  agent any
  stages {
    stage('Install') { steps { sh 'python -m pip install -e ".[dev]"' } }
    stage('Lint') { steps { sh 'ruff check src tests' } }
    stage('Test') { steps { sh 'pytest --cov=triage --cov-report=term-missing' } }
  }
  post { always { archiveArtifacts artifacts: 'reports/**', allowEmptyArchive: true } }
}
