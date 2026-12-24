pipeline {
  agent any
  stages {
    stage('Install') { steps { sh 'python -m pip install -e ".[dev]"' } }
    stage('Lint') { steps { sh 'ruff check src tests' } }
    stage('Test') { steps { sh 'pytest --cov=triage --cov-report=term-missing' } }
    stage('Triage sample') { steps { sh 'triage analyze-file --file samples/pytest/test_failure.log --output reports/jenkins.json' } }
  }
  post { always { archiveArtifacts artifacts: 'reports/**', allowEmptyArchive: true } }
}
