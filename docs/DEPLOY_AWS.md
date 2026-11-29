# Deploying on AWS

The app has two parts: the **app server** (this repo's Docker image) and **Ollama** (the language models).
Locally both run on one laptop. On AWS the simplest production-like setup is:

| Part | AWS service | Why |
|---|---|---|
| App server (FastAPI, LangGraph, Whisper) | **App Runner** or **ECS Fargate** | runs the Docker image, HTTPS and scaling handled for you |
| Language models | **EC2 GPU instance** (for example g5.xlarge) running Ollama, or **Amazon Bedrock** | an 8B model needs a GPU for interview-speed answers |
| Resumes and reports | **EFS** volume mounted at `/app/data`, or later **RDS PostgreSQL** + **S3** | the app stores SQLite files in `data/` |
| Secrets and config | **App Runner / ECS environment variables**, **Secrets Manager** | `MODEL`, `OLLAMA_HOST` |

## Steps (ECS Fargate + an Ollama GPU instance)

1. **Build and push the image** to Amazon ECR:

   ```bash
   aws ecr create-repository --repository-name mock-interviewer
   aws ecr get-login-password | docker login --username AWS --password-stdin <account>.dkr.ecr.<region>.amazonaws.com
   docker build --platform linux/amd64 -t mock-interviewer .
   docker tag mock-interviewer <account>.dkr.ecr.<region>.amazonaws.com/mock-interviewer:latest
   docker push <account>.dkr.ecr.<region>.amazonaws.com/mock-interviewer:latest
   ```

2. **Start Ollama on a GPU instance** (Deep Learning AMI), then `ollama pull qwen3:8b` and
   `ollama pull nomic-embed-text`. Keep it in a private subnet; only the app's security group may reach port 11434.

3. **Create an ECS Fargate service** from the image: 1 vCPU / 3 GB is enough (Whisper base.en runs on CPU),
   port 8000, environment `OLLAMA_HOST=http://<ollama-private-ip>:11434`, an EFS volume at `/app/data`,
   behind an Application Load Balancer with HTTPS (ACM certificate). The microphone and camera only work over HTTPS.

4. **Health check**: `/api/modes` (the Dockerfile's HEALTHCHECK uses the same path).

## Before real users

- **Sign-in**: the app has no accounts yet; put it behind Cognito or an ALB authentication rule.
- **Database**: move from SQLite on EFS to PostgreSQL (RDS) when more than one app instance runs.
- **Costs**: a GPU instance costs money every hour it runs; stop it when not in use, or use Bedrock
  (pay per request) by swapping `ChatOllama` for `ChatBedrock` in `app/llm.py`.

Status: this guide, the Dockerfile and docker-compose.yml have not been run yet (Docker isn't installed on
the development machine). The app itself is tested locally; build the image once before relying on these steps.
