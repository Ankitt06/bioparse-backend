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
                    export PATH="/opt/homebrew/opt/libpq/bin:/opt/homebrew/bin:$PATH"
                    rm -rf .venv
                    python3.12 -m venv .venv
                    . .venv/bin/activate
                    pip install --upgrade pip
                    pip install -r requirements.txt
                    pytest -v
                    rm -f test_bioparse.db
                '''
            }
        }

        stage('Package & Update Extractor Lambda') {
            steps {
                withAWS(credentials: 'aws-credentials', region: "${AWS_REGION}") {
                    sh '''
                        export PATH="/opt/homebrew/bin:$PATH"
                        cd lambda_worker
                        rm -rf pkg extractor.zip
                        mkdir -p pkg
                        ../.venv/bin/pip install -r requirements.txt -t pkg/
                        cp extractor.py pkg/
                        cd pkg && zip -r ../extractor.zip . && cd ..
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
