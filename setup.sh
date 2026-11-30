#!/usr/bin/env bash
# ==============================================================================
# setup.sh — One-Command Setup & Launch Script
# Distributed DBMS & Explainable AI Diabetes Readmission Risk Platform
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Text styles
BOLD='\033[1m'
GREEN='\033[0;32m'
CYAN='\033[0;36m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

echo -e "${BOLD}${CYAN}"
echo "========================================================================"
echo "  🏥 Distributed DBMS & Clinical Readmission Risk Platform Setup"
echo "========================================================================"
echo -e "${NC}"

# Parse optional arguments
RESET_FLAG=""
DEV_MODE=false
for arg in "$@"; do
  case $arg in
    --reset)
      RESET_FLAG="--reset"
      shift
      ;;
    --dev)
      DEV_MODE=true
      shift
      ;;
    --help|-h)
      echo "Usage: ./setup.sh [OPTIONS]"
      echo ""
      echo "Options:"
      echo "  --reset     Drop existing database tables before recreating schemas and loading data"
      echo "  --dev       Start database containers only; run backend and frontend locally"
      echo "  -h, --help  Show this help message"
      exit 0
      ;;
  esac
done

# ── 1. Check Prerequisites ───────────────────────────────────────────────────
echo -e "${BOLD}[1/5] Verifying environment and tools...${NC}"

if ! command -v docker &> /dev/null; then
  echo -e "${RED}✗ Error: 'docker' is not installed or not in PATH.${NC}"
  echo "Please install Docker Desktop: https://www.docker.com/products/docker-desktop/"
  exit 1
fi

# Detect docker compose plugin or standalone docker-compose
if docker compose version &> /dev/null; then
  DOCKER_COMPOSE="docker compose"
elif command -v docker-compose &> /dev/null; then
  DOCKER_COMPOSE="docker-compose"
else
  echo -e "${RED}✗ Error: Neither 'docker compose' nor 'docker-compose' was found.${NC}"
  exit 1
fi

# Check Docker daemon connectivity
if ! docker info &> /dev/null; then
  echo -e "${RED}✗ Error: Docker daemon is not running.${NC}"
  echo "Please start Docker Desktop and run ./setup.sh again."
  exit 1
fi

# Check or generate .env file
if [ ! -f ".env" ]; then
  echo -e "  ${YELLOW}ℹ .env file not found. Creating .env from .env.example...${NC}"
  cp .env.example .env
  echo -e "  ${GREEN}✓ .env created successfully.${NC}"
else
  echo -e "  ${GREEN}✓ .env found.${NC}"
fi

# ── 2. Start PostgreSQL Distributed Sites ─────────────────────────────────────
echo -e "\n${BOLD}[2/5] Starting Distributed PostgreSQL Database Sites (Sites 1, 2, 3)...${NC}"
$DOCKER_COMPOSE up -d site1_db site2_db site3_db

echo "  Waiting for database containers to become healthy..."
MAX_WAIT=60
WAITED=0
until [ $($DOCKER_COMPOSE ps -q site1_db site2_db site3_db | wc -l) -eq 3 ] || [ $WAITED -ge $MAX_WAIT ]; do
  sleep 2
  WAITED=$((WAITED + 2))
done

# Wait for pg_isready on each site
for site in site1_db site2_db site3_db; do
  echo -n "  Checking $site ... "
  RETRIES=30
  until $DOCKER_COMPOSE exec -T "$site" pg_isready -q || [ $RETRIES -le 0 ]; do
    sleep 1
    RETRIES=$((RETRIES - 1))
  done
  if [ $RETRIES -le 0 ]; then
    echo -e "${RED}FAILED${NC}"
    echo "Container $site failed to become ready."
    exit 1
  else
    echo -e "${GREEN}READY ✓${NC}"
  fi
done

# ── 3. Seed Schemas, Users, Distributed Data & ML Pipeline ────────────────────
echo -e "\n${BOLD}[3/5] Running Unified Seed & Data Distribution Pipeline...${NC}"

# Check for host python with virtualenv or run via backend container
RUN_VIA_CONTAINER=false
PYTHON_CMD=""

if [ -f "backend/.venv/bin/python" ]; then
  PYTHON_CMD="backend/.venv/bin/python"
elif command -v python3 &> /dev/null && python3 -c "import psycopg2, sqlalchemy, pydantic, sklearn, shap" &> /dev/null; then
  PYTHON_CMD="python3"
else
  RUN_VIA_CONTAINER=true
fi

if [ "$RUN_VIA_CONTAINER" = false ]; then
  echo -e "  Using local Python environment: ${CYAN}${PYTHON_CMD}${NC}"
  $PYTHON_CMD backend/scripts/seed_demo.py $RESET_FLAG
else
  echo -e "  ${YELLOW}ℹ Local Python dependencies not found on host. Running seed script inside backend container...${NC}"
  $DOCKER_COMPOSE run --rm backend python scripts/seed_demo.py $RESET_FLAG
fi

# ── 4. Start Application Services ─────────────────────────────────────────────
if [ "$DEV_MODE" = false ]; then
  echo -e "\n${BOLD}[4/5] Launching Backend API and Frontend Dashboard containers...${NC}"
  $DOCKER_COMPOSE up -d backend frontend

  echo "  Waiting for backend healthcheck..."
  for i in {1..20}; do
    if curl -s http://localhost:8000/health | grep -q '"status":"ok"' || curl -s http://localhost:8000/health | grep -q "Diabetes Readmission"; then
      echo -e "  ${GREEN}✓ Backend API is live and healthy.${NC}"
      break
    fi
    sleep 2
  done
else
  echo -e "\n${BOLD}[4/5] Dev Mode: Database sites are running.${NC}"
  echo "  To run backend locally:"
  echo "    source backend/.venv/bin/activate && uvicorn app.main:app --reload --port 8000"
  echo "  To run frontend locally:"
  echo "    cd frontend && npm run dev"
fi

# ── 5. Setup Complete Summary ─────────────────────────────────────────────────
echo -e "\n${BOLD}${GREEN}"
echo "========================================================================"
echo "  🎉 All Systems Ready!"
echo "========================================================================"
echo -e "${NC}"
echo -e "  ${BOLD}Interactive Web Applications:${NC}"
echo -e "    • Frontend Medical Dashboard:  ${CYAN}http://localhost:5173${NC}"
echo -e "    • FastAPI Swagger UI Docs:     ${CYAN}http://localhost:8000/docs${NC}"
echo -e "    • FastAPI ReDoc:               ${CYAN}http://localhost:8000/redoc${NC}"
echo -e "    • Backend Health Status:       ${CYAN}http://localhost:8000/health${NC}"
echo ""
echo -e "  ${BOLD}Demo Login Accounts:${NC}"
echo -e "    ┌───────────────────┬──────────────┬──────────────────┬─────────────────────────────┐"
echo -e "    │ Role              │ Username     │ Password         │ Capabilities                │"
echo -e "    ├───────────────────┼──────────────┼──────────────────┼─────────────────────────────┤"
echo -e "    │ Administrator     │ admin        │ AdminPass123!    │ Full DDBMS, 2PC, Audits, ML │"
echo -e "    │ Healthcare User   │ doctor       │ DoctorPass123!   │ Search, Risk AI, SHAP XAI   │"
echo -e "    └───────────────────┴──────────────┴──────────────────┴─────────────────────────────┘"
echo ""
echo -e "  ${BOLD}Distributed Database Ports (Host):${NC}"
echo -e "    • Site 1 (Patients & Admissions):      ${CYAN}localhost:5433${NC}"
echo -e "    • Site 2 (Diagnoses & Medications):    ${CYAN}localhost:5434${NC}"
echo -e "    • Site 3 (Laboratory & Outcomes):      ${CYAN}localhost:5435${NC}"
echo ""
echo -e "  ${BOLD}Helpful Commands:${NC}"
echo -e "    • Stop all containers:                 ${YELLOW}$DOCKER_COMPOSE down${NC}"
echo -e "    • Re-seed and reset databases:         ${YELLOW}./setup.sh --reset${NC}"
echo -e "    • Run test suite:                      ${YELLOW}backend/.venv/bin/pytest backend/tests${NC}"
echo -e "    • View backend container logs:         ${YELLOW}$DOCKER_COMPOSE logs -f backend${NC}"
echo "========================================================================"
