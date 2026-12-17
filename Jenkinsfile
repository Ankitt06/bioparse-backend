pipeline {
    agent any

    environment {
        AWS_REGION  = 'ap-south-1'
        LAMBDA_NAME = 'bioparse-v1-extractor'
        APP_DIR     = '/home/ubuntu/bioparse-backend'
    }

    stages {
        stage('Checkout Backend') {
            steps {
                checkout scm
            }
        }

        stage('Run Pytest Suite') {
            steps {
                sh '''
                    rm -rf .venv lambda_worker/pkg lambda_worker/extractor.zip
                    python3 -m venv .venv
                    . .venv/bin/activate
                    pip install --upgrade pip
                    pip install -r requirements.txt
                    pytest -v tests
                    rm -f test_bioparse.db
                '''
            }
        }

        stage('Package & Update Extractor Lambda') {
            steps {
                withAWS(credentials: 'aws-credentials', region: "${AWS_REGION}") {
                    sh '''
                        cd lambda_worker
                        rm -rf pkg extractor.zip
                        mkdir -p pkg
                        ../.venv/bin/pip install --no-cache-dir --platform manylinux2014_x86_64 --implementation cp --python-version 3.11 --only-binary=:all: -r requirements.txt -t pkg/
                        cp extractor.py pkg/
                        rm -rf pkg/googleapiclient/discovery_cache/documents
                        find pkg -type d -name "__pycache__" -exec rm -rf {} +
                        find pkg -type f -name "*.pyc" -delete
                        find pkg -type f -name "*.pyo" -delete
                        cd pkg && zip -r9 ../extractor.zip . && cd ..
                        du -sh pkg/ extractor.zip
                        aws lambda update-function-code \
                            --function-name ${LAMBDA_NAME} \
                            --zip-file fileb://extractor.zip \
                            --region ${AWS_REGION}
                        rm -rf pkg extractor.zip
                    '''
                }
            }
        }

        stage('Deploy Backend Container to EC2') {
            steps {
                withCredentials([string(credentialsId: 'ec2-public-host', variable: 'EC2_HOST')]) {
                    sshagent(credentials: ['bioparse-ec2-pem']) {
                        sh '''
                            ssh -o StrictHostKeyChecking=no ubuntu@${EC2_HOST} << 'EOF'
                                set -e
                                cd /home/ubuntu/bioparse-backend
                                git pull origin main
                                docker compose up -d --build --remove-orphans
                                docker image prune -f
EOF
                        '''
                    }
                }
            }
        }

        stage('Smoke Test Health & Prometheus Metrics') {
            steps {
                withCredentials([string(credentialsId: 'ec2-public-host', variable: 'EC2_HOST')]) {
                    sh '''
                        sleep 8
                        curl -f http://${EC2_HOST}/api/health
                        curl -f http://${EC2_HOST}/metrics | head -n 5
                    '''
                }
            }
        }
    }

    post {
        success {
            echo 'bioparse-backend & Lambda deployed successfully!'
        }
    }
}
