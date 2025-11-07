# Simple Amazon Product Scraper (FastAPI + React)

This project demonstrates a basic connection between a FastAPI backend and a React frontend to scrape and display product information from a single Amazon product page.

## Setup

### Backend (Python/FastAPI)

1.  Navigate to the `backend/` directory.
2.  Create and activate a Python virtual environment:
    ```bash
    python -m venv .venv
    .\.venv\Scripts\activate # On Windows PowerShell
    # source .venv/bin/activate # On Linux/macOS
    ```
3.  Install dependencies:
    ```bash
    pip install -r requirements.txt
    ```
4.  Create a `.env` file in the `backend/` directory:
    ```
    FRONTEND_URL=http://localhost:5173
    ```
5.  Run the FastAPI application:
    ```bash
    uvicorn main:app --host 0.0.0.0 --port 8000 --reload
    ```

### Frontend (React/Vite)

1.  Navigate to the `frontend/` directory.
2.  Install Node.js dependencies:
    ```bash
    npm install
    npm install axios # For API requests
    npm install -D tailwindcss postcss autoprefixer # For styling
    npx tailwindcss init -p # Initialize Tailwind config
    ```
3.  Create a `.env` file in the `frontend/` directory:
    ```
    VITE_API_BASE_URL=http://localhost:8000
    ```
4.  Start the React development server:
    ```bash
    npm run dev
    ```

## Usage

1.  Ensure both backend and frontend are running.
2.  Open your browser to `http://localhost:5173`.
3.  Enter an Amazon product URL (e.g., for a specific Lux Soap) and click "Scrape".